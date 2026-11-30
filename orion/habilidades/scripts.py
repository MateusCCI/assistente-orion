"""Habilidades de programador: cria scripts e roda os que salvou.

Regras do professor: criar scripts e executar programas é direito
SÓ do dono — o Assistente barra qualquer outra pessoa antes de
chegar aqui, com aviso de voz e na tela.
"""
import re
import subprocess
import sys
import time
from pathlib import Path

from .base import Habilidade

VERBOS_CRIAR = {"cria", "criar", "gera", "gerar", "escreve", "escrever", "faz", "fazer"}
PALAVRAS_DE_SCRIPT = {"script", "código", "codigo", "programa", "função", "funcao"}
VERBOS_RODAR = {"roda", "rodar", "rode", "executa", "executar"}

EXTENSOES = {
    "python": "py", "py": "py", "javascript": "js", "js": "js",
    "java": "java", "typescript": "ts", "ts": "ts",
}


class CriarScript(Habilidade):
    nome = "criar script"

    def __init__(self, cerebro, pasta: Path):
        self.__cerebro = cerebro
        self.__pasta = pasta
        self.__pasta.mkdir(parents=True, exist_ok=True)

    def sabe_executar(self, frase: str) -> bool:
        tokens = frase.lower().strip().split()
        if not tokens or tokens[0] not in VERBOS_CRIAR:
            return False
        return any(palavra in tokens for palavra in PALAVRAS_DE_SCRIPT)

    def executar(self, frase: str) -> str:
        pedido = (
            "Você é um programador sênior. Gere APENAS um script pequeno que atenda "
            "ao pedido abaixo, em Python por padrão (ou JavaScript, se o pedido pedir). "
            "Responda SOMENTE com um bloco de código entre crases triplas começando "
            "com a linguagem. Não escreva mais nada fora do bloco.\n"
            "REGRAS DO SCRIPT (o assistente roda por voz, ninguém digita nada):\n"
            "- NUNCA use input(): o script é executado sozinho e travaria esperando.\n"
            "- Use valores de exemplo fixos e imprima o resultado com print.\n"
            "- Coloque um comentário no topo dizendo quais valores trocar.\n"
            f"Pedido: {frase}"
        )
        resposta = self.__cerebro.responder(pedido, [])
        casado = re.search(r"```(\w+)?\n(.*?)```", resposta, re.S)
        if not casado:
            return "Não consegui escrever esse script agora, chefe."
        linguagem = (casado.group(1) or "python").lower()
        codigo = casado.group(2)
        extensao = EXTENSOES.get(linguagem, "txt")
        nome = f"script_{time.strftime('%H%M%S')}.{extensao}"
        arquivo = self.__pasta / nome
        arquivo.write_text(codigo, encoding="utf-8")
        return f"Script pronto, chefe: salvei em scripts_gerados/{nome}."

    @property
    def pasta(self) -> Path:
        return self.__pasta


class RodarScript(Habilidade):
    nome = "rodar script"

    def __init__(self, pasta: Path):
        self.__pasta = pasta

    def sabe_executar(self, frase: str) -> bool:
        tokens = frase.lower().strip().split()
        return bool(tokens) and tokens[0] in VERBOS_RODAR and "script" in tokens

    def executar(self, frase: str) -> str:
        termo = self.__extrair_nome(frase)
        arquivos = sorted(
            list(self.__pasta.glob("*.py")) + list(self.__pasta.glob("*.js")),
            key=lambda a: a.stat().st_mtime,
        )
        if termo:
            arquivos = [a for a in arquivos if termo in a.name.lower()] or arquivos[-1:]
        if not arquivos:
            return "Não tenho nenhum script salvo ainda, chefe."
        arquivo = arquivos[-1]
        try:
            comando = (
                [sys.executable, str(arquivo)]
                if arquivo.suffix == ".py"
                else ["node", str(arquivo)]
            )
            resultado = subprocess.run(
                comando, capture_output=True, text=True, timeout=15, check=False,
                # stdin fechado: se o script tiver input(), ele falha na hora
                # em vez de ficar esperando alguém digitar no meio da demo.
                stdin=subprocess.DEVNULL,
            )
            saida = (resultado.stdout or resultado.stderr or "").strip()
            resumo = saida[:200] + ("..." if len(saida) > 200 else "")
            return f"Rodei {arquivo.name}. Resultado: {resumo}" if resumo else f"Rodei {arquivo.name} e ele não imprimiu nada."
        except FileNotFoundError:
            return f"Não achei o interpretador pra rodar {arquivo.name}."
        except subprocess.TimeoutExpired:
            return f"{arquivo.name} demorou demais e eu interrompi."

    @staticmethod
    def __extrair_nome(frase: str) -> str:
        tokens = frase.lower().strip().split()
        return " ".join(
            t for t in tokens[1:] if t not in ("o", "a", "script", "script.")
        )
