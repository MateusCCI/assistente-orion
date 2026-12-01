"""Olhos do Orion: enxergam pela câmera e reconhecem rostos.

A classe Camera é DONA do hardware: abre a webcam uma única vez e
serve o mesmo vídeo para a visão E para a janela. Sem ela, os dois
brigariam pela câmera (só um programa por vez consegue ler
/dev/video0 — como duas pessoas puxando o mesmo cabo de rede).
"""
import threading
from abc import ABC, abstractmethod
from pathlib import Path

import cv2

def _caminho_do_haar() -> str:
    """O OpenCV 5 do pip vem SEM a lupa (cascade). Guardamos a nossa."""
    propria = Path(__file__).parent / "dados" / "haarcascade_frontalface_default.xml"
    if propria.exists():
        return str(propria)
    return str(Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml")


PASTA_HAAR = _caminho_do_haar()


class Camera:
    """Lê a webcam numa thread própria; nunca trava o assistente."""

    def __init__(self, indice: int = 0):
        self.__captura = cv2.VideoCapture(indice)
        self.__ligada = self.__captura.isOpened()
        self.__lock = threading.Lock()
        self.__frame = None
        self.__parar = threading.Event()
        self.__thread = None
        if self.__ligada:
            self.__thread = threading.Thread(target=self.__capturar, daemon=True)
            self.__thread.start()

    @property
    def ligada(self) -> bool:
        return self.__ligada

    def ultimo_frame(self):
        """Cópia do frame mais recente (ou None se ainda não houver)."""
        with self.__lock:
            return None if self.__frame is None else self.__frame.copy()

    def parar(self) -> None:
        """Encerra a thread ANTES de soltar a câmera.

        Ordem importa: soltar a câmera com a thread ainda dentro do
        read() fazia o Python abortar ao fechar o app
        ("FATAL: exception not rethrown").
        """
        self.__ligada = False
        self.__parar.set()
        if self.__thread is not None:
            self.__thread.join(timeout=2.0)
        if self.__thread is None or not self.__thread.is_alive():
            self.__captura.release()

    def __capturar(self) -> None:
        while self.__ligada and not self.__parar.is_set():
            ok, frame = self.__captura.read()
            if ok:
                with self.__lock:
                    self.__frame = frame
            self.__parar.wait(0.03)


class Visao(ABC):
    """Contrato: toda visão sabe dizer QUEM está na frente da câmera."""

    @abstractmethod
    def identificar(self) -> str:
        """Nome da pessoa, ou 'desconhecido' / 'ninguem' / 'sem_visao'."""

    @abstractmethod
    def frame(self):
        """Frame atual pra desenhar na janela (None se nada)."""

    @abstractmethod
    def ultimo_rosto(self):
        """Retrato do rosto mais recente — a 'foto discreta' do professor."""

    def encerrar(self) -> None:
        """Solta recursos (câmera, threads). Padrão: nada a soltar.

        A visão que usa hardware sobrescreve; quem não usa herda vazio,
        assim o Assistente pode chamar encerrar() sem saber o tipo exato.
        """


class VisaoOpenCV(Visao):
    """Visão real: Haar (achar o rosto) + LBPH (reconhecer quem é).

    O LBPH guarda um 'crachá matemático' de cada pessoa cadastrada
    (padrões de luz e sombra do rosto) e compara os crachás. Local,
    leve e funciona offline — ideal pra apresentação.
    """

    LIMIAR_DE_CONFIANCA = 70.0

    def __init__(self, camera: Camera, banco):
        self.__camera = camera
        self.__banco = banco
        self.__detector = cv2.CascadeClassifier(PASTA_HAAR)
        self.__ultimo_rosto = None

    def identificar(self) -> str:
        frame = self.__camera.ultimo_frame()
        if frame is None:
            return "ninguem"
        cinza = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        rostos = self.__detector.detectMultiScale(cinza, 1.2, 5)
        if len(rostos) == 0:
            return "ninguem"
        x, y, l, a = max(rostos, key=lambda r: r[2] * r[3])
        retrato = cv2.resize(cinza[y:y + a, x:x + l], (200, 200))
        self.__ultimo_rosto = retrato
        nome, confianca = self.__banco.reconhecer(retrato)
        if nome is None:
            return "desconhecido"
        self.__banco.reforcar(nome, retrato)
        return nome

    def frame(self):
        return self.__camera.ultimo_frame()

    def ultimo_rosto(self):
        return self.__ultimo_rosto

    def encerrar(self) -> None:
        """Solta a webcam: para a thread de captura e libera o dispositivo."""
        self.__camera.parar()


class VisaoCega(Visao):
    """Plano B: sem câmera (ou câmera desligada), a visão honestamente
    diz que não enxerga — o resto do assistente segue pelo teclado."""

    def identificar(self) -> str:
        return "sem_visao"

    def frame(self):
        return None

    def ultimo_rosto(self):
        return None


def criar_visao(banco, indice: int = 0) -> Visao:
    """Fábrica: entrega a visão real se houver câmera; senão, a cega."""
    # Alguns notebooks expõem mais de um /dev/video. Tentamos os dois
    # primeiros índices para não perder a webcam quando o 0 é só
    # metadado ou está ocupado.
    for tentativa in (indice, indice + 1):
        try:
            camera = Camera(tentativa)
            if camera.ligada:
                return VisaoOpenCV(camera, banco)
            camera.parar()
        except Exception:
            pass
    return VisaoCega()
