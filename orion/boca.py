"""Boca do Orion: transforma texto em voz.

Toda boca fala do seu jeito -- o Orion nao sabe qual esta usando.
E o polimorfismo: uma mensagem ("falar"), muitos comportamentos.
"""
import shutil
import subprocess
import tempfile
import threading
from abc import ABC, abstractmethod
from pathlib import Path


class Boca(ABC):
    """Contrato: toda boca precisa falar um texto."""

    @abstractmethod
    def falar(self, texto: str) -> None:
        """Escreve na tela e, se houver audio, fala em voz alta."""

    def parar(self) -> None:
        """Interrompe a fala atual, se houver."""
        pass


class BocaEspeak(Boca):
    """Voz offline via espeak-ng: timbre de terminal de nave.

    Suporta multiplas vozes masculinas em portugues:
    - pt-br: Portugues do Brasil (masculino, padrao)
    - pt: Portugues de Portugal (masculino)
    Variantes via pitch/speed: grave, medio, agudo, rapido, lento
    """

    # Vozes masculinas disponiveis (pt-BR e pt-PT)
    VOZES_DISPONIVEIS = {
        "pt-br": "Portugues Brasil (padrao)",
        "pt": "Portugal (masculino)",
    }

    # Variantes de pitch/speed para criar "personagens" diferentes
    VARIANTES = {
        "padrao":     {"voice": "pt-br", "pitch": 50, "speed": 150},
        "grave":      {"voice": "pt-br", "pitch": 30, "speed": 140},
        "muito_grave": {"voice": "pt-br", "pitch": 20, "speed": 130},
        "rapido":     {"voice": "pt-br", "pitch": 50, "speed": 180},
        "lento":      {"voice": "pt-br", "pitch": 50, "speed": 120},
        "portugal":   {"voice": "pt",    "pitch": 50, "speed": 150},
        "portugal_grave": {"voice": "pt", "pitch": 30, "speed": 140},
    }

    def __init__(self, variante: str = "padrao"):
        self.__disponivel = shutil.which("espeak-ng") is not None
        if not self.__disponivel:
            print("(aviso: espeak-ng nao instalado -- rodando sem som)")
        self.__variante = variante if variante in self.VARIANTES else "padrao"
        self.__config = self.VARIANTES[self.__variante]
        self.__processo = None
        self.__lock = threading.Lock()

    @property
    def variante(self) -> str:
        return self.__variante

    @property
    def variantes_disponiveis(self) -> list[str]:
        return list(self.VARIANTES.keys())

    def falar(self, texto: str) -> None:
        print(f"\nOrion [{self.__variante}]: {texto}")
        if self.__disponivel:
            cfg = self.__config
            with self.__lock:
                self.__processo = subprocess.Popen(
                    ["espeak-ng", "-v", cfg["voice"], "-p", str(cfg["pitch"]), "-s", str(cfg["speed"]), texto],
                )
                self.__processo.wait()
                self.__processo = None

    def parar(self) -> None:
        with self.__lock:
            if self.__processo is not None:
                try:
                    self.__processo.terminate()
                    self.__processo.wait(timeout=0.5)
                except Exception:
                    try:
                        self.__processo.kill()
                    except Exception:
                        pass
                self.__processo = None
                print("(fala interrompida)")


