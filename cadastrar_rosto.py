"""Cadastro do DONO: rode uma vez, fique na frente da câmera e sorria.

Uso:
    python cadastrar_rosto.py            (usa o nome do .env, ORION_DONO)
    python cadastrar_rosto.py SeuNome    (nome sobrescrito na hora)
"""
import sys
import time
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent))

from orion.banco_pessoas import BancoDePessoas
from orion.config import NOME_DO_DONO, RAIZ
from orion.visao import PASTA_HAAR

META_DE_FOTOS = 25


def main() -> None:
    nome = sys.argv[1] if len(sys.argv) > 1 else NOME_DO_DONO
    banco = BancoDePessoas(RAIZ / "pessoas")

    if banco.existe(nome):
        print(f"{nome} já está no banco. Apague a pasta pessoas/ pra recadastrar.")
        return

    camera = cv2.VideoCapture(0)
    if not camera.isOpened():
        print("Não encontrei a câmera. Conecte uma webcam e rode de novo.")
        return

    detector = cv2.CascadeClassifier(PASTA_HAAR)
    print(f"Olá! Fique bem na frente da câmera, {nome}.")
    print(f"Capturando {META_DE_FOTOS} retratos... mexa um pouco o rosto pra variar.")

    retratos = []
    while len(retratos) < META_DE_FOTOS:
        ok, frame = camera.read()
        if not ok:
            continue
        cinza = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        rostos = detector.detectMultiScale(cinza, 1.2, 5)
        if len(rostos) > 0:
            x, y, l, a = max(rostos, key=lambda r: r[2] * r[3])
            cv2.rectangle(frame, (x, y), (x + l, y + a), (34, 211, 238), 2)
            cv2.imshow("Cadastro do Orion — aperte q pra cancelar", frame)
            if len(retratos) == 0 or time.time() - retratos[-1][1] > 0.25:
                retratos.append((cv2.resize(cinza[y:y + a, x:x + l], (200, 200)), time.time()))
            print(f"  retrato {len(retratos)}/{META_DE_FOTOS}", end="\r")
        if cv2.waitKey(1) & 0xFF == ord("q"):
            camera.release()
            cv2.destroyAllWindows()
            print("\nCancelado.")
            return

    camera.release()
    cv2.destroyAllWindows()

    principal, _ = retratos[0]
    banco.adicionar(nome, principal, dono=True)
    for extra, _ in retratos[1:]:
        banco.reforcar(nome, extra)
    print(f"\nPronto! {nome} está cadastrado como dono. Rode: python main.py")


if __name__ == "__main__":
    main()
