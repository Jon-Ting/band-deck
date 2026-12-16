"""Configuration helpers for the Band-Deck agent layer."""

import os

AI_MODE_ENV_VAR = "BAND_DECK_AI_MODE"
AI_BASE_URL_ENV_VAR = "BAND_DECK_AI_BASE_URL"
AI_API_KEY_ENV_VAR = "BAND_DECK_AI_API_KEY"
AI_MODEL_ENV_VAR = "BAND_DECK_AI_MODEL"
AI_TIMEOUT_ENV_VAR = "BAND_DECK_AI_TIMEOUT"
DEFAULT_AI_MODE = "off"
DEFAULT_AI_TIMEOUT_SECONDS = 20.0
VALID_AI_MODES = ("off", "assist", "agent")


def get_ai_mode(explicit: str | None = None) -> str:
    """Return the requested AI mode, defaulting to ``off``.

    Unknown values fall back to ``off`` so an invalid environment setting
    cannot enable AI by accident.
    """
    raw = explicit if explicit not in (None, "") else os.environ.get(AI_MODE_ENV_VAR, DEFAULT_AI_MODE)
    mode = str(raw).strip().lower()
    return mode if mode in VALID_AI_MODES else DEFAULT_AI_MODE


def get_ai_config() -> dict[str, str | float] | None:
    """Return provider settings from the environment, or ``None`` when incomplete.

    The provider uses an OpenAI-compatible chat completions endpoint. No key
    or endpoint is stored here; values come only from environment variables.
    """
    base_url = str(os.environ.get(AI_BASE_URL_ENV_VAR) or "").strip()
    api_key = str(os.environ.get(AI_API_KEY_ENV_VAR) or "").strip()
    model = str(os.environ.get(AI_MODEL_ENV_VAR) or "").strip()
    if not (base_url and api_key and model):
        return None

    raw_timeout = os.environ.get(AI_TIMEOUT_ENV_VAR)
    try:
        timeout = float(raw_timeout) if raw_timeout not in (None, "") else DEFAULT_AI_TIMEOUT_SECONDS
    except (TypeError, ValueError):
        timeout = DEFAULT_AI_TIMEOUT_SECONDS
    if timeout <= 0:
        timeout = DEFAULT_AI_TIMEOUT_SECONDS
    return {
        "base_url": base_url,
        "api_key": api_key,
        "model": model,
        "timeout": timeout,
    }


def get_ai_status() -> dict[str, str | bool]:
    """Return a safe summary of whether optional AI assist can run.

    This checks configuration only. It does not call the AI provider, so it
    never reveals secret values or adds network latency to page loads.
    """
    mode = get_ai_mode()
    configured = get_ai_config() is not None
    if mode == "off":
        return {
            "available": False,
            "mode": mode,
            "configured": configured,
            "reason": "mode_off",
            "message": (
                "AI is off. No AI model is called. "
                "The app uses built-in steps for every goal."
            ),
        }
    if not configured:
        return {
            "available": False,
            "mode": mode,
            "configured": False,
            "reason": "provider_not_configured",
            "message": (
                "AI is not set up. AI mode is on, but the AI provider has no "
                "settings. The app uses built-in steps for every goal."
            ),
        }
    return {
        "available": True,
        "mode": mode,
        "configured": True,
        "reason": "ready",
        "message": (
            "AI is on. AI can help read goals and check search results. "
            "If the AI service fails, the app uses built-in steps."
        ),
    }
