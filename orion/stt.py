"""STT (Speech-to-Text) melhorado para o Orion.

Suporta múltiplos backends:
- whisper.cpp: Local, rápido, multilíngue, alta qualidade
- vosk: Local, streaming, leve
- google: Online, alta qualidade (fallback atual)
- faster-whisper: Python wrapper do whisper.cpp com CTranslate2
"""
import os
from abc import ABC, abstractmethod

from .config import MODELO_VOSK


class STTBackend(ABC):
    """Interface para backends de STT."""

    @abstractmethod
    def transcribe(self, audio_file: str) -> str:
        """Transcreve arquivo de áudio para texto."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Verifica se o backend está disponível."""
        pass


class GoogleSTT(STTBackend):
    """STT via Google Speech Recognition (online)."""

    def __init__(self, language: str = "pt-BR"):
        self.language = language
        self._sr = None
        self._recognizer = None
        self._init_sr()

    def _init_sr(self) -> bool:
        try:
            import speech_recognition as sr
            self._sr = sr
            self._recognizer = sr.Recognizer()
            return True
        except ImportError:
            return False

    def is_available(self) -> bool:
        return self._sr is not None

    def transcribe(self, audio_file: str) -> str:
        if not self.is_available():
            return ""

        try:
            with self._sr.AudioFile(audio_file) as source:
                audio = self._recognizer.record(source)
            return self._recognizer.recognize_google(audio, language=self.language)
        except self._sr.UnknownValueError:
            return ""
        except self._sr.RequestError:
            return ""
        except Exception:
            return ""


class VoskSTT(STTBackend):
    """STT via Vosk (offline, streaming).

    Instalação: pip install vosk
    Modelo: baixar de https://alphacephei.com/vosk/models
    """

    def __init__(self, model_path: str = None, language: str = "pt"):
        self._model = None
        self._rec = None
        # MODELO_VOSK já aponta pra scripts/models/vosk-model-pt-br quando
        # o .env não define nada (ver config.py).
        self._model_path = str(model_path or MODELO_VOSK)
        self._init_model()

    def _init_model(self) -> bool:
        if not self._model_path or not os.path.exists(self._model_path):
            print(f"(modelo Vosk não encontrado em {self._model_path})")
            return False

        try:
            from vosk import Model, KaldiRecognizer
            self._model = Model(self._model_path)
            self._rec = KaldiRecognizer(self._model, 16000)
            self._stream_rec = KaldiRecognizer(self._model, 16000)
            return True
        except ImportError:
            print("(vosk não instalado - pip install vosk)")
            return False
        except Exception as e:
            print(f"(erro ao carregar modelo Vosk: {e})")
            return False

    def is_available(self) -> bool:
        return self._model is not None

    def transcribe(self, audio_file: str) -> str:
        if not self.is_available():
            return ""

        try:
            import wave
            import json

            with wave.open(audio_file, "rb") as wf:
                # Verifica formato
                if wf.getnchannels() != 1 or wf.getsampwidth() != 2 or wf.getframerate() != 16000:
                    return ""

                self._rec.Reset()
                while True:
                    data = wf.readframes(4000)
                    if len(data) == 0:
                        break
                    if self._rec.AcceptWaveform(data):
                        pass

                result = json.loads(self._rec.FinalResult())
                texto = result.get("text", "")
                return self._corrigir(texto)
        except Exception:
            return ""


    @staticmethod
    def _corrigir(texto: str) -> str:
        """Corrige erros comuns do modelo Vosk para pt-BR."""
        if not texto:
            return texto
        palavras = texto.split()
        # O Vosk costuma confundir o nome do assistente no início.
        apelidos = {"oleo", "oléo", "óleo", "orlião", "orliao", "orleao", "orion"}
        if palavras:
            primeira = palavras[0].lower().strip(".,!?")
            if primeira in apelidos:
                palavras[0] = "orion"
        # Correções pontuais de palavras muito mal reconhecidas.
        correcoes = {
            "oi leão": "orion",
            "oi leao": "orion",
        }
        novas = [correcoes.get(p.lower().strip(".,!?"), p) for p in palavras]
        return " ".join(novas)

    # ---- streaming (tempo real) ----
    def accept_waveform(self, data: bytes) -> bool:
        """Alimenta áudio no reconhecedor de streaming. True = frase fechada."""
        if getattr(self, "_stream_rec", None) is None:
            return False
        try:
            return bool(self._stream_rec.AcceptWaveform(data))
        except Exception:
            return False

    def get_result(self) -> str:
        """Texto final da última frase fechada."""
        rec = getattr(self, "_stream_rec", None)
        if rec is None:
            return ""
        try:
            import json
            texto = json.loads(rec.Result()).get("text", "")
            return self._corrigir(texto)
        except Exception:
            return ""

    def partial(self) -> str:
        """Texto parcial do modo streaming (para mostrar enquanto você fala)."""
        rec = getattr(self, "_stream_rec", None)
        if rec is None:
            return ""
        try:
            import json
            texto = json.loads(rec.PartialResult()).get("partial", "")
            return self._corrigir(texto)
        except Exception:
            return ""

