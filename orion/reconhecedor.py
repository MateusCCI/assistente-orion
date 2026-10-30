"""Quem decide se a fala é do DONO ou de outra pessoa.

Este módulo é um Strategy: a estratégia de reconhecimento pode ser
trocada sem mexer no resto do projeto. A versão 1 usa a estratégia
FÁCIL pedida na spec (frase-senha). Uma versão futura pode comparar
o timbre da voz (reconhecimento vocal) criando apenas uma classe
nova aqui — mais nada mudaria.
"""
from abc import ABC, abstractmethod


class ReconhecedorDono(ABC):
    """Contrato: toda estratégia de reconhecimento responde sim ou não."""

    @abstractmethod
    def eh_o_dono(self, frase: str) -> bool:
        """True se a frase comprova que é o dono falando."""


class ReconhecedorSenha(ReconhecedorDono):
    """Estratégia fácil: o dono se apresenta com uma frase-senha.

    Não compara o TIMBRE da voz (isso é o reconhecimento vocal da
    fase 2) — compara o CONTEÚDO da frase. Leve e à prova de demo.
    """

    PONTUACAO = str.maketrans("", "", ",.!?;:")

    def __init__(self, senha: str):
        self.__senha = self.__normalizar(senha)

    def eh_o_dono(self, frase: str) -> bool:
        return self.__senha in self.__normalizar(frase)

    @classmethod
    def __normalizar(cls, frase: str) -> str:
        """Tira vírgulas e pontos: o reconhecimento de voz adora pontuar."""
        sem_pontuacao = frase.lower().translate(cls.PONTUACAO)
        return " ".join(sem_pontuacao.split())


class ReconhecedorAberto(ReconhecedorDono):
    """Sem segurança: todo mundo é dono (modo demonstração livre)."""

    def eh_o_dono(self, frase: str) -> bool:
        return True
