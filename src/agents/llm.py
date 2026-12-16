"""Provider-neutral LLM adapter for optional agent assistance.

The adapter speaks the OpenAI-compatible chat completions JSON shape. It is
disabled unless the base URL, API key, and model are set in the environment.
Tests use a fake provider and never make network calls.
"""

from __future__ import annotations

import json
import re
from typing import Any, Protocol

import requests

from src.agents.config import get_ai_config


class LLMError(RuntimeError):
    """Raised when an AI provider call fails or returns unusable data."""


class LLMProvider(Protocol):
    """Minimal interface used by the agent layer."""

    model: str

    def complete_json(
        self,
        *,
        system: str,
        user: str,
        purpose: str = "",
    ) -> dict[str, Any]:
        """Return one parsed JSON object from the model."""
        ...


class OpenAICompatibleProvider:
    """Small OpenAI-compatible JSON completion client."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 20.0,
        http_post: Any | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self._http_post = http_post or requests.post

    def complete_json(
        self,
        *,
        system: str,
        user: str,
        purpose: str = "",
    ) -> dict[str, Any]:
        """Call the chat completions endpoint and return one JSON object."""
        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        try:
            response = self._http_post(
                url,
                json=payload,
                headers=headers,
                timeout=self.timeout,
            )
            if hasattr(response, "raise_for_status"):
                response.raise_for_status()
            body = response.json()
        except Exception as exc:  # noqa: BLE001 - provider failures become LLMError
            raise LLMError(f"AI provider request failed for {purpose or 'request'}: {exc}") from exc

        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("AI provider response did not contain message content") from exc
        return parse_json_object(content)


def parse_json_object(content: Any) -> dict[str, Any]:
    """Parse a JSON object from model text, allowing a fenced code block."""
    if isinstance(content, dict):
        return content
    if not isinstance(content, str) or not content.strip():
        raise LLMError("AI provider returned empty content")

    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    try:
        parsed = json.loads(text)
    except (TypeError, ValueError) as exc:
        raise LLMError("AI provider returned text that is not valid JSON") from exc
    if not isinstance(parsed, dict):
        raise LLMError("AI provider JSON must be an object")
    return parsed


def get_provider_from_env() -> LLMProvider | None:
    """Return a configured provider, or ``None`` when AI is not configured."""
    config = get_ai_config()
    if config is None:
        return None
    return OpenAICompatibleProvider(
        base_url=str(config["base_url"]),
        api_key=str(config["api_key"]),
        model=str(config["model"]),
        timeout=float(config["timeout"]),
    )
