"""Run manager for agent plans and executions."""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

from src.agents import llm
from src.agents.config import get_ai_mode
from src.agents.contracts import (
    AI_ASSIST,
    DETERMINISTIC,
    DETERMINISTIC_FALLBACK,
)
from src.agents.planner import build_plan_record
from src.agents.research_agent import ResearchAgent
from src.agents.runs import read_run, utc_now, write_run
from src.agents.skills import SkillRegistry, execute_skill


def plan_run(
    payload: dict[str, Any],
    *,
    registry: SkillRegistry | None = None,
    provider: llm.LLMProvider | None = None,
) -> dict[str, Any]:
    """Create a plan-only run record and persist it. No skills run."""
    record = build_plan_record(payload, registry=registry, provider=provider)
    write_run(record)
    return record


def run_goal(
    payload: dict[str, Any],
    *,
    registry: SkillRegistry | None = None,
    provider: llm.LLMProvider | None = None,
) -> dict[str, Any]:
    """Plan and execute one G1 goal, with optional AI assist and fallback."""
    requested_mode = get_ai_mode(payload.get("mode"))
    if provider is None and requested_mode != "off":
        provider = llm.get_provider_from_env()
    record = build_plan_record(payload, registry=registry, provider=provider)
    if record["status"] != "planned":
        write_run(record)
        return record
    return _execute_record(record, registry=registry, provider=provider)


def get_run(run_id: str) -> dict[str, Any] | None:
    """Return a stored run record, or ``None`` when it is unknown."""
    return read_run(run_id)


def _execute_record(
    record: dict[str, Any],
    *,
    registry: SkillRegistry | None = None,
    provider: llm.LLMProvider | None = None,
) -> dict[str, Any]:
    state: dict[str, Any] = {
        "request": dict(record.get("request") or {}),
        "review_items": [],
    }
    fallback_reason = record.get("fallback_reason")
    active_mode = record.get("mode") or "off"
    status = "failed"
    pending_step: int | None = None

    for step in record.get("steps") or []:
        if step.get("requires_approval"):
            validation = state.get("validation") or {}
            if validation and validation.get("is_valid") is False:
                step["status"] = "blocked"
                step["blocked_reason"] = (
                    "Validation errors must be fixed before saving."
                )
                status = "needs_review"
                break
            step["status"] = "awaiting_approval"
            status = "awaiting_approval"
            pending_step = step["step_id"]
            break

        if (
            step["skill"] == "song-research"
            and active_mode in ("assist", "agent")
            and provider is not None
        ):
            result = ResearchAgent(provider).research(state.get("request") or {}, state)
        else:
            result = execute_skill(step["skill"], state)
            if (
                step["skill"] == "request-intake"
                and record.get("request_intake_source") == AI_ASSIST
                and result.ok
            ):
                result.source = AI_ASSIST
                result.checks.append({"name": "ai_request_parse", "passed": True})

        serialized = _json_safe(result.to_dict())
        if result.fallback_reason:
            record["fallback_reason"] = result.fallback_reason
        if fallback_reason and serialized.get("source") == DETERMINISTIC:
            serialized["source"] = DETERMINISTIC_FALLBACK
            serialized["fallback_reason"] = fallback_reason
            step["source"] = DETERMINISTIC_FALLBACK
        else:
            step["source"] = result.source
        step["result"] = serialized
        step["status"] = "done" if result.ok else "failed"

        if not result.ok:
            record["error"] = result.error
            status = (
                "needs_input"
                if step["skill"] == "request-intake"
                else "failed"
            )
            break

        for key, value in result.data.items():
            if key == "review_items" and isinstance(value, list):
                existing = [
                    str(item) for item in (state.get("review_items") or [])
                ]
                state["review_items"] = list(
                    dict.fromkeys([*existing, *[str(item) for item in value]])
                )
            else:
                state[key] = value
    else:
        status = "completed"

    record["status"] = status
    record["pending_step"] = pending_step
    record["updated_at"] = utc_now()
    record["artefacts"] = _json_safe(
        {
            "canonical_yaml": state.get("canonical_yaml"),
            "song_yaml": state.get("song"),
            "sources": state.get("sources"),
            "marp_markdown": state.get("marp_markdown"),
            "html_content": state.get("html_content"),
            "slide_count": state.get("slide_count"),
            "validation": state.get("validation"),
            "transposition": state.get("transposition"),
            "arrangement_source": state.get("arrangement_source"),
            "review_items": state.get("review_items") or [],
        }
    )
    write_run(record)
    return record


def _json_safe(value: Any) -> Any:
    """Convert dataclasses and paths into JSON-serializable values."""
    if is_dataclass(value) and not isinstance(value, type):
        return _json_safe(asdict(value))
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item) for item in value]
    return value
