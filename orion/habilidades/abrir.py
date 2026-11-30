"""Habilidade de mão: abre programas e sites do sistema.

Regra de segurança de propósito: o Orion só abre o que está NO
DICIONÁRIO. A fala é tratada como DADO, nunca como comando — se
alguém pedir pra abrir algo malicioso, ele responde que não conhece.
"""
import subprocess
import webbrowser

from .base import Habilidade

ARTIGOS = ("o", "a", "os", "as", "um", "uma", "meu", "minha", "novo", "nova")


class AbrirCoisa(Habilidade):
    nome = "abrir"

    APLICATIVOS = {
        "calculadora": ["gnome-calculator"],
        "editor de texto": ["gnome-text-editor"],
        "arquivos": ["nautilus"],
        "navegador": ["xdg-open", "https://duckduckgo.com"],
        "terminal": ["gnome-terminal"],
        "central de configurações": ["gnome-control-center"],
        "monitor do sistema": ["gnome-system-monitor"],
    }
    SITES = {
        "youtube": "https://www.youtube.com",
        "google": "https://www.google.com",
        "gmail": "https://mail.google.com",
        "wikipedia": "https://pt.wikipedia.org",
        "gemini": "https://gemini.google.com",
        "github": "https://github.com",
    }

    def sabe_executar(self, frase: str) -> bool:
        """Compara a PRIMEIRA PALAVRA — 'abraço' não é ordem de abrir."""
        tokens = frase.lower().strip().split()
        return bool(tokens) and tokens[0] in ("abre", "abra", "abrir")

    def executar(self, frase: str) -> str:
        alvo = self.__extrair_alvo(frase)
        if alvo in self.APLICATIVOS:
            try:
                # start_new_session + DEVNULL: o programa aberto não fica
                # "pendurado" no terminal do Orion (antes ele segurava a
                # saída do app até você fechar a calculadora).
                subprocess.Popen(
                    self.APLICATIVOS[alvo],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
                return f"Abrindo {alvo}, chefe."
            except FileNotFoundError:
                return f"Esse sistema não tem o programa '{alvo}' instalado."
        if alvo in self.SITES:
            webbrowser.open(self.SITES[alvo])
            return f"Abrindo {alvo} no navegador."
        return (
            f"Ainda não sei abrir '{alvo}'. "
            "Me ensine: adicione no dicionário da classe AbrirCoisa."
        )

    def __extrair_alvo(self, frase: str) -> str:
        """Corta verbo e artigos: 'abre o youtube' → 'youtube'."""
        tokens = frase.lower().strip().split()
        if tokens and tokens[0] in ("abre", "abra", "abrir"):
            tokens.pop(0)
        while tokens and tokens[0] in ARTIGOS:
            tokens.pop(0)
        return " ".join(tokens)
