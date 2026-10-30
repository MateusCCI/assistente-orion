"""Habilidade de DJ: acha a música no YouTube e toca.

O Orion SUGERE o que achou antes de abrir — transparência total:
'Encontrei X. Tocando agora, chefe.' Se a busca falha, abre a
página de resultados pra você escolher na mão.
"""
import json
import subprocess
import webbrowser
from urllib.parse import quote_plus

from .base import Habilidade

VERBOS = {"toca", "tocar", "põe", "poe", "bota", "coloca"}
ENFEITES = {"a", "o", "música", "musica", "pra", "pro", "um", "uma"}


class TocarMusica(Habilidade):
    nome = "dj"

    def sabe_executar(self, frase: str) -> bool:
        tokens = frase.lower().strip().split()
        return bool(tokens) and tokens[0] in VERBOS

    def executar(self, frase: str) -> str:
        busca = self.__extrair_busca(frase)
        if not busca:
            return "Tocar o quê, chefe? Diga o nome de uma música ou artista."
        musica = self.__achar_no_youtube(busca)
        if musica:
            webbrowser.open(musica["url"])
            return f"Encontrei {musica['titulo']}. Tocando agora, chefe."
        webbrowser.open(
            "https://www.youtube.com/results?search_query=" + quote_plus(busca)
        )
        return "Não achei a faixa exata; abri a busca no YouTube pra você escolher."

    def __extrair_busca(self, frase: str) -> str:
        """'põe pra tocar música do racionais' → 'do racionais'."""
        tokens = frase.lower().strip().split()
        while tokens and tokens[0] in VERBOS | ENFEITES:
            tokens.pop(0)
        return " ".join(tokens)

    def __achar_no_youtube(self, busca: str) -> dict | None:
        """Usa o yt-dlp pra achar o primeiro vídeo da busca."""
        try:
            resultado = subprocess.run(
                ["yt-dlp", f"ytsearch1:{busca}", "-j", "--no-warnings"],
                capture_output=True,
                text=True,
                timeout=12,
                check=True,
            )
            dados = json.loads(resultado.stdout)
            url = dados.get("webpage_url")
            if not url:
                return None
            titulo = dados.get("title", busca)
            if len(titulo) > 60:
                titulo = titulo[:57] + "..."
            return {"titulo": titulo, "url": url}
        except Exception:
            return None
