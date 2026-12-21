"""Provider-neutral LLM adapter for optional agent assistance.

The adapter speaks the OpenAI-compatible chat completions JSON shape. It is
disabled unless the base URL, API key, and model are set in the environment.
Tests use a fake provider and never make network calls.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Protocol

import requests

from src.agents.config import get_agent_limits, get_ai_config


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
    """Small OpenAI-compatible JSON completion client.

    One failed or invalid response is retried by default. Retries are set by
    ``BAND_DECK_AI_RETRIES`` (default 1).
    """

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 20.0,
        http_post: Any | None = None,
        max_retries: int = 1,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self._http_post = http_post or requests.post
        self.max_retries = max(0, int(max_retries))
        self.attempts = 0
        self.last_usage: dict[str, int] = {}

    def complete_json_once(
        self,
        *,
        system: str,
        user: str,
        purpose: str = "",
    ) -> dict[str, Any]:
        """Make one request attempt and return one JSON object."""
        self.attempts += 1
        self.last_usage = {}
        return self._complete_once(system=system, user=user, purpose=purpose)

    def complete_json(
        self,
        *,
        system: str,
        user: str,
        purpose: str = "",
    ) -> dict[str, Any]:
        """Call the chat completions endpoint and return one JSON object."""
        last_error: LLMError | None = None
        for attempt in range(self.max_retries + 1):
            try:
                return self.complete_json_once(
                    system=system, user=user, purpose=purpose
                )
            except LLMError as exc:
                last_error = exc
                if attempt >= self.max_retries:
                    break
        if last_error is None:
            last_error = LLMError("AI provider request failed")
        if self.max_retries:
            raise LLMError(
                f"{last_error} (after {self.max_retries + 1} attempts)"
            ) from last_error
        raise last_error

    def _complete_once(
        self,
        *,
        system: str,
        user: str,
        purpose: str,
    ) -> dict[str, Any]:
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

        usage = body.get("usage") if isinstance(body, dict) else None
        if isinstance(usage, dict):
            try:
                self.last_usage = {
                    "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                    "completion_tokens": int(usage.get("completion_tokens") or 0),
                }
            except (TypeError, ValueError):
                self.last_usage = {}
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("AI provider response did not contain message content") from exc
        return parse_json_object(content)


class MeteredProvider:
    """Wrap a provider to count AI calls, tokens, cost, and latency.

    The wrapper enforces the AI call limit, prompt and completion token limits,
    and AI cost limit from the agent configuration. When a limit is reached it
    raises ``LLMError`` so the calling agent falls back to deterministic code.
    """

    def __init__(
        self,
        provider: LLMProvider,
        *,
        max_calls: int,
        max_cost_aud: float,
        price_input_per_1k: float,
        price_output_per_1k: float,
        max_prompt_tokens: int | None = None,
        max_completion_tokens: int | None = None,
    ) -> None:
        self.provider = provider
        self.model = getattr(provider, "model", "metered")
        self.max_calls = max(0, int(max_calls))
        self.max_cost_aud = max(0.0, float(max_cost_aud))
        self.price_input_per_1k = max(0.0, float(price_input_per_1k))
        self.price_output_per_1k = max(0.0, float(price_output_per_1k))
        self.max_prompt_tokens = (
            None if max_prompt_tokens is None else max(0, int(max_prompt_tokens))
        )
        self.max_completion_tokens = (
            None
            if max_completion_tokens is None
            else max(0, int(max_completion_tokens))
        )
        self.calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.estimated_cost_aud = 0.0
        self.latency_ms = 0.0

    def _enforce_limits(self) -> None:
        if self.calls >= self.max_calls:
            raise LLMError(
                f"AI call limit reached ({self.max_calls} calls). "
                "Deterministic fallback is used."
            )
        if (
            self.max_prompt_tokens is not None
            and self.prompt_tokens >= self.max_prompt_tokens
        ):
            raise LLMError(
                "AI prompt token limit reached "
                f"({self.prompt_tokens} of {self.max_prompt_tokens} tokens). "
                "Deterministic fallback is used."
            )
        if (
            self.max_completion_tokens is not None
            and self.completion_tokens >= self.max_completion_tokens
        ):
            raise LLMError(
                "AI completion token limit reached "
                f"({self.completion_tokens} of {self.max_completion_tokens} tokens). "
                "Deterministic fallback is used."
            )
        if self.estimated_cost_aud >= self.max_cost_aud:
            raise LLMError(
                "AI cost limit reached "
                f"(A${self.estimated_cost_aud:.4f} of A${self.max_cost_aud:.4f}). "
                "Deterministic fallback is used."
            )

    def _attempt(
        self,
        call: Any,
        *,
        system: str,
        user: str,
        purpose: str,
    ) -> dict[str, Any]:
        self.calls += 1
        started = time.perf_counter()
        result: dict[str, Any] | None = None
        succeeded = False
        try:
            result = call(system=system, user=user, purpose=purpose)
            succeeded = True
            return result
        finally:
            self.latency_ms += (time.perf_counter() - started) * 1000.0
            usage_result = (
                (result if isinstance(result, dict) else {})
                if succeeded
                else None
            )
            prompt_tokens, completion_tokens = _usage_tokens(
                self.provider,
                system=system,
                user=user,
                result=usage_result,
            )
            self.prompt_tokens += prompt_tokens
            self.completion_tokens += completion_tokens
            self.estimated_cost_aud += (
                prompt_tokens / 1000.0 * self.price_input_per_1k
                + completion_tokens / 1000.0 * self.price_output_per_1k
            )

    def complete_json(
        self,
        *,
        system: str,
        user: str,
        purpose: str = "",
    ) -> dict[str, Any]:
        attempt_once = getattr(self.provider, "complete_json_once", None)
        if callable(attempt_once):
            retries = max(
                0, int(getattr(self.provider, "max_retries", 0) or 0)
            )
            last_error: LLMError | None = None
            for attempt in range(retries + 1):
                self._enforce_limits()
                try:
                    return self._attempt(
                        attempt_once,
                        system=system,
                        user=user,
                        purpose=purpose,
                    )
                except LLMError as exc:
                    last_error = exc
                    if attempt >= retries:
                        break
            if last_error is None:
                last_error = LLMError("AI provider request failed")
            if retries:
                raise LLMError(
                    f"{last_error} (after {retries + 1} attempts)"
                ) from last_error
            raise last_error
        self._enforce_limits()
        return self._attempt(
            self.provider.complete_json,
            system=system,
            user=user,
            purpose=purpose,
        )

    def usage(self) -> dict[str, Any]:
        """Return a JSON-safe snapshot of the metered provider usage."""
        return {
            "calls": self.calls,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "estimated_cost_aud": round(self.estimated_cost_aud, 6),
            "latency_ms": round(self.latency_ms, 2),
        }


def _usage_tokens(
    provider: Any,
    *,
    system: str,
    user: str,
    result: dict[str, Any] | None,
) -> tuple[int, int]:
    usage = getattr(provider, "last_usage", None)
    if isinstance(usage, dict):
        prompt = usage.get("prompt_tokens")
        completion = usage.get("completion_tokens")
        if isinstance(prompt, int) and isinstance(completion, int):
            return max(0, prompt), max(0, completion)
    # Estimate when a provider does not report token usage.
    prompt_estimate = max(1, (len(system) + len(user)) // 4)
    if result is None:
        return prompt_estimate, 0
    try:
        completion_text = json.dumps(result, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        completion_text = str(result)
    return prompt_estimate, max(1, len(completion_text) // 4)


def get_usage(provider: Any) -> dict[str, Any]:
    """Return usage totals for a provider, or zeros when none are available."""
    if provider is None:
        return {
            "calls": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "estimated_cost_aud": 0.0,
            "latency_ms": 0.0,
        }
    if isinstance(provider, MeteredProvider):
        return provider.usage()
    calls = getattr(provider, "calls", None)
    count = len(calls) if isinstance(calls, list) else int(getattr(provider, "call_count", 0) or 0)
    return {
        "calls": count,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "estimated_cost_aud": 0.0,
        "latency_ms": 0.0,
    }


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
    limits = get_agent_limits()
    return OpenAICompatibleProvider(
        base_url=str(config["base_url"]),
        api_key=str(config["api_key"]),
        model=str(config["model"]),
        timeout=float(config["timeout"]),
        max_retries=int(limits["ai_retries"]),
    )
