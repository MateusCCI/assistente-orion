"""Testes do Orion: rodam sem internet, sem microfone e sem câmera.

As peças falsas provam o valor da injeção de dependência: o
Assistente é testado de ponta a ponta sem nenhum hardware.
"""
import tempfile
import unittest
from pathlib import Path

import numpy as np

from orion.assistente import Assistente, ObservadorDoOrion
from orion.banco_pessoas import BancoDePessoas
from orion.boca import Boca
from orion.cerebro import Cerebro, CerebroEmCascata, EcoCerebro
from orion.habilidades.abrir import AbrirCoisa
from orion.habilidades.hora import QueHorasSao
from orion.habilidades.musica import TocarMusica
from orion.habilidades.scripts import CriarScript, RodarScript
from orion.memoria import Memoria
from orion.reconhecedor import ReconhecedorSenha
from orion.roteador import Roteador


class OuvidosFake:
    def __init__(self, falas: list[str]):
        self.__fila = list(falas)
        self.__ligado = True
        self.__continuo_ativo = False

    @property
    def ligado(self) -> bool:
        return self.__ligado

    @property
    def continuo_ativo(self) -> bool:
        return self.__continuo_ativo

    def escutar(self) -> str:
        if self.__fila:
            return self.__fila.pop(0)
        return "tchau"

    def escutar_clique(self) -> str:
        return self.escutar()

    def alternar(self) -> bool:
        self.__ligado = not self.__ligado
        return self.__ligado

    def iniciar_continuo(self, ao_nivel=None, ao_frase=None) -> bool:
        self.__continuo_ativo = True
        return True

    def parar_continuo(self) -> None:
        self.__continuo_ativo = False


class BocaFake(Boca):
    def __init__(self):
        self.falas: list[str] = []

    def falar(self, texto: str) -> None:
        self.falas.append(texto)


class VisaoFake:
    """Devolve identidades de uma fila; repete a última quando acaba."""

    def __init__(self, sequencia: list[str]):
        self.__sequencia = list(sequencia)
        self.__indice = -1

    def identificar(self) -> str:
        if self.__indice < len(self.__sequencia) - 1:
            self.__indice += 1
        return self.__sequencia[self.__indice] if self.__sequencia else "sem_visao"

    def frame(self):
        return None

    def ultimo_rosto(self):
        return np.zeros((200, 200), dtype=np.uint8)


class CerebroFixo(Cerebro):
    def __init__(self, resposta: str):
        self.__resposta = resposta

    def responder(self, pergunta: str, historico: list[dict]) -> str:
        return self.__resposta


class CerebroQueFalha(Cerebro):
    def responder(self, pergunta: str, historico: list[dict]) -> str:
        raise RuntimeError("cérebro fora do ar")


class ObservadorFake(ObservadorDoOrion):
    def __init__(self):
        self.eventos: list[dict] = []

    def ao_evento(self, evento: dict) -> None:
        self.eventos.append(evento)


class BuscadorFake:
    def text(self, termo: str, max_results: int = 4):
        return [{"title": "Orion é uma constelação", "body": "Caçador gigante"}]


class BuscadorQueFalha:
    def text(self, termo: str, max_results: int = 4):
        raise ConnectionError("sem rede")


DONO = "Mateus"
ROSTO = np.zeros((200, 200), dtype=np.uint8)


def montar(pasta: Path, visao, cerebro=None, com_dono=False):
    banco = BancoDePessoas(pasta / "pessoas")
    if com_dono:
        banco.adicionar(DONO, ROSTO, dono=True)
    ouvidos = OuvidosFake([])
    boca = BocaFake()
    cerebro = cerebro or EcoCerebro()
    habilidades = [QueHorasSao(), AbrirCoisa(), TocarMusica()]
    roteador = Roteador(habilidades, cerebro)
    memoria = Memoria(pasta / "conversas", inicializar_embeddings=False)
    orion = Assistente(
        ouvidos, boca, cerebro, ReconhecedorSenha("orion destravar"),
        roteador, memoria, visao, banco, DONO,
    )
    observador = ObservadorFake()
    orion.adicionar_observador(observador)
    return orion, boca, banco, observador


