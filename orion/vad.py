"""VAD (Voice Activity Detection): decide quando alguém está FALANDO.

O VAD é o porteiro do microfone: sem ele, o Orion tentaria transcrever
silêncio e barulho o tempo todo. Três backends, todos com a mesma
interface (`is_speech`), e uma fábrica que escolhe o melhor disponível:

- SimpleRMSVAD: energia do som (RMS), calibrada no ruído do ambiente.
  Zero dependências — é o padrão.
- WebRTCVAD: detector espectral do Google, leve e rápido.
- SileroVAD: rede neural (torch), a mais precisa em ambiente barulhento.

Trocar sem editar código: `python main.py --vad webrtc`.
"""
import math
import struct
import threading
from abc import ABC, abstractmethod
from typing import Optional


class VADBackend(ABC):
    """Interface comum: cada backend decide do seu jeito."""

    @abstractmethod
    def is_speech(self, audio_frame: bytes, sample_rate: int) -> bool:
        """Retorna True se o frame contém fala."""

    @abstractmethod
    def reset(self) -> None:
        """Zera o estado interno (chamado entre frases)."""


def _rms(audio_frame: bytes) -> float:
    """Energia média do frame (o "quão alto" o som está).

    Medido em 30/11 com o microfone deste notebook: silêncio ~760,
    fala normal ~2700 e picos ~13000, com o Capture em 50%.
    """
    if len(audio_frame) < 2:
        return 0.0
    valores = struct.unpack(f"<{len(audio_frame) // 2}h", audio_frame)
    return math.sqrt(sum(v * v for v in valores) / len(valores)) if valores else 0.0


class SimpleRMSVAD(VADBackend):
    """VAD por energia, calibrado no ruído do lugar onde o Orion está.

    Por que calibrar: um limiar fixo erra sempre — microfone baixo nunca
    dispara e microfone alto dispara com a ventoinha. Nos primeiros
    ~0,6s (30 frames) o detector mede o silêncio da sala e passa a
    considerar "fala" só o que for 3x mais alto que esse ruído.
    """

    def __init__(self, fator_ruido: float = 3.0, piso: float = 250.0,
                 teto: float = 8000.0):
        self.fator_ruido = fator_ruido
        self.piso = piso
        self.teto = teto
        self.threshold = piso
        self.nivel_ruido = 0.0
        self._calibrado = False
        self._calib_frames = 0
        self._calib_soma = 0.0

    def is_speech(self, audio_frame: bytes, sample_rate: int) -> bool:
        rms = _rms(audio_frame)

        if not self._calibrado:
            self._calib_soma += rms
            self._calib_frames += 1
            if self._calib_frames >= 30:
                self.nivel_ruido = self._calib_soma / self._calib_frames
                self.threshold = max(
                    self.piso, min(self.teto, self.nivel_ruido * self.fator_ruido)
                )
                self._calibrado = True
            return False

        return rms > self.threshold

    def reset(self) -> None:
        # A calibração do ambiente vale para a sessão inteira: não se
        # refaz a cada frase (senão o Orion "esqueceria" o ruído da sala).
        pass


