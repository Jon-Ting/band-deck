"""Configuration helpers for the Band-Deck agent layer."""

import os

AI_MODE_ENV_VAR = "BAND_DECK_AI_MODE"
AI_BASE_URL_ENV_VAR = "BAND_DECK_AI_BASE_URL"
AI_API_KEY_ENV_VAR = "BAND_DECK_AI_API_KEY"
AI_MODEL_ENV_VAR = "BAND_DECK_AI_MODEL"
AI_TIMEOUT_ENV_VAR = "BAND_DECK_AI_TIMEOUT"
AGENT_MAX_STEPS_ENV_VAR = "BAND_DECK_AGENT_MAX_STEPS"
AGENT_MAX_SECONDS_ENV_VAR = "BAND_DECK_AGENT_MAX_SECONDS"
AI_MAX_CALLS_ENV_VAR = "BAND_DECK_AI_MAX_CALLS"
AI_MAX_COST_AUD_ENV_VAR = "BAND_DECK_AI_MAX_COST_AUD"
AI_MAX_PROMPT_TOKENS_ENV_VAR = "BAND_DECK_AI_MAX_PROMPT_TOKENS"
AI_MAX_COMPLETION_TOKENS_ENV_VAR = "BAND_DECK_AI_MAX_COMPLETION_TOKENS"
AI_RETRIES_ENV_VAR = "BAND_DECK_AI_RETRIES"
AI_PRICE_INPUT_ENV_VAR = "BAND_DECK_AI_PRICE_INPUT_PER_1K"
AI_PRICE_OUTPUT_ENV_VAR = "BAND_DECK_AI_PRICE_OUTPUT_PER_1K"
DEFAULT_AI_MODE = "off"
DEFAULT_AI_TIMEOUT_SECONDS = 20.0
DEFAULT_AGENT_MAX_STEPS = 12
DEFAULT_AGENT_MAX_SECONDS = 60.0
DEFAULT_AI_MAX_CALLS = 8
DEFAULT_AI_MAX_COST_AUD = 0.50
DEFAULT_AI_MAX_PROMPT_TOKENS = 20000
DEFAULT_AI_MAX_COMPLETION_TOKENS = 4000
DEFAULT_AI_RETRIES = 1
DEFAULT_PRICE_INPUT_PER_1K = 0.0005
DEFAULT_PRICE_OUTPUT_PER_1K = 0.0015
# ``assist`` and ``agent`` currently run the same fixed, approval-gated pipeline.
# There is no model-selected tool calling. See docs/DECISIONS.md (ADR-015).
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


def _parse_int_env(name: str, default: int, minimum: int) -> int:
    raw = os.environ.get(name)
    if raw in (None, ""):
        return default
    try:
        value = int(float(str(raw).strip()))
    except (TypeError, ValueError):
        return default
    return value if value >= minimum else default


def _parse_float_env(name: str, default: float, minimum: float) -> float:
    raw = os.environ.get(name)
    if raw in (None, ""):
        return default
    try:
        value = float(str(raw).strip())
    except (TypeError, ValueError):
        return default
    if value < minimum:
        return default
    return value


def get_agent_limits() -> dict[str, float | int]:
    """Return the run step, time, AI call, AI token, and AI cost limits.

    Invalid or out-of-range environment values use the safe defaults.
    """
    return {
        "max_steps": _parse_int_env(
            AGENT_MAX_STEPS_ENV_VAR, DEFAULT_AGENT_MAX_STEPS, minimum=1
        ),
        "max_seconds": _parse_float_env(
            AGENT_MAX_SECONDS_ENV_VAR, DEFAULT_AGENT_MAX_SECONDS, minimum=0.001
        ),
        "max_ai_calls": _parse_int_env(
            AI_MAX_CALLS_ENV_VAR, DEFAULT_AI_MAX_CALLS, minimum=0
        ),
        "max_ai_cost_aud": _parse_float_env(
            AI_MAX_COST_AUD_ENV_VAR, DEFAULT_AI_MAX_COST_AUD, minimum=0.0
        ),
        "max_prompt_tokens": _parse_int_env(
            AI_MAX_PROMPT_TOKENS_ENV_VAR, DEFAULT_AI_MAX_PROMPT_TOKENS, minimum=0
        ),
        "max_completion_tokens": _parse_int_env(
            AI_MAX_COMPLETION_TOKENS_ENV_VAR,
            DEFAULT_AI_MAX_COMPLETION_TOKENS,
            minimum=0,
        ),
        "ai_retries": _parse_int_env(
            AI_RETRIES_ENV_VAR, DEFAULT_AI_RETRIES, minimum=0
        ),
        "price_input_per_1k": _parse_float_env(
            AI_PRICE_INPUT_ENV_VAR, DEFAULT_PRICE_INPUT_PER_1K, minimum=0.0
        ),
        "price_output_per_1k": _parse_float_env(
            AI_PRICE_OUTPUT_ENV_VAR, DEFAULT_PRICE_OUTPUT_PER_1K, minimum=0.0
        ),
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
            "Assist and agent modes run the same fixed steps. "
            "If the AI service fails, the app uses built-in steps."
        ),
    }
