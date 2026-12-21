"""Run manager for agent plans, executions, and approvals."""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from pathlib import Path
import time
from typing import Any

from src.agents import llm
from src.agents.config import get_agent_limits, get_ai_mode
from src.agents.contracts import (
    AI_ASSIST,
    DETERMINISTIC,
    DETERMINISTIC_FALLBACK,
)
from src.agents.improvement_agent import ArrangementAgent, MetadataAgent, ReviewAgent
from src.agents.library_agent import LibraryAgent
from src.agents.planner import G2_GOAL, G3_GOAL, G4_GOAL, build_plan_record
from src.agents.research_agent import ResearchAgent
from src.agents.runs import read_run, utc_now, write_run
from src.agents.skills import SkillRegistry, execute_skill
from src.utils.compiler import _load_song_yaml
from src.utils.preview import _song_from_payload
from src.utils.slide_storage import update_slide


def plan_run(
    payload: dict[str, Any],
    *,
    registry: SkillRegistry | None = None,
    provider: llm.LLMProvider | None = None,
) -> dict[str, Any]:
    """Create a plan-only run record and persist it. No skills run."""
    started = time.monotonic()
    limits = get_agent_limits()
    requested_mode = get_ai_mode(payload.get("mode"))
    if provider is None and requested_mode != "off":
        provider = llm.get_provider_from_env()
    provider = _meter_provider(provider, requested_mode, limits)
    record = build_plan_record(payload, registry=registry, provider=provider)
    record["limits"] = limits
    record["metrics"] = _build_metrics(
        record,
        provider=provider,
        elapsed_ms=(time.monotonic() - started) * 1000.0,
    )
    write_run(record)
    return record


def run_goal(
    payload: dict[str, Any],
    *,
    registry: SkillRegistry | None = None,
    provider: llm.LLMProvider | None = None,
) -> dict[str, Any]:
    """Plan and execute one G1-G4 goal, with optional AI assist and fallback."""
    started = time.monotonic()
    limits = get_agent_limits()
    requested_mode = get_ai_mode(payload.get("mode"))
    if provider is None and requested_mode != "off":
        provider = llm.get_provider_from_env()
    provider = _meter_provider(provider, requested_mode, limits)
    record = build_plan_record(payload, registry=registry, provider=provider)
    record["limits"] = limits
    if record["status"] != "planned":
        record["metrics"] = _build_metrics(
            record,
            provider=provider,
            elapsed_ms=(time.monotonic() - started) * 1000.0,
        )
        write_run(record)
        return record
    state = _initial_state(record)
    if state is None:
        return record
    return _execute_record(
        record,
        registry=registry,
        provider=provider,
        state=state,
        limits=limits,
        run_started=started,
    )


def get_run(run_id: str) -> dict[str, Any] | None:
    """Return a stored run record, or ``None`` when it is unknown."""
    return read_run(run_id)


def approve_run(run_id: str) -> tuple[dict[str, Any] | None, str | None]:
    """Approve the pending action of a run and continue it.

    Returns ``(record, None)`` on success, ``(None, "not_found")`` for an
    unknown run, or ``(record, "no_pending_action")`` when nothing is waiting.
    """
    record = read_run(run_id)
    if record is None:
        return None, "not_found"
    if record.get("status") != "awaiting_approval" or not record.get("pending_step"):
        return record, "no_pending_action"

    state = _state_from_record(record)
    record = _execute_record(
        record,
        state=state,
        approved_step_id=int(record["pending_step"]),
        limits=record.get("limits") or get_agent_limits(),
    )

    request_data = record.get("request") or {}
    if (
        record.get("goal") == G2_GOAL
        and record.get("status") == "completed"
        and request_data.get("slide_id")
    ):
        song_payload = (record.get("artefacts") or {}).get("song_yaml")
        if isinstance(song_payload, dict):
            try:
                meta = update_slide(str(request_data["slide_id"]), {"song": song_payload})
                record.setdefault("artefacts", {})["saved_slide"] = _json_safe(meta)
            except Exception as exc:  # noqa: BLE001 - keep applied fixes visible
                record["status"] = "needs_review"
                record["error"] = (
                    f"Fixes were applied, but the saved slide could not be updated: {exc}"
                )
            record["updated_at"] = utc_now()
            write_run(record)
    return record, None


