"""Ouvidos do Orion v2: Pipeline completo de áudio.

Arquitetura:
┌─────────────┐    ┌──────────┐    ┌──────────┐    ┌──────────┐
│ Microfone   │───▶│   VAD    │───▶│ WakeWord │───▶│   STT    │
│ (PyAudio)   │    │ (segment)│    │ (trigger)│    │ (transcribe)│
└─────────────┘    └──────────┘    └──────────┘    └──────────┘
                                               │
                                               ▼
                                    ┌──────────────────┐
                                    │ Callback: frase  │
                                    │ ou wake word     │
                                    └──────────────────┘

Features:
- VAD plugável (WebRTC, Silero, RMS)
- Wake Word plugável (Porcupine, openWakeWord, frase)
- STT plugável (Google, Vosk, Whisper, faster-whisper)
- Interrupção de fala (barge-in)
- Thread-safe, non-blocking UI
"""
import threading
import time
import queue
import tempfile
import wave
from typing import Optional, Callable
from pathlib import Path

from .vad import criar_vad, VADWrapper
from .stt import criar_stt
from .wakeword import criar_wake_word


class OuvidosV2:
    """Pipeline de áudio moderno para o Orion."""

    def __init__(
        self,
        modo_texto: bool = False,
        vad_backend: str = "auto",
        stt_backend: str = "auto",
        wake_word_backend: str = "auto",
        sample_rate: int = 16000,
        frame_ms: int = 20,
    ):
        self.__modo_texto = modo_texto
        self.__sample_rate = sample_rate
        self.__frame_ms = frame_ms
        self.__frame_size = sample_rate * frame_ms // 1000
        self.__bytes_per_frame = self.__frame_size * 2  # 16-bit

        self.__ligado = True
        self.__modo_continuo = False
        self.__thread = None
        self.__pa = None
        self.__stream = None

        # Callbacks
        self.__ao_nivel: Optional[Callable[[float], None]] = None
        self.__ao_frase: Optional[Callable[[str], None]] = None
        self.__ao_wake: Optional[Callable[[str], None]] = None

        # Estado
        self.__nivel = 0.0
        self.__lock = threading.Lock()
        self.__fila_audio = queue.Queue(maxsize=100)

        # Componentes do pipeline
        self.__vad_backend = None
        self.__vad_wrapper = None
        self.__stt_backend = None
        self.__wake_word = None

        if not modo_texto:
            self.__inicializar_pipeline(vad_backend, stt_backend, wake_word_backend)

    def __inicializar_pipeline(self, vad_backend: str, stt_backend: str, wake_word_backend: str):
        """Inicializa componentes do pipeline."""
        # VAD
        self.__vad_backend = criar_vad(vad_backend)
        self.__vad_wrapper = VADWrapper(
            self.__vad_backend,
            sample_rate=self.__sample_rate,
            frame_ms=self.__frame_ms,
            grace_frames=15  # ~300ms silêncio para fechar frase
        )

        # STT
        self.__stt_backend = criar_stt(stt_backend)

        # Wake Word
        self.__wake_word = criar_wake_word(wake_word_backend, self.__stt_backend)

        print(f"(Pipeline: VAD={type(self.__vad_backend).__name__}, "
              f"STT={type(self.__stt_backend).__name__}, "
              f"WakeWord={type(self.__wake_word).__name__})")

    @property
    def ligado(self) -> bool:
        return self.__ligado

    @property
    def nivel(self) -> float:
        with self.__lock:
            return self.__nivel

    @property
    def continuo_ativo(self) -> bool:
        return self.__modo_continuo

    def alternar(self) -> bool:
        self.__ligado = not self.__ligado
        if not self.__ligado:
            self.parar_continuo()
        return self.__ligado

    def iniciar_continuo(
        self,
        ao_nivel: Optional[Callable[[float], None]] = None,
        ao_frase: Optional[Callable[[str], None]] = None,
        ao_wake: Optional[Callable[[str], None]] = None
    ) -> bool:
        """Inicia captura contínua com pipeline completo."""
        if not self.__ligado or self.__modo_texto:
            return False
        if self.__modo_continuo:
            return True

        self.__ao_nivel = ao_nivel
        self.__ao_frase = ao_frase
        self.__ao_wake = ao_wake

        try:
            import pyaudio
            self.__pa = pyaudio.PyAudio()
            self.__stream = self.__pa.open(
                format=pyaudio.paInt16,
                channels=1,
                rate=self.__sample_rate,
                input=True,
                frames_per_buffer=self.__frame_size,
            )
        except Exception as e:
            print(f"(erro ao abrir stream: {e})")
            return False

        self.__modo_continuo = True
        self.__thread = threading.Thread(target=self.__loop_audio, daemon=True)
        self.__thread.start()
        return True

    def parar_continuo(self) -> None:
        """Para captura contínua."""
        self.__modo_continuo = False
        if self.__thread is not None:
            self.__thread.join(timeout=1.0)
            self.__thread = None
        if self.__stream is not None:
            try:
                self.__stream.stop_stream()
                self.__stream.close()
            except Exception:
                pass
            self.__stream = None
        if self.__pa is not None:
            try:
                self.__pa.terminate()
            except Exception:
                pass
            self.__pa = None
        with self.__lock:
            self.__nivel = 0.0

    def __loop_audio(self) -> None:
        """Loop principal de áudio - roda em thread separada."""
        while self.__modo_continuo and self.__stream is not None:
            try:
                data = self.__stream.read(self.__frame_size, exception_on_overflow=False)
            except Exception:
                time.sleep(0.01)
                continue

            # Calcula nível (RMS) para visualização
            rms = self.__calcular_rms(data)
            nivel_norm = min(1.0, rms / 3000.0)
            with self.__lock:
                self.__nivel = nivel_norm
            if self.__ao_nivel:
                try:
                    self.__ao_nivel(nivel_norm)
                except Exception:
                    pass

            # Pipeline: VAD -> segmenta frases
            frase_audio = self.__vad_wrapper.process_frame(data)
            if frase_audio:
                # Transcreve em thread separada para não bloquear
                threading.Thread(
                    target=self.__transcrever_frase,
                    args=(frase_audio,),
                    daemon=True
                ).start()
                continue

            # Wake Word (roda em paralelo, menos frequente)
            if self.__wake_word and len(data) == self.__bytes_per_frame:
                if self.__wake_word.process(data):
                    if self.__ao_wake:
                        try:
                            self.__ao_wake(self.__wake_word.wake_words[0])
                        except Exception:
                            pass
                    self.__vad_wrapper.reset()
                    self.__wake_word.reset()

    def __transcrever_frase(self, audio_data: bytes) -> None:
        """Transcreve áudio completo da frase."""
        if not self.__stt_backend or not self.__stt_backend.is_available():
            return

        # Salva em arquivo temporário WAV
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            self.__salvar_wav(f.name, audio_data)
            temp_path = f.name

        try:
            texto = self.__stt_backend.transcribe(temp_path)
            if texto and self.__ao_frase:
                texto = texto.strip()
                if texto:
                    self.__ao_frase(texto)
        finally:
            try:
                Path(temp_path).unlink()
            except Exception:
                pass

    @staticmethod
    def __calcular_rms(data: bytes) -> float:
        import struct
        import math
        if len(data) < 2:
            return 0.0
        vals = struct.unpack(f"<{len(data) // 2}h", data)
        if not vals:
            return 0.0
        return math.sqrt(sum(v * v for v in vals) / len(vals))

    @staticmethod
    def __salvar_wav(filename: str, audio_data: bytes) -> None:
        with wave.open(filename, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(audio_data)

    # Compatibilidade com API antiga
    def escutar(self) -> str:
        """Modo terminal: bloqueia até frase."""
        if self.__modo_texto:
            return input("\nVocê: ").strip()
        # TODO: implementar modo síncrono se necessário
        return ""

    def escutar_clique(self) -> str:
        """Modo janela: grava uma frase (botão FALAR)."""
        return self.escutar()


# ═══════════════════════════════════════════════════════════════
# Adapter para compatibilidade com código existente
# ═══════════════════════════════════════════════════════════════

class OuvidosAdapter:
    """Adapter que expõe API antiga (Ouvidos) mas usa OuvidosV2 internamente."""

    def __init__(self, modo_texto: bool = False):
        self.__ouvidos_v2 = OuvidosV2(modo_texto=modo_texto)
        self.__modo_texto = modo_texto

    @property
    def ligado(self) -> bool:
        return self.__ouvidos_v2.ligado

    @property
    def nivel(self) -> float:
        return self.__ouvidos_v2.nivel

    @property
    def continuo_ativo(self) -> bool:
        return self.__ouvidos_v2.continuo_ativo

    def alternar(self) -> bool:
        return self.__ouvidos_v2.alternar()

    def iniciar_continuo(self, ao_nivel=None, ao_frase=None) -> bool:
        return self.__ouvidos_v2.iniciar_continuo(ao_nivel, ao_frase)

    def parar_continuo(self) -> None:
        self.__ouvidos_v2.parar_continuo()

    def escutar(self) -> str:
        return self.__ouvidos_v2.escutar()

    def escutar_clique(self) -> str:
        return self.__ouvidos_v2.escutar_clique()


# Para compatibilidade: exporta Ouvidos como OuvidosAdapter
Ouvidos = OuvidosAdapter