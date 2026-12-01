"""Skill de exemplo: Anotações e Tarefas (offline, persistente).

Guarda notas e tarefas em arquivo JSON local.
"""
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List

from orion.skills import SkillBase, SkillManifest


class SkillNotas(SkillBase):
    """Skill: cria, lista e gerencia anotações e tarefas."""

    MANIFEST = SkillManifest(
        nome="notas",
        versao="1.0.0",
        descricao="Gerencia anotações e lista de tarefas (offline)",
        comandos=["anota", "anotação", "anotacao", "nota", "tarefa", "task", "lembrete", "lista tarefas", "minhas notas"],
        tags=["produtividade", "organização", "offline"],
        config_schema={
            "arquivo_dados": {"type": "string", "default": "notas_orion.json"},
            "max_notas": {"type": "integer", "default": 100},
        },
    )

    def __init__(self, config: Dict = None, cerebro=None, boca=None):
        super().__init__(config, cerebro, boca)
        config = config or {}
        self.arquivo_dados = Path(config.get("arquivo_dados", "notas_orion.json"))
        self.max_notas = config.get("max_notas", 100)
        self._dados = self._carregar()

    def _carregar(self) -> Dict:
        if self.arquivo_dados.exists():
            try:
                with open(self.arquivo_dados, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {"notas": [], "tarefas": []}

    def _salvar(self) -> None:
        try:
            with open(self.arquivo_dados, "w", encoding="utf-8") as f:
                json.dump(self._dados, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _nova_id(self) -> int:
        ids = [n.get("id", 0) for n in self._dados["notas"]]
        ids += [t.get("id", 0) for t in self._dados["tarefas"]]
        return max(ids, default=0) + 1

    def _extrair_texto_apos(self, comando: str, palavras: List[str]) -> str:
        """Extrai texto após uma palavra-chave, sem o enchimento da fala."""
        comando_lower = comando.lower()
        for palavra in palavras:
            idx = comando_lower.find(palavra.lower())
            if idx >= 0:
                resto = comando[idx + len(palavra):].strip()
                # "anota aí: comprar pão" → "comprar pão"
                resto = re.sub(r"^[\s:,\-–—]+", "", resto)
                resto = re.sub(
                    r"^(?:aí|ai|que|isso|por favor|pra mim)\b[\s:,\-–—]*",
                    "", resto, flags=re.IGNORECASE,
                )
                return resto.strip()
        return ""

    def sabe_executar(self, comando: str) -> bool:
        comando_lower = comando.lower()

        def contem(palavra: str) -> bool:
            # Palavra inteira: "ver" não pode casar com "verdade".
            return re.search(r"\b" + re.escape(palavra) + r"\b", comando_lower) is not None

        # Ações de nota
        if any(contem(p) for p in ["anota", "anotação", "anotacao", "nota", "guarda"]):
            return True

        # Ações de tarefa
        if any(contem(p) for p in ["tarefa", "task", "lembrete", "adiciona"]):
            return True

        # Listagem
        if any(contem(p) for p in ["lista", "mostra", "ver", "quais"]):
            if any(p in comando_lower for p in ["tarefa", "task", "nota", "anota"]):
                return True

        # Conclusão/remoção
        if any(p in comando_lower for p in ["conclui", "concluir", "feito", "remove", "apaga", "deleta"]):
            if any(p in comando_lower for p in ["tarefa", "task", "nota", "anota"]):
                return True

        return False

    def execute(self, comando: str, contexto: Dict) -> str:
        comando_lower = comando.lower()

        # === CRIAR NOTA ===
        if any(p in comando_lower for p in ["anota", "anotação", "anotacao", "nota", "guarda"]):
            texto = self._extrair_texto_apos(comando, ["anota", "anotação", "anotacao", "nota", "guarda"])
            if not texto:
                return "O que você quer que eu anote?"

            nota = {
                "id": self._nova_id(),
                "texto": texto,
                "criada_em": datetime.now().isoformat(),
                "tags": []
            }
            self._dados["notas"].append(nota)
            if len(self._dados["notas"]) > self.max_notas:
                self._dados["notas"] = self._dados["notas"][-self.max_notas:]
            self._salvar()
            return f"Anotado: \"{texto}\""

        # === CRIAR TAREFA ===
        if any(p in comando_lower for p in ["tarefa", "task", "lembrete", "adiciona"]):
            texto = self._extrair_texto_apos(comando, ["tarefa", "task", "lembrete", "adiciona"])
            if not texto:
                return "Qual tarefa você quer adicionar?"

            tarefa = {
                "id": self._nova_id(),
                "texto": texto,
                "criada_em": datetime.now().isoformat(),
                "concluida": False,
                "concluida_em": None,
            }
            self._dados["tarefas"].append(tarefa)
            self._salvar()
            return f"Tarefa adicionada: \"{texto}\""

        # === LISTAR TAREFAS ===
        if "tarefa" in comando_lower or "task" in comando_lower:
            tarefas_abertas = [t for t in self._dados["tarefas"] if not t["concluida"]]
            tarefas_feitas = [t for t in self._dados["tarefas"] if t["concluida"]]

            if not tarefas_abertas and not tarefas_feitas:
                return "Nenhuma tarefa cadastrada."

            linhas = []
            if tarefas_abertas:
                linhas.append("📋 Tarefas pendentes:")
                for t in tarefas_abertas:
                    linhas.append(f"  {t['id']}. {t['texto']}")

            if tarefas_feitas and ("todas" in comando_lower or "completas" in comando_lower):
                linhas.append("\n✅ Concluídas:")
                for t in tarefas_feitas[-5:]:  # últimas 5
                    linhas.append(f"  {t['id']}. {t['texto']}")

            return "\n".join(linhas) if linhas else "Nenhuma tarefa pendente."

        # === LISTAR NOTAS ===
        if "nota" in comando_lower or "anota" in comando_lower:
            notas = self._dados["notas"]
            if not notas:
                return "Nenhuma anotação salva."

            if "todas" in comando_lower or "tudo" in comando_lower:
                mostrar = notas
            else:
                mostrar = notas[-10:]  # últimas 10

            linhas = ["📝 Suas anotações:"]
            for n in reversed(mostrar):
                data = datetime.fromisoformat(n["criada_em"]).strftime("%d/%m %H:%M")
                linhas.append(f"  [{n['id']}] {data} - {n['texto'][:80]}")

            return "\n".join(linhas)

        # === CONCLUIR TAREFA ===
        if any(p in comando_lower for p in ["conclui", "concluir", "feito"]):
            # Extrai ID
            nums = re.findall(r"\b(\d+)\b", comando)
            if not nums:
                return "Qual tarefa concluir? (diga o número)"

            tid = int(nums[0])
            for t in self._dados["tarefas"]:
                if t["id"] == tid:
                    if t["concluida"]:
                        return f"Tarefa {tid} já estava concluída."
                    t["concluida"] = True
                    t["concluida_em"] = datetime.now().isoformat()
                    self._salvar()
                    return f"✅ Tarefa {tid} concluída: \"{t['texto']}\""

            return f"Tarefa {tid} não encontrada."

        # === REMOVER ===
        if any(p in comando_lower for p in ["remove", "apaga", "deleta"]):
            nums = re.findall(r"\b(\d+)\b", comando)
            if not nums:
                return "Qual item remover? (diga o número)"

            tid = int(nums[0])

            # Tenta tarefa
            for i, t in enumerate(self._dados["tarefas"]):
                if t["id"] == tid:
                    self._dados["tarefas"].pop(i)
                    self._salvar()
                    return f"Tarefa {tid} removida."

            # Tenta nota
            for i, n in enumerate(self._dados["notas"]):
                if n["id"] == tid:
                    self._dados["notas"].pop(i)
                    self._salvar()
                    return f"Anotação {tid} removida."

            return f"Item {tid} não encontrado."

        return "Não entendi. Tente: 'anota comprar pão', 'tarefa ligar pro médico', 'lista tarefas', 'conclui 1'."