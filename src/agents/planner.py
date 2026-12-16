"""Deterministic planner with optional AI assist for G1-G4 goals."""

from __future__ import annotations

from typing import Any

from src.agents import llm
from src.agents.conductor import intake_with_assist
from src.agents.config import get_agent_limits, get_ai_mode
from src.agents.contracts import (
    DETERMINISTIC,
    DETERMINISTIC_FALLBACK,
    PROMPT_VERSION,
    PlanStep,
)
from src.agents.library_agent import (
    entries_from_slide_ids,
    parse_rights_text,
    parse_setlist_text,
    resolve_slide_requests,
)
from src.agents.runs import new_run_id, utc_now
from src.agents.skills import SkillRegistry, build_default_registry
from src.utils.slide_storage import get_slide, list_slides


G1_GOAL = "G1"
G1_DESCRIPTION = "Make a slide deck for one song."
G2_GOAL = "G2"
G2_DESCRIPTION = "Fix or improve a saved or open deck."
G3_GOAL = "G3"
G3_DESCRIPTION = "Build a set from saved slides and compile one deck."
G4_GOAL = "G4"
G4_DESCRIPTION = "Check sources and rights for an open deck or saved slides."
VALID_STYLES = ("practice", "performance", "simple")
SUPPORTED_GOAL_ALIASES = {
    "g1",
    "make_deck",
    "make-deck",
    "make a deck",
    "deck",
}
G2_GOAL_ALIASES = {
    "g2",
    "fix_deck",
    "fix-deck",
    "fix a deck",
    "fix deck",
    "improve a deck",
    "improve_deck",
}
G3_GOAL_ALIASES = {
    "g3",
    "build_set",
    "build-set",
    "build a set",
    "build a setlist",
    "make a setlist",
    "setlist",
    "set",
    "compile setlist",
    "compile a setlist",
}
G4_GOAL_ALIASES = {
    "g4",
    "check_sources",
    "check-sources",
    "check sources",
    "check sources and rights",
    "rights",
    "rights review",
    "check rights",
    "sources and rights",
    "review sources",
    "review rights",
}


def _resolve_ai(
    payload: dict[str, Any],
    provider: llm.LLMProvider | None,
) -> tuple[str, str, llm.LLMProvider | None, str | None]:
    """Resolve AI availability. ``assist`` and ``agent`` use the same path."""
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
    return requested_mode, active_mode, active_provider, fallback_reason


def _base_record(
    goal: str,
    description: str,
    *,
    requested_mode: str,
    active_mode: str,
    fallback_reason: str | None,
    model: str | None = None,
) -> dict[str, Any]:
    now = utc_now()
    return {
        "run_id": new_run_id(),
        "goal": goal,
        "goal_description": description,
        "mode": active_mode,
        "requested_mode": requested_mode,
        "model": model,
        "prompt_version": PROMPT_VERSION if model else None,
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
        "limits": get_agent_limits(),
        "metrics": {},
    }


def build_plan_record(
    payload: dict[str, Any],
    *,
    registry: SkillRegistry | None = None,
    provider: llm.LLMProvider | None = None,
) -> dict[str, Any]:
    """Build a G1 or G2 plan record, using AI assist only when configured."""
    registry = registry or build_default_registry()
    requested_mode, active_mode, active_provider, fallback_reason = _resolve_ai(
        payload, provider
    )
    model_name = str(getattr(active_provider, "model", "") or "") or None
    goal_input = str(payload.get("goal") or G1_GOAL).strip().lower()
    if goal_input in G2_GOAL_ALIASES:
        return _build_g2_plan_record(
            payload,
            registry=registry,
            requested_mode=requested_mode,
            active_mode=active_mode,
            fallback_reason=fallback_reason,
            model=model_name,
        )
    if goal_input in G3_GOAL_ALIASES:
        return _build_g3_plan_record(
            payload,
            registry=registry,
            requested_mode=requested_mode,
            active_mode=active_mode,
            fallback_reason=fallback_reason,
            model=model_name,
        )
    if goal_input in G4_GOAL_ALIASES:
        return _build_g4_plan_record(
            payload,
            registry=registry,
            requested_mode=requested_mode,
            active_mode=active_mode,
            fallback_reason=fallback_reason,
            model=model_name,
        )

    record = _base_record(
        G1_GOAL,
        G1_DESCRIPTION,
        requested_mode=requested_mode,
        active_mode=active_mode,
        fallback_reason=fallback_reason,
        model=model_name,
    )

    if goal_input not in SUPPORTED_GOAL_ALIASES:
        record["questions"] = [
            {
                "field": "goal",
                "question": "This goal is not available. Use G1 (make a deck), G2 (fix a deck), G3 (build a set), or G4 (check sources and rights).",
            }
        ]
        return record

    provider_fallback_reason = fallback_reason
    intake_result, intake_fallback = intake_with_assist(
        payload,
        mode=active_mode,
        provider=active_provider,
    )
    record["request_intake_source"] = intake_result.source
    record["request_intake_model"] = intake_result.model
    record["request_intake_prompt_version"] = intake_result.prompt_version
    record["request_intake_fallback_reason"] = intake_result.fallback_reason
    if intake_fallback:
        fallback_reason = intake_fallback
        record["fallback_reason"] = fallback_reason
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

    step_source = (
        DETERMINISTIC_FALLBACK if provider_fallback_reason else DETERMINISTIC
    )
    request = intake_result.data["request"]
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
        source=None if provider_fallback_reason else intake_result.source,
    )
    steps[-1].model = intake_result.model
    steps[-1].prompt_version = intake_result.prompt_version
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
            "suggest_arrangement": request.get("suggest_arrangement"),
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