class TesteHabilidades(unittest.TestCase):
    def testa_hora(self):
        h = QueHorasSao()
        self.assertTrue(h.sabe_executar("que horas são?"))
        self.assertFalse(h.sabe_executar("conte uma piada"))
        self.assertIn("Hoje é", h.executar("que horas"))

    def testa_abrir_desconhecido(self):
        a = AbrirCoisa()
        self.assertTrue(a.sabe_executar("abre o youtube"))
        self.assertIn("Ainda não sei abrir", a.executar("abre o xyzzy"))

    def testa_abrir_so_aceita_ordens_de_abrir(self):
        a = AbrirCoisa()
        self.assertFalse(a.sabe_executar("fecha a calculadora"))
        self.assertFalse(a.sabe_executar("abraço pro orion"))

    def testa_musica_sem_nome_avisa(self):
        m = TocarMusica()
        self.assertTrue(m.sabe_executar("toca racionais"))
        self.assertIn("Tocar o quê", m.executar("toca música"))


class TesteCerebroEmCascata(unittest.TestCase):
    def testa_primeiro_que_falha_cai_pro_segundo(self):
        cascata = CerebroEmCascata([CerebroQueFalha(), CerebroFixo("funcionei")])
        self.assertEqual(cascata.responder("oi", []), "funcionei")

    def testa_todos_mudios_tem_ultima_palavra(self):
        cascata = CerebroEmCascata([CerebroQueFalha()])
        self.assertIn("Não consegui pensar", cascata.responder("oi", []))


class TesteHabilidadesNovas(unittest.TestCase):
    def testa_pesquisa_resume(self):
        from orion.habilidades.pesquisa import Pesquisar

        p = Pesquisar(BuscadorFake(), CerebroFixo("resumo: é uma constelação"))
        self.assertTrue(p.sabe_executar("pesquisa orion constelação"))
        self.assertIn("constelação", p.executar("pesquisa orion constelação"))

    def testa_pesquisa_sem_internet_avisa(self):
        from orion.habilidades.pesquisa import Pesquisar

        p = Pesquisar(BuscadorQueFalha(), CerebroFixo("não deveria chegar aqui"))
        self.assertIn("sem internet", p.executar("pesquisa qualquer coisa"))

    def testa_pesquisa_gatilho_dolar(self):
        from orion.habilidades.pesquisa import Pesquisar

        p = Pesquisar(BuscadorFake(), CerebroFixo("dólar a 5 reais"))
        self.assertTrue(p.sabe_executar("qual a cotação do dólar hoje?"))

    def testa_pesquisa_gatilho_noticias(self):
        from orion.habilidades.pesquisa import Pesquisar

        p = Pesquisar(BuscadorFake(), CerebroFixo("manchetes do dia"))
        self.assertTrue(p.sabe_executar("notícias de hoje"))

    def testa_pesquisa_nao_rouba_comando_abrir(self):
        from orion.habilidades.pesquisa import Pesquisar

        p = Pesquisar(BuscadorFake(), CerebroFixo("x"))
        self.assertFalse(p.sabe_executar("abre o youtube"))

    def testa_criar_script_salva_arquivo(self):
        with tempfile.TemporaryDirectory() as pasta:
            cerebro = CerebroFixo("```python\nprint('ola mundo')\n```")
            criador = CriarScript(cerebro, Path(pasta))
            self.assertTrue(criador.sabe_executar("cria um script que diga ola"))
            resposta = criador.executar("cria um script que diga ola")
            self.assertIn("salvei", resposta)
            arquivos = list(Path(pasta).glob("*.py"))
            self.assertEqual(len(arquivos), 1)
            self.assertIn("ola mundo", arquivos[0].read_text())

    def testa_rodar_script_roda_e_relata(self):
        with tempfile.TemporaryDirectory() as pasta:
            cerebro = CerebroFixo("```python\nprint('resultado 42')\n```")
            criador = CriarScript(cerebro, Path(pasta))
            criador.executar("cria um script")
            roda = RodarScript(Path(pasta))
            self.assertTrue(roda.sabe_executar("roda o script"))
            self.assertIn("42", roda.executar("roda o script"))