class WebRTCVAD(VADBackend):
    """VAD espectral do WebRTC (o mesmo do Google Meet)."""

    def __init__(self, aggressiveness: int = 1):
        """aggressiveness: 0 (permissivo) a 3 (só fala clara)."""
        self._vad = None
        self._aggressiveness = aggressiveness
        self._init_vad()

    def _init_vad(self) -> bool:
        try:
            import webrtcvad
            self._vad = webrtcvad.Vad(self._aggressiveness)
            return True
        except ImportError:
            print("(webrtcvad não instalado — pip install webrtcvad-wheels)")
            return False

    def is_speech(self, audio_frame: bytes, sample_rate: int) -> bool:
        if self._vad is None:
            return False
        # O WebRTC só aceita frames de 10, 20 ou 30ms.
        if len(audio_frame) != (sample_rate // 50) * 2:
            return False
        try:
            return self._vad.is_speech(audio_frame, sample_rate)
        except Exception:
            return False

    def reset(self) -> None:
        pass


class SileroVAD(VADBackend):
    """VAD neural do Silero (preciso em ambiente barulhento, usa torch).

    Detalhe que quebrava antes: o modelo exige blocos de EXATAMENTE 512
    amostras (32ms a 16kHz), mas o pipeline entrega frames de 320
    (20ms). Aqui os frames são acumulados até fechar 512.
    """

    BLOCO = 512  # amostras exigidas pelo modelo

    def __init__(self, threshold: float = 0.5):
        self._model = None
        self._threshold = threshold
        self._buffer = bytearray()
        self._init_model()

    def _init_model(self) -> bool:
        try:
            import torch
            self._torch = torch
            self._model, _ = torch.hub.load(
                repo_or_dir="snakers4/silero-vad",
                model="silero_vad",
                force_reload=False,
                trust_repo=True,
            )
            return True
        except Exception as e:
            print(f"(silero-vad não disponível: {e})")
            return False

    def is_speech(self, audio_frame: bytes, sample_rate: int) -> bool:
        if self._model is None:
            return False

        import numpy as np

        self._buffer.extend(audio_frame)
        bytes_do_bloco = self.BLOCO * 2  # int16 = 2 bytes por amostra
        falou = False
        while len(self._buffer) >= bytes_do_bloco:
            bloco = bytes(self._buffer[:bytes_do_bloco])
            del self._buffer[:bytes_do_bloco]
            audio = np.frombuffer(bloco, dtype=np.int16).astype(np.float32) / 32768.0
            try:
                prob = self._model(self._torch.from_numpy(audio), sample_rate).item()
            except Exception:
                continue
            if prob > self._threshold:
                falou = True
        return falou

    def reset(self) -> None:
        self._buffer.clear()
        if self._model is not None:
            try:
                self._model.reset_states()
            except Exception:
                pass


def criar_vad(preferencia: str = "auto") -> VADBackend:
    """Fábrica: devolve o detector pedido (ou o melhor disponível).

    Ordem do 'auto' (medida neste notebook em 30/11): WebRTC com
    agressividade 2 → Silero → RMS calibrado. O WebRTC acertou 78% dos
    frames de fala contra 9% de silêncio; o RMS, que depende do volume
    absoluto do microfone, errava porque o nível do microfone varia
    muito entre máquinas. O RMS fica como último recurso (zero
    dependências).
    """
    pref = preferencia.lower().strip()

    if pref in ("simple", "rms"):
        return SimpleRMSVAD()
    if pref in ("webrtc", "webrtcvad"):
        vad = WebRTCVAD()
        if vad._vad is not None:
            return vad
        print("(WebRTC VAD indisponível — usando RMS calibrado)")
    elif pref == "silero":
        vad = SileroVAD()
        if vad._model is not None:
            return vad
        print("(Silero VAD indisponível — usando RMS calibrado)")
    elif pref not in ("auto", ""):
        print(f"(VAD '{preferencia}' não existe — usando o automático)")

    # auto
    # Agressividade 1: menos corte de fala. Na apresentação vale mais
    # reconhecer a frase do que evitar um falso disparo ocasional.
    vad = WebRTCVAD(aggressiveness=1)
    if vad._vad is not None:
        return vad
    vad = SileroVAD()
    if vad._model is not None:
        return vad
    return SimpleRMSVAD()


class VADWrapper:
    """Transforma frames soltos em FRASES: silêncio → fala → silêncio.

    É uma máquina de dois estados. Enquanto há fala, os frames vão para
    um buffer; quando o silêncio dura `grace_frames`, a frase inteira é
    devolvida de uma vez para o STT transcrever. Segmentos curtos demais
    (`min_frames`) são descartados — é o que impede uma tosse de virar
    comando.
    """

    def __init__(self, backend: VADBackend, sample_rate: int = 16000,
                 frame_ms: int = 20, grace_frames: int = 50, min_frames: int = 8):
        self.backend = backend
        self.sample_rate = sample_rate
        self.frame_size = sample_rate * frame_ms // 1000
        self.bytes_per_frame = self.frame_size * 2
        self.grace_frames = grace_frames
        self.min_frames = min_frames
        self._threshold_factor = 1.0
        self._state = "silencio"
        self._silence_count = 0
        self._speech_buffer: list[bytes] = []
        self._lock = threading.Lock()

    def set_threshold_factor(self, factor: float) -> None:
        """1.0 = normal, < 1.0 = mais sensível (usado no barge-in)."""
        with self._lock:
            self._threshold_factor = max(0.1, min(2.0, factor))

    def _is_speech_with_factor(self, audio_frame: bytes) -> bool:
        """Pergunta ao backend, com a opção de ficar mais sensível.

        Alguns backends (WebRTC/Silero) ignoram o fator — nesses casos a
        sensibilidade vem do próprio backend. No RMS, o fator baixa o
        limiar de energia.
        """
        if self._threshold_factor != 1.0 and isinstance(self.backend, SimpleRMSVAD):
            limite = self.backend.threshold * self._threshold_factor
            return _rms(audio_frame) > limite
        return self.backend.is_speech(audio_frame, self.sample_rate)

    def process_frame(self, audio_frame: bytes) -> Optional[bytes]:
        """Devolve a frase completa quando ela termina; None no resto."""
        if len(audio_frame) != self.bytes_per_frame:
            return None

        is_speech = self._is_speech_with_factor(audio_frame)

        with self._lock:
            if self._state == "silencio":
                if is_speech:
                    self._state = "fala"
                    self._speech_buffer = [audio_frame]
                    self._silence_count = 0
            else:  # "fala"
                self._speech_buffer.append(audio_frame)
                if is_speech:
                    self._silence_count = 0
                else:
                    self._silence_count += 1
                    if self._silence_count >= self.grace_frames:
                        frase = b"".join(self._speech_buffer)
                        longa_o_bastante = len(self._speech_buffer) >= self.min_frames
                        self._state = "silencio"
                        self._silence_count = 0
                        self._speech_buffer = []
                        self.backend.reset()
                        return frase if longa_o_bastante else None
        return None

    def reset(self) -> None:
        with self._lock:
            self._state = "silencio"
            self._silence_count = 0
            self._speech_buffer = []
            self.backend.reset()
