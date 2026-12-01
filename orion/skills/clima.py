"""Skill de clima usando o Open-Meteo (sem chave de API).

Antes esta skill dependia de `OPENWEATHER_API_KEY`. Agora ela consulta
duas APIs públicas e gratuitas:

1. geocoding — transforma "São Paulo" em latitude/longitude;
2. forecast — devolve temperatura, sensação, umidade, vento e o código
   do tempo (código WMO traduzido para português).

O cliente HTTP entra por injeção de dependência. Nos testes entra um
cliente falso; na apresentação entra o cliente real com `requests`.
"""
import re
from typing import Any, Dict

from orion.skills import SkillBase, SkillManifest


CODIGOS_CLIMA: Dict[int, str] = {
    0: "céu limpo",
    1: "quase limpo",
    2: "parcialmente nublado",
    3: "nublado",
    45: "nevoeiro",
    48: "nevoeiro com geada",
    51: "garoa leve",
    53: "garoa",
    55: "garoa forte",
    56: "garoa congelante",
    57: "garoa congelante forte",
    61: "chuva fraca",
    63: "chuva",
    65: "chuva forte",
    66: "chuva congelante",
    67: "chuva congelante forte",
    71: "neve fraca",
    73: "neve",
    75: "neve forte",
    77: "flocos de neve",
    80: "pancadas de chuva",
    81: "pancadas de chuva",
    82: "pancadas de chuva fortes",
    85: "neve fraca",
    86: "neve forte",
    95: "tempestade",
    96: "tempestade com granizo",
    99: "tempestade com granizo forte",
}


class ClienteOpenMeteo:
    """Cliente real das duas APIs do Open-Meteo (sem chave)."""

    def geocodificar(self, cidade: str) -> list[Dict[str, Any]]:
        import requests

        resposta = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={
                "name": cidade,
                "count": 1,
                "language": "pt",
                "format": "json",
            },
            timeout=10,
        )
        resposta.raise_for_status()
        return resposta.json().get("results", [])

    def clima_atual(self, latitude: float, longitude: float) -> Dict[str, Any]:
        import requests

        resposta = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": latitude,
                "longitude": longitude,
                "current": (
                    "temperature_2m,relative_humidity_2m,"
                    "apparent_temperature,precipitation,"
                    "weather_code,wind_speed_10m"
                ),
                "timezone": "America/Sao_Paulo",
            },
            timeout=10,
        )
        resposta.raise_for_status()
        return resposta.json()


class SkillClima(SkillBase):
    """Skill: consulta clima atual por cidade, sem chave de API."""

    publico = True
    MANIFEST = SkillManifest(
        nome="clima",
        versao="1.1.0",
        descricao="Consulta clima atual e previsão para uma cidade (Open-Meteo)",
        comandos=["clima", "tempo", "temperatura", "previsão", "previsao", "chuva", "sol"],
        requer_internet=True,
        tags=["clima", "informação", "externo"],
        config_schema={
            "cidade_padrao": {"type": "string", "default": "São Paulo"},
        },
    )

    def __init__(self, config: Dict = None, cerebro=None, boca=None, cliente=None):
        super().__init__(config, cerebro, boca)
        self.cidade_padrao = self.config.get("cidade_padrao", "São Paulo")
        self.__cliente = cliente or ClienteOpenMeteo()

    def sabe_executar(self, comando: str) -> bool:
        """Só aceita se a frase FALA de clima.

        Antes bastava ter "em/na/no/para" em qualquer lugar — então
        "o que é polimorfismo em uma frase?" caía aqui e o Orion
        respondia sobre temperatura. Agora a palavra de clima é
        obrigatória; o padrão "clima em X" só ajuda a achar a cidade.
        """
        comando_lower = comando.lower()

        explicitas = ("clima", "temperatura", "previsão", "previsao",
                      "chuva", "chover", "chovendo", "umidade", "vento",
                      "frio", "calor", "ensolarado", "nublado")
        if any(p in comando_lower for p in explicitas):
            return True

        # "tempo" é ambíguo (tempo de espera, tempo verbal...): só vale
        # quando a frase tem cara de pergunta de meteorologia.
        if "tempo" in comando_lower:
            contexto_de_clima = ("hoje", "agora", "está", "esta", "vai",
                                 "faz", "como", "previsão", "previsao")
            return any(c in comando_lower for c in contexto_de_clima)

        return False

    def _extrair_cidade(self, comando: str) -> str:
        """Extrai cidade do comando, sem deixar 'hoje' no nome."""
        comando_lower = comando.lower()
        padroes = [
            r"clima\s+(?:em|para|na|no)\s+([\w\sà-ÿ]+)",
            r"tempo\s+(?:em|para|na|no)\s+([\w\sà-ÿ]+)",
            r"temperatura\s+(?:em|para|na|no)\s+([\w\sà-ÿ]+)",
            r"previs[aã]o\s+(?:em|para|na|no)\s+([\w\sà-ÿ]+)",
            r"como\s+est[aá]\s+(?:em|para|na|no)\s+([\w\sà-ÿ]+)",
        ]

        for padrao in padroes:
            encontrado = re.search(padrao, comando_lower)
            if encontrado:
                return self.__limpar_cidade(encontrado.group(1))

        return self.cidade_padrao

    @staticmethod
    def __limpar_cidade(texto: str) -> str:
        cidade = texto.strip(" ?,.;:!").strip()
        # A fala vem com enchimento: "clima em São Paulo hoje".
        cidade = re.sub(
            r"\b(hoje|agora|amanha|amanhã|atualmente|atual|depois|tarde|noite)\b.*$",
            "", cidade,
        ).strip(" ?,.;:!").strip()
        return cidade.title() if cidade else "São Paulo"

    @staticmethod
    def descrever_codigo(codigo: Any) -> str:
        try:
            return CODIGOS_CLIMA.get(int(codigo), "condição não identificada")
        except (TypeError, ValueError):
            return "condição não identificada"

    def execute(self, comando: str, contexto: Dict) -> str:
        cidade = self._extrair_cidade(comando)

        try:
            lugares = self.__cliente.geocodificar(cidade)
        except Exception:
            return "A consulta de clima não respondeu agora, chefe."

        if not lugares:
            return f"Não achei a cidade {cidade}."

        lugar = lugares[0]
        try:
            dados = self.__cliente.clima_atual(lugar["latitude"], lugar["longitude"])
        except Exception:
            return "A consulta de clima não respondeu agora, chefe."

        atual = dados.get("current", {})
        if not atual:
            return "A API de clima não devolveu dados atuais."

        descricao = self.descrever_codigo(atual.get("weather_code"))
        temperatura = atual.get("temperature_2m")
        sensacao = atual.get("apparent_temperature")
        umidade = atual.get("relative_humidity_2m")
        vento = atual.get("wind_speed_10m")

        if temperatura is None:
            return "A API de clima não devolveu a temperatura."

        def numero_br(valor: Any, casas: int = 1) -> str:
            return f"{float(valor):.{casas}f}".replace(".", ",")

        parte_temp = f"{numero_br(temperatura)} °C"
        if sensacao is not None:
            parte_temp += f" (sensação de {numero_br(sensacao)} °C)"
        parte_extra = []
        if umidade is not None:
            parte_extra.append(f"umidade {umidade}%")
        if vento is not None:
            parte_extra.append(f"vento a {numero_br(vento, 0)} km/h")
        sufixo = f". {', '.join(parte_extra)}." if parte_extra else "."

        return (
            f"Clima em {lugar.get('name', cidade)}: {descricao}. "
            f"Temperatura {parte_temp}{sufixo}"
        )