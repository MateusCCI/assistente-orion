"""Boca do Orion: transforma texto em voz.

Toda boca fala do seu jeto — o Orion não sabe qual está usando.
É o polimorfismo: uma mensagem ("falar"), muitos comportamentos.
"""
import shutil
import subprocess
import tempfile
from abc import ABC, abstractmethod
from pathlib import Path


class Boca(ABC):
    """Contrato: toda boca precisa falar um texto."""

    @abstractmethod
    def falar(self, texto: str) -> None:
        """Escreve na tela e, se houver áudio, fala em voz alta."""


class BocaEspeak(Boca):
    """Voz offline via espeak-ng: timbre de terminal de nave."""

    def __init__(self):
        self.__disponivel = shutil.which("espeak-ng") is not None
        if not self.__disponivel:
            print("(aviso: espeak-ng não instalado — rodando sem som)")

    def falar(self, texto: str) -> None:
        print(f"\nOrion: {texto}")
        if self.__disponivel:
            subprocess.run(
                ["espeak-ng", "-v", "pt-br", "-s", "150", texto],
                check=False,
            )


class BocaGoogle(Boca):
    """Voz natural online: o Google gera o áudio, o mpv toca."""

    def __init__(self):
        self.__disponivel = shutil.which("mpv") is not None
        if not self.__disponivel:
            print("(aviso: mpv não instalado — voz natural desligada)")

    def falar(self, texto: str) -> None:
        print(f"\nOrion: {texto}")
        if not self.__disponivel:
            return
        try:
            from gtts import gTTS

            with tempfile.TemporaryDirectory() as pasta:
                arquivo = Path(pasta) / "fala.mp3"
                gTTS(text=texto, lang="pt").save(str(arquivo))
                subprocess.run(
                    ["mpv", "--no-video", "--really-quiet", str(arquivo)],
                    check=False,
                )
        except Exception:
            print("(sem internet pra voz natural — falando por escrito)")


class BocaSilenciosa(Boca):
    """Plano B definitivo: apenas escreve na tela."""

    def falar(self, texto: str) -> None:
        print(f"\nOrion: {texto}")


def criar_boca(preferencia: str) -> Boca:
    """Fábrica: escolhe a melhor boca disponível no sistema.

    A preferência é uma INTENÇÃO; a disponibilidade é a REALIDADE.
    A fábrica devolve a melhor combinação das duas.
    """
    if preferencia == "google" and shutil.which("mpv"):
        return BocaGoogle()
    if preferencia != "silenciosa" and shutil.which("espeak-ng"):
        return BocaEspeak()
    return BocaSilenciosa()