class TesteReconhecedorSenha(unittest.TestCase):
    def testa_senha_do_dono(self):
        r = ReconhecedorSenha("orion destravar")
        self.assertTrue(r.eh_o_dono("Orion, destravar!"))
        self.assertFalse(r.eh_o_dono("oi orion"))


class TesteMemoria(unittest.TestCase):
    def testa_diario_guarda_data_hora_e_falante(self):
        with tempfile.TemporaryDirectory() as pasta:
            memoria = Memoria(Path(pasta))
            memoria.lembrar("dono", "boa noite")
            memoria.registrar_no_diario()
            arquivo = sorted(Path(pasta).glob("*.json"))[0]
            conteudo = arquivo.read_text(encoding="utf-8")
            self.assertIn('"dono"', conteudo)
            self.assertIn("data_e_hora", conteudo)


class TesteRoteador(unittest.TestCase):
    def testa_ordem_vai_para_habilidade(self):
        roteador = Roteador([QueHorasSao()], EcoCerebro())
        self.assertIn("Hoje é", roteador.responder("que horas são", []))

    def testa_eh_ordem_diferencia_conversa(self):
        roteador = Roteador([QueHorasSao()], EcoCerebro())
        self.assertTrue(roteador.eh_ordem("que horas são"))
        self.assertFalse(roteador.eh_ordem("fale sobre a vida"))