def _load_request_song(request_data: dict[str, Any]):
    if request_data.get("slide_id"):
        return _load_song_yaml(str(request_data["slide_id"]))
    song_payload = request_data.get("song_yaml")
    if isinstance(song_payload, dict):
        return _song_from_payload({"song": song_payload})
    raise ValueError("No song data or slide id was supplied.")


def _load_request_songs(request_data: dict[str, Any]):
    if request_data.get("slide_id"):
        return [_load_song_yaml(str(request_data["slide_id"]))]
    slide_ids = request_data.get("slide_ids")
    if isinstance(slide_ids, list) and slide_ids:
        return [_load_song_yaml(str(slide_id)) for slide_id in slide_ids]
    song_payload = request_data.get("song_yaml")
    if isinstance(song_payload, dict):
        return [_song_from_payload({"song": song_payload})]
    raise ValueError("No song data or slide ids were supplied.")


def _initial_state(record: dict[str, Any]) -> dict[str, Any] | None:
    state: dict[str, Any] = {
        "request": dict(record.get("request") or {}),
        "review_items": [],
    }
    if record.get("goal") == G3_GOAL:
        request_data = state["request"]
        state["slide_ids"] = list(request_data.get("slide_ids") or [])
        state["setlist"] = list(request_data.get("setlist") or [])
    if record.get("goal") == G2_GOAL:
        try:
            state["song"] = _load_request_song(state["request"])
        except Exception as exc:  # noqa: BLE001 - broken input becomes a failed run
            record["status"] = "failed"
            record["error"] = f"Could not load the song to fix: {exc}"
            record["updated_at"] = utc_now()
            write_run(record)
            return None
    if record.get("goal") == G4_GOAL:
        try:
            state["songs"] = _load_request_songs(state["request"])
        except Exception as exc:  # noqa: BLE001 - broken input becomes a failed run
            record["status"] = "failed"
            record["error"] = f"Could not load the songs for the rights review: {exc}"
            record["updated_at"] = utc_now()
            write_run(record)
            return None
    return state


def _state_from_record(record: dict[str, Any]) -> dict[str, Any]:
    artefacts = record.get("artefacts") or {}
    state: dict[str, Any] = {
        "request": dict(record.get("request") or {}),
        "review_items": list(artefacts.get("review_items") or []),
    }
    for key in (
        "sources",
        "validation",
        "transposition",
        "arrangement_source",
        "marp_markdown",
        "html_content",
        "slide_count",
        "canonical_yaml",
        "fixes",
        "setlist",
        "setlist_order_source",
        "compiled_path",
        "rights_review",
        "export_path",
    ):
        if artefacts.get(key) is not None:
            state[key] = artefacts[key]
    if isinstance(artefacts.get("slide_ids"), list):
        state["slide_ids"] = list(artefacts["slide_ids"])
    if artefacts.get("style"):
        state["style"] = artefacts["style"]
    song_payload = artefacts.get("song_yaml")
    if isinstance(song_payload, dict):
        try:
            state["song"] = _song_from_payload({"song": song_payload})
        except Exception:  # noqa: BLE001 - broken artefacts are reported by the step
            pass
    return state


def _run_step(
    step: dict[str, Any],
    state: dict[str, Any],
    *,
    record: dict[str, Any],
    active_mode: str,
    provider: llm.LLMProvider | None,
) -> Any:
    skill = step["skill"]
    ai_active = active_mode in ("assist", "agent") and provider is not None
    if skill == "song-research" and ai_active:
        return ResearchAgent(provider).research(state.get("request") or {}, state)
    if skill == "request-intake":
        result = execute_skill("request-intake", state)
        intake_source = record.get("request_intake_source")
        if intake_source == AI_ASSIST and result.ok:
            result.source = AI_ASSIST
            result.checks.append({"name": "ai_request_parse", "passed": True})
        elif intake_source == DETERMINISTIC_FALLBACK:
            reason = (
                record.get("request_intake_fallback_reason")
                or record.get("fallback_reason")
            )
            result.source = DETERMINISTIC_FALLBACK
            if reason:
                result.fallback_reason = reason
                result.checks.append(
                    {"name": "ai_request_parse", "passed": False, "detail": reason}
                )
        result.model = record.get("request_intake_model")
        result.prompt_version = record.get("request_intake_prompt_version")
        return result
    if skill == "metadata-source" and ai_active:
        return MetadataAgent(provider).source(state.get("request") or {}, state)
    if skill == "arrangement-plan" and ai_active:
        return ArrangementAgent(provider).plan(state.get("request") or {}, state)
    if skill == "deck-validate" and ai_active:
        return ReviewAgent(provider).validate(state)
    if skill == "setlist-compile":
        step_inputs = step.get("inputs") or {}
        if (
            step_inputs.get("propose") is True
            and state.get("approval_granted") is not True
        ):
            state = {**state, "propose": True}
        if ai_active:
            request_data = state.get("request") or {}
            if (
                request_data.get("suggest_order")
                and step.get("requires_approval") is not True
                and state.get("approval_granted") is not True
            ):
                return LibraryAgent(provider).propose(state)
    return execute_skill(skill, state)


