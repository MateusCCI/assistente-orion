"""Memória do Orion: lembra da conversa atual e guarda tudo no diário.

Duas responsabilidades separadas de propósito:
1. O histórico da SESSÃO (só enquanto o programa roda);
2. O DIÁRIO em disco (conversas salvas com data e hora, um arquivo por dia).
"""
import json
from datetime import datetime
from pathlib import Path


class Registro:
    """Uma única fala guardada: quem falou, o que falou e quando."""

    def __init__(self, falante: str, texto: str):
        self.__momento = datetime.now()
        self.__falante = falante
        self.__texto = texto

    @property
    def falante(self) -> str:
        return self.__falante

    @property
    def texto(self) -> str:
        return self.__texto

    def para_dict(self) -> dict:
        """Converte o registro pra formato que o JSON entende guardar."""
        return {
            "data_e_hora": self.__momento.isoformat(timespec="seconds"),
            "falante": self.__falante,
            "texto": self.__texto,
        }


class Memoria:
    """Encapsula o histórico e o diário.

    Quem usa a Memoria não sabe COMO ela guarda as coisas — essa é a
    ideia do encapsulamento. Se um dia o diário trocar de JSON pra
    banco de dados, nenhuma outra classe muda.
    """

    def __init__(self, pasta: Path):
        self.__historico: list[Registro] = []
        self.__pasta = pasta
        self.__pasta.mkdir(parents=True, exist_ok=True)

    @property
    def historico(self) -> list[dict]:
        """Cópia do histórico no formato que o Cérebro entende."""
        return [
            {"quem": r.falante, "texto": r.texto}
            for r in self.__historico
        ]

    def lembrar(self, falante: str, texto: str) -> None:
        """Guarda uma fala na memória da sessão e no diário."""
        self.__historico.append(Registro(falante, texto))

    def registrar_no_diario(self) -> Path:
        """Escreve o diário do dia: um JSON com data e hora de cada fala."""
        if not self.__historico:
            return self.__arquivo_do_dia()

        arquivo = self.__arquivo_do_dia()
        falas = []
        if arquivo.exists():
            try:
                falas = json.loads(arquivo.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                falas = []

        falas.extend(r.para_dict() for r in self.__historico)
        arquivo.write_text(
            json.dumps(falas, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        self.__historico.clear()
        return arquivo

    def __arquivo_do_dia(self) -> Path:
        """Cada dia tem seu arquivo: conversas/2026-10-20.json."""
        hoje = datetime.now().strftime("%Y-%m-%d")
        return self.__pasta / f"{hoje}.json"
