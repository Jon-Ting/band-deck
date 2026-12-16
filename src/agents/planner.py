"""Deterministic G1 planner with optional AI assist."""

from __future__ import annotations

from typing import Any

from src.agents import llm
from src.agents.conductor import intake_with_assist
from src.agents.config import get_ai_mode
from src.agents.contracts import (
    DETERMINISTIC,
    DETERMINISTIC_FALLBACK,
    PlanStep,
)
from src.agents.runs import new_run_id, utc_now
from src.agents.skills import SkillRegistry, build_default_registry


G1_GOAL = "G1"
G1_DESCRIPTION = "Make a slide deck for one song."
SUPPORTED_GOAL_ALIASES = {
    "g1",
    "make_deck",
    "make-deck",
    "make a deck",
    "deck",
}


def build_plan_record(
    payload: dict[str, Any],
    *,
    registry: SkillRegistry | None = None,
    provider: llm.LLMProvider | None = None,
) -> dict[str, Any]:
    """Build a G1 plan record, using AI assist only when configured."""
    registry = registry or build_default_registry()
    requested_mode = get_ai_mode(payload.get("mode"))

    active_mode = "off"
    active_provider = None
    fallback_reason = None
    if requested_mode != "off":
        active_provider = provider if provider is not None else llm.get_provider_from_env()
        if active_provider is None:
            fallback_reason = "AI provider is not configured. Deterministic planning is used."
        else:
            active_mode = requested_mode

    now = utc_now()
    record: dict[str, Any] = {
        "run_id": new_run_id(),
        "goal": G1_GOAL,
        "goal_description": G1_DESCRIPTION,
        "mode": active_mode,
        "requested_mode": requested_mode,
        "fallback_reason": fallback_reason,
        "status": "needs_input",
        "created_at": now,
        "updated_at": now,
        "request": {},
        "questions": [],
        "steps": [],
        "pending_step": None,
        "error": None,
        "artefacts": {},
    }

    goal_input = str(payload.get("goal") or G1_GOAL).strip().lower()
    if goal_input not in SUPPORTED_GOAL_ALIASES:
        record["questions"] = [
            {
                "field": "goal",
                "question": "Only goal G1 (make a deck for one song) is available in Phase 1.",
            }
        ]
        return record

    intake_result, intake_fallback = intake_with_assist(
        payload,
        mode=active_mode,
        provider=active_provider,
    )
    if intake_fallback:
        fallback_reason = intake_fallback
        active_mode = "off"
        record["fallback_reason"] = fallback_reason
        record["mode"] = "off"
    if not intake_result.ok:
        record["request"] = intake_result.data.get("request") or {}
        record["questions"] = intake_result.data.get("questions") or [
            {
                "field": "request",
                "question": intake_result.error or "Tell me what to make.",
            }
        ]
        record["error"] = intake_result.error
        if intake_result.fallback_reason:
            record["fallback_reason"] = intake_result.fallback_reason
        return record

    step_source = DETERMINISTIC_FALLBACK if fallback_reason else DETERMINISTIC
    request = intake_result.data["request"]
    record["request_intake_source"] = intake_result.source
    steps: list[PlanStep] = []

    def add_step(
        skill_name: str,
        reason: str,
        inputs: dict[str, Any],
        *,
        requires_approval: bool = False,
        source: str | None = None,
    ) -> None:
        manifest = registry.get(skill_name)
        steps.append(
            PlanStep(
                step_id=len(steps) + 1,
                skill=skill_name,
                goal=manifest.goal,
                mode="deterministic",
                source=step_source if source is None else source,
                reason=reason,
                requires_approval=requires_approval,
                inputs=inputs,
            )
        )

    add_step(
        "request-intake",
        "Parse the request and validate the song, key, style, and outputs.",
        {
            "song": request["song"],
            "artist": request.get("artist"),
            "key": request.get("key"),
            "style": request["style"],
            "outputs": request["outputs"],
        },
        source=None if fallback_reason else intake_result.source,
    )
    add_step(
        "song-research",
        "Find the song on the registered chord and lyric source.",
        {"song": request["song"], "artist": request.get("artist")},
    )
    add_step(
        "metadata-source",
        "Collect metadata from the found source and leave missing fields empty.",
        {"source": "song-research.raw_song"},
    )
    add_step(
        "chart-normalise",
        "Convert the raw chart into sections and ChordPro lines.",
        {
            "source": "song-research.raw_song",
            "metadata": "metadata-source.metadata",
        },
    )
    if request.get("key"):
        add_step(
            "transpose-key",
            f"Transpose chords to the requested key ({request['key']}).",
            {
                "from_key": "chart-normalise.original_key",
                "to_key": request["key"],
            },
        )
    add_step(
        "arrangement-plan",
        "Keep the source or user order, or propose one when no order is present.",
        {
            "sections": "chart-normalise.song",
            "requested_order": request.get("arrangement"),
        },
    )
    add_step(
        "deck-build",
        f"Build canonical YAML, Marp, and the {request['style']} preview.",
        {
            "song": "arrangement-plan.song",
            "style": request["style"],
            "outputs": request["outputs"],
        },
    )
    add_step(
        "deck-validate",
        "Check schema, chords, arrangement, fit, and licensing.",
        {"song": "arrangement-plan.song", "style": request["style"]},
    )
    save_formats = [
        fmt for fmt in request["outputs"] if fmt in ("yaml", "marp", "html")
    ] or ["yaml", "marp", "html"]
    add_step(
        "library-store",
        "Save the deck only after the user approves.",
        {
            "song": "deck-validate.song",
            "formats": save_formats,
            "approval": "required",
        },
        requires_approval=True,
    )

    record.update(
        {
            "status": "planned",
            "request": request,
            "questions": [],
            "steps": [step.to_dict() for step in steps],
            "error": None,
        }
    )
    return record
