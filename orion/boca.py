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
            proc = subprocess.Popen(
                ["espeak-ng", "-v", cfg["voice"], "-p", str(cfg["pitch"]), "-s", str(cfg["speed"]), texto],
            )
            with self.__lock:
                self.__processo = proc
            proc.wait()
            with self.__lock:
                if self.__processo is proc:
                    self.__processo = None

    def parar(self) -> None:
        with self.__lock:
            proc = self.__processo
            self.__processo = None
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=0.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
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
                proc = subprocess.Popen(
                    ["mpv", "--no-video", "--really-quiet", str(arquivo)],
                )
                with self.__lock:
                    self.__processo = proc
                proc.wait()
                with self.__lock:
                    if self.__processo is proc:
                        self.__processo = None
        except Exception:
            print("(sem internet pra voz natural -- falando por escrito)")

    def parar(self) -> None:
        with self.__lock:
            proc = self.__processo
            self.__processo = None
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=0.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            print("(fala interrompida)")


class BocaSilenciosa(Boca):
    """Plano B definitivo: apenas escreve na tela."""

    def falar(self, texto: str) -> None:
        print(f"\nOrion: {texto}")



class BocaEdge(Boca):
    """Voz natural online via Edge TTS (Microsoft Azure).

    Soa como as vozes usadas em vídeos de IA do YouTube. Requer
    internet e o pacote edge-tts (pip install edge-tts).
    """

    VOZES = {
        "edge-antonio": "pt-BR-AntonioNeural",
        "edge-francisca": "pt-BR-FranciscaNeural",
        "edge-thalita": "pt-BR-ThalitaMultilingualNeural",
    }

    def __init__(self, voz: str = "pt-BR-AntonioNeural"):
        self.__voz = voz
        self.__edge_bin = shutil.which("edge-tts") or ".venv/bin/edge-tts"
        self.__disponivel = shutil.which("mpv") is not None and Path(self.__edge_bin).exists()
        if not self.__disponivel:
            print("(aviso: Edge TTS indisponível -- instale edge-tts e mpv)")
        self.__processo = None
        self.__lock = threading.Lock()

    def falar(self, texto: str) -> None:
        print(f"\nOrion [Edge {self.__voz}]: {texto}")
        if not self.__disponivel:
            return
        try:
            with tempfile.TemporaryDirectory() as pasta:
                arquivo = Path(pasta) / "fala.mp3"
                subprocess.run(
                    [self.__edge_bin, "--voice", self.__voz, "--text", texto, "--write-media", str(arquivo)],
                    check=True, capture_output=True,
                )
                with self.__lock:
                    self.__processo = subprocess.Popen(
                        ["mpv", "--no-video", "--really-quiet", str(arquivo)],
                    )
                    self.__processo.wait()
                    self.__processo = None
        except Exception:
            print("(falha no Edge TTS -- sem áudio)")

    def parar(self) -> None:
        with self.__lock:
            proc = self.__processo
            self.__processo = None
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=0.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass


class BocaPiper(Boca):
    """Voz neural offline via Piper TTS.

    Requer o binário piper e um modelo .onnx em vozes/piper/.
    """

    def __init__(self, modelo: str):
        self.__modelo = modelo
        self.__disponivel = (
            (shutil.which("piper") is not None or Path(".venv/bin/piper").exists())
            and (shutil.which("mpv") is not None or shutil.which("aplay") is not None)
            and Path(modelo).exists()
        )
        if not self.__disponivel:
            print(f"(aviso: Piper indisponível -- modelo {modelo} ou player ausente)")
        self.__processo = None
        self.__lock = threading.Lock()

    def falar(self, texto: str) -> None:
        print(f"\nOrion [Piper]: {texto}")
        if not self.__disponivel:
            return
        player = "mpv" if shutil.which("mpv") else "aplay"
        piper_bin = shutil.which("piper") or ".venv/bin/piper"
        try:
            with tempfile.TemporaryDirectory() as pasta:
                arquivo = Path(pasta) / "fala.wav"
                subprocess.run(
                    [piper_bin, "-m", self.__modelo, "-f", str(arquivo)],
                    input=texto.encode("utf-8"),
                    check=True, capture_output=True,
                )
                cmd = (["mpv", "--no-video", "--really-quiet", str(arquivo)]
                       if player == "mpv" else ["aplay", "-q", str(arquivo)])
                with self.__lock:
                    self.__processo = subprocess.Popen(cmd)
                    self.__processo.wait()
                    self.__processo = None
        except Exception:
            print("(falha no Piper TTS -- sem áudio)")

    def parar(self) -> None:
        with self.__lock:
            proc = self.__processo
            self.__processo = None
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=0.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass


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

    # Edge TTS (Microsoft) - vozes naturais online
    if pref.startswith("edge"):
        voz = BocaEdge.VOZES.get(pref, "pt-BR-AntonioNeural")
        if pref in BocaEdge.VOZES:
            voz = BocaEdge.VOZES[pref]
        return BocaEdge(voz)

    # Piper TTS (neural offline)
    if pref.startswith("piper"):
        raiz = Path(__file__).resolve().parent.parent
        modelo = raiz / "vozes" / "piper" / "pt_BR-faber-medium.onnx"
        return BocaPiper(str(modelo))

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

    # Edge TTS
    edge_bin = shutil.which("edge-tts") or ".venv/bin/edge-tts"
    if Path(edge_bin).exists() and shutil.which("mpv"):
        vozes["edge"] = {}
        for key, voice in BocaEdge.VOZES.items():
            vozes["edge"][key] = f"Edge TTS - {voice}"

    # Piper TTS
    raiz = Path(__file__).resolve().parent.parent
    modelo_piper = raiz / "vozes" / "piper" / "pt_BR-faber-medium.onnx"
    if modelo_piper.exists() and (shutil.which("mpv") or shutil.which("aplay")):
        vozes["piper"] = {}
        vozes["piper"]["piper"] = "Piper TTS - pt_BR faber (offline)"

    vozes["silenciosa"] = "Silenciosa (apenas texto)"
    return vozes