"""VAD (Voice Activity Detection) melhorado para o Orion.

Suporta múltiplos backends:
- webrtcvad: Leve, rápido, bom para tempo real
- silero-vad: ML-based, mais preciso, requer torch
- simple_rms: Fallback baseado em energia (atual)
"""
import os
import threading
from abc import ABC, abstractmethod
from typing import Optional, Callable


class VADBackend(ABC):
    """Interface para backends de VAD."""

    @abstractmethod
    def is_speech(self, audio_frame: bytes, sample_rate: int) -> bool:
        """Retorna True se o frame contém fala."""
        pass

    @abstractmethod
    def reset(self) -> None:
        """Reseta estado interno (útil entre frases)."""
        pass


class SimpleRMSVAD(VADBackend):
    """VAD baseado em RMS simples (fallback atual)."""

    def __init__(self, threshold: float = 1500.0):
        self.threshold = threshold
        self._noise_floor = 0.0
        self._calibrated = False
        self._calib_frames = 0
        self._calib_sum = 0.0

    def is_speech(self, audio_frame: bytes, sample_rate: int) -> bool:
        import struct
        import math

        if len(audio_frame) < 2:
            return False

        # Calcula RMS
        vals = struct.unpack(f"<{len(audio_frame) // 2}h", audio_frame)
        rms = math.sqrt(sum(v * v for v in vals) / len(vals)) if vals else 0.0

        # Calibração inicial
        if not self._calibrated:
            self._calib_sum += rms
            self._calib_frames += 1
            if self._calib_frames >= 30:
                self._noise_floor = self._calib_sum / self._calib_frames
                # Limita o limiar para não explodir se houver fala no período
                # de calibração (ambiente ruidoso / usuário falando cedo).
                self.threshold = max(1500.0, min(6000.0, self._noise_floor * 2))
                self._calibrated = True
            return False

        return rms > self.threshold

    def reset(self) -> None:
        pass


class WebRTCVAD(VADBackend):
    """VAD usando webrtcvad (Google WebRTC).

    Instalação: pip install webrtcvad-wheels
    """

    def __init__(self, aggressiveness: int = 0):
        """
        aggressiveness: 0 (menos agressivo) a 3 (mais agressivo)
        """
        self._vad = None
        self._aggressiveness = aggressiveness
        self._init_vad()

    def _init_vad(self) -> bool:
        try:
            import webrtcvad
            self._vad = webrtcvad.Vad(self._aggressiveness)
            return True
        except ImportError:
            print("(webrtcvad não instalado - pip install webrtcvad-wheels)")
            return False

    def is_speech(self, audio_frame: bytes, sample_rate: int) -> bool:
        if self._vad is None:
            return False

        # webrtcvad exige frame de 10, 20 ou 30ms
        # 16kHz * 20ms = 320 samples = 640 bytes
        frame_size = sample_rate // 50  # 20ms
        if len(audio_frame) != frame_size * 2:  # 16-bit = 2 bytes
            # Resample ou pad se necessário
            return False

        try:
            return self._vad.is_speech(audio_frame, sample_rate)
        except Exception:
            return False

    def reset(self) -> None:
        pass


class SileroVAD(VADBackend):
    """VAD usando Silero (modelo ML da NVIDIA/Snakers4).

    Mais preciso que WebRTC, especialmente em ruído.
    Instalação: pip install silero-vad torch torchaudio
    """

    def __init__(self, threshold: float = 0.5):
        self._model = None
        self._utils = None
        self._threshold = threshold
        self._init_model()

    def _init_model(self) -> bool:
        try:
            import torch
            # Carrega modelo do torch hub (cache local após primeira vez)
            model, utils = torch.hub.load(
                repo_or_dir='snakers4/silero-vad',
                model='silero_vad',
                force_reload=False,
                trust_repo=True
            )
            self._model = model
            self._utils = utils
            return True
        except Exception as e:
            print(f"(silero-vad não disponível: {e})")
            return False

    def is_speech(self, audio_frame: bytes, sample_rate: int) -> bool:
        if self._model is None:
            return False

        try:
            import torch
            import numpy as np

            # Converte bytes para tensor float32 [-1, 1]
            audio_np = np.frombuffer(audio_frame, dtype=np.int16).astype(np.float32) / 32768.0
            audio_tensor = torch.from_numpy(audio_np)

            # Silero espera sample rate 16kHz ou 8kHz
            if sample_rate != 16000:
                # TODO: resample se necessário
                pass

            speech_prob = self._model(audio_tensor, sample_rate).item()
            return speech_prob > self._threshold
        except Exception:
            return False

    def reset(self) -> None:
        pass


