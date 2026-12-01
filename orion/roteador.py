"""Roteador: o porteiro que decide pra quem cada frase vai.

Primeiro ele pergunta às habilidades ('isso é uma ordem?'). Se
nenhuma aceitar, a frase vai pro Cérebro — conversa livre.
"""
import re

from .cerebro import Cerebro
from .habilidades.base import Habilidade
from ._skills_core import SkillRegistry

# Nome que as pessoas usam pra CHAMAR o assistente. É lido do config
# pra não ficar repetido — e continua funcionando se o dono renomear.
from .config import NOME as NOME_DO_ASSISTENTE

# "Orion, abre a calculadora" → o nome é um CHAMADO, não parte da ordem.
# Sem tirar isso, a primeira palavra vira "orion," e as habilidades que
# comparam a primeira palavra ("abre", "toca", "pesquisa") recusam.
_PADRAO_CHAMADO = re.compile(
    r"^\s*(?:(?:ei|oi|hey|ok|olá|ola)\s*[,\s]\s*)?"
    + re.escape(NOME_DO_ASSISTENTE)
    + r"\b[\s,!:.\-]*",
    re.IGNORECASE,
)


def tirar_o_chamado(frase: str) -> str:
    """Remove o nome do assistente do começo da frase.

    'Orion, abre a calculadora' → 'abre a calculadora'
    'Orion' sozinho → devolve a frase original (senão virava vazio).
    """
    limpa = _PADRAO_CHAMADO.sub("", frase.strip(), count=1).strip()
    return limpa or frase.strip()


class Roteador:
    def __init__(self, habilidades: list[Habilidade], cerebro: Cerebro):
        self.__habilidades = habilidades
        self.__cerebro = cerebro

    def responder(self, frase: str, historico: list[dict]) -> str:
        ordem = tirar_o_chamado(frase)
        for habilidade in self.__habilidades:
            if habilidade.sabe_executar(ordem):
                return habilidade.executar(ordem)
        return self.__cerebro.responder(ordem, historico)

    def eh_ordem(self, frase: str) -> bool:
        """A frase é um COMANDO (habilidade)? Usado pra barrar visitantes:
        o Assistente pergunta antes de deixar qualquer um mandar."""
        ordem = tirar_o_chamado(frase)
        return any(h.sabe_executar(ordem) for h in self.__habilidades)

    def eh_publico(self, frase: str) -> bool:
        """A frase é um comando público (hora, pesquisa, clima...)?"""
        ordem = tirar_o_chamado(frase)
        return any(
            getattr(h, "publico", False) and h.sabe_executar(ordem)
            for h in self.__habilidades
        )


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
        ordem = tirar_o_chamado(frase)

        # 1. Tenta skills novas (plugin system)
        contexto = {"historico": historico}
        resposta = self.__skill_registry.executar(ordem, contexto)
        if resposta is not None:
            return resposta

        # 2. Tenta habilidades clássicas
        for habilidade in self.__habilidades_classicas:
            if habilidade.sabe_executar(ordem):
                return habilidade.executar(ordem)

        # 3. Fallback: cérebro (conversa livre)
        return self.__cerebro.responder(ordem, historico)

    def eh_ordem(self, frase: str) -> bool:
        """Verifica se é comando em QUALQUER sistema (skills ou clássicas)."""
        ordem = tirar_o_chamado(frase)

        # Skills novas
        for skill in self.__skill_registry.listar():
            skill_obj = self.__skill_registry.obter(skill.nome)
            if skill_obj and skill_obj.sabe_executar(ordem):
                return True

        # Habilidades clássicas
        return any(h.sabe_executar(ordem) for h in self.__habilidades_classicas)

    def eh_publico(self, frase: str) -> bool:
        """Comando permitido para visitante identificado?"""
        ordem = tirar_o_chamado(frase)

        for skill in self.__skill_registry.listar():
            skill_obj = self.__skill_registry.obter(skill.nome)
            if (
                skill_obj
                and getattr(skill_obj, "publico", False)
                and skill_obj.sabe_executar(ordem)
            ):
                return True

        return any(
            getattr(h, "publico", False) and h.sabe_executar(ordem)
            for h in self.__habilidades_classicas
        )
