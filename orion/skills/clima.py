"""Skill de exemplo: Clima (requer API key).

Para usar:
1. Obtenha API key gratuita em https://openweathermap.org/api
2. Configure OPENWEATHER_API_KEY no .env
3. A skill será carregada automaticamente
"""
import os
import re
import requests
from typing import Dict
from orion.skills import SkillBase, SkillManifest


class SkillClima(SkillBase):
    """Skill: consulta clima atual e previsão."""

    MANIFEST = SkillManifest(
        nome="clima",
        versao="1.0.0",
        descricao="Consulta clima atual e previsão para uma cidade",
        comandos=["clima", "tempo", "temperatura", "previsão", "previsao", "chuva", "sol"],
        requer_internet=True,
        tags=["clima", "informação", "externo"],
        config_schema={
            "cidade_padrao": {"type": "string", "default": "São Paulo"},
            "unidades": {"type": "string", "enum": ["metric", "imperial"], "default": "metric"},
        },
    )

    def __init__(self, config: Dict = None, cerebro=None, boca=None):
        super().__init__(config, cerebro, boca)
        self.api_key = os.environ.get("OPENWEATHER_API_KEY")
        self.cidade_padrao = self.config.get("cidade_padrao", "São Paulo")
        self.unidades = self.config.get("unidades", "metric")
        self.base_url = "https://api.openweathermap.org/data/2.5"

    def sabe_executar(self, comando: str) -> bool:
        """Só aceita se a frase FALA de clima.

        Antes bastava ter "em/na/no/para" em qualquer lugar — então
        "o que é polimorfismo em uma frase?" caía aqui e o Orion
        respondia sobre temperatura. Agora a palavra de clima é
        obrigatória; o padrão "clima em X" só ajuda a achar a cidade.
        """
        comando_lower = comando.lower()

        # Palavras que só existem no assunto clima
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
        """Extrai nome da cidade do comando."""
        import re
        comando_lower = comando.lower()

        # Padrões: "clima em São Paulo", "tempo para Rio", "como está em BH"
        padroes = [
            r"clima\s+(?:em|para|na|no)\s+([\w\sà-ÿ]+)",
            r"tempo\s+(?:em|para|na|no)\s+([\w\sà-ÿ]+)",
            r"temperatura\s+(?:em|para|na|no)\s+([\w\sà-ÿ]+)",
            r"previs[aã]o\s+(?:em|para|na|no)\s+([\w\sà-ÿ]+)",
            r"como\s+est[aá]\s+(?:em|para|na|no)\s+([\w\sà-ÿ]+)",
        ]

        for padrao in padroes:
            match = re.search(padrao, comando_lower)
            if match:
                return match.group(1).strip().title()

        return self.cidade_padrao

    def _fallback_web(self, comando: str) -> str:
        """Sem chave do OpenWeather: busca na web e resume com o cérebro."""
        cidade = self._extrair_cidade(comando)
        termo = f"clima {cidade} hoje temperatura previsão"
        try:
            from ddgs import DDGS

            resultados = list(DDGS().text(termo, max_results=4))
        except Exception:
            return (
                "Não consegui ver o clima: configure OPENWEATHER_API_KEY no .env "
                "ou verifique sua internet."
            )
        if not resultados:
            return f"Não encontrei informações de clima para {cidade}."
        contexto = "\n".join(
            f"- {r.get('title', '')}: {r.get('body', '')}" for r in resultados
        )
        if self._cerebro is not None:
            try:
                return self._cerebro.responder(
                    f"Resuma em no máximo 2 frases curtas o clima atual em {cidade}, "
                    f"com base nestes dados da web:\n{contexto}",
                    [],
                )
            except Exception:
                pass
        return f"Clima em {cidade} (via web): {resultados[0].get('body', '')[:200]}"

    def _consultar_clima(self, cidade: str) -> Dict:
        """Consulta API OpenWeatherMap."""
        if not self.api_key:
            return {"erro": "API key não configurada (OPENWEATHER_API_KEY)"}

        try:
            # Geocoding para obter lat/lon
            geo_url = f"http://api.openweathermap.org/geo/1.0/direct"
            geo_params = {"q": cidade, "limit": 1, "appid": self.api_key}
            geo_resp = requests.get(geo_url, params=geo_params, timeout=10)
            geo_data = geo_resp.json()

            if not geo_data:
                return {"erro": f"Cidade '{cidade}' não encontrada"}

            lat, lon = geo_data[0]["lat"], geo_data[0]["lon"]
            cidade_nome = geo_data[0].get("name", cidade)

            # Clima atual
            weather_url = f"{self.base_url}/weather"
            weather_params = {
                "lat": lat, "lon": lon,
                "appid": self.api_key,
                "units": self.unidades,
                "lang": "pt_br"
            }
            weather_resp = requests.get(weather_url, params=weather_params, timeout=10)
            weather = weather_resp.json()

            return {
                "cidade": cidade_nome,
                "temperatura": weather["main"]["temp"],
                "sensacao": weather["main"]["feels_like"],
                "minima": weather["main"]["temp_min"],
                "maxima": weather["main"]["temp_max"],
                "umidade": weather["main"]["humidity"],
                "descricao": weather["weather"][0]["description"],
                "vento": weather["wind"]["speed"],
            }

        except requests.Timeout:
            return {"erro": "Timeout na consulta"}
        except Exception as e:
            return {"erro": f"Erro: {e}"}

    def execute(self, comando: str, contexto: Dict) -> str:
        # Sem chave do OpenWeather: cai pra busca na web (não trava o usuário).
        if not self.api_key:
            return self._fallback_web(comando)
        cidade = self._extrair_cidade(comando)
        resultado = self._consultar_clima(cidade)

        if "erro" in resultado:
            return f"Não consegui ver o clima: {resultado['erro']}"

        temp_unit = "°C" if self.unidades == "metric" else "°F"
        vento_unit = "m/s" if self.unidades == "metric" else "mph"

        return (
            f"Clima em {resultado['cidade']}: {resultado['descricao'].capitalize()}. "
            f"Temperatura: {resultado['temperatura']:.1f}{temp_unit} "
            f"(sensação {resultado['sensacao']:.1f}{temp_unit}), "
            f"mín {resultado['minima']:.1f}{temp_unit} / máx {resultado['maxima']:.1f}{temp_unit}. "
            f"Umidade: {resultado['umidade']}%, Vento: {resultado['vento']}{vento_unit}."
        )