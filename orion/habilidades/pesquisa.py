"""Habilidade de pesquisador: busca na web e resume a resposta.

O buscador e o cérebro entram por injeção de dependência: na vida
real é o DuckDuckGo + a cascata de LLMs; nos testes, versões falsas.
"""
from .base import Habilidade

VERBOS = {"pesquisa", "pesquisar", "busca", "busque", "procure", "google"}

# Gatilhos de "informação atual": quando a frase contém um destes termos,
# o Orion busca na web em vez de tentar responder de memória (que falha
# em dados em tempo real como cotação, clima, notícias).
GATILHOS_ATUAIS = {
    "dólar", "dolar", "cotação", "cotacao", "câmbio", "cambio",
    "bitcoin", "preço", "preco", "cotação", "bitcoin",
    "notícia", "noticia", "notícias", "noticias", "manchete", "manchetes",
    "clima", "temperatura", "chuva", "sol", "previsão", "previsao",
    "agora", "atual", "atualizado", "últimas", "ultimas",
}

# Verbos que indicam OUTRAS habilidades: se a frase começar com um
# destes, não tratamos como pesquisa (hora/abrir/música/etc. vêm antes).
VERBOS_OUTROS = {
    "abre", "abra", "abrir", "toca", "tocar", "põe", "poe", "bota", "coloca",
    "cria", "criar", "gera", "gerar", "escreve", "escrever", "faz", "fazer",
    "roda", "rodar", "rode", "executa", "executar",
}


class BuscadorWeb:
    """Busca real na web com região Brasil (evita resultado estranho).

    Fica fora da habilidade para os testes continuarem injetando uma
    versão falsa sem tocar em rede.
    """

    REGIAO = "br-pt"

    def text(self, termo: str, max_results: int = 4) -> list[dict]:
        from ddgs import DDGS

        with DDGS() as buscador:
            return buscador.text(termo, region=self.REGIAO, max_results=max_results)


class Pesquisar(Habilidade):
    nome = "pesquisa"
    # O dono pediu: outro usuário identificado pode pesquisar, mas não
    # executa ações confidenciais no computador.
    publico = True

    def __init__(self, buscador, cerebro):
        self.__buscador = buscador
        self.__cerebro = cerebro

    def sabe_executar(self, frase: str) -> bool:
        tokens = frase.lower().strip().split()
        if not tokens:
            return False
        # Comando explícito de pesquisa
        if tokens[0] in VERBOS:
            return True
        # Não rouba comando de outra habilidade
        if tokens[0] in VERBOS_OUTROS:
            return False
        # Gatilho de informação atual (linguagem natural)
        low = frase.lower()
        return any(g in low for g in GATILHOS_ATUAIS)

    def executar(self, frase: str) -> str:
        termo = self.__extrair_termo(frase)
        if not termo:
            return "Pesquisar o quê, chefe?"

        # A fala vem cheia de enchimento ("o que é..."). Se a frase
        # completa não achar nada, tentamos a consulta enxuta.
        consultas = list(dict.fromkeys([termo, self.__simplificar_termo(termo)]))
        for consulta in consultas:
            try:
                resultados = list(self.__buscador.text(consulta, max_results=4))
            except Exception as erro:
                if "no results" in str(erro).lower():
                    continue
                return "A busca web não respondeu agora, chefe."

            if resultados:
                return self.__resumir(resultados, termo)

        return f"Não encontrei resultados suficientes sobre '{termo}'."

    def __resumir(self, resultados: list[dict], termo: str) -> str:
        contexto = "\n".join(
            f"- {r.get('title', '')}: {r.get('body', '')}" for r in resultados
        )
        pedido = (
            f"Resuma em no máximo 3 frases curtas, pra eu falar em voz alta, "
            f"o que a internet diz sobre '{termo}'. Dados coletados:\n{contexto}"
        )
        return self.__cerebro.responder(pedido, [])

    @staticmethod
    def __extrair_termo(frase: str) -> str:
        tokens = frase.lower().strip().split()
        # Comando explícito: tira o verbo e conectores
        if tokens and tokens[0] in VERBOS:
            while tokens and tokens[0] in VERBOS | {"sobre", "na", "internet", "o", "a"}:
                tokens.pop(0)
            return " ".join(tokens)
        # Linguagem natural: usa a frase inteira (DDGS lida bem com perguntas)
        return frase.strip().rstrip("?").strip()

    @staticmethod
    def __simplificar_termo(termo: str) -> str:
        enchimento = {
            "o", "a", "os", "as", "um", "uma", "de", "do", "da", "dos", "das",
            "que", "qual", "quais", "como", "eh", "é", "e", "em", "no", "na",
            "nos", "nas", "para", "por", "sobre", "me", "fala", "diz",
        }
        palavras = [
            p for p in termo.split()
            if p.lower().strip(",.:;!?") not in enchimento
        ]
        return " ".join(palavras[:6]) or termo