"""Habilidade de relógio: que horas são, que dia é hoje."""
from datetime import datetime

from .base import Habilidade

DIAS = (
    "segunda-feira", "terça-feira", "quarta-feira",
    "quinta-feira", "sexta-feira", "sábado", "domingo",
)
MESES = (
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)


class QueHorasSao(Habilidade):
    nome = "relógio"
    publico = True

    def sabe_executar(self, frase: str) -> bool:
        f = frase.lower()
        return (
            "que horas" in f
            or "que dia" in f
            or "qual a data" in f
            or "que data" in f
        )

    def executar(self, frase: str) -> str:
        agora = datetime.now()
        dia = DIAS[agora.weekday()]
        mes = MESES[agora.month - 1]
        return f"Hoje é {dia}, {agora.day} de {mes} de {agora.year}, e agora são {agora.hour:02d}h{agora.minute:02d}."