def _execute_record(
    record: dict[str, Any],
    *,
    registry: SkillRegistry | None = None,
    provider: llm.LLMProvider | None = None,
    state: dict[str, Any] | None = None,
    approved_step_id: int | None = None,
    limits: dict[str, Any] | None = None,
    run_started: float | None = None,
) -> dict[str, Any]:
    if state is None:
        state = _initial_state(record)
        if state is None:
            return record

    limits = limits or record.get("limits") or get_agent_limits()
    prior_metrics = (
        record.get("metrics") if isinstance(record.get("metrics"), dict) else {}
    )
    if run_started is None:
        phase_started = time.monotonic()
        elapsed_base_ms = float(prior_metrics.get("elapsed_ms") or 0.0)
    else:
        phase_started = run_started
        elapsed_base_ms = 0.0

    def elapsed_ms_now() -> float:
        return (
            elapsed_base_ms
            + max(0.0, time.monotonic() - phase_started) * 1000.0
        )

    max_steps = int(limits.get("max_steps") or 0)
    max_seconds = float(limits.get("max_seconds") or 0.0)
    step_count = len(record.get("steps") or [])
    if max_steps and step_count > max_steps:
        record["status"] = "failed"
        record["error"] = (
            f"This plan has {step_count} steps. The run limit is {max_steps} steps."
        )
        record["pending_step"] = None
        record["updated_at"] = utc_now()
        record["metrics"] = _build_metrics(
            record,
            provider=provider,
            elapsed_ms=elapsed_ms_now(),
        )
        write_run(record)
        return record

    active_mode = record.get("mode") or "off"
    status = "failed"
    pending_step: int | None = None

    for step in record.get("steps") or []:
        if step.get("status") == "done":
            continue
        if max_seconds and (elapsed_ms_now() / 1000.0) >= max_seconds:
            record["error"] = (
                f"The run reached the time limit of {max_seconds:g} seconds "
                f"at step {step.get('step_id')}."
            )
            break
        if step.get("requires_approval"):
            if approved_step_id is not None and step["step_id"] == approved_step_id:
                state["approval_granted"] = True
            else:
                validation = state.get("validation") or {}
                has_errors = bool(validation) and validation.get("is_valid") is False
                if step["skill"] == "deck-fix":
                    if has_errors and not (state.get("fixes") or []):
                        step["status"] = "blocked"
                        step["blocked_reason"] = (
                            "No automatic fix can clear the validation errors. "
                            "Review the issues and edit the deck."
                        )
                        status = "needs_review"
                        break
                elif has_errors:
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

        step_started = time.perf_counter()
        result = _run_step(
            step,
            state,
            record=record,
            active_mode=active_mode,
            provider=provider,
        )
        step_duration_ms = round(
            (time.perf_counter() - step_started) * 1000.0, 2
        )
        planned_source = step.get("source")
        serialized = _json_safe(result.to_dict())
        if result.fallback_reason and not record.get("fallback_reason"):
            record["fallback_reason"] = result.fallback_reason
        if (
            serialized.get("source") == DETERMINISTIC
            and planned_source == DETERMINISTIC_FALLBACK
        ):
            reason = (
                record.get("fallback_reason")
                or "Deterministic fallback is used."
            )
            serialized["source"] = DETERMINISTIC_FALLBACK
            serialized["fallback_reason"] = reason
            step["source"] = DETERMINISTIC_FALLBACK
        else:
            step["source"] = result.source
        step["result"] = serialized
        step["status"] = "done" if result.ok else "failed"
        step["model"] = result.model
        step["prompt_version"] = result.prompt_version
        step["duration_ms"] = step_duration_ms

        if not result.ok:
            record["error"] = result.error
            questions = (
                result.data.get("questions")
                if isinstance(result.data, dict)
                else None
            )
            if isinstance(questions, list) and questions:
                record["questions"] = list(questions)
                status = "needs_input"
            else:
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
        if isinstance(result.data.get("style"), str):
            state.setdefault("request", {})["style"] = result.data["style"]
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
            "fixes": state.get("fixes"),
            "applied_fixes": state.get("applied_fixes"),
            "style": state.get("style") or (state.get("request") or {}).get("style"),
            "saved_slide": state.get("saved_slide"),
            "slide_ids": state.get("slide_ids"),
            "setlist": state.get("setlist"),
            "setlist_order_source": state.get("setlist_order_source"),
            "compiled_path": state.get("compiled_path"),
            "rights_review": state.get("rights_review"),
            "export_path": state.get("export_path"),
        }
    )
    record["metrics"] = _build_metrics(
        record,
        provider=provider,
        elapsed_ms=elapsed_ms_now(),
    )
    write_run(record)
    return record


