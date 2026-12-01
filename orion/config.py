"""Configurações do Orion: identidade, personalidade e ajustes.

Tudo que pode mudar de um semestre pro outro mora aqui: nome,
senha do dono, modelo do Gemini. As outras classes apenas LÊEM
estes valores, nunca os repetem.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# Pasta raiz do projeto (este arquivo fica em orion/config.py)
RAIZ = Path(__file__).resolve().parent.parent

# Carrega variáveis do arquivo .env (chave da API, senha personalizada)
load_dotenv(RAIZ / ".env")

NOME = "Orion"

# O que o professor chama por nome
NOME_DO_DONO = os.getenv("ORION_DONO", "Mateus")

# Como o Orion chama o dono nas respostas
APELIDO_DO_DONO = "chefe"

# Frase que identifica o dono (o "reconhecimento fácil" da spec).
# Pode ser trocada no .env com ORION_SENHA.
SENHA_DO_DONO = os.getenv("ORION_SENHA", "orion destravar")

# Cérebro Agnes (preferido do dono) — caminho descoberto em 2026-10-27
AGNES_API_KEY = os.getenv("AGNES_API_KEY", "")
AGNES_BASE_URL = os.getenv("AGNES_BASE_URL", "https://apihub.agnes-ai.com/v1")
AGNES_MODELO = os.getenv("AGNES_MODELO", "agnes-2.5-flash")

# Cérebro NVIDIA (StepFun) — agora é o PRIMEIRO da cascata quando existe chave.
NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY", "")
NVIDIA_BASE_URL = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
NVIDIA_MODELO = os.getenv("NVIDIA_MODELO", "stepfun-ai/step-5-preview")

# A chave gratuita do Gemini vem de https://aistudio.google.com/apikey
# (reconhecível pelo prefixo AIza — outros formatos são rejeitados)
API_KEY = os.getenv("ORION_API_KEY", "")

# Modelo gratuito do Gemini (pode ser trocado sem mexer nas classes).
# "latest" aponta sempre pro modelo mais novo da família, então não
# quebra quando o Google aposenta uma versão (ex: 2.5-flash saiu do ar).
# Escolhi o LITE (2026-10-30): os modelos "flash" cheios andam devolvendo
# 503/504 de sobrecarga; o lite responde na hora e basta pras respostas
# curtas do Orion. Se um dia quiser mais capacidade, troque a linha.
MODELO_GEMINI = "gemini-flash-lite-latest"

# Qual voz preferir: "edge-antonio" (natural, online), "piper" (neural
# offline) ou "silenciosa". Se a preferida não estiver disponível, a
# fábrica escolhe a melhor que existir (ver orion/boca.py).
BOCA_PREFERIDA = os.getenv("ORION_VOZ", "edge-antonio")

# Pastas de dados do projeto
PASTA_CONVERSAS = RAIZ / "conversas"
PASTA_PESSOAS = RAIZ / "pessoas"
PASTA_SCRIPTS = RAIZ / "scripts_gerados"

# Modelo do Vosk (transcrição offline). O caminho é DERIVADO da raiz do
# projeto, não fixo no .env: assim o projeto roda em qualquer pasta e o
# Vosk nunca "desaparece" se alguém esquecer de carregar o .env antes.
MODELO_VOSK = Path(
    os.getenv("VOSK_MODEL_PATH") or RAIZ / "scripts" / "models" / "vosk-model-pt-br"
)

# A personalidade define o "jeito de ser" das respostas
PERSONALIDADE = (
    f"Você é {NOME}, um assistente pessoal que vive no computador do seu dono, "
    f"que se chama {NOME_DO_DONO} e você o trata pelo nome. Regras: responda "
    "sempre em português do Brasil, com frases curtas e diretas, no máximo 3 "
    "frases por resposta. Você tem um humor sutil de assistente de filme de "
    "ficção científica: prestativo, levemente sarcástico, mas nunca "
    "desrespeitoso. Não use emojis. Não se apresente em toda resposta. "
    "Se não souber algo, admita sem inventar. Visitantes merecem educação, "
    "mas não têm autorização de comando. Se a pergunta exigir dados em "
    "tempo real (cotação, clima, notícias) e você não tiver a resposta, "
    "sugira: 'peça pesquisa <assunto>' para eu buscar na web."
)
