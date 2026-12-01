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
import os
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
        self.__ao_estado: Optional[Callable[[str], None]] = None
        self.__ao_parcial: Optional[Callable[[str], None]] = None
        self.__ao_wake: Optional[Callable[[str], None]] = None
        self.__ao_barge_in: Optional[Callable[[], None]] = None  # NOVO: callback barge-in

        # Estado
        self.__nivel = 0.0
        # Ganho digital: microfones baixos chegam com pico pequeno e o
        # STT devolve vazio. Ajustamos o pico sem deixar estourar.
        self.__pico_alvo = int(os.getenv("ORION_PICO_MICROFONE", "18000"))
        self.__ganho_maximo = float(os.getenv("ORION_GANHO_MICROFONE", "15"))
        self.__lock = threading.Lock()
        self.__fila_audio = queue.Queue(maxsize=100)
        self.__fila_frases: queue.Queue[str] = queue.Queue()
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
        """Deixa o microfone audível, sem estourar (best-effort).

        Medido neste notebook (30/11): com o Capture em 100% (30 dB) o
        ruído de fundo chega a ~6400 e o áudio satura — o VAD acha que
        há fala o tempo todo. Em 50% o silêncio fica em ~760 e a fala em
        ~2700, que é onde o detector separa bem. Por isso o ajuste é
        feito no ALSA; o PipeWire só é desmutado, nunca tem o volume
        forçado para baixo (era o que deixava o Orion surdo).
        """
        try:
            import shutil
            import subprocess

            def roda(*cmd: str) -> None:
                subprocess.run(cmd, capture_output=True, text=True, timeout=3)

            if shutil.which("amixer"):
                # Placa 0 = placa de som interna (a do microfone).
                roda("amixer", "-c", "0", "sset", "Capture", "50%")
                roda("amixer", "-c", "0", "sset", "Mic Boost", "0%")
                roda("amixer", "-c", "0", "sset", "Internal Mic Boost", "0%")
            if shutil.which("wpctl"):
                # Só garante que não está mudo; o volume fica como está.
                roda("wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "0")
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
            grace_frames=50,  # ~1s de silêncio para fechar a frase
            min_frames=8,     # aceita recados curtos (~160ms)
        )

        # STT
        self.__stt_backend = criar_stt(stt_backend)

        # Wake Word (opcional: só existe com a access key do Porcupine)
        self.__wake_word = criar_wake_word(wake_word_backend)

        print(f"(Pipeline: VAD={type(self.__vad_backend).__name__}, "
              f"STT={type(self.__stt_backend).__name__}, "
              f"WakeWord={type(self.__wake_word).__name__ if self.__wake_word else 'nenhum'})")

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

    def set_barge_in_callback(self, callback: Optional[Callable[[], None]]) -> None:
        """Define callback chamado quando barge-in é detectado."""
        self.__ao_barge_in = callback

    def iniciar_continuo(
        self,
        ao_nivel: Optional[Callable[[float], None]] = None,
        ao_frase: Optional[Callable[[str], None]] = None,
        ao_estado: Optional[Callable[[str], None]] = None,
        ao_parcial: Optional[Callable[[str], None]] = None,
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
        self.__ao_estado = ao_estado
        self.__ao_parcial = ao_parcial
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
        self.__notificar_estado("ouvindo")
        return True

    def __notificar_estado(self, estado: str) -> None:
        """Avisa a interface em que ponto do pipeline de voz estamos."""
        if self.__ao_estado:
            try:
                self.__ao_estado(estado)
            except Exception:
                pass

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
        self.__notificar_estado("parado")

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

            # Wake Word (Porcupine). Fica ANTES do STT de propósito: com o
            # Vosk, o `continue` abaixo encerra o laço, então qualquer
            # checagem depois dele nunca executaria.
            if self.__wake_word and len(data) == self.__bytes_per_frame:
                if self.__wake_word.process(data):
                    if self.__ao_wake:
                        try:
                            self.__ao_wake(self.__wake_word.wake_words[0])
                        except Exception:
                            pass
                    self.__vad_wrapper.reset()
                    self.__wake_word.reset()

            # Streaming STT (Vosk): segmentação feita pelo próprio recognizer
            if hasattr(self.__stt_backend, "accept_waveform"):
                try:
                    dados_voz = self.__aplicar_ganho_automatico(data)
                    if self.__stt_backend.accept_waveform(dados_voz):
                        texto = self.__stt_backend.get_result()
                        if texto and self.__ao_frase:
                            self.__notificar_estado("reconhecido")
                            self.__ao_frase(texto)
                    elif self.__ao_parcial and hasattr(self.__stt_backend, "partial"):
                        parcial = self.__stt_backend.partial()
                        if parcial and parcial.strip():
                            self.__ao_parcial(parcial.strip())
                except Exception:
                    pass
                continue

            # Pipeline: VAD -> segmenta frases
            frase_audio = self.__vad_wrapper.process_frame(data)
            if frase_audio:
                # Transcreve em thread separada para não bloquear
                self.__notificar_estado("transcrevendo")
                threading.Thread(
                    target=self.__transcrever_frase,
                    args=(frase_audio,),
                    daemon=True
                ).start()
                continue

    def __transcrever_frase(self, audio_data: bytes) -> None:
        """Transcreve áudio completo da frase.

        Se não reconhecer, guarda uma cópia local do áudio para você
        ouvir e descobrir se o problema é ruído, volume ou modelo.
        """
        self.__notificar_estado("transcrevendo")
        if not self.__stt_backend or not self.__stt_backend.is_available():
            audio_data = self.__aplicar_ganho_automatico(audio_data)
            self.__salvar_audio_debug(audio_data)
            self.__notificar_estado("sem_reconhecimento")
            return

        # Deixa o áudio em um volume que o transcritor reconhece.
        audio_data = self.__aplicar_ganho_automatico(audio_data)

        # Salva em arquivo temporário WAV
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            self.__salvar_wav(f.name, audio_data)
            temp_path = f.name

        texto = ""
        try:
            with self.__stt_lock:
                texto = self.__stt_backend.transcribe(temp_path)
        except Exception:
            self.__salvar_audio_debug(audio_data)
            self.__notificar_estado("erro_transcricao")
            return
        finally:
            try:
                Path(temp_path).unlink()
            except Exception:
                pass

        texto = (texto or "").strip()
        if not texto:
            self.__salvar_audio_debug(audio_data)
            self.__notificar_estado("sem_reconhecimento")
            return

        self.__notificar_estado("reconhecido")
        if self.__ao_frase:
            self.__ao_frase(texto)

    def __aplicar_ganho_automatico(self, audio_data: bytes) -> bytes:
        """Amplifica áudio baixo sem deixar o pico estourar.

        Usa o pico do trecho para calcular um ganho seguro: se o som já
        está alto, quase não mexe; se está baixo, aproxima do alvo.
        """
        if not audio_data:
            return audio_data
        import struct

        amostras = struct.unpack(f"<{len(audio_data) // 2}h", audio_data)
        if not amostras:
            return audio_data
        pico = max((abs(v) for v in amostras), default=0)
        if pico <= 0:
            return audio_data

        ganho = min(self.__ganho_maximo, max(1.0, self.__pico_alvo / pico))
        if ganho <= 1.02:
            return audio_data

        ampliado = [
            max(-32767, min(32767, int(v * ganho)))
            for v in amostras
        ]
        return struct.pack(f"<{len(ampliado)}h", *ampliado)

    def __salvar_audio_debug(self, audio_data: bytes) -> None:
        """Guarda o último trecho não reconhecido (local, fora do git)."""
        try:
            from .config import RAIZ

            pasta = RAIZ / "conversas" / "debug_voz"
            pasta.mkdir(parents=True, exist_ok=True)
            arquivo = pasta / "ultimo_sem_reconhecimento.wav"
            self.__salvar_wav(str(arquivo), audio_data)
            print("(voz: trecho não reconhecido salvo em conversas/debug_voz/)")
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

    # ---------------- modo terminal (bloqueante) ----------------

    def escutar(self) -> str:
        """Devolve a próxima frase, esperando se preciso.

        No modo texto, é o teclado. No modo voz sem janela
        (`python main.py --terminal`), liga o pipeline contínuo e
        espera a fila: sem isso, o laço do Assistente girava em falso
        a 100% de CPU devolvendo "" para sempre.
        """
        if self.__modo_texto:
            return input("\nVocê: ").strip()
        if not self.__modo_continuo:
            if not self.iniciar_continuo(ao_frase=self.__fila_frases.put):
                return ""
        try:
            return self.__fila_frases.get(timeout=1.0)
        except queue.Empty:
            return ""

    def encerrar(self) -> None:
        """Solta o microfone (chamado quando o assistente desliga)."""
        self.parar_continuo()
        self.__ligado = False
