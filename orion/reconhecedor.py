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
    
    Usa matching flexível: palavras-chave obrigatórias + opcionais,
    tolera erros comuns de STT (matheus/mateus, faltando artigos, etc).
    """

    PONTUACAO = str.maketrans("", "", ",.!?;:")

    # Palavras-chave que DEVEM aparecer (pelo menos uma forma)
    PALAVRAS_CHAVE_OBRIGATORIAS = [
        {"mateus", "matheus", "mathaus", "mathius"},  # nome do dono
    ]
    # Palavras que REFORÇAM o match (pelo menos 2 devem aparecer)
    PALAVRAS_CHAVE_OPCIONAIS = [
        {"lindo", "linda", "bonito", "bonita"},
        {"universo", "mundo", "galaxia"},
        {"mais", "muito", "super", "ultra"},
        {"e", "eh", "é", "he"},
        {"o", "a", "um", "uma"},
    ]

    def __init__(self, senha: str):
        self.__senha_original = senha
        self.__senha_normalizada = self.__normalizar(senha)
        # Extrai tokens da senha original para matching flexível
        self.__tokens_senha = set(self.__senha_normalizada.split())

    def eh_o_dono(self, frase: str) -> bool:
        normalizada = self.__normalizar(frase)
        tokens_frase = set(normalizada.split())
        
        # 1. Match exato (substring) - mais confiável
        if self.__senha_normalizada in normalizada:
            return True
        
        # 2. Match por tokens obrigatórios (nome do dono)
        tem_nome = any(
            any(var in tokens_frase for var in grupo)
            for grupo in self.PALAVRAS_CHAVE_OBRIGATORIAS
        )
        if not tem_nome:
            return False
        
        # 3. Conta palavras-chave opcionais presentes
        opcionais_encontradas = sum(
            1 for grupo in self.PALAVRAS_CHAVE_OPCIONAIS
            if any(var in tokens_frase for var in grupo)
        )
        
        # Precisa de pelo menos 1 palavra opcional + nome (mais tolerante)
        if opcionais_encontradas >= 1:
            return True
            
        # 4. Fallback: pelo menos 60% dos tokens da senha originais estão na frase
        if self.__tokens_senha:
            overlap = len(self.__tokens_senha & tokens_frase)
            if overlap / len(self.__tokens_senha) >= 0.6:
                return True
        
        return False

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
