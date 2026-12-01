"""Teste de fumaça da janela: abre, digita, anima e fecha sozinho.

 Se travar ou explodir, está quebrado. Se imprimir JANELA OK no fim,
 a vitrine do professor está de pé.

 Uso:  .venv/bin/python testes/smoke_janela.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    import tkinter  # noqa: F401
except ImportError:
    print("TKINTER AUSENTE — rode: sudo apt install python3-tk")
    raise SystemExit(0)

from main import montar_assistente
from orion.interface import InterfaceOrion


def enviar_digitacao_na_janela(ui) -> None:
    """Digita no campo da janela e envia a frase."""
    entrada = ui._InterfaceOrion__entrada
    # Foco primeiro: remove a dica do placeholder sem apagar a frase.
    ui._InterfaceOrion__focar_entrada(None)
    entrada.delete(0, "end")
    entrada.insert(0, "que horas são")
    ui._InterfaceOrion__enviar()


def confirmar_digitacao_na_janela(ui) -> None:
    """Confere se a frase digitada e a resposta entraram no painel."""
    conteudo = ui._InterfaceOrion__conversa.get("1.0", "end")
    assert "VOCÊ" in conteudo, "a frase digitada não apareceu na conversa"
    assert "Hoje é" in conteudo, "a resposta da digitação não apareceu no painel"
    print("DIGITAÇÃO OK: campo de texto digitou e a resposta apareceu na janela")


def validar_requisitos_visuais(ui) -> None:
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

    # Diagnóstico de voz: o botão existe e os eventos aparecem na tela.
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


def main() -> None:
    orion = montar_assistente(
        texto=True, sem_voz=True, eco=True, aberto=True,
        inicializar_embeddings=False,
    )
    ui = InterfaceOrion(orion)
    raiz = ui._InterfaceOrion__raiz

    raiz.after(1200, lambda: enviar_digitacao_na_janela(ui))
    raiz.after(2000, lambda: confirmar_digitacao_na_janela(ui))
    raiz.after(2200, lambda: validar_requisitos_visuais(ui))
    raiz.after(3500, ui.fechar)
    ui.rodar()
    print("JANELA OK: abriu, digitou, animou 3s e fechou sem travar")


if __name__ == "__main__":
    main()