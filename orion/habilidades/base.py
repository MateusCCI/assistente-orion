"""Habilidade: o contrato de tudo que o Orion sabe FAZER de verdade.

Conversar é com o Cérebro. Habilidade é ação: tocar música, abrir
programa, dizer a hora. Toda habilidade nova é uma classe filha
nova — o resto do projeto não muda (princípio aberto/fechado).
"""
from abc import ABC, abstractmethod


class Habilidade(ABC):
    """Contrato: toda habilidade sabe se é dela — e sabe agir."""

    nome: str = "habilidade"
    # Ações que um visitante identificado pode usar sem ser o dono.
    # Confidencial (abrir programa, criar script, tocar música) fica False.
    publico: bool = False

    @abstractmethod
    def sabe_executar(self, frase: str) -> bool:
        """O Orion pergunta: 'essa frase é um pedido pra eu agir?'"""

    @abstractmethod
    def executar(self, frase: str) -> str:
        """Executa a ação e devolve o que o Orion deve falar."""
