"""Ouvidos do Orion: transformam voz em texto.

Se o microfone falhar (ou estiver desligado), os Ouvidos não
quebram: caem automaticamente pra digitação. À prova de demo.

O import da biblioteca acontece só quando o microfone é usado de
verdade (import atrasado): assim o modo texto — e os testes —
funcionam mesmo sem as bibliotecas de áudio instaladas.
"""


class Ouvidos:
    """Escuta o microfone; sabe pedir socorro (digitação) se precisar."""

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

    @property
    def ligado(self) -> bool:
        return self.__ligado

    def alternar(self) -> bool:
        """Botão da janela: liga/desliga o microfone."""
        self.__ligado = not self.__ligado
        return self.__ligado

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
