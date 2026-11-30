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
        self.__ao_barge_in: Optional[Callable[[], None]] = None  # NOVO: callback barge-in

        # Estado
        self.__nivel = 0.0
        self.__lock = threading.Lock()
        self.__fila_audio = queue.Queue(maxsize=100)
        self.__stt_lock = threading.Lock()

        # Estado de barge-in
        self.__orion_falando = False
        self.__barge_in_threshold_factor = 0.5  # Fator de redução do threshold durante fala

        # Componentes do pipeline
        self.__vad_backend = None
        self.__vad_wrapper = None
        self.__stt_backend = None
        self.__wake_word = None

        if not modo_texto:
            self.__inicializar_pipeline(vad_backend, stt_backend, wake_word_backend)

    @staticmethod
    def __ajustar_ganho_microfone() -> None:
        """Baixa o ganho de captura no Linux (ALSA) para evitar clipping.

        Em muitos notebooks o 'Capture' vem em 100% (30 dB), saturando o
        sinal e fazendo o VAD achar que ha fala o tempo todo. Isso e
        best-effort: se amixer nao existir ou falhar, segue normal.
        """
        try:
            import shutil
            import subprocess

            # PipeWire/WirePlumber (padrão no Ubuntu recente)
            if shutil.which("wpctl"):
                subprocess.run(
                    ["wpctl", "set-volume", "@DEFAULT_AUDIO_SOURCE@", "0.4"],
                    capture_output=True, text=True, timeout=3,
                )
            # ALSA (fallback)
            if shutil.which("amixer"):
                subprocess.run(
                    ["amixer", "-c", "0", "set", "Capture", "50%"],
                    capture_output=True, text=True, timeout=3,
                )
                subprocess.run(
                    ["amixer", "-c", "0", "set", "Mic Boost", "0%"],
                    capture_output=True, text=True, timeout=3,
                )
        except Exception:
            pass

    def __inicializar_pipeline(self, vad_backend: str, stt_backend: str, wake_word_backend: str):
        """Inicializa componentes do pipeline."""
        # Ajuste best-effort do ganho do microfone (evita clipping/saturacao).
        self.__ajustar_ganho_microfone()

        # VAD
        self.__vad_backend = criar_vad(vad_backend)
        self.__vad_wrapper = VADWrapper(
            self.__vad_backend,
            sample_rate=self.__sample_rate,
            frame_ms=self.__frame_ms,
            grace_frames=25,  # ~500ms silêncio para fechar frase
            min_frames=15,    # ignora segmentos < ~300ms (ruido)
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

    # ══════════════════════════════════════════════════════════════
    # BARGE-IN: controle de estado "Orion falando"
    # ══════════════════════════════════════════════════════════════

    def orion_comecou_falar(self) -> None:
        """Chamado quando Orion começa a falar (para ativar barge-in)."""
        with self.__lock:
            self.__orion_falando = True
        # Reduz threshold do VAD para detectar fala do usuário durante playback
        if self.__vad_wrapper:
            self.__vad_wrapper.set_threshold_factor(self.__barge_in_threshold_factor)

    def orion_parou_falar(self) -> None:
        """Chamado quando Orion para de falar (restaura threshold normal)."""
        with self.__lock:
            self.__orion_falando = False
        # Restaura threshold normal
        if self.__vad_wrapper:
            self.__vad_wrapper.set_threshold_factor(1.0)

    @property
    def orion_falando(self) -> bool:
        with self.__lock:
            return self.__orion_falando

    def set_barge_in_callback(self, callback: Optional[Callable[[], None]]) -> None:
        """Define callback chamado quando barge-in é detectado."""
        self.__ao_barge_in = callback

    def iniciar_continuo(
        self,
        ao_nivel: Optional[Callable[[float], None]] = None,
        ao_frase: Optional[Callable[[str], None]] = None,
        ao_wake: Optional[Callable[[str], None]] = None,
        ao_barge_in: Optional[Callable[[], None]] = None,
    ) -> bool:
        """Inicia captura contínua com pipeline completo."""
        if not self.__ligado or self.__modo_texto:
            return False
        if self.__modo_continuo:
            return True

        self.__ao_nivel = ao_nivel
        self.__ao_frase = ao_frase
        self.__ao_wake = ao_wake
        self.__ao_barge_in = ao_barge_in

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

            # Detecta barge-in: Orion falando + VAD detecta fala do usuário
            barge_in = False
            with self.__lock:
                if self.__orion_falando:
                    # Verifica se VAD detecta fala (com threshold reduzido)
                    if self.__vad_wrapper and len(data) == self.__bytes_per_frame:
                        is_speech = self.__vad_wrapper.backend.is_speech(data, self.__sample_rate)
                        if is_speech:
                            barge_in = True

            if barge_in:
                # Barge-in detectado: notifica callback e para fala do Orion
                if self.__ao_barge_in:
                    try:
                        self.__ao_barge_in()
                    except Exception:
                        pass
                # Para a fala do Orion
                # O callback externo deve chamar boca.parar()
                # Reseta VAD para capturar a nova fala do usuário
                if self.__vad_wrapper:
                    self.__vad_wrapper.reset()
                continue

            # Streaming STT (Vosk): segmentação feita pelo próprio recognizer
            if hasattr(self.__stt_backend, "accept_waveform"):
                try:
                    if self.__stt_backend.accept_waveform(data):
                        texto = self.__stt_backend.get_result()
                        if texto and self.__ao_frase:
                            self.__ao_frase(texto)
                except Exception:
                    pass
                continue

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
            with self.__stt_lock:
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

    def iniciar_continuo(self, ao_nivel=None, ao_frase=None, ao_wake=None, ao_barge_in=None) -> bool:
        return self.__ouvidos_v2.iniciar_continuo(ao_nivel, ao_frase, ao_wake, ao_barge_in)

    def set_barge_in_callback(self, callback=None):
        return self.__ouvidos_v2.set_barge_in_callback(callback)

    def parar_continuo(self) -> None:
        self.__ouvidos_v2.parar_continuo()

    def orion_comecou_falar(self) -> None:
        self.__ouvidos_v2.orion_comecou_falar()

    def orion_parou_falar(self) -> None:
        self.__ouvidos_v2.orion_parou_falar()

    def escutar(self) -> str:
        return self.__ouvidos_v2.escutar()

    def escutar_clique(self) -> str:
        return self.__ouvidos_v2.escutar_clique()


# Para compatibilidade: exporta Ouvidos como OuvidosAdapter
Ouvidos = OuvidosAdapter