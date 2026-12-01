"""O maestro: junta todas as peças e orquestra a vida do Orion.

Tudo entra por injeção de dependência (ouvidos, boca, cérebro,
visão, banco, roteador, memória) — por isso os testes conseguem
montar um Orion inteiro com peças falsas, sem áudio e sem câmera.
"""
import threading
import time
from abc import ABC, abstractmethod

from .banco_pessoas import BancoDePessoas
from .boca import Boca
from .cerebro import Cerebro
from .memoria import Memoria
from .ouvidos import Ouvidos
from .reconhecedor import ReconhecedorDono
from .roteador import Roteador
from .visao import Visao, VisaoCega, criar_visao

TEMPO_SEM_ROSTO_PARA_TRAVAR = 120.0

# A voz fala o essencial; a tela mostra a resposta completa.
FRASES_PARA_FALAR = 2
CARACTERES_PARA_FALAR = 260

DESPEDIDAS = {
    "tchau", "tchau orion", "até logo", "ate logo", "até mais", "ate mais",
    "encerra", "encerrar", "encerra orion", "desliga", "desligar",
    "desliga orion", "sai", "sair", "fecha", "sessão encerrada",
}


class ObservadorDoOrion(ABC):
    """Contrato do padrão Observer: quem quiser assistir aos eventos
    do Orion (janela, arquivador, teste...) implementa esta classe."""

    @abstractmethod
    def ao_evento(self, evento: dict) -> None:
        """Recebe eventos: estado, fala, presenca, bloqueio, microfone, camera."""


