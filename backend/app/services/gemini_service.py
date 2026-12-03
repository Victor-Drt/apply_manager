import json
import re

import httpx

_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class GeminiError(Exception):
    def __init__(self, detail: str) -> None:
        self.detail = detail
        super().__init__(detail)


class GeminiClient:
    """Cliente HTTP do Gemini. Não aplica regra de negócio."""

    def __init__(self, api_key: str, model: str, timeout: float = 60) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout

    def gerar_json(self, instrucao: str, conteudo: str, schema: dict) -> dict:
        corpo = {
            "systemInstruction": {"parts": [{"text": instrucao}]},
            "contents": [{"role": "user", "parts": [{"text": conteudo}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": schema,
                "maxOutputTokens": 4096,
            },
        }
        try:
            with httpx.Client(timeout=self._timeout) as cliente:
                resposta = cliente.post(
                    _URL.format(model=self._model),
                    headers={
                        "Content-Type": "application/json",
                        "x-goog-api-key": self._api_key,
                    },
                    json=corpo,
                )
        except httpx.TimeoutException as exc:
            raise GeminiError("Tempo esgotado ao consultar o Gemini.") from exc
        except httpx.HTTPError as exc:
            raise GeminiError("Não foi possível conectar ao Gemini.") from exc

        if resposta.status_code >= 400:
            raise GeminiError("O Gemini recusou a classificação.")

        try:
            payload = resposta.json()
            texto = payload["candidates"][0]["content"]["parts"][0]["text"]
            return _carregar_json(texto)
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise GeminiError("O Gemini retornou uma resposta inválida.") from exc


def _carregar_json(texto: str) -> dict:
    limpo = texto.strip()
    if limpo.startswith("```"):
        limpo = re.sub(r"^```(?:json)?", "", limpo).strip()
        limpo = re.sub(r"```$", "", limpo).strip()
    dados = json.loads(limpo)
    if not isinstance(dados, dict):
        raise json.JSONDecodeError("objeto esperado", limpo, 0)
    return dados
