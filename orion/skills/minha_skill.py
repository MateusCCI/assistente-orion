from orion.skills import SkillBase, SkillManifest

class MinhaSkill(SkillBase):
    MANIFEST = SkillManifest(
        nome="minha_skill",
        versao="1.0.0",
        descricao="O que faz",
        comandos=["palavra1", "palavra2"],
    )
    
    def execute(self, comando: str, contexto: Dict) -> str:
        return "Resposta"
