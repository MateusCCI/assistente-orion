"""Quem decide se a fala é do DONO ou de outra pessoa.

Este módulo é um Strategy: a estratégia de reconhecimento pode ser
trocada sem mexer no resto do projeto. A versão 1 usa a estratégia
FÁCIL pedida na spec (frase-senha). Uma versão futura pode comparar
o timbre da voz (reconhecimento vocal) criando apenas uma classe
nova aqui — mais nada mudaria.
"""
import unicodedata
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
    
    Compara a frase-senha configurada no `.env`. Tolera pontuação,
    acentos e letras maiúsculas — mas não aceita pedaço da senha.
    """

    PONTUACAO = str.maketrans("", "", ",.!?;:")

    def __init__(self, senha: str):
        self.__senha_original = senha
        self.__senha_normalizada = self.__normalizar(senha)
        # Token = palavra exigida. A frase-senha é comparada de verdade:
        # sem nome solto, sem adivinhação por palavra opcional.
        self.__tokens_senha = set(self.__senha_normalizada.split())

    def eh_o_dono(self, frase: str) -> bool:
        normalizada = self.__normalizar(frase)
        if not self.__tokens_senha:
            return False
        # 1) frase completa (ignora pontuação e acentos).
        if self.__senha_normalizada in normalizada:
            return True
        # 2) todas as palavras da senha foram ditas, em qualquer ordem.
        tokens_frase = set(normalizada.split())
        return self.__tokens_senha.issubset(tokens_frase)

    @classmethod
    def __normalizar(cls, frase: str) -> str:
        """Tira vírgulas e pontos: o reconhecimento de voz adora pontuar.
        Também normaliza acentos (é->e, á->a...) pois o STT costuma
        devolver sem acento, e aceita 'eh' como 'é'.
        """
        # NFD separa letra do acento (ex: 'é' -> 'e' + '´')
        sem_acento = "".join(
            c for c in unicodedata.normalize("NFD", frase.lower())
            if unicodedata.category(c) != "Mn"
        )
        sem_pontuacao = sem_acento.translate(cls.PONTUACAO)
        # normaliza 'eh' -> 'e' (comum no STT português)
        sem_pontuacao = sem_pontuacao.replace("eh ", "e ").replace(" eh", " e")
        # normaliza variações comuns de 'mateus'
        sem_pontuacao = sem_pontuacao.replace("matheus", "mateus").replace("mathaus", "mateus").replace("mathius", "mateus")
        # remove duplicações de espaços e palavras vazias
        return " ".join(sem_pontuacao.split())


class ReconhecedorAberto(ReconhecedorDono):
    """Sem segurança: todo mundo é dono (modo demonstração livre)."""

    def eh_o_dono(self, frase: str) -> bool:
        return True