class Assistente:
    """Guarda as peças por COMPOSIÇÃO (TEM-UM) e orquestra o dia a dia."""

    def __init__(
        self,
        ouvidos: Ouvidos,
        boca: Boca,
        cerebro: Cerebro,
        reconhecedor: ReconhecedorDono,
        roteador: Roteador,
        memoria: Memoria,
        visao: Visao,
        banco: BancoDePessoas,
        nome_do_dono: str,
        fabrica_visao=None,
        relogio=None,
    ):
        self.__ouvidos = ouvidos
        self.__boca = boca
        self.__cerebro = cerebro
        self.__reconhecedor = reconhecedor
        self.__roteador = roteador
        self.__memoria = memoria
        self.__visao = visao
        self.__visao_real = visao
        self.__visao_ativa = not isinstance(visao, VisaoCega)
        self.__tem_camera = not isinstance(visao, VisaoCega)
        self.__banco = banco
        # Fábrica permite religar a câmera sem abrir duas vezes. Nos
        # testes, ela devolve uma visão falsa — injeção de dependência.
        self.__fabrica_visao = fabrica_visao or (lambda: criar_visao(self.__banco))
        self.__dono = nome_do_dono
        self.__agora = relogio or time.monotonic
        self.__observadores: list[ObservadorDoOrion] = []
        self.__quem: str | None = None
        self.__vista: str | None = None
        self.__liberado = False
        self.__liberado_por_rosto = False
        self.__ultimo_reconhecimento_rosto: float | None = None
        self.__login_por_senha = False
        self.__aguardando_nome = False
        self.__nivel_mic = 0.0
        # Geração da frase em curso: barge-in/nova frase incrementa;
        # processar antigo vira "stale" e desiste antes de falar.
        self.__geracao = 0
        # encerrar() pode ser chamado pela janela E pelo fim do programa;
        # o guarda evita salvar o diário duas vezes.
        self.__encerrado = False

    # ---------------- eventos (Observer) ----------------

    def adicionar_observador(self, observador: ObservadorDoOrion) -> None:
        self.__observadores.append(observador)

    def __emitir(self, tipo: str, **dados) -> None:
        evento = {"tipo": tipo, **dados}
        for observador in self.__observadores:
            try:
                observador.ao_evento(evento)
            except Exception:
                pass

    # ---------------- estado geral ----------------

    @property
    def quem(self) -> str | None:
        return self.__quem

    @property
    def liberado(self) -> bool:
        return self.__liberado

    @property
    def visao_ativa(self) -> bool:
        return self.__visao_ativa

    @property
    def microfone_ligado(self) -> bool:
        """O hardware do microfone está aceitando áudio?"""
        return bool(getattr(self.__ouvidos, "ligado", False))

    @property
    def captura_continua(self) -> bool:
        """A captura contínua está rodando de verdade?"""
        return bool(getattr(self.__ouvidos, "continuo_ativo", False))

    @property
    def tem_camera(self) -> bool:
        return self.__tem_camera

    def alternar_camera(self) -> bool:
        """Botão da janela: liga/desliga a captura da câmera.

        Desligar agora SOLTA a webcam de verdade (`Camera.parar()`), não
        é só esconder a imagem. Ligar pede uma nova captura à fábrica.
        """
        if not self.__tem_camera:
            self.__emitir("camera", ligada=False)
            return False

        if self.__visao_ativa:
            # Desligar: para o hardware e zera a autorização visual.
            self.__visao_ativa = False
            encerrar = getattr(self.__visao_real, "encerrar", None)
            if callable(encerrar):
                try:
                    encerrar()
                except Exception:
                    pass
            self.__visao_real = None
            self.__visao = VisaoCega()
            self.__quem = None
            self.__liberado = False
            self.__login_por_senha = False
            self.__aguardando_nome = False
            self.__emitir("camera", ligada=False)
            return False

        # Ligar: criador entrega uma visão nova (ou a cega se não houver câmera).
        nova = self.__fabrica_visao()
        if isinstance(nova, VisaoCega):
            self.__tem_camera = False
            self.__visao_ativa = False
            self.__visao = VisaoCega()
            self.__visao_real = None
            self.__emitir("camera", ligada=False)
            return False
        self.__tem_camera = True
        self.__visao_ativa = True
        self.__visao_real = nova
        self.__visao = nova
        self.__emitir("camera", ligada=True)
        return True

    def alternar_microfone(self) -> bool:
        ligado = self.__ouvidos.alternar()
        self.__emitir("microfone", ligado=ligado)
        return ligado

    @property
    def nivel_microfone(self) -> float:
        """Nível de volume do microfone em tempo real (0.0 a 1.0)."""
        return self.__nivel_mic

    def iniciar_escuta_continua(self) -> bool:
        """Liga a captura contínua de áudio (mic sempre ligado).

        Cada frase detectada é processada automaticamente e um evento
        'voz_ouvida' é emitido para a interface escrever na conversa.
        """
        if not self.__ouvidos.ligado:
            return False
        iniciador = getattr(self.__ouvidos, "iniciar_continuo", None)
        if iniciador is None:
            return False

        def ao_nivel(nivel: float) -> None:
            self.__nivel_mic = nivel

        def ao_estado(estado: str) -> None:
            self.__emitir("stt_estado", valor=estado)

        def ao_parcial(texto: str) -> None:
            self.__emitir("stt_parcial", texto=texto)

        def ao_frase(frase: str) -> None:
            self.__nivel_mic = 0.0
            # Ordem importa: a interface vê PRIMEIRO a frase reconhecida
            # e só depois a resposta do Orion.
            self.__emitir("stt_estado", valor="reconhecido")
            self.__emitir("voz_ouvida", texto=frase)
            # Nova frase => geração incrementa; processar antigo vira stale.
            self.__geracao += 1
            geracao = self.__geracao
            threading.Thread(
                target=self.processar, args=(frase, "voz", geracao), daemon=True
            ).start()

        def ao_barge_in() -> None:
            """Barge-in: usuário falou enquanto Orion falava."""
            # Marca a fala atual como cancelada e para o áudio.
            self.__geracao += 1
            self.parar_fala()
            self.__emitir("barge_in", {})
            # O processamento da frase do usuário virá via ao_frase

        set_barge = getattr(self.__ouvidos, "set_barge_in_callback", None)
        if callable(set_barge):
            set_barge(ao_barge_in)
        return bool(
            iniciador(ao_nivel, ao_frase, ao_estado=ao_estado, ao_parcial=ao_parcial)
        )

    def parar_escuta_continua(self) -> None:
        parador = getattr(self.__ouvidos, "parar_continuo", None)
        if parador is not None:
            parador()
        self.__nivel_mic = 0.0

    def trocar_boca(self, boca: Boca) -> None:
        """Seletor de voz da janela: troca a boca com o Orion ligado."""
        self.__boca = boca

    def parar_fala(self) -> None:
        """Interrompe a fala atual (botão STOP ou comando de voz)."""
        if hasattr(self.__boca, 'parar'):
            self.__boca.parar()

    def frame_da_camera(self):
        """Frame atual pra janela desenhar (None se câmera desligada)."""
        return self.__visao.frame() if self.__visao_ativa else None

    # ---------------- fala ----------------

    def __falar(self, texto: str) -> None:
        """Fala o texto, notificando o pipeline de áudio para barge-in.

        Notifica o pipeline quando Orion começa/para de falar para
        ativar/desativar detecção de barge-in (interrupção por usuário).
        """
        # Notifica pipeline: Orion começou a falar (ativa barge-in)
        if hasattr(self.__ouvidos, 'orion_comecou_falar'):
            self.__ouvidos.orion_comecou_falar()

        # A tela mostra a resposta completa; a voz fala só o essencial,
        # para não ficar lendo texto longo por muito tempo.
        self.__emitir("fala", texto=texto)
        self.__boca.falar(self.__resumir_para_fala(texto))

        # Notifica pipeline: Orion parou de falar (desativa barge-in)
        if hasattr(self.__ouvidos, 'orion_parou_falar'):
            self.__ouvidos.orion_parou_falar()

    @staticmethod
    def __resumir_para_fala(texto: str) -> str:
        """Fala no máximo 2 frases curtas; a tela continua completa."""
        if not texto:
            return texto
        partes = []
        atual = []
        for caractere in texto:
            atual.append(caractere)
            if caractere in ".!?\n":
                frase = "".join(atual).strip()
                if frase:
                    partes.append(frase)
                atual = []
                if len(partes) == FRASES_PARA_FALAR:
                    break
        if atual:
            resto = "".join(atual).strip()
            if resto and len(partes) < FRASES_PARA_FALAR:
                partes.append(resto)
        fala = " ".join(partes).strip()
        if len(fala) > CARACTERES_PARA_FALAR:
            fala = fala[:CARACTERES_PARA_FALAR].rsplit(" ", 1)[0] + "..."
        return fala or texto

    # ---------------- presença (a janela chama no ticker) ----------------

    def __sessao_facial_expirada(self) -> bool:
        if not self.__liberado_por_rosto:
            return False
        if self.__ultimo_reconhecimento_rosto is None:
            return False
        return (
            self.__agora() - self.__ultimo_reconhecimento_rosto
            > TEMPO_SEM_ROSTO_PARA_TRAVAR
        )

    def __travar_sessao_facial_expirada(self) -> None:
        self.__liberado = False
        self.__liberado_por_rosto = False
        self.__ultimo_reconhecimento_rosto = None
        self.__quem = None
        self.__vista = None
        self.__aguardando_nome = False
        self.__emitir("presenca", quem=None)
        self.__falar("Sessão expirada. Me mostre seu rosto ou diga a frase de destravar.")

    def __renovar_sessao_facial(self, identidade: str) -> None:
        self.__liberado = True
        self.__liberado_por_rosto = True
        self.__login_por_senha = False
        self.__ultimo_reconhecimento_rosto = self.__agora()
        if self.__quem != identidade:
            self.__quem = identidade
            self.__vista = identidade

    def verificar_presenca(self) -> None:
        """Câmera serve pra saber QUEM está na frente e manter a sessão facial.

        Regra do dono: o rosto libera uma vez e a sessão continua até
        travar, despedir, desligar a câmera ou passar 2 minutos sem vê-lo.
        """
        if not self.__visao_ativa:
            return
        identidade = self.__visao.identificar()

        # Tempo sem ver o rosto estourou: trava antes de qualquer coisa.
        if self.__sessao_facial_expirada():
            self.__travar_sessao_facial_expirada()
            return

        if identidade == "desconhecido":
            self.__vista = "desconhecido"
            self.__emitir("presenca", quem="desconhecido")
            if not self.__aguardando_nome and not self.__liberado:
                self.__aguardando_nome = True
                self.__quem = None
                self.__falar("Vejo alguém que ainda não conheço. Como se chama?")
            return

        if identidade in ("ninguem", "sem_visao"):
            self.__vista = None
            self.__aguardando_nome = False
            # Sessão facial continua ativa durante os 2 minutos de folga.
            if not self.__liberado:
                self.__quem = None
            self.__emitir("presenca", quem=None)
            return

        if self.__banco.eh_dono(identidade):
            ja_estava_liberado = self.__liberado
            self.__renovar_sessao_facial(identidade)
            self.__emitir("presenca", quem=identidade)
            # Só fala na transição: nunca repete "rosto reconhecido" a cada tick.
            if not ja_estava_liberado:
                self.__falar(f"Rosto reconhecido, {identidade}. Acesso liberado.")
            return

        if identidade == self.__quem:
            return

        # Visitante conhecido: conversa liberada, ações confidenciais não.
        pessoa_anterior = self.__quem
        self.__quem = identidade
        self.__vista = identidade
        if (
            self.__liberado
            and (pessoa_anterior is None or self.__banco.eh_dono(pessoa_anterior))
        ):
            self.__liberado = False
            self.__liberado_por_rosto = False
            self.__ultimo_reconhecimento_rosto = None
        self.__login_por_senha = False
        self.__emitir("presenca", quem=identidade)
        self.__falar(
            f"Olá, {identidade}. Posso conversar e te dar informações públicas, "
            f"mas ações do computador são direito só do {self.__dono}."
        )

    # ---------------- o coração: processar uma frase ----------------

    def processar(self, frase: str, origem: str = "voz", geracao: int | None = None) -> None:
        if geracao is None:
            geracao = self.__geracao
        frase = frase.strip()
        if not frase:
            return
        # Se uma frase mais nova chegou (ou barge-in), desiste cedo.
        if geracao != self.__geracao:
            return
        self.__emitir("estado", valor="pensando")
        if self.__eh_despedida(frase):
            quem_saiu = self.__quem
            self.__quem = None
            self.__liberado = False
            self.__liberado_por_rosto = False
            self.__ultimo_reconhecimento_rosto = None
            self.__login_por_senha = False
            self.__aguardando_nome = False
            self.__memoria.lembrar(quem_saiu or "alguém", frase)
            self.__falar("Sessão encerrada. Até a próxima.")
            self.__memoria.registrar_no_diario()
            self.__emitir("estado", valor="dormindo")
            return
        # Comando explícito de travar
        if frase.lower().strip() in ("travar", "bloquear", "lock"):
            self.__liberado = False
            self.__liberado_por_rosto = False
            self.__ultimo_reconhecimento_rosto = None
            self.__login_por_senha = False
            self.__falar("Sistema travado. Diga a frase de destravar pra liberar.")
            self.__emitir("estado", valor="dormindo")
            return
        # Comando para interromper fala (stop/pare/calado)
        if frase.lower().strip() in ("stop", "pare", "calado", "silencio", "quieto"):
            self.parar_fala()
            self.__emitir("estado", valor="dormindo")
            return
        # Frase de destravar SEMPRE tem prioridade (exceto modo aberto)
        from .reconhecedor import ReconhecedorAberto
        if not isinstance(self.__reconhecedor, ReconhecedorAberto) and self.__reconhecedor.eh_o_dono(frase):
            # Frase-senha vale quando NÃO há visitante/conhecido na câmera.
            # Quem está sendo visto como outra pessoa não pode liberar o
            # modo dono sabendo a frase.
            visitante_na_frente = (
                self.__vista == "desconhecido"
                or (self.__quem is not None and not self.__banco.eh_dono(self.__quem))
            )
            if visitante_na_frente:
                self.__emitir("bloqueio", quem=self.__quem or "desconhecido", texto=frase)
                self.__falar(
                    f"Essa frase vale só pro {self.__dono}, "
                    f"{(self.__quem or 'visitante')}."
                )
                self.__emitir("estado", valor="dormindo")
                return

            self.__liberado = True
            self.__liberado_por_rosto = False
            self.__ultimo_reconhecimento_rosto = None
            self.__login_por_senha = True
            self.__aguardando_nome = False
            if not (self.__quem and self.__banco.eh_dono(self.__quem)):
                self.__quem = self.__dono
            self.__memoria.lembrar(self.__dono, frase)
            self.__falar(f"Às ordens, {self.__dono}. Sistema liberado.")
            self.__emitir("estado", valor="dormindo")
            return
        # Modo aberto: todos são donos, já liberado
        if isinstance(self.__reconhecedor, ReconhecedorAberto) and not self.__liberado:
            self.__liberado = True
            self.__login_por_senha = False
            if not (self.__quem and self.__banco.eh_dono(self.__quem)):
                self.__quem = self.__dono
        if self.__aguardando_nome:
            self.__cadastrar_visitante(frase)
            self.__emitir("estado", valor="dormindo")
            return
        resposta = self.__responder_com_autorizacao(frase)
        # Se ficou stale durante o pensamento, não fala nem salva.
        if geracao != self.__geracao:
            self.__emitir("estado", valor="dormindo")
            return
        falante = self.__quem or ("dono" if self.__liberado else "anônimo")
        self.__memoria.lembrar(falante, frase)
        self.__memoria.lembrar("orion", resposta)
        self.__memoria.registrar_no_diario()
        # Última checagem antes de falar: barge-in pode ter ocorrido.
        if geracao != self.__geracao:
            self.__emitir("estado", valor="dormindo")
            return
        self.__falar(resposta)
        self.__emitir("estado", valor="dormindo")

    def __responder_com_autorizacao(self, frase: str) -> str:
        """Autorização em duas camadas:
        - dono (rosto ou senha) faz tudo;
        - visitante identificado só faz ações públicas;
        - desconhecido precisa se identificar.
        """
        if self.__liberado:
            return self.__roteador.responder(
                frase, self.__memoria.historico_com_lembrancas(frase)
            )

        visitante_conhecido = (
            self.__quem is not None and not self.__banco.eh_dono(self.__quem)
        )
        eh_publico = False
        verificador = getattr(self.__roteador, "eh_publico", None)
        if callable(verificador):
            eh_publico = verificador(frase)

        if visitante_conhecido and eh_publico:
            return self.__roteador.responder(
                frase, self.__memoria.historico_com_lembrancas(frase)
            )

        if visitante_conhecido:
            if self.__roteador.eh_ordem(frase):
                self.__emitir("bloqueio", quem=self.__quem, texto=frase)
                return (
                    f"Comando negado, {self.__quem}. Posso te dar hora, pesquisa, "
                    f"clima ou cotação; ações do computador são só do {self.__dono}."
                )
            contexto = f"(Você está conversando com {self.__quem}, um visitante.) "
            return self.__cerebro.responder(
                contexto + frase, self.__memoria.historico_com_lembrancas(frase)
            )

        # Mensagens variadas pra não ficar repetitivo
        import random
        mensagens = [
            "Quem fala? Diga a senha ou apareça na câmera.",
            "Não te reconheço. Senha ou rosto, chefe.",
            "Identifique-se: frase de destravar ou câmera.",
            "Acesso restrito. Como quer entrar?",
            "Desconhecido. Senha ou mostre o rosto.",
        ]
        return random.choice(mensagens)

    def __cadastrar_visitante(self, frase: str) -> None:
        """Fluxo do requisito: guarda o nome e a foto tirada sem perceber."""
        retrato = self.__visao.ultimo_rosto()
        if retrato is None:
            self.__aguardando_nome = False
            self.__falar("Perdi você da câmera. Volte depois pra tentar de novo.")
            return
        nome = " ".join(frase.title().split())
        novo = self.__banco.adicionar(nome, retrato, dono=False)
        self.__aguardando_nome = False
        self.__quem = nome
        self.__vista = nome
        self.__emitir("presenca", quem=nome, novo=novo)
        if novo:
            self.__falar(
                f"Prazer, {nome}. Guardei seu rosto; "
                "da próxima vez vou te reconhecer."
            )
        else:
            self.__falar(f"Você já estava na minha memória, {nome}.")
        self.__memoria.lembrar(nome, "(se apresentou e foi cadastrado)")
        self.__memoria.registrar_no_diario()

    # ---------------- modos de operação ----------------

    def ligar(self) -> None:
        """Modo terminal: o loop original, pra testes e fallback."""
        self.verificar_presenca()
        self.__falar("Sistemas online. Diga a frase de destravar ou apareça na câmera.")
        while True:
            frase = self.__ouvidos.escutar()
            if not frase:
                continue
            if self.__eh_despedida(frase):
                self.__falar("Desligando os sistemas. Até a próxima.")
                break
            self.processar(frase)
            self.verificar_presenca()
        self.encerrar()

    def encerrar(self) -> None:
        if self.__encerrado:
            return
        self.__encerrado = True
        # Solta a câmera ANTES de salvar: a thread de captura presa
        # dentro do OpenCV fazia o Python abortar ao fechar a janela.
        encerrar_visao = getattr(self.__visao_real or self.__visao, "encerrar", None)
        if callable(encerrar_visao):
            try:
                encerrar_visao()
            except Exception:
                pass
        # Solta o microfone (fecha o stream do pyaudio).
        encerrar_ouvidos = getattr(self.__ouvidos, "encerrar", None)
        if callable(encerrar_ouvidos):
            try:
                encerrar_ouvidos()
            except Exception:
                pass
        arquivo = self.__memoria.registrar_no_diario()
        print(f"\n(Conversas salvas em {arquivo})")

    @staticmethod
    def __eh_despedida(frase: str) -> bool:
        return frase.lower().strip().rstrip("!.").strip() in DESPEDIDAS
