"""Sistema de Skills (Habilidades) do Orion - Arquitetura Plugin.

Uma Skill é uma unidade autocontida de funcionalidade que o Orion pode
carregar dinamicamente. Cada skill tem:
- Manifesto (metadados: nome, versão, descrição, comandos)
- Classe principal com método execute()
- Dependências declaradas
- Configuração opcional

Exemplos: abrir apps, tocar música, pesquisar web, criar scripts,
controlar smart home, ler notícias, etc.
"""
import abc
import importlib
import inspect
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Type


@dataclass
class SkillManifest:
    """Metadados de uma skill."""
    nome: str
    versao: str
    descricao: str
    autor: str = "Orion"
    comandos: List[str] = field(default_factory=list)  # Palavras-chave que ativam
    requer_internet: bool = False
    requer_audio: bool = False
    tags: List[str] = field(default_factory=list)
    config_schema: Dict[str, Any] = field(default_factory=dict)
    prioridade: int = 0  # Maior = mais prioritário (checado primeiro)


class SkillBase(abc.ABC):
    """Classe base para todas as skills."""

    # Sobrescrever em subclasses
    MANIFEST = SkillManifest(
        nome="base",
        versao="1.0.0",
        descricao="Skill base",
    )

    def __init__(self, config: Dict[str, Any] = None, cerebro=None):
        self.config = config or {}
        self._cerebro = cerebro  # Referência opcional ao cérebro para LLM

    @abc.abstractmethod
    def execute(self, comando: str, contexto: Dict[str, Any]) -> str:
        """Executa a skill com o comando do usuário.

        Args:
            comando: Texto bruto do usuário
            contexto: Dict com info extra (histórico, usuário, etc)

        Returns:
            Resposta em linguagem natural
        """
        pass

    def sabe_executar(self, comando: str) -> bool:
        """Verifica se a skill pode lidar com este comando.

        Compara PALAVRA INTEIRA, não pedaço de palavra. Antes bastava
        conter a letra solta: "d**oi**s" casava com a saudação "oi",
        e "cria um script que soma dois números" virava um "E aí, chefe".
        """
        comando_lower = comando.lower()
        for palavra in self.MANIFEST.comandos:
            alvo = palavra.lower().strip()
            if not alvo:
                continue
            if " " in alvo:
                # Frase inteira ("bom dia", "tudo bem"): substring serve.
                if alvo in comando_lower:
                    return True
            else:
                # Palavra única: precisa estar inteira na frase.
                if re.search(r"\b" + re.escape(alvo) + r"\b", comando_lower):
                    return True
        return False

    def get_ajuda(self) -> str:
        """Retorna texto de ajuda para esta skill."""
        cmds = ", ".join(self.MANIFEST.comandos) if self.MANIFEST.comandos else "nenhum"
        return f"{self.MANIFEST.descricao}\nComandos: {cmds}"


class SkillRegistry:
    """Registry global de skills - carrega, gerencia e despacha."""

    def __init__(self, pasta_skills: Path = None, cerebro=None):
        self.__cerebro = cerebro
        self.__skills: Dict[str, SkillBase] = {}
        self.__manifests: Dict[str, SkillManifest] = {}
        self.__pasta_skills = pasta_skills or Path(__file__).parent / "skills"

    def registrar(self, skill_class: Type[SkillBase], config: Dict = None) -> None:
        """Registra uma skill class manualmente."""
        manifest = skill_class.MANIFEST
        instance = skill_class(config=config, cerebro=self.__cerebro)
        self.__skills[manifest.nome] = instance
        self.__manifests[manifest.nome] = manifest

    def carregar_todas(self, pasta: Path = None) -> int:
        """Carrega todas as skills de uma pasta (auto-descoberta)."""
        pasta = pasta or self.__pasta_skills
        if not pasta.exists():
            return 0

        count = 0
        for arquivo in pasta.glob("*.py"):
            if arquivo.name.startswith("_"):
                continue
            try:
                modulo_nome = f"orion.skills.{arquivo.stem}"
                modulo = importlib.import_module(modulo_nome)

                # Procura classes que herdam de SkillBase
                for nome, obj in inspect.getmembers(modulo, inspect.isclass):
                    if issubclass(obj, SkillBase) and obj is not SkillBase:
                        if hasattr(obj, "MANIFEST"):
                            self.registrar(obj)
                            count += 1
            except Exception as e:
                print(f"(erro ao carregar skill {arquivo}: {e})")

        return count

    def obter(self, nome: str) -> Optional[SkillBase]:
        return self.__skills.get(nome)

    def listar(self) -> List[SkillManifest]:
        return list(self.__manifests.values())

    def executar(self, comando: str, contexto: Dict[str, Any] = None) -> Optional[str]:
        """Tenta executar o comando com a skill apropriada.

        Returns:
            Resposta da skill ou None se nenhuma skill souber executar
        """
        contexto = contexto or {}
        # Ordena por prioridade (maior primeiro) para skills mais específicas
        skills_ordenadas = sorted(
            self.__skills.values(),
            key=lambda s: s.MANIFEST.prioridade,
            reverse=True
        )
        for skill in skills_ordenadas:
            if skill.sabe_executar(comando):
                try:
                    return skill.execute(comando, contexto)
                except Exception as e:
                    return f"(erro na skill {skill.MANIFEST.nome}: {e})"
        return None

    def executar_por_nome(self, nome: str, comando: str, contexto: Dict = None) -> Optional[str]:
        """Executa uma skill específica pelo nome."""
        skill = self.obter(nome)
        if skill:
            try:
                return skill.execute(comando, contexto or {})
            except Exception as e:
                return f"(erro na skill {nome}: {e})"
        return None


