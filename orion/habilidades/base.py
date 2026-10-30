"""Habilidade: o contrato de tudo que o Orion sabe FAZER de verdade.

Conversar é com o Cérebro. Habilidade é ação: tocar música, abrir
programa, dizer a hora. Toda habilidade nova é uma classe filha
nova — o resto do projeto não muda (princípio aberto/fechado).
"""
from abc import ABC, abstractmethod


class Habilidade(ABC):
    """Contrato: toda habilidade sabe se é dela — e sabe agir."""

    nome: str = "habilidade"

    @abstractmethod
    def sabe_executar(self, frase: str) -> bool:
        """O Orion pergunta: 'essa frase é um pedido pra eu agir?'"""

    @abstractmethod
    def executar(self, frase: str) -> str:
        """Executa a ação e devolve o que o Orion deve falar."""