class BocaGoogle(Boca):
    """Voz natural online: o Google gera o audio, o mpv toca.

    gTTS nao permite escolher voz masculina/feminina diretamente,
    mas podemos usar lang='pt' (Brasil) ou lang='pt-pt' (Portugal).
    """

    def __init__(self, regiao: str = "br"):
        self.__disponivel = shutil.which("mpv") is not None
        if not self.__disponivel:
            print("(aviso: mpv nao instalado -- voz natural desligada)")
        self.__regiao = regiao  # "br" ou "pt"
        self.__lang = "pt" if regiao == "br" else "pt-pt"
        self.__processo = None
        self.__lock = threading.Lock()

    @property
    def regiao(self) -> str:
        return self.__regiao

    def falar(self, texto: str) -> None:
        print(f"\nOrion [Google {self.__regiao.upper()}]: {texto}")
        if not self.__disponivel:
            return
        try:
            from gtts import gTTS

            with tempfile.TemporaryDirectory() as pasta:
                arquivo = Path(pasta) / "fala.mp3"
                gTTS(text=texto, lang=self.__lang).save(str(arquivo))
                with self.__lock:
                    self.__processo = subprocess.Popen(
                        ["mpv", "--no-video", "--really-quiet", str(arquivo)],
                    )
                    self.__processo.wait()
                    self.__processo = None
        except Exception:
            print("(sem internet pra voz natural -- falando por escrito)")

    def parar(self) -> None:
        with self.__lock:
            if self.__processo is not None:
                try:
                    self.__processo.terminate()
                    self.__processo.wait(timeout=0.5)
                except Exception:
                    try:
                        self.__processo.kill()
                    except Exception:
                        pass
                self.__processo = None
                print("(fala interrompida)")


class BocaSilenciosa(Boca):
    """Plano B definitivo: apenas escreve na tela."""

    def falar(self, texto: str) -> None:
        print(f"\nOrion: {texto}")


def criar_boca(preferencia: str) -> Boca:
    """Fabrica: escolhe a melhor boca disponivel no sistema.

    Formatos aceitos:
    - "google" / "google-br" / "google-pt" -> Google TTS
    - "espeak" / "pt-br" / "pt" -> espeak-ng padrao
    - "grave" / "muito_grave" / "rapido" / "lento" / "portugal" / "portugal_grave" -> espeak variantes
    - "silenciosa" -> sem audio

    A preferencia e uma INTENCAO; a disponibilidade e a REALIDADE.
    A fabrica devolve a melhor combinacao das duas.
    """
    pref = preferencia.lower().strip()

    # Silenciosa (sem audio) - sempre disponivel
    if pref == "silenciosa":
        return BocaSilenciosa()

    # Google TTS variants
    if pref.startswith("google"):
        if shutil.which("mpv"):
            regiao = "pt" if pref.endswith("pt") else "br"
            return BocaGoogle(regiao)
        # fallback para espeak
        print("(Google TTS indisponivel -- caindo para espeak-ng)")

    # espeak-ng variants (male voices)
    if pref in BocaEspeak.VARIANTES:
        if shutil.which("espeak-ng"):
            return BocaEspeak(pref)
        print("(espeak-ng indisponivel)")

    # Aliases para vozes espeak
    aliases = {
        "pt-br": "padrao",
        "pt": "portugal",
        "brasil": "padrao",
        "brazil": "padrao",
        "masculino": "padrao",
        "male": "padrao",
    }
    if pref in aliases and shutil.which("espeak-ng"):
        return BocaEspeak(aliases[pref])

    # Default: espeak padrao se disponivel
    if shutil.which("espeak-ng"):
        return BocaEspeak("padrao")

    return BocaSilenciosa()


def listar_vozes_disponiveis() -> dict:
    """Retorna dicionario com todas as vozes disponiveis no sistema."""
    vozes = {"google": {}, "espeak": {}, "silenciosa": "Sem audio (apenas texto)"}

    if shutil.which("mpv"):
        vozes["google"]["google-br"] = "Google TTS - Portugues Brasil"
        vozes["google"]["google-pt"] = "Google TTS - Portugues Portugal"

    if shutil.which("espeak-ng"):
        for key, desc in BocaEspeak.VARIANTES.items():
            cfg = BocaEspeak.VARIANTES[key]
            vozes["espeak"][key] = f"espeak-ng {cfg['voice'].upper()} pitch={cfg['pitch']} speed={cfg['speed']}"

    vozes["silenciosa"] = "Silenciosa (apenas texto)"
    return vozes