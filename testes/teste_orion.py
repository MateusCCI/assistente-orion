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
from orion.habilidades.pesquisa import Pesquisar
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

    def iniciar_continuo(self, ao_nivel=None, ao_frase=None, ao_estado=None,
                         ao_parcial=None) -> bool:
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


class VisaoComEncerrar(VisaoFake):
    """Visão falsa que anota quando o botão pede para encerrar o hardware."""

    def __init__(self, sequencia: list[str]):
        super().__init__(sequencia)
        self.encerrada = False

    def encerrar(self) -> None:
        self.encerrada = True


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


def montar(pasta: Path, visao, cerebro=None, com_dono=False, ouvidos=None):
    banco = BancoDePessoas(pasta / "pessoas")
    if com_dono:
        banco.adicionar(DONO, ROSTO, dono=True)
    ouvidos = ouvidos or OuvidosFake([])
    boca = BocaFake()
    cerebro = cerebro or EcoCerebro()
    habilidades = [QueHorasSao(), Pesquisar(BuscadorFake(), cerebro), AbrirCoisa(), TocarMusica()]
    roteador = Roteador(habilidades, cerebro)
    memoria = Memoria(pasta / "conversas", inicializar_embeddings=False)
    orion = Assistente(
        ouvidos, boca, cerebro, ReconhecedorSenha("orion destravar"),
        roteador, memoria, visao, banco, DONO,
        fabrica_visao=lambda: visao,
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


class TesteSkillsDoRegistry(unittest.TestCase):
    """As skills do registry são checadas ANTES das habilidades clássicas
    pelo RoteadorHibrido — se elas errarem, elas escondem a versão boa."""

    def testa_skill_hora_responde_em_portugues(self):
        from orion.skills import criar_registry

        resposta = criar_registry().executar("que horas são", {})
        self.assertIsNotNone(resposta)
        self.assertIn("Hoje é", resposta)
        # Regressão: strftime('%A'/'%B') com locale C devolvia "Monday".
        for ingles in ("Monday", "Tuesday", "Wednesday", "Thursday",
                       "Friday", "Saturday", "Sunday",
                       "January", "February", "March", "April", "May",
                       "June", "July", "August", "September", "October",
                       "November", "December"):
            self.assertNotIn(ingles, resposta)

    def testa_skill_hora_concorda_com_a_habilidade_classica(self):
        """As duas fontes de data/hora não podem divergir."""
        from orion.skills import criar_registry

        da_skill = criar_registry().executar("que horas são", {})
        da_habilidade = QueHorasSao().executar("que horas são")
        # Mesma frase de abertura: "Hoje é <dia>, <n> de <mês> de <ano>"
        self.assertEqual(da_skill.split(", e agora")[0],
                         da_habilidade.split(", e agora")[0])


class HabilidadeEspia:
    """Habilidade falsa: só anota a frase que recebeu."""

    def __init__(self):
        self.recebidas = []

    def sabe_executar(self, frase):
        return frase.lower().startswith("abre")

    def executar(self, frase):
        self.recebidas.append(frase)
        return "abri"


class TesteChamadoPeloNome(unittest.TestCase):
    """Quem fala com o Orion chama ele pelo nome: 'Orion, abre a calculadora'.
    O nome é CHAMADO, não parte da ordem — se ficar na frase, as habilidades
    (que comparam a primeira palavra) recusam o comando."""

    def testa_tira_o_nome_do_comeco(self):
        from orion.roteador import tirar_o_chamado

        self.assertEqual(tirar_o_chamado("Orion, abre a calculadora"),
                         "abre a calculadora")
        self.assertEqual(tirar_o_chamado("ei Orion, que horas são"),
                         "que horas são")
        self.assertEqual(tirar_o_chamado("ORION  toca racionais"),
                         "toca racionais")

    def testa_nome_sozinho_nao_vira_frase_vazia(self):
        from orion.roteador import tirar_o_chamado

        self.assertEqual(tirar_o_chamado("Orion"), "Orion")

    def testa_nome_no_meio_nao_e_chamado(self):
        from orion.roteador import tirar_o_chamado

        self.assertEqual(tirar_o_chamado("pesquisa orion"), "pesquisa orion")

    def testa_ordem_com_nome_chega_na_habilidade_sem_o_nome(self):
        from orion.roteador import Roteador

        espia = HabilidadeEspia()
        roteador = Roteador([espia], EcoCerebro())
        self.assertEqual(roteador.responder("Orion, abre a calculadora", []), "abri")
        self.assertEqual(espia.recebidas, ["abre a calculadora"])

    def testa_eh_ordem_reconhece_ordem_com_nome(self):
        from orion.roteador import Roteador

        roteador = Roteador([HabilidadeEspia()], EcoCerebro())
        self.assertTrue(roteador.eh_ordem("Orion, abre a calculadora"))
        self.assertFalse(roteador.eh_ordem("Orion, como você está"))


class TesteSkillClima(unittest.TestCase):
    """A skill de clima já roubou pergunta de POO ("polimorfismo em uma
    frase") porque aceitava qualquer frase com 'em/na/no/para'."""

    def testa_aceita_assunto_de_clima(self):
        from orion.skills.clima import SkillClima

        clima = SkillClima()
        for frase in ("qual o clima em São Paulo",
                      "vai chover hoje?",
                      "como está o tempo agora",
                      "que temperatura faz"):
            self.assertTrue(clima.sabe_executar(frase), frase)

    def testa_nao_rouba_pergunta_qualquer(self):
        from orion.skills.clima import SkillClima

        clima = SkillClima()
        for frase in ("o que é polimorfismo em uma frase",
                      "cria um script em python",
                      "abre a calculadora no terminal",
                      "quanto tempo leva um merge"):
            self.assertFalse(clima.sabe_executar(frase), frase)


class TesteSkillsNaoRoubamComando(unittest.TestCase):
    """Skills casavam PEDAÇO de palavra: "d-oi-s" casava com a saudação
    "oi" e o pedido de script virava "E aí, chefe"."""

    def testa_palavra_inteira_e_nao_pedaco(self):
        from orion.skills import criar_registry

        registry = criar_registry()
        # "dois" contém "oi", mas não é saudação
        self.assertIsNone(registry.executar("cria um script que soma dois numeros", {}))

    def testa_saudacao_continua_funcionando(self):
        from orion.skills import criar_registry

        registry = criar_registry()
        self.assertIsNotNone(registry.executar("oi", {}))
        self.assertIsNotNone(registry.executar("bom dia", {}))


class TesteCerebroEmCascata(unittest.TestCase):
    def testa_primeiro_que_falha_cai_pro_segundo(self):
        cascata = CerebroEmCascata([CerebroQueFalha(), CerebroFixo("funcionei")])
        self.assertEqual(cascata.responder("oi", []), "funcionei")

    def testa_todos_mudios_tem_ultima_palavra(self):
        cascata = CerebroEmCascata([CerebroQueFalha()])
        self.assertIn("Não consegui pensar", cascata.responder("oi", []))

    def testa_nvidia_fica_em_primeiro_na_cascata(self):
        from orion.cerebro import NvidiaCerebro, criar_cerebro

        cerebro = criar_cerebro({
            "nvidia_api_key": "chave-falsa-de-teste",
            "nvidia_base_url": "https://integrate.api.nvidia.com/v1",
            "nvidia_modelo": "stepfun-ai/step-5-preview",
            "agnes_api_key": "chave-falsa-agnes",
            "agnes_base_url": "https://apihub.agnes-ai.com/v1",
            "agnes_modelo": "agnes-2.5-flash",
            "gemini_api_key": "",
            "gemini_modelo": "gemini-flash-lite-latest",
            "personalidade": "teste",
        })
        cerebros = cerebro._CerebroEmCascata__cerebros
        self.assertIsInstance(cerebros[0], NvidiaCerebro)
        self.assertEqual(
            cerebros[0]._NvidiaCerebro__modelo,
            "stepfun-ai/step-5-preview",
        )


class TesteHabilidadesNovas(unittest.TestCase):
    def testa_pesquisa_resume(self):
        from orion.habilidades.pesquisa import Pesquisar

        p = Pesquisar(BuscadorFake(), CerebroFixo("resumo: é uma constelação"))
        self.assertTrue(p.sabe_executar("pesquisa orion constelação"))
        self.assertIn("constelação", p.executar("pesquisa orion constelação"))

    def testa_pesquisa_sem_internet_avisa(self):
        from orion.habilidades.pesquisa import Pesquisar

        p = Pesquisar(BuscadorQueFalha(), CerebroFixo("não deveria chegar aqui"))
        resposta = p.executar("pesquisa qualquer coisa")
        self.assertIn("busca web não respondeu", resposta)
        self.assertNotIn("sem internet", resposta)

    def testa_pesquisa_sem_resultado_nao_mente_sobre_internet(self):
        from orion.habilidades.pesquisa import Pesquisar

        class BuscadorSemResultado:
            def text(self, termo, max_results=4):
                raise RuntimeError("DDGSException No results found.")

        p = Pesquisar(BuscadorSemResultado(), CerebroFixo("não deveria chegar aqui"))
        resposta = p.executar("qual a cotação do dólar hoje")
        self.assertIn("Não encontrei resultados", resposta)
        self.assertNotIn("sem internet", resposta)

    def testa_pesquisa_tenta_consulta_simplificada(self):
        from orion.habilidades.pesquisa import Pesquisar

        class BuscadorQueFalaDepoisAcha:
            def __init__(self):
                self.chamadas = []

            def text(self, termo, max_results=4):
                self.chamadas.append(termo)
                if len(self.chamadas) == 1:
                    raise RuntimeError("DDGSException No results found.")
                return [{"title": "Polimorfismo", "body": "É da POO."}]

        buscador = BuscadorQueFalaDepoisAcha()
        p = Pesquisar(buscador, CerebroFixo("resumo da POO"))
        resposta = p.executar("pesquisa o que é polimorfismo")
        self.assertEqual(resposta, "resumo da POO")
        self.assertEqual(len(buscador.chamadas), 2)
        self.assertEqual(buscador.chamadas[1], "polimorfismo")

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


class OuvidosDiagnosticoFake(OuvidosFake):
    """Ouvidos falsos que chamam os callbacks do pipeline de voz."""

    def iniciar_continuo(self, ao_nivel=None, ao_frase=None, ao_estado=None,
                         ao_parcial=None) -> bool:
        self._OuvidosFake__continuo_ativo = True
        if ao_parcial:
            ao_parcial("qual a cotação")
        if ao_estado:
            ao_estado("transcrevendo")
        if ao_frase:
            ao_frase("qual a cotação do dólar hoje")
        return True


class TesteDiagnosticoDeVoz(unittest.TestCase):
    def testa_assistente_emite_eventos_de_transcricao(self):
        eventos = []

        class Observador(ObservadorDoOrion):
            def ao_evento(self, evento):
                eventos.append(evento)

        with tempfile.TemporaryDirectory() as pasta:
            orion, _, _, _ = montar(
                Path(pasta), VisaoFake(["ninguem"]), com_dono=True,
                ouvidos=OuvidosDiagnosticoFake([]),
            )
            orion.adicionar_observador(Observador())
            self.assertTrue(orion.iniciar_escuta_continua())

            # O callback dispara uma thread de processamento; sem esperar,
            # o diretório temporário Some antes da memória salvar.
            import time
            time.sleep(0.3)

            tipos = [e["tipo"] for e in eventos]
            self.assertIn("stt_estado", tipos)
            self.assertIn("stt_parcial", tipos)
            self.assertIn("voz_ouvida", tipos)
            self.assertIn({"tipo": "stt_estado", "valor": "transcrevendo"}, eventos)
            self.assertIn({"tipo": "stt_estado", "valor": "reconhecido"}, eventos)
            self.assertIn({"tipo": "voz_ouvida", "texto": "qual a cotação do dólar hoje"}, eventos)


class TesteGanhoAutomatico(unittest.TestCase):
    def testa_audio_baixo_e_amplificado_sem_estourar(self):
        import struct

        from orion.ouvidos_v2 import OuvidosV2

        ouvidos = OuvidosV2(modo_texto=True)
        baixo = struct.pack("<4h", 100, -100, 100, -100)
        ampliado = ouvidos._OuvidosV2__aplicar_ganho_automatico(baixo)

        pico_original = 100
        pico_novo = max(abs(v) for v in struct.unpack("<4h", ampliado))
        self.assertGreater(pico_novo, pico_original)
        self.assertLessEqual(pico_novo, 32767)

        limite = min(ouvidos._OuvidosV2__ganho_maximo,
                     max(1.0, ouvidos._OuvidosV2__pico_alvo / pico_original))
        self.assertAlmostEqual(pico_novo, int(pico_original * limite), delta=1)

    def testa_audio_alte_nao_estoura(self):
        import struct

        from orion.ouvidos_v2 import OuvidosV2

        ouvidos = OuvidosV2(modo_texto=True)
        alto = struct.pack("<4h", 30000, -30000, 30000, -30000)
        saida = ouvidos._OuvidosV2__aplicar_ganho_automatico(alto)
        self.assertEqual(saida, alto)


class TesteClima(unittest.TestCase):
    def testa_skill_clima_sem_chave_usa_open_meteo(self):
        from orion.skills.clima import SkillClima

        class ClienteFake:
            def geocodificar(self, cidade):
                assert cidade == "São Paulo"
                return [{"name": "São Paulo", "latitude": -23.5, "longitude": -46.6}]

            def clima_atual(self, latitude, longitude):
                return {
                    "current": {
                        "temperature_2m": 18.6,
                        "apparent_temperature": 21.6,
                        "relative_humidity_2m": 98,
                        "wind_speed_10m": 0.4,
                        "weather_code": 3,
                    }
                }

        resposta = SkillClima(cliente=ClienteFake()).execute(
            "clima em São Paulo hoje", {}
        )
        self.assertIn("Clima em São Paulo", resposta)
        self.assertIn("18,6 °C", resposta)
        self.assertIn("nublado", resposta)

    def testa_skill_clima_cidade_inexistente(self):
        from orion.skills.clima import SkillClima

        class ClienteFake:
            def geocodificar(self, cidade):
                return []

            def clima_atual(self, latitude, longitude):
                raise AssertionError("não deveria consultar o clima")

        resposta = SkillClima(cliente=ClienteFake()).execute(
            "clima em Cidade Inexistente", {}
        )
        self.assertIn("Não achei a cidade", resposta)


class TesteCotacao(unittest.TestCase):
    def testa_identifica_pedido_de_dolar(self):
        from orion.habilidades.cotacao import Cotacao

        c = Cotacao()
        self.assertTrue(c.sabe_executar("qual a cotação do dólar hoje"))
        self.assertTrue(c.sabe_executar("quanto está o euro"))
        self.assertFalse(c.sabe_executar("abre a calculadora"))

    def testa_cotacao_com_cliente_falso(self):
        from orion.habilidades.cotacao import Cotacao

        def cliente_falso(par):
            assert par == "USD-BRL"
            return {
                "USDBRL": {
                    "name": "Dólar Americano/Real Brasileiro",
                    "bid": "5.5685",
                    "pctChange": "0.208749",
                    "create_date": "2026-11-30 20:42:55",
                }
            }

        resposta = Cotacao(cliente_falso).executar("qual a cotação do dólar hoje")
        self.assertIn("Dólar Americano/Real Brasileiro", resposta)
        self.assertIn("5,5685", resposta)

    def testa_cotacao_fora_do_ar_avisa_sem_mentir_sobre_internet(self):
        from orion.habilidades.cotacao import Cotacao

        def cliente_falso(par):
            raise ConnectionError("falhou")

        resposta = Cotacao(cliente_falso).executar("qual a cotação do dólar hoje")
        self.assertIn("cotação não respondeu", resposta)
        self.assertNotIn("sem internet", resposta)


class TesteReconhecedorSenha(unittest.TestCase):
    def testa_senha_do_dono(self):
        r = ReconhecedorSenha("orion destravar")
        self.assertTrue(r.eh_o_dono("Orion, destravar!"))
        self.assertFalse(r.eh_o_dono("oi orion"))

    def testa_senha_nao_aceita_pedaco(self):
        r = ReconhecedorSenha("caçador gigante")
        self.assertTrue(r.eh_o_dono("caçador gigante"))
        self.assertTrue(r.eh_o_dono("caçador, gigante!"))
        self.assertFalse(r.eh_o_dono("caçador"))
        self.assertFalse(r.eh_o_dono("mateus e"))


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

    def testa_historico_com_lembrancas_sem_indice_nao_quebra(self):
        """Sem embeddings (máquina fraca), a busca devolve nada e o
        histórico da sessão continua intacto."""
        with tempfile.TemporaryDirectory() as pasta:
            memoria = Memoria(Path(pasta), inicializar_embeddings=False)
            memoria.lembrar("dono", "meu nome é Mateus")
            historico = memoria.historico_com_lembrancas("qual meu nome?")
            self.assertEqual(historico, [{"quem": "dono", "texto": "meu nome é Mateus"}])


class TesteRoteador(unittest.TestCase):
    def testa_ordem_vai_para_habilidade(self):
        roteador = Roteador([QueHorasSao()], EcoCerebro())
        self.assertIn("Hoje é", roteador.responder("que horas são", []))

    def testa_eh_ordem_diferencia_conversa(self):
        roteador = Roteador([QueHorasSao()], EcoCerebro())
        self.assertTrue(roteador.eh_ordem("que horas são"))
        self.assertFalse(roteador.eh_ordem("fale sobre a vida"))

    def testa_eh_publico_separa_hora_de_comando_confidencial(self):
        roteador = Roteador([QueHorasSao(), AbrirCoisa()], EcoCerebro())
        self.assertTrue(roteador.eh_publico("que horas são"))
        self.assertFalse(roteador.eh_publico("abre a calculadora"))


class TesteAssistenteFacial(unittest.TestCase):
    def testa_dono_reconhecido_pelo_rosto_libera_sem_senha(self):
        """Câmera reconhece o dono e pode comandar sem frase-senha."""
        with tempfile.TemporaryDirectory() as pasta:
            orion, boca, _, _ = montar(
                Path(pasta), VisaoFake([DONO]), com_dono=True
            )
            orion.verificar_presenca()
            self.assertIn("Rosto reconhecido", boca.falas[-1])
            self.assertTrue(orion.liberado)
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
            fotos = list((Path(pasta) / "pessoas" / "joao-da-silva").glob("*.pgm"))
            self.assertTrue(fotos, "a foto discreta deveria ter sido salva")

    def testa_visitante_volta_e_e_reconhecido(self):
        with tempfile.TemporaryDirectory() as pasta:
            orion, boca, banco, _ = montar(
                Path(pasta), VisaoFake(["desconhecido", "João", "ninguem", "João"])
            )
            orion.verificar_presenca()
            orion.processar("joão")
            orion.verificar_presenca()   # João ainda na frente (mesma pessoa, sem repetir)
            orion.verificar_presenca()   # João sai da frente (sem login)
            orion.verificar_presenca()   # João volta: deve cumprimentar pelo nome
            self.assertIn("Olá, João", boca.falas[-1])
            self.assertTrue(banco.existe("João"))

    def testa_visitante_nao_herda_sessao_do_dono(self):
        with tempfile.TemporaryDirectory() as pasta:
            orion, boca, banco, _ = montar(
                Path(pasta), VisaoFake(["ninguem", "joão"]), com_dono=True
            )
            banco.adicionar("João", ROSTO)
            orion.processar("orion destravar")
            self.assertTrue(orion.liberado)
            orion.verificar_presenca()   # câmera vê ninguém: dono continua liberado
            orion.verificar_presenca()   # visitante aparece: sessão deve ser revogada
            self.assertFalse(orion.liberado)
            orion.processar("abre a calculadora")
            self.assertIn("negado", boca.falas[-1])

    def testa_visitante_conversa_mas_comando_confidencial_e_negado(self):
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
            # Comando público permitido para visitante identificado.
            orion.processar("pesquisa orion constelação")
            self.assertIn("conversa liberada", boca.falas[-1])
            bloqueios = [e for e in observador.eventos if e["tipo"] == "bloqueio"]
            self.assertEqual(len(bloqueios), 1)
            orion.processar("como vai você")
            self.assertIn("conversa liberada", boca.falas[-1])

    def testa_visitante_nao_libera_com_frase_do_dono(self):
        with tempfile.TemporaryDirectory() as pasta:
            orion, boca, banco, _ = montar(
                Path(pasta),
                VisaoFake(["desconhecido", "João", "João"]),
            )
            orion.verificar_presenca()
            orion.processar("joão")
            self.assertFalse(orion.liberado)
            orion.processar("orion destravar")
            self.assertIn("frase", boca.falas[-1].lower())
            self.assertFalse(orion.liberado)
            # Mesmo sem liberar ação confidencial, informação pública continua.
            orion.processar("que horas são")
            self.assertIn("Hoje é", boca.falas[-1])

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

    def testa_botao_camera_solta_hardware_e_religa(self):
        with tempfile.TemporaryDirectory() as pasta:
            visao = VisaoComEncerrar([DONO])
            orion, _, _, _ = montar(Path(pasta), visao, com_dono=True)
            self.assertFalse(orion.alternar_camera())  # desligar devolve False
            self.assertTrue(visao.encerrada)
            self.assertFalse(orion.visao_ativa)
            self.assertTrue(orion.alternar_camera())   # ligar devolve True
            self.assertTrue(orion.visao_ativa)
            self.assertTrue(orion.tem_camera)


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

    def testa_rosto_libera_e_senha_persiste_fora_da_camera(self):
        """Rosto libera sessão persistente; senha funciona fora da câmera."""
        with tempfile.TemporaryDirectory() as pasta:
            orion, boca, _, _ = montar(
                Path(pasta), VisaoFake([DONO, "ninguem", "ninguem"]), com_dono=True
            )
            # Câmera vê o dono: acesso liberado automaticamente.
            orion.verificar_presenca()
            self.assertTrue(orion.liberado)

            # Dono sai: a sessão facial NÃO cai na hora (aguarda 2 minutos).
            orion.verificar_presenca()
            self.assertTrue(orion.liberado)

            # Sem câmera, a frase-senha continua funcionando (plano B).
            orion.processar("orion destravar")
            self.assertIn(f"Às ordens, {DONO}", boca.falas[-1])
            orion.verificar_presenca()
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

    def testa_sessao_facial_expira_em_dois_minutos(self):
        with tempfile.TemporaryDirectory() as pasta:
            orion, boca, _, _ = montar(
                Path(pasta), VisaoFake([DONO, "ninguem", "ninguem"]), com_dono=True
            )
            orion.verificar_presenca()
            self.assertTrue(orion.liberado)

            # Simula 2 minutos e 1 segundo sem ver o dono.
            orion._Assistente__ultimo_reconhecimento_rosto = (
                orion._Assistente__agora() - 121
            )
            orion.verificar_presenca()
            self.assertFalse(orion.liberado)
            self.assertIn("expirada", boca.falas[-1].lower())

    def testa_nao_repete_aviso_de_rosto_reconhecido(self):
        with tempfile.TemporaryDirectory() as pasta:
            orion, boca, _, _ = montar(
                Path(pasta), VisaoFake([DONO, DONO]), com_dono=True
            )
            orion.verificar_presenca()
            orion.verificar_presenca()
            avisos = [f for f in boca.falas if "Rosto reconhecido" in f]
            self.assertEqual(len(avisos), 1)


if __name__ == "__main__":
    unittest.main()
