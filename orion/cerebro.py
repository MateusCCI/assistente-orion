"""Cérebro do Orion: quem pensa nas respostas de conversa livre.

A classe Cerebro é ABSTRATA: define o contrato (responder), mas não
sabe pensar. Os filhos pensam cada um do seu jeito — e o
CerebroEmCascata tenta um a um até alguém responder.
"""
import os
from abc import ABC, abstractmethod


class Cerebro(ABC):
    """Contrato: todo cérebro precisa responder uma pergunta."""

    @abstractmethod
    def responder(self, pergunta: str, historico: list[dict]) -> str:
        """Recebe a pergunta e o histórico; devolve a resposta pronta."""


class AgnesCerebro(Cerebro):
    """Cérebro pela plataforma Agnes (preferida do dono).

    Fala o 'idioma OpenAI' (chat/completions). Se a Agnes mudar o
    endereço ou o nome do modelo, ajusta no .env sem tocar no código:
    AGNES_BASE_URL e AGNES_MODELO.
    """

    def __init__(self, api_key: str, base_url: str, modelo: str, personalidade: str):
        from openai import OpenAI

        self.__cliente = OpenAI(api_key=api_key, base_url=base_url)
        self.__modelo = modelo
        self.__personalidade = personalidade

    def responder(self, pergunta: str, historico: list[dict]) -> str:
        resposta = self.__cliente.chat.completions.create(
            model=self.__modelo,
            messages=[
                {"role": "system", "content": self.__personalidade},
                *self.__historico_para_api(historico),
                {"role": "user", "content": pergunta},
            ],
            max_tokens=300,
        )
        return (resposta.choices[0].message.content or "").strip() or "Fiquei mudo, chefe."

    @staticmethod
    def __historico_para_api(historico: list[dict]) -> list[dict]:
        return [
            {"role": "assistant" if fala["quem"] == "orion" else "user",
             "content": fala["texto"]}
            for fala in historico[-8:]
        ]


class NvidiaCerebro(Cerebro):
    """Cérebro da plataforma NVIDIA (NIM), compatível com OpenAI.

    O StepFun responde bem perguntas que exigem pesquisa na web, então
    ele entra na frente da cascata quando `NVIDIA_API_KEY` existe.
    """

    def __init__(self, api_key: str, base_url: str, modelo: str, personalidade: str):
        from openai import OpenAI

        self.__cliente = OpenAI(api_key=api_key, base_url=base_url)
        self.__modelo = modelo
        self.__personalidade = personalidade

    def responder(self, pergunta: str, historico: list[dict]) -> str:
        resposta = self.__cliente.chat.completions.create(
            model=self.__modelo,
            messages=[
                {"role": "system", "content": self.__personalidade},
                *self.__historico_para_api(historico),
                {"role": "user", "content": pergunta},
            ],
            # O Step 5 Preview usa uma parte dos tokens para raciocinar.
            # Com 300 ele às vezes acabava o espaço antes da resposta final.
            max_tokens=900,
        )
        conteudo = getattr(resposta.choices[0].message, "content", None)
        if not (conteudo or "").strip():
            # Sem texto final, o cérebro não serviu: levanta erro para a
            # cascata tentar Agnes/Gemini em vez de travar a resposta.
            raise RuntimeError("NVIDIA devolveu apenas raciocínio, sem resposta final.")
        return conteudo.strip()

    @staticmethod
    def __historico_para_api(historico: list[dict]) -> list[dict]:
        return [
            {"role": "assistant" if fala["quem"] == "orion" else "user",
             "content": fala["texto"]}
            for fala in historico[-8:]
        ]


class GeminiCerebro(Cerebro):
    """Cérebro online do Google. O import é atrasado: a biblioteca só
    entra na memória quando este cérebro é usado de verdade."""

    def __init__(self, api_key: str, personalidade: str, modelo: str):
        from google import genai

        self.__cliente = genai.Client(api_key=api_key)
        self.__personalidade = personalidade
        self.__modelo = modelo

    def responder(self, pergunta: str, historico: list[dict]) -> str:
        from google.genai import types

        # O Gemini fala em "user"/"model": o histórico vira o começo da
        # conversa. Sem isso, o Orion esquecia o que foi dito há 2 falas
        # sempre que a Agnes caía e ele trocava de cérebro.
        conteudo = [
            types.Content(
                role="model" if fala["quem"] == "orion" else "user",
                parts=[types.Part(text=fala["texto"])],
            )
            for fala in historico[-8:]
        ]
        conteudo.append(
            types.Content(role="user", parts=[types.Part(text=pergunta)])
        )
        resposta = self.__cliente.models.generate_content(
            model=self.__modelo,
            contents=conteudo,
            config=types.GenerateContentConfig(
                system_instruction=self.__personalidade,
            ),
        )
        return (resposta.text or "").strip() or "Fiquei sem palavras, chefe."


class EcoCerebro(Cerebro):
    """Cérebro offline (última linha de defesa): respostas prontas.

    Usado quando todos os cérebros online falharam. O resto do
    projeto não percebe a troca — é o polimorfismo trabalhando.
    """

    def responder(self, pergunta: str, historico: list[dict]) -> str:
        frase = pergunta.lower()
        if any(p in frase for p in ("olá", "ola", "oi", "bom dia", "boa tarde", "boa noite")):
            return "Olá, chefe. Estou de plantão no modo econômico."
        if any(p in frase for p in ("tchau", "até logo", "ate logo")):
            return "Até a próxima, chefe."
        return (
            "Meus cérebros online estão fora do ar agora, chefe. "
            "Enquanto isso, minhas habilidades continuam de plantão: "
            "peça a hora, uma música, uma pesquisa ou pra abrir alguma coisa."
        )


class CerebroEmCascata(Cerebro):
    """Padrão Chain of Responsibility: tenta os cérebros em ordem.

    Se a Agnes estiver em pico, cai pro Gemini; se a internet cair
    por completo, o Eco responde. O Orion nunca fica mudo.
    """

    def __init__(self, cerebros: list[Cerebro]):
        self.__cerebros = cerebros

    def responder(self, pergunta: str, historico: list[dict]) -> str:
        for cerebro in self.__cerebros:
            try:
                return cerebro.responder(pergunta, historico)
            except Exception:
                continue
        return "Não consegui pensar agora, chefe. Tente de novo em instantes."


def criar_cerebro(config: dict) -> Cerebro:
    """Fábrica: monta a cascata com os cérebros que têm chave.

    Ordem atual: NVIDIA/StepFun → Agnes → Gemini → Eco. A NVIDIA é a
    principal quando existe chave. O Eco nunca falta — é o último plano.
    """
    cerebros: list[Cerebro] = []
    # NVIDIA/StepFun primeiro: é o cérebro principal escolhido pelo dono.
    if config.get("nvidia_api_key"):
        cerebros.append(
            NvidiaCerebro(
                config["nvidia_api_key"],
                config["nvidia_base_url"],
                config["nvidia_modelo"],
                config["personalidade"],
            )
        )
    if config.get("agnes_api_key"):
        cerebros.append(
            AgnesCerebro(
                config["agnes_api_key"],
                config["agnes_base_url"],
                config["agnes_modelo"],
                config["personalidade"],
            )
        )
    gemini_key = config.get("gemini_api_key", "")
    if gemini_key.startswith(("AIza", "AQ.")):
        cerebros.append(
            GeminiCerebro(gemini_key, config["personalidade"], config["gemini_modelo"])
        )
    cerebros.append(EcoCerebro())
    if len(cerebros) == 1:
        return cerebros[0]
    return CerebroEmCascata(cerebros)
