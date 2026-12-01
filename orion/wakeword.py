"""Wake Word do Orion: acordar o assistente chamando pelo nome.

Por que só Porcupine aqui: é o único detector que roda em tempo real
(custa ~0,1ms por frame de 20ms) e é gratuito para uso pessoal. As
alternativas que existiam neste arquivo foram removidas em 30/11:

- openWakeWord: quebrado (a API da lib mudou, o modelo nunca carregava).
- "frase simples": transcrevia 3 segundos de áudio com o STT a cada
  200ms — pesado demais, e ficava atrás de um `continue` no pipeline,
  ou seja, nunca executava.

Sem access key, `criar_wake_word()` devolve None e o pipeline simplesmente
não usa wake word: o Vosk transcreve a fala contínua e as habilidades
casam por palavra-chave ("Orion, que horas são" já funciona).
"""
import os
from abc import ABC, abstractmethod
from typing import List, Optional


class WakeWordBackend(ABC):
    """Interface para backends de wake word."""

    @abstractmethod
    def process(self, audio_frame: bytes) -> bool:
        """Processa frame de áudio. Retorna True se wake word detectada."""

    @abstractmethod
    def reset(self) -> None:
        """Reseta estado interno."""

    @property
    @abstractmethod
    def wake_words(self) -> List[str]:
        """Lista de wake words configuradas."""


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
            print("(PORCUPINE_ACCESS_KEY não definido — sem wake word nativa)")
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


def criar_wake_word(preferencia: str = "auto") -> Optional[WakeWordBackend]:
    """Fábrica: devolve o detector de wake word, ou None se não houver.

    Devolver None é proposital: sem access key não existe detector que
    valha o custo, e o pipeline segue sem wake word.
    """
    pref = preferencia.lower().strip()
    if pref not in ("auto", "porcupine", ""):
        print(f"(wake word '{preferencia}' não existe — usando Porcupine ou nada)")

    detector = PorcupineWakeWord()
    return detector if detector._porcupine is not None else None
