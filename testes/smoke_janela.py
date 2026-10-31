"""Teste de fumaça da janela: abre, anima 2,5 segundos e fecha sozinha.

Se travar ou explodir, está quebrado. Se imprimir JANELA OK no fim,
a vitrine do professor está de pé.

Uso:  .venv/bin/python testes/smoke_janela.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    import tkinter  # noqa: F401
except ImportError:
    print("TKINTER AUSENTE — rode: sudo apt install python3-tk")
    raise SystemExit(0)

from main import montar_assistente
from orion.interface import InterfaceOrion


def main() -> None:
    orion = montar_assistente(texto=True, sem_voz=True, eco=True, aberto=True, 
                              inicializar_embeddings=False)
    ui = InterfaceOrion(orion)
    ui._InterfaceOrion__raiz.after(2500, ui.fechar)
    ui.rodar()
    print("JANELA OK: abriu, animou 2,5s e fechou sem travar")


if __name__ == "__main__":
    main()
