"""Ouvidos do modo TEXTO: em vez de microfone, o teclado.

Por que este arquivo é pequeno: o microfone tem um arquivo próprio
(`ouvidos_v2.py`) com VAD + STT + wake word. Aqui só existe o caminho
digitado, que é o que os testes e o modo `--texto` usam. A versão
antiga tinha um motor de áudio inteiro (speech_recognition + laço
contínuo) que ninguém mais chamava depois da V2 — foi removido em
30/11 para não deixar código morto no projeto.

A interface é a mesma dos ouvidos de verdade (`ligado`, `alternar`,
`escutar`), então o Assistente não sabe a diferença — isso é
polimorfismo: a mesma mensagem, implementações diferentes.
"""
import threading


class Ouvidos:
    """Escuta pelo teclado (modo texto)."""

    def __init__(self, modo_texto: bool = True):
        self.__ligado = True
        self.__nivel = 0.0
        self.__lock = threading.Lock()

    @property
    def ligado(self) -> bool:
        return self.__ligado

    @property
    def nivel(self) -> float:
        """Nível do microfone — aqui sempre 0 (não há microfone)."""
        with self.__lock:
            return self.__nivel

    @property
    def continuo_ativo(self) -> bool:
        return False

    def alternar(self) -> bool:
        """Botão da janela: liga/desliga a escuta."""
        self.__ligado = not self.__ligado
        return self.__ligado

    def escutar(self) -> str:
        """Devolve a próxima frase digitada."""
        if not self.__ligado:
            return ""
        return input("\nVocê: ").strip()

    def encerrar(self) -> None:
        self.__ligado = False