def criar_vad(preferencia: str = "auto") -> VADBackend:
    """Fábrica: escolhe o melhor VAD disponível.

    Preferências:
    - 'webrtc' / 'webrtcvad' → WebRTC VAD
    - 'silero' → Silero VAD (ML)
    - 'simple' / 'rms' → RMS simples
    - 'auto' → tenta na ordem: webrtc -> silero -> simple
    """
    pref = preferencia.lower().strip()

    if pref == "webrtc" or pref == "webrtcvad":
        vad = WebRTCVAD()
        if vad._vad is not None:
            return vad
        print("(WebRTC VAD falhou, tentando próximo)")

    if pref == "silero":
        vad = SileroVAD()
        if vad._model is not None:
            return vad
        print("(Silero VAD falhou, tentando próximo)")

    if pref == "simple" or pref == "rms":
        return SimpleRMSVAD()

    # Auto: prefere RMS simples (mais robusto neste ambiente) e depois WebRTC
    for cls in (SimpleRMSVAD, WebRTCVAD, SileroVAD):
        try:
            vad = cls()
            if hasattr(vad, '_vad') and vad._vad is not None:
                return vad
            if hasattr(vad, '_model') and vad._model is not None:
                return vad
            if cls == SimpleRMSVAD:
                return vad
        except Exception:
            continue

    return SimpleRMSVAD()


# ═══════════════════════════════════════════════════════════════
# VAD Wrapper para integração com Ouvidos
# ═══════════════════════════════════════════════════════════════

