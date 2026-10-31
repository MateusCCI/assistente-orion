"""Wake Word Detection para o Orion.

Suporta:
- Porcupine (Picovoice): Comercial, gratuito para uso pessoal, muito preciso
- openWakeWord: Open source, ML-based, roda local
- Simple phrase: Fallback usando STT + matching (atual)
"""
import os
import threading
from abc import ABC, abstractmethod
from typing import Optional, Callable, List


class WakeWordBackend(ABC):
    """Interface para backends de wake word."""

    @abstractmethod
    def process(self, audio_frame: bytes) -> bool:
        """Processa frame de áudio. Retorna True se wake word detectada."""
        pass

    @abstractmethod
    def reset(self) -> None:
        """Reseta estado interno."""
        pass

    @property
    @abstractmethod
    def wake_words(self) -> List[str]:
        """Lista de wake words configuradas."""
        pass


class PorcupineWakeWord(WakeWordBackend):
    """Wake word via Porcupine (Picovoice).

    Gratuito para uso pessoal (até 3 wake words).
    Requer access key: https://console.picovoice.ai/
    Instalação: pip install pvporcupine
    """

    def __init__(self, access_key: str = None, keywords: List[str] = None,
                 sensitivities: List[float] = None):
        self._porcupine = None
        self._keywords = keywords or ["orion"]
        self._sensitivities = sensitivities or [0.7] * len(self._keywords)
        self._access_key = access_key or os.environ.get("PORCUPINE_ACCESS_KEY")
        self._init_porcupine()

    def _init_porcupine(self) -> bool:
        if not self._access_key:
            print("(PORCUPINE_ACCESS_KEY não definido)")
            return False

        try:
            import pvporcupine

            # Mapeia keywords para built-ins ou arquivos .ppn
            keyword_paths = []
            for kw in self._keywords:
                if kw in pvporcupine.KEYWORDS:
                    keyword_paths.append(pvporcupine.KEYWORDS[kw])
                else:
                    # Assume arquivo .ppn personalizado
                    keyword_paths.append(kw)

            self._porcupine = pvporcupine.create(
                access_key=self._access_key,
                keyword_paths=keyword_paths,
                sensitivities=self._sensitivities
            )
            return True
        except ImportError:
            print("(pvporcupine não instalado - pip install pvporcupine)")
            return False
        except Exception as e:
            print(f"(erro ao inicializar Porcupine: {e})")
            return False

    def process(self, audio_frame: bytes) -> bool:
        if self._porcupine is None:
            return False

        try:
            import struct
            # Porcupine espera 16-bit PCM, frame size = porcupine.frame_length
            pcm = struct.unpack_from("h" * self._porcupine.frame_length, audio_frame)
            result = self._porcupine.process(pcm)
            return result >= 0
        except Exception:
            return False

    def reset(self) -> None:
        pass

    @property
    def wake_words(self) -> List[str]:
        return self._keywords

    def __del__(self):
        if self._porcupine:
            self._porcupine.delete()


class OpenWakeWord(WakeWordBackend):
    """Wake word via openWakeWord (open source, ML).

    Modelos treinados para "hey jarvis", "hey mycroft", etc.
    Pode treinar modelos customizados.
    Instalação: pip install openwakeword
    """

    def __init__(self, model_name: str = "hey_jarvis", threshold: float = 0.5):
        self._model = None
        self._model_name = model_name
        self._threshold = threshold
        self._init_model()

    def _init_model(self) -> bool:
        try:
            from openwakeword.model import Model
            self._model = Model(wakeword_models=[self._model_name])
            return True
        except ImportError:
            print("(openwakeword não instalado - pip install openwakeword)")
            return False
        except Exception as e:
            print(f"(erro ao carregar openWakeWord: {e})")
            return False

    def process(self, audio_frame: bytes) -> bool:
        if self._model is None:
            return False

        try:
            import numpy as np
            # Converte para float32 [-1, 1]
            audio = np.frombuffer(audio_frame, dtype=np.int16).astype(np.float32) / 32768.0
            prediction = self._model.predict(audio)
            score = prediction.get(self._model_name, 0.0)
            return score > self._threshold
        except Exception:
            return False

    def reset(self) -> None:
        if self._model:
            self._model.reset()

    @property
    def wake_words(self) -> List[str]:
        return [self._model_name]


class SimplePhraseWakeWord(WakeWordBackend):
    """Wake word simples via matching de frase (fallback atual).

    Usa STT para transcrever e depois matching flexível.
    Não é real-time, mas funciona sem dependências extras.
    """

    def __init__(self, stt_backend, phrases: List[str] = None):
        self._stt = stt_backend
        self._phrases = phrases or ["orion", "ôriom", "orion acordar", "orion desperte"]
        self._buffer: List[bytes] = []
        self._max_buffer_frames = 50  # ~3 segundos a 20ms/frame

    def process(self, audio_frame: bytes) -> bool:
        # Acumula frames
        self._buffer.append(audio_frame)
        if len(self._buffer) > self._max_buffer_frames:
            self._buffer.pop(0)

        # A cada N frames, tenta transcrever
        if len(self._buffer) % 10 == 0:
            audio_data = b"".join(self._buffer)
            # Salva temp e transcreve
            import tempfile
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                self._save_wav(f.name, audio_data)
                text = self._stt.transcribe(f.name)
                os.unlink(f.name)

            if text:
                normalized = text.lower().strip()
                for phrase in self._phrases:
                    if phrase in normalized:
                        self._buffer.clear()
                        return True

        return False

    def _save_wav(self, filename: str, audio_data: bytes) -> None:
        import wave
        with wave.open(filename, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(audio_data)

    def reset(self) -> None:
        self._buffer.clear()

    @property
    def wake_words(self) -> List[str]:
        return self._phrases


def criar_wake_word(preferencia: str = "auto", stt_backend=None) -> WakeWordBackend:
    """Fábrica: escolhe o melhor wake word detector.

    Preferências:
    - 'porcupine' → Porcupine (preciso, precisa access key)
    - 'openwakeword' → openWakeWord (open source)
    - 'simple' / 'phrase' → matching de frase via STT
    - 'auto' → tenta porcupine -> openwakeword -> simple
    """
    pref = preferencia.lower().strip()

    backends = {
        "porcupine": PorcupineWakeWord,
        "openwakeword": OpenWakeWord,
        "simple": lambda: SimplePhraseWakeWord(stt_backend),
        "phrase": lambda: SimplePhraseWakeWord(stt_backend),
    }

    if pref in backends:
        ww = backends[pref]()
        if hasattr(ww, '_porcupine') and ww._porcupine is not None:
            return ww
        if hasattr(ww, '_model') and ww._model is not None:
            return ww
        if pref in ("simple", "phrase"):
            return ww
        print(f"({pref} não disponível, tentando próximo)")

    if pref == "auto":
        for name in ["porcupine", "openwakeword", "simple"]:
            try:
                ww = backends[name]()
                if name == "porcupine" and ww._porcupine is not None:
                    return ww
                if name == "openwakeword" and ww._model is not None:
                    return ww
                if name == "simple":
                    return ww
            except Exception:
                continue

    return SimplePhraseWakeWord(stt_backend)