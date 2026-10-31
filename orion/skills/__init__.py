"""Orion Skills Package - Auto-descoberta de skills."""
from .._skills_core import (
    SkillBase, SkillManifest, SkillRegistry, criar_registry
)

__all__ = ["SkillBase", "SkillManifest", "SkillRegistry", "criar_registry"]