# ═══════════════════════════════════════════════════════════════
# Skills built-in (exemplos)
# ═══════════════════════════════════════════════════════════════

class SkillHora(SkillBase):
    """Skill: informa data/hora atual."""

    MANIFEST = SkillManifest(
        nome="hora",
        versao="1.0.0",
        descricao="Informa a data e hora atual",
        comandos=["que horas", "hora", "horas", "data", "horário", "horario", "relógio", "relogio"],
        tags=["sistema", "informação"],
    )

    def execute(self, comando: str, contexto: Dict) -> str:
        from datetime import datetime
        # Reusa as listas em português da habilidade clássica (hora.py).
        # O strftime('%A'/'%B') depende do locale do sistema e devolvia
        # "Monday"/"November" — bug que aparecia na demo.
        from orion.habilidades.hora import DIAS, MESES

        agora = datetime.now()
        dia = DIAS[agora.weekday()]
        mes = MESES[agora.month - 1]
        return (
            f"Hoje é {dia}, {agora.day} de {mes} de {agora.year}, "
            f"e agora são {agora.hour:02d}h{agora.minute:02d}."
        )


class SkillSaudacao(SkillBase):
    """Skill: saudações e conversa fiada."""

    MANIFEST = SkillManifest(
        nome="saudacao",
        versao="1.0.0",
        descricao="Responde saudações e conversa casual",
        comandos=["oi", "olá", "ola", "e aí", "eai", "tudo bem", "como vai", "bom dia", "boa tarde", "boa noite"],
        tags=["conversa", "social"],
    )

    def execute(self, comando: str, contexto: Dict) -> str:
        import random
        saudacoes = [
            "Olá! Como posso ajudar?",
            "Oi! Tudo bem por aqui.",
            "E aí, chefe. Em que posso ser útil?",
            "Olá! Sistemas operacionais.",
        ]
        return random.choice(saudacoes)


class SkillSistema(SkillBase):
    """Skill: informações do sistema (CPU, RAM, disco)."""

    MANIFEST = SkillManifest(
        nome="sistema",
        versao="1.0.0",
        descricao="Mostra uso de CPU, memória e disco",
        comandos=["cpu", "memória", "memoria", "ram", "disco", "sistema", "status", "recursos"],
        tags=["sistema", "monitoramento"],
    )

    def execute(self, comando: str, contexto: Dict) -> str:
        import psutil
        cpu = psutil.cpu_percent(interval=0.5)
        mem = psutil.virtual_memory()
        disco = psutil.disk_usage("/")

        return (
            f"CPU: {cpu:.0f}% | "
            f"RAM: {mem.percent:.0f}% ({mem.used // 1024**3}GB / {mem.total // 1024**3}GB) | "
            f"Disco: {disco.percent:.0f}% ({disco.used // 1024**3}GB / {disco.total // 1024**3}GB)"
        )


# ═══════════════════════════════════════════════════════════════
# Factory function
# ═══════════════════════════════════════════════════════════════

def criar_registry(cerebro=None, pasta_skills: Path = None) -> SkillRegistry:
    """Cria registry com skills built-in + auto-descoberta."""
    registry = SkillRegistry(pasta_skills=pasta_skills, cerebro=cerebro)

    # Skills built-in
    for skill_cls in [SkillHora, SkillSaudacao, SkillSistema]:
        registry.registrar(skill_cls)

    # Auto-descoberta de skills personalizadas
    registry.carregar_todas(pasta_skills)

    return registry