class STTEmCascata(STTBackend):
    """Tenta vários STTs até um devolver texto.

    A cascata é preguiçosa: o Google só carrega o próximo motor se ele
    realmente falhar. Isso evita acordar Faster-Whisper e Vosk sem
    necessidade quando a internet está boa.
    """

    def __init__(self, fabricas):
        self.__fabricas = list(fabricas)
        self.__backends: list[STTBackend] = []
        self.__proximo_indice = 0

    def __proximo_backend(self) -> STTBackend | None:
        while self.__proximo_indice < len(self.__fabricas):
            fabrica = self.__fabricas[self.__proximo_indice]
            self.__proximo_indice += 1
            try:
                backend = fabrica()
            except Exception:
                continue
            if backend.is_available():
                self.__backends.append(backend)
                return backend
        return None

    def is_available(self) -> bool:
        return self.__proximo_backend() is not None

    def transcribe(self, audio_file: str) -> str:
        # Primeiro tenta os já instanciados; depois instala novos.
        tentativas = list(self.__backends)
        while True:
            backend = tentativas.pop(0) if tentativas else self.__proximo_backend()
            if backend is None:
                return ""
            try:
                texto = backend.transcribe(audio_file)
            except Exception:
                continue
            if texto and texto.strip():
                return texto.strip()


class WhisperCPPSTT(STTBackend):
    """STT via whisper.cpp (offline, alta qualidade).

    Requer: whisper.cpp compilado ou whisper-cpp-python
    Modelos: tiny, base, small, medium, large
    """

    def __init__(self, model: str = "base", language: str = "pt"):
        self.model = model
        self.language = language
        self._whisper = None
        self._init_whisper()

    def _init_whisper(self) -> bool:
        # Tenta whisper-cpp-python primeiro
        try:
            from whisper_cpp_python import Whisper
            self._whisper = Whisper.from_pretrained(f"ggml-{self.model}.bin")
            return True
        except ImportError:
            pass

        # Tenta whisper.cpp via subprocess
        try:
            import subprocess
            result = subprocess.run(["whisper-cpp", "--help"], capture_output=True)
            if result.returncode == 0:
                self._whisper = "cli"
                return True
        except Exception:
            pass

        return False

    def is_available(self) -> bool:
        return self._whisper is not None

    def transcribe(self, audio_file: str) -> str:
        if not self.is_available():
            return ""

        try:
            if self._whisper == "cli":
                import subprocess
                result = subprocess.run(
                    ["whisper-cpp", "-m", f"ggml-{self.model}.bin",
                     "-l", self.language, "-f", audio_file],
                    capture_output=True, text=True, timeout=30
                )
                return result.stdout.strip()
            else:
                # whisper-cpp-python
                segments = self._whisper.transcribe(audio_file)
                return " ".join(s.text for s in segments)
        except Exception:
            return ""


class FasterWhisperSTT(STTBackend):
    """STT via faster-whisper (CTranslate2 + Whisper).

    Mais rápido que whisper.cpp original, boa qualidade.
    Instalação: pip install faster-whisper
    """

    def __init__(self, model: str = None, language: str = "pt", device: str = "cpu"):
        self.model = model or os.getenv("ORION_STT_MODELO", "base")
        self.language = language
        self.device = device
        self._prompt = os.getenv("ORION_FW_PROMPT", "").strip() or None
        self._depurar = os.getenv("ORION_FW_DEBUG") == "1"
        self._model = None
        self._init_model()

    def _init_model(self) -> bool:
        try:
            from faster_whisper import WhisperModel
            self._model = WhisperModel(self.model, device=self.device, compute_type="int8")
            return True
        except ImportError:
            print("(faster-whisper não instalado - pip install faster-whisper)")
            return False
        except Exception as e:
            print(f"(erro ao carregar faster-whisper: {e})")
            return False

    def is_available(self) -> bool:
        return self._model is not None

    def transcribe(self, audio_file: str) -> str:
        if not self.is_available():
            return ""

        try:
            # Evita dependência do PyAV (av), que quebra em versões novas:
            # carregamos o WAV manualmente e passamos um array float32.
            import wave
            import numpy as np

            if self._depurar:
                print("[FW] opening wav", flush=True)
            with wave.open(audio_file, "rb") as wf:
                if wf.getnchannels() != 1 or wf.getsampwidth() != 2:
                    return ""
                sr = wf.getframerate()
                if sr != 16000:
                    return ""
                frames = wf.readframes(wf.getnframes())
            if not frames:
                return ""
            audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0

            segments, _ = self._model.transcribe(
                audio,
                language=self.language,
                beam_size=5,
                vad_filter=True,
                initial_prompt=self._prompt,
            )
            return " ".join(s.text for s in segments).strip()
        except Exception:
            return ""


def criar_stt(preferencia: str = "auto") -> STTBackend:
    """Fábrica: escolhe o melhor STT disponível.

    Preferências:
    - 'google' → Google STT (online)
    - 'vosk' → Vosk (offline)
    - 'whisper' / 'whisper-cpp' → whisper.cpp
    - 'faster-whisper' → faster-whisper
    - 'auto' → offline primeiro (faster-whisper > whisper > vosk), depois google
    """
    pref = preferencia.lower().strip()

    backends = {
        "google": GoogleSTT,
        "vosk": VoskSTT,
        "whisper": WhisperCPPSTT,
        "whisper-cpp": WhisperCPPSTT,
        "faster-whisper": FasterWhisperSTT,
    }

    if pref in backends:
        stt = backends[pref]()
        if stt.is_available():
            return stt
        print(f"({pref} não disponível, tentando próximo)")

    if pref == "auto":
        # Cascata: tenta o melhor reconhecedor disponível e cai para o
        # próximo se ele devolver vazio ou falhar. A cascata não expõe
        # `accept_waveform`, então o pipeline usa VAD + transcrição.
        return STTEmCascata([GoogleSTT, FasterWhisperSTT, VoskSTT])

    # Fallback final: Google
    return GoogleSTT()