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
    raiz = ui._InterfaceOrion__raiz

    def validar_requisitos_visuais() -> None:
        cpu = ui._InterfaceOrion__cpu_bar
        memoria = ui._InterfaceOrion__mem_bar
        botao_mic = ui._InterfaceOrion__btn_mic["btn"]
        botao_cam = ui._InterfaceOrion__btn_cam["btn"]
        canvas_reator = ui._InterfaceOrion__canvas_reator

        assert 0 <= cpu.valor <= 100, f"CPU fora da faixa: {cpu.valor}"
        assert 0 <= memoria.valor <= 100, f"memória fora da faixa: {memoria.valor}"
        assert "MICROFONE" in botao_mic["text"], botao_mic["text"]
        assert "CÂMERA" in botao_cam["text"], botao_cam["text"]
        assert canvas_reator.find_all(), "o símbolo JARVIS não desenhou nada"

        # Diagnóstico de voz: o botão existe e os eventos aparecem antes da resposta.
        botao_diag = ui._InterfaceOrion__btn_diagnostico["btn"]
        assert "DIAGNÓSTICO" in botao_diag["text"], botao_diag["text"]
        label_estado = ui._InterfaceOrion__label_diag_estado
        label_frase = ui._InterfaceOrion__label_diag_frase
        assert ui._InterfaceOrion__diagnostico_visivel

        ui._InterfaceOrion__aplicar_evento(
            {"tipo": "stt_estado", "valor": "transcrevendo"}
        )
        ui._InterfaceOrion__aplicar_evento(
            {"tipo": "stt_parcial", "texto": "qual a cotação"}
        )
        ui._InterfaceOrion__aplicar_evento(
            {"tipo": "voz_ouvida", "texto": "qual a cotação do dólar hoje"}
        )
        assert "TRANSCREVENDO" in label_estado["text"], label_estado["text"]
        assert "qual a cotação do dólar hoje" in label_frase["text"], label_frase["text"]

        # Um clique oculta; outro clique mostra de novo.
        botao_diag.invoke()
        assert not ui._InterfaceOrion__diagnostico_visivel
        botao_diag.invoke()
        assert ui._InterfaceOrion__diagnostico_visivel

        print(
            f"JANELA OK: CPU={cpu.valor:.0f}% MEM={memoria.valor:.0f}% "
            f"| botões de microfone/câmera/diagnóstico | símbolo animado ativo"
        )
        print("DIAGNÓSTICO OK: estado da transcrição e frase reconhecida aparecem na tela")

    raiz.after(2000, validar_requisitos_visuais)
    raiz.after(2500, ui.fechar)
    ui.rodar()
    print("JANELA OK: abriu, animou 2,5s e fechou sem travar")


if __name__ == "__main__":
    main()
