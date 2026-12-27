from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

import requests


class OllamaError(RuntimeError):
    """Raised when the local Ollama service cannot complete a request."""


class OllamaTimeoutError(OllamaError):
    """Raised when a local model response exceeds the configured timeout."""


class OllamaClient:
    """Small HTTP client restricted to a local Ollama instance."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        model: str = "qwen3:4b",
        timeout_seconds: int = 240,
        temperature: float = 0.2,
        num_predict: int = 450,
        think: bool = False,
        keep_alive: str = "10m",
    ) -> None:
        parsed = urlparse(base_url)
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("Ollama должен быть запущен локально на этом компьютере (localhost).")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = max(30, int(timeout_seconds))
        self.temperature = float(temperature)
        self.num_predict = max(128, int(num_predict))
        self.think = bool(think)
        self.keep_alive = str(keep_alive or "10m")

    def check_available(self) -> None:
        try:
            response = requests.get(
                f"{self.base_url}/api/tags",
                timeout=(3, 10),
            )
            response.raise_for_status()
            payload = response.json()
        except requests.RequestException as exc:
            raise OllamaError(
                "Не удалось подключиться к локальному Ollama. Проверь, что Ollama запущен."
            ) from exc
        except ValueError as exc:
            raise OllamaError("Ollama вернул некорректный ответ при проверке моделей.") from exc

        model_names = {
            str(item.get("name") or "")
            for item in payload.get("models", [])
            if isinstance(item, dict)
        }
        if self.model not in model_names:
            available = ", ".join(sorted(model_names)) or "нет установленных моделей"
            raise OllamaError(
                f"Модель {self.model!r} не найдена в Ollama. Доступно: {available}."
            )

    def chat_json(self, messages: list[dict[str, str]]) -> dict[str, Any]:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "format": "json",
            "think": self.think,
            "keep_alive": self.keep_alive,
            "options": {
                "temperature": self.temperature,
                "num_predict": self.num_predict,
            },
        }
        try:
            response = requests.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=(5, self.timeout_seconds),
            )
            response.raise_for_status()
            result = response.json()
        except requests.Timeout as exc:
            raise OllamaTimeoutError(
                f"Локальная модель не уложилась в тайм-аут {self.timeout_seconds} сек."
            ) from exc
        except requests.RequestException as exc:
            detail = ""
            if getattr(exc, "response", None) is not None:
                detail = f" HTTP {exc.response.status_code}."
            raise OllamaError(f"Ошибка запроса к локальному Ollama.{detail}") from exc
        except ValueError as exc:
            raise OllamaError("Ollama вернул некорректный JSON-ответ.") from exc

        message = result.get("message") or {}
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise OllamaError("Локальная модель вернула пустой ответ.")
        return {"content": content, "model": result.get("model") or self.model}
