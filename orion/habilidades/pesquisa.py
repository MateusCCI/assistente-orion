"""Habilidade de pesquisador: busca na web e resume a resposta.

O buscador e o cérebro entram por injeção de dependência: na vida
real é o DuckDuckGo + a cascata de LLMs; nos testes, versões falsas.
"""
from .base import Habilidade

VERBOS = {"pesquisa", "pesquisar", "busca", "busque", "procure", "google"}


class Pesquisar(Habilidade):
    nome = "pesquisa"

    def __init__(self, buscador, cerebro):
        self.__buscador = buscador
        self.__cerebro = cerebro

    def sabe_executar(self, frase: str) -> bool:
        tokens = frase.lower().strip().split()
        return bool(tokens) and tokens[0] in VERBOS

    def executar(self, frase: str) -> str:
        termo = self.__extrair_termo(frase)
        if not termo:
            return "Pesquisar o quê, chefe?"
        try:
            resultados = list(self.__buscador.text(termo, max_results=4))
        except Exception:
            return "Estou sem internet pra pesquisar agora, chefe."
        if not resultados:
            return f"Não encontrei nada sobre '{termo}'."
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
        while tokens and tokens[0] in VERBOS | {"sobre", "na", "internet", "o", "a"}:
            tokens.pop(0)
        return " ".join(tokens)