def _build_g2_plan_record(
    payload: dict[str, Any],
    *,
    registry: SkillRegistry,
    requested_mode: str,
    active_mode: str,
    fallback_reason: str | None,
    model: str | None = None,
) -> dict[str, Any]:
    record = _base_record(
        G2_GOAL,
        G2_DESCRIPTION,
        requested_mode=requested_mode,
        active_mode=active_mode,
        fallback_reason=fallback_reason,
        model=model,
    )

    raw_request = payload.get("request") if isinstance(payload.get("request"), dict) else {}
    source = raw_request or payload
    slide_id = source.get("slide_id")
    song_payload = source.get("song") if isinstance(source.get("song"), dict) else source.get("song_yaml")
    style = str(source.get("style") or "practice").strip().lower()
    if style not in VALID_STYLES:
        style = "practice"

    request: dict[str, Any] = {"style": style}
    if slide_id not in (None, ""):
        slide_id = str(slide_id)
        if not get_slide(slide_id):
            record["questions"] = [
                {"field": "slide_id", "question": f"Slide '{slide_id}' was not found."}
            ]
            record["error"] = "Slide not found."
            return record
        request["slide_id"] = slide_id
    elif isinstance(song_payload, dict) and song_payload:
        request["song_yaml"] = song_payload
    else:
        record["questions"] = [
            {
                "field": "song",
                "question": "Open a deck or give a saved slide id to fix.",
            }
        ]
        record["error"] = "No deck data was supplied."
        return record

    step_source = DETERMINISTIC_FALLBACK if fallback_reason else DETERMINISTIC
    steps: list[PlanStep] = []

    def add_step(
        skill_name: str,
        reason: str,
        inputs: dict[str, Any],
        *,
        requires_approval: bool = False,
    ) -> None:
        manifest = registry.get(skill_name)
        steps.append(
            PlanStep(
                step_id=len(steps) + 1,
                skill=skill_name,
                goal=manifest.goal,
                mode="deterministic",
                source=step_source,
                reason=reason,
                requires_approval=requires_approval,
                inputs=inputs,
            )
        )

    add_step(
        "deck-validate",
        "Check schema, chords, arrangement, fit, and licensing.",
        {"song": "request.song_yaml or saved slide", "style": style},
    )
    add_step(
        "deck-fix",
        "Propose validated fixes for deck issues. Lyrics are not changed.",
        {
            "song": "deck-validate.song",
            "validation": "deck-validate.validation",
            "style": style,
            "approval_granted": False,
        },
    )
    add_step(
        "deck-fix",
        "Apply only approved fixes that pass validation.",
        {
            "song": "deck-fix.song",
            "fixes": "deck-fix.fixes",
            "approval": "required",
        },
        requires_approval=True,
    )
    add_step(
        "deck-build",
        "Rebuild the preview with the approved fixes.",
        {
            "song": "deck-fix.song",
            "style": "deck-fix.style",
            "outputs": ["yaml", "marp", "html"],
        },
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


def _song_queries(value: Any) -> list[str] | None:
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return None


def _build_g3_plan_record(
    payload: dict[str, Any],
    *,
    registry: SkillRegistry,
    requested_mode: str,
    active_mode: str,
    fallback_reason: str | None,
    model: str | None = None,
) -> dict[str, Any]:
    record = _base_record(
        G3_GOAL,
        G3_DESCRIPTION,
        requested_mode=requested_mode,
        active_mode=active_mode,
        fallback_reason=fallback_reason,
        model=model,
    )

    raw_request = payload.get("request") if isinstance(payload.get("request"), dict) else {}
    source = raw_request or payload
    raw_ids = source.get("slide_ids")
    raw_songs = source.get("songs")
    text = source.get("text")
    parsed_text: dict[str, Any] = {}
    if not raw_ids and not raw_songs and isinstance(text, str) and text.strip():
        parsed_text = parse_setlist_text(text)

    suggest_order = source.get("suggest_order")
    if suggest_order is None:
        suggest_order = parsed_text.get("suggest_order", False)
    suggest_order = bool(suggest_order)

    slides = list_slides()
    entries: list[dict[str, Any]] = []
    questions: list[dict[str, str]] = []
    if raw_ids not in (None, "", []):
        if isinstance(raw_ids, list):
            entries, questions = entries_from_slide_ids(raw_ids, slides)
        else:
            questions = [
                {
                    "field": "slide_ids",
                    "question": "slide_ids must be a list of saved slide ids.",
                }
            ]
    else:
        queries = _song_queries(raw_songs)
        if queries is None:
            queries = list(parsed_text.get("songs") or [])
        if not queries:
            record["questions"] = [
                {
                    "field": "songs",
                    "question": "Which saved songs should I put in the set? List the song titles.",
                }
            ]
            record["error"] = "No songs were supplied."
            return record
        entries, questions = resolve_slide_requests(slides, queries)

    if questions:
        record["questions"] = questions
        record["error"] = questions[0]["question"]
        return record
    if not entries:
        record["questions"] = [
            {
                "field": "songs",
                "question": "Which saved songs should I put in the set? List the song titles.",
            }
        ]
        record["error"] = "No songs were supplied."
        return record

    slide_ids = [entry["slide_id"] for entry in entries]
    request: dict[str, Any] = {
        "slide_ids": slide_ids,
        "setlist": entries,
        "suggest_order": suggest_order,
    }
    if isinstance(text, str) and text.strip():
        request["text"] = text.strip()

    step_source = DETERMINISTIC_FALLBACK if fallback_reason else DETERMINISTIC
    steps: list[PlanStep] = []

    def add_step(
        skill_name: str,
        reason: str,
        inputs: dict[str, Any],
        *,
        requires_approval: bool = False,
    ) -> None:
        manifest = registry.get(skill_name)
        steps.append(
            PlanStep(
                step_id=len(steps) + 1,
                skill=skill_name,
                goal=manifest.goal,
                mode="deterministic",
                source=step_source,
                reason=reason,
                requires_approval=requires_approval,
                inputs=inputs,
            )
        )

    add_step(
        "setlist-compile",
        "Resolve the saved slides and propose the order. No file is written yet.",
        {
            "slide_ids": slide_ids,
            "suggest_order": suggest_order,
            "propose": True,
        },
    )
    add_step(
        "setlist-compile",
        "Compile the ordered slides into one HTML deck only after the user approves.",
        {
            "slide_ids": "setlist-compile.slide_ids",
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


def _build_g4_plan_record(
    payload: dict[str, Any],
    *,
    registry: SkillRegistry,
    requested_mode: str,
    active_mode: str,
    fallback_reason: str | None,
    model: str | None = None,
) -> dict[str, Any]:
    record = _base_record(
        G4_GOAL,
        G4_DESCRIPTION,
        requested_mode=requested_mode,
        active_mode=active_mode,
        fallback_reason=fallback_reason,
        model=model,
    )

    raw_request = payload.get("request") if isinstance(payload.get("request"), dict) else {}
    source = raw_request or payload
    text = source.get("text")
    raw_ids = source.get("slide_ids")
    raw_songs = source.get("songs")
    single_slide_id = source.get("slide_id")
    song_payload = source.get("song")
    if not isinstance(song_payload, dict):
        song_payload = source.get("song_yaml")

    slides = list_slides()
    entries: list[dict[str, Any]] = []
    questions: list[dict[str, str]] = []
    request: dict[str, Any] = {}

    if single_slide_id not in (None, ""):
        entries, questions = entries_from_slide_ids([str(single_slide_id)], slides)
    elif raw_ids not in (None, "", []):
        if isinstance(raw_ids, list):
            entries, questions = entries_from_slide_ids(raw_ids, slides)
        else:
            questions = [
                {
                    "field": "slide_ids",
                    "question": "slide_ids must be a list of saved slide ids.",
                }
            ]
    else:
        queries = _song_queries(raw_songs)
        if queries is None and isinstance(text, str) and text.strip():
            queries = list(parse_rights_text(text).get("songs") or [])
        if queries:
            entries, questions = resolve_slide_requests(slides, queries)

    if not questions and not entries and isinstance(song_payload, dict) and song_payload:
        request["song_yaml"] = song_payload

    if questions:
        record["questions"] = questions
        record["error"] = questions[0]["question"]
        return record
    if not request.get("song_yaml") and not entries:
        record["questions"] = [
            {
                "field": "song",
                "question": "Open a deck or name saved songs to check sources and rights.",
            }
        ]
        record["error"] = "No song data was supplied."
        return record

    if entries:
        request["slide_ids"] = [entry["slide_id"] for entry in entries]
        request["setlist"] = entries
    if isinstance(text, str) and text.strip():
        request["text"] = text.strip()

    step_source = DETERMINISTIC_FALLBACK if fallback_reason else DETERMINISTIC
    steps: list[PlanStep] = []

    def add_step(
        skill_name: str,
        reason: str,
        inputs: dict[str, Any],
        *,
        requires_approval: bool = False,
    ) -> None:
        manifest = registry.get(skill_name)
        steps.append(
            PlanStep(
                step_id=len(steps) + 1,
                skill=skill_name,
                goal=manifest.goal,
                mode="deterministic",
                source=step_source,
                reason=reason,
                requires_approval=requires_approval,
                inputs=inputs,
            )
        )

    add_step(
        "rights-review",
        "Check sources, confidence, licence status, and review items for each song.",
        {"songs": "request.song_yaml or saved slides"},
    )
    add_step(
        "rights-review",
        "Export the review summary only after the user approves.",
        {"review": "rights-review.rights_review", "approval": "required"},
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