def _meter_provider(
    provider: llm.LLMProvider | None,
    requested_mode: str,
    limits: dict[str, Any],
) -> llm.LLMProvider | None:
    """Wrap a provider with AI call, token, and cost limits when AI is active."""
    if requested_mode == "off" or provider is None:
        return provider
    if isinstance(provider, llm.MeteredProvider):
        return provider
    return llm.MeteredProvider(
        provider,
        max_calls=int(limits.get("max_ai_calls") or 0),
        max_cost_aud=float(limits.get("max_ai_cost_aud") or 0.0),
        price_input_per_1k=float(limits.get("price_input_per_1k") or 0.0),
        price_output_per_1k=float(limits.get("price_output_per_1k") or 0.0),
        max_prompt_tokens=int(limits.get("max_prompt_tokens") or 0),
        max_completion_tokens=int(limits.get("max_completion_tokens") or 0),
    )


def _build_metrics(
    record: dict[str, Any],
    *,
    provider: llm.LLMProvider | None,
    elapsed_ms: float,
) -> dict[str, Any]:
    """Build run metrics from the current record and provider usage."""
    usage = llm.get_usage(provider)
    prior = record.get("metrics") if isinstance(record.get("metrics"), dict) else {}
    steps = record.get("steps") or []
    executed = [step for step in steps if isinstance(step.get("result"), dict)]
    fallback_steps = 0
    ai_steps = 0
    for step in executed:
        source = (step.get("result") or {}).get("source") or step.get("source")
        if source == DETERMINISTIC_FALLBACK:
            fallback_steps += 1
        elif source == AI_ASSIST:
            ai_steps += 1
    return {
        "elapsed_ms": round(max(0.0, elapsed_ms), 2),
        "step_count": len(steps),
        "executed_steps": len(executed),
        "ai_steps": ai_steps,
        "fallback_steps": fallback_steps,
        "llm_calls": max(
            int(prior.get("llm_calls") or 0), int(usage.get("calls") or 0)
        ),
        "prompt_tokens": max(
            int(prior.get("prompt_tokens") or 0),
            int(usage.get("prompt_tokens") or 0),
        ),
        "completion_tokens": max(
            int(prior.get("completion_tokens") or 0),
            int(usage.get("completion_tokens") or 0),
        ),
        "estimated_cost_aud": round(
            max(
                float(prior.get("estimated_cost_aud") or 0.0),
                float(usage.get("estimated_cost_aud") or 0.0),
            ),
            6,
        ),
        "llm_latency_ms": round(
            max(
                float(prior.get("llm_latency_ms") or 0.0),
                float(usage.get("latency_ms") or 0.0),
            ),
            2,
        ),
    }


def get_run_file(run_id: str, kind: str) -> tuple[str | None, str | None]:
    """Return the path of a compiled deck (G3) or exported review (G4).

    Returns ``(path, None)`` on success or ``(None, error)`` where error is
    ``not_found``, ``not_ready``, or ``missing_file``.
    """
    record = read_run(run_id)
    if record is None:
        return None, "not_found"
    artefacts = record.get("artefacts") or {}
    key = {"compiled": "compiled_path", "export": "export_path"}.get(kind)
    if key is None:
        return None, "not_ready"
    path_value = artefacts.get(key)
    if not isinstance(path_value, str) or not path_value:
        return None, "not_ready"
    path = Path(path_value)
    if not path.is_file():
        return None, "missing_file"
    return str(path), None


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
