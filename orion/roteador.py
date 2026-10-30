"""Roteador: o porteiro que decide pra quem cada frase vai.

Primeiro ele pergunta às habilidades ('isso é uma ordem?'). Se
nenhuma aceitar, a frase vai pro Cérebro — conversa livre.
"""
from .cerebro import Cerebro
from .habilidades.base import Habilidade


class Roteador:
    def __init__(self, habilidades: list[Habilidade], cerebro: Cerebro):
        self.__habilidades = habilidades
        self.__cerebro = cerebro

    def responder(self, frase: str, historico: list[dict]) -> str:
        for habilidade in self.__habilidades:
            if habilidade.sabe_executar(frase):
                return habilidade.executar(frase)
        return self.__cerebro.responder(frase, historico)

    def eh_ordem(self, frase: str) -> bool:
        """A frase é um COMANDO (habilidade)? Usado pra barrar visitantes:
        o Assistente pergunta antes de deixar qualquer um mandar."""
        return any(h.sabe_executar(frase) for h in self.__habilidades)
