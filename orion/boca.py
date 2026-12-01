"""Boca do Orion: transforma texto em voz.

Toda boca fala do seu jeito — o Orion não sabe qual está usando.
Isso é polimorfismo: uma mensagem ("falar"), muitas implementações.

Vozes disponíveis (decisão de 30/11, a pedido do dono):
- Edge TTS: voz neural da Microsoft, natural. É a padrão.
- Piper: voz neural offline, para quando não houver internet.
- Silenciosa: só escreve na tela.

As vozes robóticas foram removidas: o espeak-ng (timbre de terminal)
e o Google TTS (gTTS), que era o que aparecia como "Google BR".
"""
import shutil
import subprocess
import tempfile
import threading
from abc import ABC, abstractmethod
from pathlib import Path

# Raiz do projeto: os binários do .venv são achados por caminho absoluto,
# então a voz funciona mesmo rodando o Orion de outra pasta.
RAIZ = Path(__file__).resolve().parent.parent
PASTA_VOZES = RAIZ / "vozes" / "piper"
MODELO_PIPER = PASTA_VOZES / "pt_BR-faber-medium.onnx"


def _binario(nome: str) -> str | None:
    """Acha um executável no sistema ou no .venv do projeto."""
    achado = shutil.which(nome)
    if achado:
        return achado
    no_venv = RAIZ / ".venv" / "bin" / nome
    return str(no_venv) if no_venv.exists() else None


class Boca(ABC):
    """Contrato: toda boca precisa falar um texto."""

    @abstractmethod
    def falar(self, texto: str) -> None:
        """Escreve na tela e, se houver áudio, fala em voz alta."""

    def parar(self) -> None:
        """Interrompe a fala atual, se houver."""


class BocaEdge(Boca):
    """Voz neural online da Microsoft (Edge TTS).

    Soa como as vozes de vídeo de IA. Precisa de internet e do pacote
    edge-tts; o áudio é tocado pelo mpv.
    """

    VOZES = {
        "edge-antonio": "pt-BR-AntonioNeural",
        "edge-francisca": "pt-BR-FranciscaNeural",
        "edge-thalita": "pt-BR-ThalitaMultilingualNeural",
    }

    def __init__(self, voz: str = "pt-BR-AntonioNeural"):
        self.__voz = voz
        self.__edge_bin = _binario("edge-tts")
        self.__disponivel = self.__edge_bin is not None and _binario("mpv") is not None
        if not self.__disponivel:
            print("(aviso: Edge TTS indisponível — precisa de edge-tts e mpv)")
        self.__processo = None
        self.__lock = threading.Lock()

    @property
    def disponivel(self) -> bool:
        return self.__disponivel

    def falar(self, texto: str) -> None:
        print(f"\nOrion [Edge {self.__voz}]: {texto}")
        if not self.__disponivel:
            return
        try:
            with tempfile.TemporaryDirectory() as pasta:
                arquivo = Path(pasta) / "fala.mp3"
                subprocess.run(
                    [self.__edge_bin, "--voice", self.__voz,
                     "--text", texto, "--write-media", str(arquivo)],
                    check=True, capture_output=True, timeout=20,
                )
                proc = subprocess.Popen(["mpv", "--no-video", "--really-quiet", str(arquivo)])
                with self.__lock:
                    self.__processo = proc
                # O wait fica FORA do lock: se ficasse dentro, o botão
                # STOP (parar) esperaria a fala inteira para conseguir
                # interromper — ou seja, nunca interromperia.
                proc.wait()
                with self.__lock:
                    if self.__processo is proc:
                        self.__processo = None
        except Exception:
            print("(falha no Edge TTS — sem áudio)")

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


class BocaPiper(Boca):
    """Voz neural OFFLINE (Piper): funciona sem internet.

    Precisa do binário piper e de um modelo .onnx em vozes/piper/.
    É o plano B da demo: se a rede cair, o Orion continua falando.
    """

    def __init__(self, modelo: Path = MODELO_PIPER):
        self.__modelo = str(modelo)
        self.__piper_bin = _binario("piper")
        self.__player = _binario("mpv") or _binario("aplay")
        self.__disponivel = (
            self.__piper_bin is not None
            and self.__player is not None
            and Path(self.__modelo).exists()
        )
        if not self.__disponivel:
            print(f"(aviso: Piper indisponível — modelo ou player ausente)")
        self.__processo = None
        self.__lock = threading.Lock()

    @property
    def disponivel(self) -> bool:
        return self.__disponivel

    def falar(self, texto: str) -> None:
        print(f"\nOrion [Piper]: {texto}")
        if not self.__disponivel:
            return
        try:
            with tempfile.TemporaryDirectory() as pasta:
                arquivo = Path(pasta) / "fala.wav"
                subprocess.run(
                    [self.__piper_bin, "-m", self.__modelo, "-f", str(arquivo)],
                    input=texto.encode("utf-8"), check=True,
                    capture_output=True, timeout=20,
                )
                comando = (
                    [self.__player, "--no-video", "--really-quiet", str(arquivo)]
                    if Path(self.__player).name == "mpv"
                    else [self.__player, "-q", str(arquivo)]
                )
                proc = subprocess.Popen(comando)
                with self.__lock:
                    self.__processo = proc
                proc.wait()
                with self.__lock:
                    if self.__processo is proc:
                        self.__processo = None
        except Exception:
            print("(falha no Piper TTS — sem áudio)")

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


class BocaSilenciosa(Boca):
    """Plano B definitivo: apenas escreve na tela."""

    def falar(self, texto: str) -> None:
        print(f"\nOrion: {texto}")


def criar_boca(preferencia: str) -> Boca:
    """Fábrica: devolve a boca pedida, ou a melhor que existir.

    A preferência é uma INTENÇÃO; a disponibilidade é a REALIDADE —
    a fábrica devolve a melhor combinação das duas.
    """
    pref = preferencia.lower().strip()

    if pref == "silenciosa":
        return BocaSilenciosa()

    if pref.startswith("piper"):
        boca = BocaPiper()
        if boca.disponivel:
            return boca
        print("(Piper indisponível — tentando Edge TTS)")

    if pref.startswith("edge") or pref in ("", "auto"):
        voz = BocaEdge.VOZES.get(pref, "pt-BR-AntonioNeural")
        boca = BocaEdge(voz)
        if boca.disponivel:
            return boca
        print("(Edge TTS indisponível — tentando Piper offline)")

    # Plano B: voz neural offline. Se nem ela existir, só texto.
    piper = BocaPiper()
    if piper.disponivel:
        return piper
    return BocaSilenciosa()


def listar_vozes_disponiveis() -> dict:
    """Vozes que REALMENTE podem ser usadas nesta máquina."""
    vozes: dict = {}

    edge = BocaEdge()
    if edge.disponivel:
        vozes["edge"] = {
            chave: f"Edge TTS — {nome}" for chave, nome in BocaEdge.VOZES.items()
        }

    if BocaPiper().disponivel:
        vozes["piper"] = {"piper": "Piper TTS — pt_BR faber (offline)"}

    vozes["silenciosa"] = "Silenciosa (apenas texto)"
    return vozes