class VADWrapper:
    """Wrapper que usa VADBackend para detectar segmentos de fala.

    Mantém estado de máquina: SILÊNCIO -> FALA -> SILÊNCIO (fim da frase)
    
    Suporta ajuste dinâmico de threshold para barge-in (interrupção de fala).
    """

    def __init__(self, backend: VADBackend, sample_rate: int = 16000,
                 frame_ms: int = 20, grace_frames: int = 15, min_frames: int = 15):
        self.backend = backend
        self.sample_rate = sample_rate
        self.frame_size = sample_rate * frame_ms // 1000  # samples per frame
        self.bytes_per_frame = self.frame_size * 2  # 16-bit

        self.grace_frames = grace_frames  # frames de silêncio para fechar frase
        self.min_frames = min_frames  # mínimo de frames para considerar fala
        self._threshold_factor = 1.0  # Fator multiplicativo do threshold (1.0 = normal)
        self._state = "silencio"  # silencio | fala
        self._silence_count = 0
        self._speech_buffer: list[bytes] = []
        self._lock = threading.Lock()

    def set_threshold_factor(self, factor: float) -> None:
        """Ajusta fator de sensibilidade do VAD.
        
        Args:
            factor: 1.0 = normal, < 1.0 = mais sensível (para barge-in)
        """
        with self._lock:
            self._threshold_factor = max(0.1, min(2.0, factor))

    def _is_speech_with_factor(self, audio_frame: bytes) -> bool:
        """Verifica fala aplicando fator de threshold."""
        is_speech = self.backend.is_speech(audio_frame, self.sample_rate)
        
        # Se fator < 1.0, inverte alguns falsos negativos para positivos
        # (heurística simples: se RMS alto mas VAD disse não, considera fala)
        if self._threshold_factor < 1.0 and not is_speech:
            import struct
            import math
            vals = struct.unpack(f"<{len(audio_frame) // 2}h", audio_frame)
            if vals:
                rms = math.sqrt(sum(v * v for v in vals) / len(vals))
                # Se RMS acima de threshold reduzido, considera fala
                if rms > 500 * self._threshold_factor:
                    return True
        return is_speech

    def process_frame(self, audio_frame: bytes) -> Optional[bytes]:
        """Processa um frame de áudio.

        Returns:
            bytes: frase completa quando detecta fim da fala, None caso contrário
        """
        if len(audio_frame) != self.bytes_per_frame:
            # Acumula ou descarta frames de tamanho errado
            return None

        is_speech = self._is_speech_with_factor(audio_frame)

        with self._lock:
            if self._state == "silencio":
                if is_speech:
                    self._state = "fala"
                    self._speech_buffer = [audio_frame]
                    self._silence_count = 0
            elif self._state == "fala":
                self._speech_buffer.append(audio_frame)
                if is_speech:
                    self._silence_count = 0
                else:
                    self._silence_count += 1
                    if self._silence_count >= self.grace_frames:
                        # Fim da frase detectado
                        if len(self._speech_buffer) < self.min_frames:
                            # segmento curto demais: descarta (evita ruidos virarem frase)
                            self._state = "silencio"
                            self._silence_count = 0
                            self._speech_buffer = []
                            self.backend.reset()
                            return None
                        frase_audio = b"".join(self._speech_buffer)
                        self._state = "silencio"
                        self._silence_count = 0
                        self._speech_buffer = []
                        self.backend.reset()
                        return frase_audio

        return None

    def set_threshold_factor(self, factor: float) -> None:
        """Ajusta fator de sensibilidade do VAD.
        
        Args:
            factor: 1.0 = normal, < 1.0 = mais sensível (para barge-in)
        """
        with self._lock:
            self._threshold_factor = max(0.1, min(2.0, factor))

    def _is_speech_with_factor(self, audio_frame: bytes) -> bool:
        """Verifica fala aplicando fator de threshold."""
        is_speech = self.backend.is_speech(audio_frame, self.sample_rate)
        
        # Se fator < 1.0, inverte alguns falsos negativos para positivos
        # (heurística simples: se RMS alto mas VAD disse não, considera fala)
        if self._threshold_factor < 1.0 and not is_speech:
            import struct
            import math
            vals = struct.unpack(f"<{len(audio_frame) // 2}h", audio_frame)
            if vals:
                rms = math.sqrt(sum(v * v for v in vals) / len(vals))
                # Se RMS acima de threshold reduzido, considera fala
                if rms > 500 * self._threshold_factor:
                    return True
        return is_speech

    def process_frame(self, audio_frame: bytes) -> Optional[bytes]:
        """Processa um frame de áudio.

        Returns:
            bytes: frase completa quando detecta fim da fala, None caso contrário
        """
        if len(audio_frame) != self.bytes_per_frame:
            # Acumula ou descarta frames de tamanho errado
            return None

        is_speech = self._is_speech_with_factor(audio_frame)

        with self._lock:
            if self._state == "silencio":
                if is_speech:
                    self._state = "fala"
                    self._speech_buffer = [audio_frame]
                    self._silence_count = 0
            elif self._state == "fala":
                self._speech_buffer.append(audio_frame)
                if is_speech:
                    self._silence_count = 0
                else:
                    self._silence_count += 1
                    if self._silence_count >= self.grace_frames:
                        # Fim da frase detectado
                        if len(self._speech_buffer) < self.min_frames:
                            # segmento curto demais: descarta (evita ruidos virarem frase)
                            self._state = "silencio"
                            self._silence_count = 0
                            self._speech_buffer = []
                            self.backend.reset()
                            return None
                        frase_audio = b"".join(self._speech_buffer)
                        self._state = "silencio"
                        self._silence_count = 0
                        self._speech_buffer = []
                        self.backend.reset()
                        return frase_audio

        return None

    def set_threshold_factor(self, factor: float) -> None:
        """Ajusta fator de sensibilidade do VAD.
        
        Args:
            factor: 1.0 = normal, < 1.0 = mais sensível (para barge-in)
        """
        with self._lock:
            self._threshold_factor = max(0.1, min(2.0, factor))

    def _is_speech_with_factor(self, audio_frame: bytes) -> bool:
        """Verifica fala aplicando fator de threshold."""
        is_speech = self.backend.is_speech(audio_frame, self.sample_rate)
        
        # Se fator < 1.0, inverte alguns falsos negativos para positivos
        # (heurística simples: se RMS alto mas VAD disse não, considera fala)
        if self._threshold_factor < 1.0 and not is_speech:
            import struct
            import math
            vals = struct.unpack(f"<{len(audio_frame) // 2}h", audio_frame)
            if vals:
                rms = math.sqrt(sum(v * v for v in vals) / len(vals))
                # Se RMS acima de threshold reduzido, considera fala
                if rms > 500 * self._threshold_factor:
                    return True
        return is_speech

    def process_frame(self, audio_frame: bytes) -> Optional[bytes]:
        """Processa um frame de áudio.

        Returns:
            bytes: frase completa quando detecta fim da fala, None caso contrário
        """
        if len(audio_frame) != self.bytes_per_frame:
            # Acumula ou descarta frames de tamanho errado
            return None

        is_speech = self._is_speech_with_factor(audio_frame)

        with self._lock:
            if self._state == "silencio":
                if is_speech:
                    self._state = "fala"
                    self._speech_buffer = [audio_frame]
                    self._silence_count = 0
            elif self._state == "fala":
                self._speech_buffer.append(audio_frame)
                if is_speech:
                    self._silence_count = 0
                else:
                    self._silence_count += 1
                    if self._silence_count >= self.grace_frames:
                        # Fim da frase detectado
                        if len(self._speech_buffer) < self.min_frames:
                            # segmento curto demais: descarta (evita ruidos virarem frase)
                            self._state = "silencio"
                            self._silence_count = 0
                            self._speech_buffer = []
                            self.backend.reset()
                            return None
                        frase_audio = b"".join(self._speech_buffer)
                        self._state = "silencio"
                        self._silence_count = 0
                        self._speech_buffer = []
                        self.backend.reset()
                        return frase_audio

        return None

    def reset(self) -> None:
        with self._lock:
            self._state = "silencio"
            self._silence_count = 0
            self._speech_buffer = []
            self.backend.reset()

    def set_threshold_factor(self, factor: float) -> None:
        """Ajusta fator de sensibilidade do VAD.
        
        Args:
            factor: 1.0 = normal, < 1.0 = mais sensível (para barge-in)
        """
        with self._lock:
            self._threshold_factor = max(0.1, min(2.0, factor))

    def _is_speech_with_factor(self, audio_frame: bytes) -> bool:
        """Verifica fala aplicando fator de threshold."""
        is_speech = self.backend.is_speech(audio_frame, self.sample_rate)
        
        # Se fator < 1.0, inverte alguns falsos negativos para positivos
        # (heurística simples: se RMS alto mas VAD disse não, considera fala)
        if self._threshold_factor < 1.0 and not is_speech:
            import struct
            import math
            vals = struct.unpack(f"<{len(audio_frame) // 2}h", audio_frame)
            if vals:
                rms = math.sqrt(sum(v * v for v in vals) / len(vals))
                # Se RMS acima de threshold reduzido, considera fala
                if rms > 500 * self._threshold_factor:
                    return True
        return is_speech

    def process_frame(self, audio_frame: bytes) -> Optional[bytes]:
        """Processa um frame de áudio.

        Returns:
            bytes: frase completa quando detecta fim da fala, None caso contrário
        """
        if len(audio_frame) != self.bytes_per_frame:
            # Acumula ou descarta frames de tamanho errado
            return None

        is_speech = self._is_speech_with_factor(audio_frame)

        with self._lock:
            if self._state == "silencio":
                if is_speech:
                    self._state = "fala"
                    self._speech_buffer = [audio_frame]
                    self._silence_count = 0
            elif self._state == "fala":
                self._speech_buffer.append(audio_frame)
                if is_speech:
                    self._silence_count = 0
                else:
                    self._silence_count += 1
                    if self._silence_count >= self.grace_frames:
                        # Fim da frase detectado
                        if len(self._speech_buffer) < self.min_frames:
                            # segmento curto demais: descarta (evita ruidos virarem frase)
                            self._state = "silencio"
                            self._silence_count = 0
                            self._speech_buffer = []
                            self.backend.reset()
                            return None
                        frase_audio = b"".join(self._speech_buffer)
                        self._state = "silencio"
                        self._silence_count = 0
                        self._speech_buffer = []
                        self.backend.reset()
                        return frase_audio

        return None

    def reset(self) -> None:
        with self._lock:
            self._state = "silencio"
            self._silence_count = 0
            self._speech_buffer = []
            self.backend.reset()