"""Habilidade de cotação: consulta valores atuais de moedas na web.

Por que não usar o buscador comum: a pesquisa devolve páginas, não o
número vivo. Aqui a habilidade consulta uma API pública e devolve o
valor pronto para falar em voz alta.

O cliente HTTP entra por injeção de dependência. Nos testes, entra um
cliente falso; na vida real, entra o `requests`.
"""
from .base import Habilidade

MOEDAS = {
    ("dolar", "dólar", "dollar", "usd"): "USD-BRL",
    ("euro", "eur"): "EUR-BRL",
    ("bitcoin", "btc"): "BTC-BRL",
}

GATILHOS = ("cotacao", "cotação", "valor", "quanto", "preco", "preço")

ENDERECO = "https://economia.awesomeapi.com.br/last/{}"


def _consultar_http(par: str) -> dict:
    """Consulta real. Fica isolada para os testes não dependerem de rede."""
    import requests

    resposta = requests.get(ENDERECO.format(par), timeout=10)
    resposta.raise_for_status()
    return resposta.json()


class Cotacao(Habilidade):
    nome = "cotação"
    publico = True

    def __init__(self, consultar=None):
        # consultar é a "porta da internet". Nos testes entra um falso.
        self.__consultar = consultar or _consultar_http

    def sabe_executar(self, frase: str) -> bool:
        baixa = frase.lower()
        if not any(gatilho in baixa for gatilho in GATILHOS):
            return False
        return any(nome in baixa for nomes in MOEDAS for nome in nomes)

    def executar(self, frase: str) -> str:
        par = self.__par_da_frase(frase)
        if not par:
            return "Qual moeda devo consultar, chefe?"
        try:
            dados = self.__consultar(par)
        except Exception:
            return "A cotação não respondeu agora, chefe."

        chave = par.replace("-", "")
        item = dados.get(chave)
        if not item:
            return "Não achei essa cotação agora."

        valor = str(item.get("bid", "")).replace(".", ",")
        nome = item.get("name", par)
        variacao = item.get("pctChange", "0")
        try:
            variacao = f"{float(variacao):+.2f}".replace(".", ",")
        except (TypeError, ValueError):
            variacao = "0,00"
        quando = item.get("create_date", "horário não informado")
        return f"{nome}: R$ {valor}. Variação de {variacao}% até {quando}."

    @staticmethod
    def __par_da_frase(frase: str) -> str | None:
        baixa = frase.lower()
        for nomes, par in MOEDAS.items():
            if any(nome in baixa for nome in nomes):
                return par
        return None