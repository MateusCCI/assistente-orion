"""Ouvidos do Orion: transformam voz em texto.

Se o microfone falhar (ou estiver desligado), os Ouvidos não
quebram: caem automaticamente pra digitação. À prova de demo.

O import da biblioteca acontece só quando o microfone é usado de
verdade (import atrasado): assim o modo texto — e os testes —
funcionam mesmo sem as bibliotecas de áudio instaladas.

Modo contínuo: quando ligado, os Ouvidos capturam áudio em
tempo real, calculam o volume (RMS) de cada pedaço e, quando
detectam fala (volume acima do limiar) seguida de silêncio,
transcrevem a frase e avisam por callback. O nível de volume
fica disponível em `nivel` pra interface animar o reator.
"""

import math
import struct
import threading
import time


class Ouvidos:
    """Escuta o microfone; sabe pedir socorro (digitação) se precisar."""

    LIMIAR_FALA = 1500  # RMS mínimo pra considerar que há fala (ruído de fundo alto)
    GRACE_SILENCIO = 8  # chunks de silêncio (~0.5s) para fechar a frase
    TAXA = 16000

    def __init__(self, modo_texto: bool = False):
        self.__modo_texto = modo_texto
        self.__ligado = True
        self.__sr = None
        self.__reconhecedor = None
        self.__microfone = None
        if not modo_texto:
            try:
                import speech_recognition as sr

                self.__sr = sr
                self.__reconhecedor = sr.Recognizer()
                self.__microfone = sr.Microphone()
                with self.__microfone as fonte:
                    self.__reconhecedor.adjust_for_ambient_noise(fonte, duration=1)
            except Exception:
                self.__microfone = None
                print("(aviso: microfone indisponível — usando digitação)")

        # estado do modo contínuo
        self.__pa = None
        self.__stream = None
        self.__continuo = False
        self.__thread = None
        self.__nivel = 0.0
        self.__lock = threading.Lock()
        self.__ao_nivel = None
        self.__ao_frase = None
        self.__calibrado = False
        self.__ruido_fundo = 0.0

    @property
    def ligado(self) -> bool:
        return self.__ligado

    @property
    def nivel(self) -> float:
        """Último nível de volume captado (0.0 a 1.0)."""
        with self.__lock:
            return self.__nivel

    @property
    def continuo_ativo(self) -> bool:
        return self.__continuo

    def alternar(self) -> bool:
        """Botão da janela: liga/desliga o microfone."""
        self.__ligado = not self.__ligado
        if not self.__ligado:
            self.parar_continuo()
        return self.__ligado

    def set_barge_in_callback(self, callback=None) -> None:
        # Modo legado não suporta barge-in; aceita por compatibilidade.
        pass

    def escutar(self) -> str:
        """Devolve a próxima frase falada (ou digitada)."""
        if not self.__ligado:
            return ""
        if self.__modo_texto or self.__microfone is None:
            return self.__digitar()
        return self.__ouvir_voz(pedir_enter=True)

    def escutar_clique(self) -> str:
        """Modo janela: gravar direto, sem pedir Enter no terminal."""
        if not self.__ligado or self.__microfone is None:
            return ""
        return self.__ouvir_voz(pedir_enter=False)

    def iniciar_continuo(self, ao_nivel=None, ao_frase=None, ao_barge_in=None) -> bool:
        """Liga a captura contínua de áudio (thread própria).

        `ao_nivel(nivel)` é chamado a cada pedaço de áudio com o
        volume normalizado (0.0 a 1.0). `ao_frase(texto)` é chamado
        quando uma frase completa é transcrita.
        """
        if not self.__ligado or self.__modo_texto or self.__microfone is None:
            return False
        if self.__continuo:
            return True
        try:
            import pyaudio

            self.__pa = pyaudio.PyAudio()
            self.__stream = self.__pa.open(
                format=pyaudio.paInt16,
                channels=1,
                rate=self.TAXA,
                input=True,
                frames_per_buffer=1024,
            )
        except Exception:
            self.__stream = None
            if self.__pa is not None:
                try:
                    self.__pa.terminate()
                except Exception:
                    pass
            self.__pa = None
            print("(aviso: não consegui abrir o stream contínuo)")
            return False
        self.__ao_nivel = ao_nivel
        self.__ao_frase = ao_frase
        self.__continuo = True
        self.__thread = threading.Thread(target=self.__loop_continuo, daemon=True)
        self.__thread.start()
        return True

    def parar_continuo(self) -> None:
        """Para a captura contínua e libera o hardware."""
        self.__continuo = False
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

    def __loop_continuo(self) -> None:
        chunks_fala: list[bytes] = []
        em_fala = False
        silencio = 0
        calibracao_frames = 0
        rms_acumulado = 0.0
        cooldown_frames = 0  # frames para ignorar após detectar frase
        COOLDOWN_FRAMES = 30  # ~1 segundo a 30fps (1024 samples @ 16kHz = ~64ms per frame)
        while self.__continuo and self.__stream is not None:
            try:
                data = self.__stream.read(1024, exception_on_overflow=False)
            except Exception:
                time.sleep(0.05)
                continue
            rms = self.__calcular_rms(data)
            # calibração inicial: mede ruído de fundo nos primeiros 30 frames (~1s)
            if not self.__calibrado:
                rms_acumulado += rms
                calibracao_frames += 1
                if calibracao_frames >= 30:
                    self.__ruido_fundo = rms_acumulado / calibracao_frames
                    # limiar = ruído de fundo + margem (mínimo 1500)
                    self.LIMIAR_FALA = max(1500, self.__ruido_fundo * 3)
                    self.__calibrado = True
                    print(f"(calibrado: ruído fundo={self.__ruido_fundo:.0f}, limiar={self.LIMIAR_FALA:.0f})")
                # durante calibração, só reporta nível 0
                with self.__lock:
                    self.__nivel = 0.0
                if self.__ao_nivel is not None:
                    try:
                        self.__ao_nivel(0.0)
                    except Exception:
                        pass
                continue
            # filtra ruído ALSA/overflow
            if rms < 50:
                rms = 0.0
            # escala visual: 0 = ruído de fundo, 1 = 3x o ruído de fundo
            base = max(1000.0, self.__ruido_fundo)
            nivel = min(1.0, rms / (base * 3))
            with self.__lock:
                self.__nivel = nivel
            if self.__ao_nivel is not None:
                try:
                    self.__ao_nivel(nivel)
                except Exception:
                    pass
            # cooldown após detectar frase: ignora áudio por ~1s
            if cooldown_frames > 0:
                cooldown_frames -= 1
                continue
            # usa limiar dinâmico após calibração
            limiar = self.LIMIAR_FALA
            if rms > limiar:
                em_fala = True
                silencio = 0
                chunks_fala.append(data)
            elif em_fala:
                silencio += 1
                chunks_fala.append(data)
                if silencio >= self.GRACE_SILENCIO:
                    audio = b"".join(chunks_fala)
                    chunks_fala = []
                    em_fala = False
                    silencio = 0
                    if len(audio) > 0:
                        threading.Thread(
                            target=self.__transcrever, args=(audio,), daemon=True
                        ).start()
                        # Inicia cooldown para não captar eco/resíduo
                        cooldown_frames = COOLDOWN_FRAMES
        # limpeza final
        with self.__lock:
            self.__nivel = 0.0

    def __transcrever(self, audio_bytes: bytes) -> None:
        if self.__reconhecedor is None or self.__sr is None:
            return
        try:
            audio = self.__sr.AudioData(audio_bytes, self.TAXA, 2)
            frase = self.__reconhecedor.recognize_google(audio, language="pt-BR")
            frase = (frase or "").strip()
            if frase and self.__ao_frase is not None:
                self.__ao_frase(frase)
        except Exception:
            # silêncio ou não entendeu — ignora
            pass

    @staticmethod
    def __calcular_rms(data: bytes) -> float:
        if not data or len(data) < 2:
            return 0.0
        try:
            valores = struct.unpack(f"<{len(data) // 2}h", data)
        except struct.error:
            return 0.0
        if not valores:
            return 0.0
        soma = sum(v * v for v in valores)
        return math.sqrt(soma / len(valores))

    def __digitar(self) -> str:
        return input("\nVocê: ").strip()

    def __ouvir_voz(self, pedir_enter: bool) -> str:
        if pedir_enter:
            input("\n[Aperte Enter e fale] ")
        try:
            with self.__microfone as fonte:
                audio = self.__reconhecedor.listen(
                    fonte, timeout=6, phrase_time_limit=12
                )
            frase = self.__reconhecedor.recognize_google(audio, language="pt-BR")
            frase = frase.strip()
            if frase:
                print(f"Você (voz): {frase}")
            return frase
        except self.__sr.WaitTimeoutError:
            print("(silêncio total — ouvi só o ventilador)")
            return ""
        except self.__sr.UnknownValueError:
            print("(não entendi — fale mais perto do microfone)")
            return ""
        except Exception:
            print("(a escuta falhou — mudando pra digitação)")
            return self.__digitar() if pedir_enter else ""
