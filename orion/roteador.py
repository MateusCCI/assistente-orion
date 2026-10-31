"""Roteador: o porteiro que decide pra quem cada frase vai.

Primeiro ele pergunta às habilidades ('isso é uma ordem?'). Se
nenhuma aceitar, a frase vai pro Cérebro — conversa livre.
"""
from .cerebro import Cerebro
from .habilidades.base import Habilidade
from ._skills_core import SkillRegistry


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


class RoteadorHibrido:
    """Roteador que combina skills novas (plugin) + habilidades clássicas."""

    def __init__(
        self,
        habilidades_classicas: list[Habilidade],
        cerebro: Cerebro,
        skill_registry: SkillRegistry
    ):
        self.__habilidades_classicas = habilidades_classicas
        self.__cerebro = cerebro
        self.__skill_registry = skill_registry

    def responder(self, frase: str, historico: list[dict]) -> str:
        # 1. Tenta skills novas (plugin system)
        contexto = {"historico": historico}
        resposta = self.__skill_registry.executar(frase, contexto)
        if resposta is not None:
            return resposta

        # 2. Tenta habilidades clássicas
        for habilidade in self.__habilidades_classicas:
            if habilidade.sabe_executar(frase):
                return habilidade.executar(frase)

        # 3. Fallback: cérebro (conversa livre)
        return self.__cerebro.responder(frase, historico)

    def eh_ordem(self, frase: str) -> bool:
        """Verifica se é comando em QUALQUER sistema (skills ou clássicas)."""
        # Skills novas
        for skill in self.__skill_registry.listar():
            skill_obj = self.__skill_registry.obter(skill.nome)
            if skill_obj and skill_obj.sabe_executar(frase):
                return True

        # Habilidades clássicas
        return any(h.sabe_executar(frase) for h in self.__habilidades_classicas)
