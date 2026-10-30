"""Banco de pessoas conhecidas: nomes, rostos e o modelo de
reconhecimento.

Requisito do professor: quando um visitante aparece, o Orion pergunta
o nome dele, tira UMA FOTO SEM ELE PERCEBER (o frame que a câmera já
estava vendo) e salva aqui. Quando a pessoa volta, o Orion a
reconhece e a chama pelo nome.
"""
import json
import threading
import unicodedata
from pathlib import Path

import cv2
import numpy as np

MAX_FOTOS_POR_PESSOA = 8


class BancoDePessoas:
    """Guarda pessoas em disco (JSON + fotos) e treina o LBPH na hora.

    O Lock existe porque a interface olha a câmera numa thread
    enquanto o assistente cadastra gente noutra: duas mãos no mesmo
    caderno precisam de regra de vez (thread-safety).
    """

    def __init__(self, pasta: Path):
        self.__pasta = pasta
        self.__pasta.mkdir(parents=True, exist_ok=True)
        self.__arquivo = pasta / "pessoas.json"
        self.__lock = threading.Lock()
        self.__pessoas = self.__carregar()
        self.__modelo = None
        self.__treinar()

    @property
    def pessoas(self) -> list[dict]:
        with self.__lock:
            return [dict(p) for p in self.__pessoas]

    def eh_dono(self, nome: str) -> bool:
        with self.__lock:
            return any(p["dono"] and p["nome"].lower() == nome.lower() for p in self.__pessoas)

    def existe(self, nome: str) -> bool:
        with self.__lock:
            return any(p["nome"].lower() == nome.lower() for p in self.__pessoas)

    def adicionar(self, nome: str, rosto, dono: bool = False) -> bool:
        """Cadastra uma pessoa com a foto tirada. Devolve True se novo."""
        with self.__lock:
            if any(p["nome"].lower() == nome.lower() for p in self.__pessoas):
                return False
            pasta_da_pessoa = self.__pasta / self.__slug(nome)
            pasta_da_pessoa.mkdir(exist_ok=True)
            self.__salvar_foto(pasta_da_pessoa, rosto)
            self.__pessoas.append(
                {
                    "nome": nome,
                    "dono": dono,
                    "pasta": str(pasta_da_pessoa.relative_to(self.__pasta)),
                }
            )
            self.__gravar()
        self.__treinar()
        return True

    def reforcar(self, nome: str, rosto) -> None:
        """Fotos extras, sem alarde: quanto mais ângulos, melhor o LBPH."""
        with self.__lock:
            pessoa = next(
                (p for p in self.__pessoas if p["nome"].lower() == nome.lower()),
                None,
            )
            if pessoa is None:
                return
            pasta_da_pessoa = self.__pasta / pessoa["pasta"]
            fotos = list(pasta_da_pessoa.glob("*.pgm"))
            if len(fotos) >= MAX_FOTOS_POR_PESSOA:
                return
            if fotos and self.__iguais(cv2.imread(str(fotos[-1]), 0), rosto):
                return
            self.__salvar_foto(pasta_da_pessoa, rosto)
        self.__treinar()

    def reconhecer(self, rosto) -> tuple[str | None, float]:
        """Devolve (nome, confiança) — confiança menor é melhor no LBPH."""
        with self.__lock:
            if self.__modelo is None or not self.__pessoas:
                return None, 999.0
            label, confianca = self.__modelo.predict(rosto)
            if 0 <= label < len(self.__pessoas):
                return self.__pessoas[label]["nome"], float(confianca)
            return None, float(confianca)

    def __treinar(self) -> None:
        with self.__lock:
            imagens, rotulos = [], []
            for indice, pessoa in enumerate(self.__pessoas):
                for foto in (self.__pasta / pessoa["pasta"]).glob("*.pgm"):
                    imagens.append(cv2.imread(str(foto), 0))
                    rotulos.append(indice)
            if not imagens:
                self.__modelo = None
                return
            modelo = cv2.face.LBPHFaceRecognizer_create()
            modelo.train(imagens, np.array(rotulos))
            self.__modelo = modelo

    @staticmethod
    def __iguais(ultima, nova) -> bool:
        if ultima is None or nova is None or ultima.shape != nova.shape:
            return False
        return float(np.mean(np.abs(ultima.astype(int) - nova.astype(int)))) < 3.0

    @staticmethod
    def __slug(nome: str) -> str:
        limpo = unicodedata.normalize("NFKD", nome)
        limpo = "".join(c for c in limpo if not unicodedata.combining(c))
        return "".join(c.lower() if c.isalnum() else "-" for c in limpo).strip("-")

    @staticmethod
    def __salvar_foto(pasta: Path, rosto) -> None:
        if rosto is None:
            return
        numero = len(list(pasta.glob("*.pgm"))) + 1
        cv2.imwrite(str(pasta / f"{numero:02d}.pgm"), rosto)

    def __carregar(self) -> list[dict]:
        if self.__arquivo.exists():
            try:
                return json.loads(self.__arquivo.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return []
        return []

    def __gravar(self) -> None:
        self.__arquivo.write_text(
            json.dumps(self.__pessoas, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
