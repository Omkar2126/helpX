"""LLM provider abstraction — OpenAI-compatible chat completions with JSON output."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class AIProviderError(Exception):
    """Raised for any provider/transport/parse failure; the classifier then falls back."""


def parse_json_content(content: str) -> dict[str, Any]:
    if not isinstance(content, str):
        raise AIProviderError("Provider returned non-text content")
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise AIProviderError("Provider response did not contain a JSON object")
    try:
        parsed = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise AIProviderError(f"Provider returned invalid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise AIProviderError("Provider JSON was not an object")
    return parsed


class OpenAICompatibleProvider:
    """Works with OpenAI, Azure-compatible gateways, OpenRouter, Groq, Ollama, etc."""

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float, max_retries: int) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.max_retries = max(0, max_retries)

    def complete_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                with httpx.Client(timeout=self.timeout) as client:
                    response = client.post(url, json=payload, headers=headers)
                if response.status_code == 429 or response.status_code >= 500:
                    raise AIProviderError(f"provider returned HTTP {response.status_code}")
                if response.status_code >= 400:
                    raise AIProviderError(f"provider rejected request with HTTP {response.status_code}")
                body = response.json()
                content = body["choices"][0]["message"]["content"]
                return parse_json_content(content)
            except AIProviderError as exc:
                last_error = exc
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = AIProviderError(f"provider transport error: {exc.__class__.__name__}")
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                last_error = AIProviderError(f"provider returned malformed payload: {exc}")
            if attempt < self.max_retries:
                time.sleep(0.4 * (attempt + 1))
        logger.warning("AI provider failed after %s attempt(s): %s", self.max_retries + 1, last_error)
        raise AIProviderError(str(last_error or "unknown provider error"))


def get_ai_provider() -> OpenAICompatibleProvider | None:
    settings = get_settings()
    if settings.AI_PROVIDER != "openai_compatible" or not settings.AI_API_KEY:
        return None
    return OpenAICompatibleProvider(
        base_url=settings.AI_BASE_URL,
        api_key=settings.AI_API_KEY,
        model=settings.AI_MODEL,
        timeout=settings.AI_TIMEOUT_SECONDS,
        max_retries=settings.AI_MAX_RETRIES,
    )