class TesteAssistenteFacial(unittest.TestCase):
    def testa_dono_reconhecido_pela_camera_e_chamado_pelo_nome(self):
        """Câmera reconhece o dono e chama pelo nome, mas NÃO destrava automaticamente.
        O dono precisa dizer a frase de destravar para comandar."""
        with tempfile.TemporaryDirectory() as pasta:
            orion, boca, _, _ = montar(
                Path(pasta), VisaoFake([DONO]), com_dono=True
            )
            orion.verificar_presenca()
            # Câmera cumprimenta mas pede senha
            self.assertIn(f"Olá, {DONO}", boca.falas[-1])
            self.assertIn("frase de destravar", boca.falas[-1])
            # Comando sem senha é negado
            orion.processar("que horas são")
            # Mensagem variada - aceita qualquer uma das opções
            mensagens_validas = [
                "Quem fala?", "Não te reconheço", "Identifique-se",
                "Acesso restrito", "Desconhecido"
            ]
            self.assertTrue(any(msg in boca.falas[-1] for msg in mensagens_validas),
                           f"Mensagem inesperada: {boca.falas[-1]}")
            # Com senha, libera
            orion.processar("orion destravar")
            self.assertIn(f"Às ordens, {DONO}", boca.falas[-1])
            orion.processar("que horas são")
            self.assertIn("Hoje é", boca.falas[-1])

    def testa_visitante_e_cadastrado_com_foto_discreta(self):
        with tempfile.TemporaryDirectory() as pasta:
            orion, boca, banco, _ = montar(
                Path(pasta), VisaoFake(["desconhecido", "João", "João"])
            )
            orion.verificar_presenca()
            self.assertIn("Como se chama", boca.falas[-1])
            orion.processar("joão da silva")
            self.assertIn("Prazer, João Da Silva", boca.falas[-1])
            self.assertTrue(banco.existe("João Da Silva"))

    def testa_visitante_conversa_mas_comando_e_negado(self):
        with tempfile.TemporaryDirectory() as pasta:
            orion, boca, banco, observador = montar(
                Path(pasta),
                VisaoFake(["desconhecido", "João", "João"]),
                cerebro=CerebroFixo("conversa liberada"),
            )
            orion.verificar_presenca()
            orion.processar("joão")
            orion.processar("abre a calculadora")
            self.assertIn("negado", boca.falas[-1])
            bloqueios = [e for e in observador.eventos if e["tipo"] == "bloqueio"]
            self.assertEqual(len(bloqueios), 1)
            orion.processar("como vai você")
            self.assertIn("conversa liberada", boca.falas[-1])

    def testa_anonimo_sem_senha_e_convidado_a_identificar(self):
        with tempfile.TemporaryDirectory() as pasta:
            orion, boca, _, _ = montar(Path(pasta), VisaoFake(["ninguem"]))
            orion.processar("abre a calculadora")
            # Mensagem variada - aceita qualquer uma das opções
            mensagens_validas = [
                "Quem fala?", "Não te reconheço", "Identifique-se",
                "Acesso restrito", "Desconhecido"
            ]
            self.assertTrue(any(msg in boca.falas[-1] for msg in mensagens_validas),
                           f"Mensagem inesperada: {boca.falas[-1]}")

    def testa_senha_libera_dono(self):
        with tempfile.TemporaryDirectory() as pasta:
            orion, boca, _, _ = montar(Path(pasta), VisaoFake(["ninguem"]), com_dono=True)
            orion.processar("orion destravar")
            self.assertIn(f"Às ordens, {DONO}", boca.falas[-1])
            orion.processar("que horas são")
            self.assertIn("Hoje é", boca.falas[-1])

    def testa_despedida_encerra_sessao(self):
        with tempfile.TemporaryDirectory() as pasta:
            orion, boca, _, _ = montar(Path(pasta), VisaoFake(["ninguem"]), com_dono=True)
            orion.processar("orion destravar")
            orion.processar("tchau")
            self.assertIn("Sessão encerrada", boca.falas[-1])
            self.assertFalse(orion.liberado)

    def testa_trocar_boca_a_quente(self):
        with tempfile.TemporaryDirectory() as pasta:
            orion, _, _, _ = montar(Path(pasta), VisaoFake(["ninguem"]))
            nova_boca = BocaFake()
            orion.trocar_boca(nova_boca)
            orion.processar("orion destravar")
            self.assertIn(f"Às ordens, {DONO}", nova_boca.falas[-1])

    def testa_camera_desligada_nao_ve_ninguem(self):
        with tempfile.TemporaryDirectory() as pasta:
            orion, boca, _, _ = montar(Path(pasta), VisaoFake([DONO]), com_dono=True)
            self.assertFalse(orion.alternar_camera())
            orion.verificar_presenca()
            self.assertEqual(len(boca.falas), 0)
            self.assertTrue(orion.alternar_camera())


    def testa_login_por_senha_nao_e_derrubado_por_cadeira_vazia(self):
        with tempfile.TemporaryDirectory() as pasta:
            orion, boca, _, _ = montar(
                Path(pasta), VisaoFake(["ninguem", "ninguem"]), com_dono=True
            )
            orion.processar("orion destravar")
            orion.verificar_presenca()
            self.assertTrue(orion.liberado)
            orion.processar("que horas são")
            self.assertIn("Hoje é", boca.falas[-1])

    def testa_dono_que_sai_da_frente_nao_perde_comandos(self):
        """Com novo comportamento: senha trava/destrava, câmera NÃO afeta login.
        Dono diz senha -> liberado=True. Sai da frente -> continua liberado.
        Só 'travar' ou despedida travar."""
        with tempfile.TemporaryDirectory() as pasta:
            orion, boca, _, _ = montar(
                Path(pasta), VisaoFake([DONO, "ninguem", "ninguem"]), com_dono=True
            )
            # Câmera vê dono
            orion.verificar_presenca()
            self.assertIn(f"Olá, {DONO}", boca.falas[-1])
            self.assertFalse(orion.liberado)  # ainda não liberado
            
            # Dono diz senha
            orion.processar("orion destravar")
            self.assertIn(f"Às ordens, {DONO}", boca.falas[-1])
            self.assertTrue(orion.liberado)
            
            # Dono sai da frente (câmera vê ninguém)
            orion.verificar_presenca()
            orion.verificar_presenca()
            # Login NÃO cai por câmera vazia
            self.assertTrue(orion.liberado)
            orion.processar("que horas são")
            self.assertIn("Hoje é", boca.falas[-1])
            
            # Comando explícito de travar
            orion.processar("travar")
            self.assertFalse(orion.liberado)
            orion.processar("que horas são")
            mensagens_validas = [
                "Quem fala?", "Não te reconheço", "Identifique-se",
                "Acesso restrito", "Desconhecido"
            ]
            self.assertTrue(any(msg in boca.falas[-1] for msg in mensagens_validas),
                           f"Mensagem inesperada: {boca.falas[-1]}")


if __name__ == "__main__":
    unittest.main()
