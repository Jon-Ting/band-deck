"""Offline evaluation harness for the Band-Deck agent layer.

Runs a fixed set of G1-G4 requests with offline fixtures. No network calls and
no Marp CLI calls are made. The harness reports expectation match rate,
validation pass rate, edit count, fallback rate, latency, and estimated AI
cost.
"""

from __future__ import annotations

from contextlib import ExitStack
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from typing import Any
from unittest.mock import patch

from src.agents.llm import LLMError
from src.agents.runs import write_run
from src.agents.runtime import approve_run, run_goal
from src.agents.text_request import parse_free_text_request

FIXTURES_PATH = Path(__file__).with_name("eval_fixtures.json")


def load_eval_fixtures(path: Path | str | None = None) -> list[dict[str, Any]]:
    """Load the fixed offline fixtures and return the fixture list."""
    fixture_path = Path(path) if path else FIXTURES_PATH
    with fixture_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError("Evaluation fixtures file must hold a JSON object.")
    fixtures = payload.get("fixtures")
    if not isinstance(fixtures, list) or not fixtures:
        raise ValueError("Evaluation fixtures file must hold a non-empty fixtures list.")
    seen: set[str] = set()
    for fixture in fixtures:
        if not isinstance(fixture, dict):
            raise ValueError("Each evaluation fixture must be a JSON object.")
        fixture_id = str(fixture.get("id") or "").strip()
        if not fixture_id:
            raise ValueError("Each evaluation fixture needs an id.")
        if fixture_id in seen:
            raise ValueError(f"Duplicate evaluation fixture id: {fixture_id}")
        seen.add(fixture_id)
        if not isinstance(fixture.get("request"), dict):
            raise ValueError(f"Fixture {fixture_id} needs a request object.")
    return fixtures


def _fake_search_for(fixtures: list[dict[str, Any]]):
    by_title: dict[str, dict[str, Any]] = {}
    for fixture in fixtures:
        song = fixture.get("song")
        if isinstance(song, dict) and song.get("title"):
            by_title.setdefault(str(song["title"]).strip().lower(), song)

    def fake_search(song_name, artist="", target_key=None, log_mode="preview"):
        return by_title.get(str(song_name).strip().lower())

    return fake_search


def _fake_preview(payload: dict[str, Any]) -> dict[str, Any]:
    song = payload.get("song") or {}
    title = str(song.get("title") or "Song")
    return {
        "marp_markdown": f"# {title}\n",
        "html_content": f"<html><body><h1>{title}</h1></body></html>",
        "slide_count": 1,
        "warnings": [],
    }


def _default_ai_response(purpose: str, user: str) -> dict[str, Any]:
    try:
        data = json.loads(user)
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    if purpose == "request-intake":
        return parse_free_text_request(str(data.get("text") or ""))
    if purpose == "song-research":
        return {"match": "yes", "reason": "Title and artist match."}
    if purpose == "metadata-source":
        source = data.get("source") if isinstance(data.get("source"), dict) else {}
        artist = str(source.get("artist") or "").strip()
        return {"authors": [artist]} if artist else {}
    if purpose == "deck-validate":
        return {"fix_notes": ["Check the licence before you share this deck."]}
    if purpose == "arrangement-plan":
        sections = data.get("sections") if isinstance(data.get("sections"), list) else []
        names = [
            str(item.get("name"))
            for item in sections
            if isinstance(item, dict) and item.get("name")
        ]
        return {"arrangement": names}
    if purpose == "setlist-order":
        songs = data.get("songs") if isinstance(data.get("songs"), list) else []
        return {
            "slide_ids": [
                str(item.get("slide_id"))
                for item in songs
                if isinstance(item, dict) and item.get("slide_id")
            ]
        }
    raise LLMError(f"fixture provider has no response for {purpose}")


class _FixtureEvalProvider:
    """Small scripted provider for offline AI failure-path fixtures."""

    model = "eval-fixture"

    def __init__(self, spec: dict[str, Any]) -> None:
        self.max_retries = max(0, int(spec.get("retries") or 0))
        self.responses = spec.get("responses") if isinstance(spec.get("responses"), dict) else {}
        failures = spec.get("failures") if isinstance(spec.get("failures"), dict) else {}
        self.failures = {
            str(purpose): int(count or 0)
            for purpose, count in failures.items()
        }
        self.calls: list[str] = []

    def complete_json_once(
        self,
        *,
        system: str,
        user: str,
        purpose: str = "",
    ) -> dict[str, Any]:
        self.calls.append(purpose)
        remaining = self.failures.get(purpose, 0)
        if remaining > 0:
            self.failures[purpose] = remaining - 1
            raise LLMError(f"fixture provider failure for {purpose}")
        if purpose in self.responses:
            return deepcopy(self.responses[purpose])
        return _default_ai_response(purpose, user)

    def complete_json(
        self,
        *,
        system: str,
        user: str,
        purpose: str = "",
    ) -> dict[str, Any]:
        return self.complete_json_once(system=system, user=user, purpose=purpose)


def _step_source(step: dict[str, Any]) -> str:
    result = step.get("result") if isinstance(step.get("result"), dict) else None
    if result:
        return str(result.get("source") or step.get("source") or "")
    return str(step.get("source") or "")


def _expect_mismatches(expect: dict[str, Any], row: dict[str, Any]) -> list[str]:
    mismatches: list[str] = []

    def add(field: str, expected: Any, actual: Any) -> None:
        mismatches.append(f"{field}: expected {expected!r}, got {actual!r}")

    if "goal" in expect and row["goal"] != str(expect["goal"]):
        add("goal", expect["goal"], row["goal"])
    if "status" in expect and row["status"] != str(expect["status"]):
        add("status", expect["status"], row["status"])
    if "found" in expect and row["found"] != bool(expect["found"]):
        add("found", bool(expect["found"]), row["found"])
    if expect.get("title"):
        expected_title = str(expect["title"]).strip().casefold()
        if not row["found"] or row["found_title"].casefold() != expected_title:
            add("title", expect["title"], row["found_title"])
    if "key" in expect and row["key_matches"] is not True:
        add("key", expect["key"], row["key_matches"])
    if "valid" in expect and row["validation_passed"] != bool(expect["valid"]):
        add("valid", bool(expect["valid"]), row["validation_passed"])
    if "question_field" in expect and row["question_field"] != expect["question_field"]:
        add("question_field", expect["question_field"], row["question_field"])
    for field, row_field in (
        ("error_contains", "error"),
        ("fallback_contains", "fallback_reason"),
    ):
        if field in expect:
            needle = str(expect[field]).lower()
            if needle not in str(row.get(row_field) or "").lower():
                add(field, expect[field], row.get(row_field))
    if "review_contains" in expect:
        needle = str(expect["review_contains"]).lower()
        if not any(needle in item.lower() for item in row["review_items"]):
            add("review_contains", expect["review_contains"], row["review_items"])
    if "min_fixes" in expect and row["fixes_count"] < int(expect["min_fixes"]):
        add("min_fixes", expect["min_fixes"], row["fixes_count"])
    if "rights_song_count" in expect and row["rights_song_count"] != int(
        expect["rights_song_count"]
    ):
        add("rights_song_count", expect["rights_song_count"], row["rights_song_count"])
    if (
        "rights_license_status" in expect
        and row["rights_license_status"] != expect["rights_license_status"]
    ):
        add(
            "rights_license_status",
            expect["rights_license_status"],
            row["rights_license_status"],
        )
    if "slide_ids" in expect:
        expected_ids = [str(item) for item in expect["slide_ids"]]
        if row["slide_ids"] != expected_ids:
            add("slide_ids", expected_ids, row["slide_ids"])
    if "plain_fix_notes_present" in expect:
        expected_present = bool(expect["plain_fix_notes_present"])
        if row["plain_fix_notes_present"] != expected_present:
            add(
                "plain_fix_notes_present",
                expected_present,
                row["plain_fix_notes_present"],
            )
    if "llm_calls" in expect and row["llm_calls"] != int(expect["llm_calls"]):
        add("llm_calls", expect["llm_calls"], row["llm_calls"])
    if "min_llm_calls" in expect and row["llm_calls"] < int(expect["min_llm_calls"]):
        add("min_llm_calls", expect["min_llm_calls"], row["llm_calls"])
    if "min_elapsed_ms" in expect and row["elapsed_ms"] < float(
        expect["min_elapsed_ms"]
    ):
        add("min_elapsed_ms", expect["min_elapsed_ms"], row["elapsed_ms"])
    if "min_estimated_cost_aud" in expect and row["estimated_cost_aud"] < float(
        expect["min_estimated_cost_aud"]
    ):
        add(
            "min_estimated_cost_aud",
            expect["min_estimated_cost_aud"],
            row["estimated_cost_aud"],
        )
    return mismatches


def _row_from_record(
    fixture: dict[str, Any],
    record: dict[str, Any],
    elapsed_ms: float,
    *,
    requested_mode: str = "off",
) -> dict[str, Any]:
    expect = fixture.get("expect") if isinstance(fixture.get("expect"), dict) else {}
    goal = str(record.get("goal") or fixture.get("goal") or "G1")
    fixture_mode = str(fixture.get("mode") or requested_mode)
    effective_mode = str(record.get("mode") or fixture_mode)
    scripted = isinstance(fixture.get("ai"), dict)
    artefacts = record.get("artefacts") if isinstance(record.get("artefacts"), dict) else {}
    validation = artefacts.get("validation") if isinstance(artefacts.get("validation"), dict) else {}
    steps = record.get("steps") if isinstance(record.get("steps"), list) else []
    request_data = record.get("request") if isinstance(record.get("request"), dict) else {}

    research_step = next(
        (step for step in steps if step.get("skill") == "song-research"),
        None,
    )
    research_result = (
        (research_step or {}).get("result")
        if isinstance((research_step or {}).get("result"), dict)
        else {}
    )
    raw_song = (research_result.get("data") or {}).get("raw_song") or {}
    if goal == "G1":
        found = bool(
            research_step
            and research_step.get("status") == "done"
            and research_result.get("ok", True)
        )
    else:
        found = bool(
            artefacts.get("song_yaml")
            or artefacts.get("rights_review")
            or artefacts.get("slide_ids")
            or artefacts.get("setlist")
            or artefacts.get("validation")
        )
    song_yaml = artefacts.get("song_yaml") if isinstance(artefacts.get("song_yaml"), dict) else {}
    found_title = str(song_yaml.get("title") or raw_song.get("title") or "").strip()

    validation_present = bool(validation)
    validation_passed = bool(validation.get("is_valid")) if validation_present else None
    edit_count = (
        len(validation.get("errors") or []) + len(validation.get("overflow") or [])
        if validation_present
        else 0
    )
    expected_key = expect.get("key")
    key_matches = None
    if expected_key:
        key_matches = str(song_yaml.get("target_key") or "") == str(expected_key)

    executed_steps = [
        step for step in steps if isinstance(step.get("result"), dict)
    ]
    fallback_steps = sum(
        1
        for step in executed_steps
        if (step.get("result") or {}).get("source") == "deterministic-fallback"
    )
    ai_steps = sum(
        1
        for step in executed_steps
        if (step.get("result") or {}).get("source") == "ai-assist"
    )
    metrics = record.get("metrics") if isinstance(record.get("metrics"), dict) else {}

    question = (record.get("questions") or [None])[0] if isinstance(record.get("questions"), list) else None
    question_field = (
        str(question.get("field"))
        if isinstance(question, dict) and question.get("field")
        else None
    )
    review_items = [
        str(item)
        for item in (
            artefacts.get("review_items")
            or validation.get("review_items")
            or []
        )
        if str(item).strip()
    ]
    fixes = artefacts.get("fixes") if isinstance(artefacts.get("fixes"), list) else []
    rights_review = (
        artefacts.get("rights_review")
        if isinstance(artefacts.get("rights_review"), dict)
        else {}
    )
    rights_songs = (
        rights_review.get("songs")
        if isinstance(rights_review.get("songs"), list)
        else []
    )
    first_rights_song = rights_songs[0] if rights_songs and isinstance(rights_songs[0], dict) else {}
    slide_ids = artefacts.get("slide_ids") or request_data.get("slide_ids") or []
    if not isinstance(slide_ids, list):
        slide_ids = []

    row: dict[str, Any] = {
        "fixture_id": str(fixture.get("id") or ""),
        "goal": goal,
        "mode": effective_mode,
        "requested_mode": str(record.get("requested_mode") or fixture_mode),
        "scripted": scripted,
        "status": str(record.get("status") or ""),
        "found": found,
        "expect_found": bool(expect.get("found", True)),
        "matched": False,
        "found_title": found_title,
        "validation_passed": validation_passed,
        "edit_count": edit_count,
        "key_matches": key_matches,
        "question_field": question_field,
        "error": record.get("error"),
        "review_items": review_items,
        "fixes_count": len(fixes),
        "rights_song_count": len(rights_songs),
        "rights_license_status": first_rights_song.get("license_status"),
        "slide_ids": [str(slide_id) for slide_id in slide_ids],
        "plain_fix_notes_present": "plain_fix_notes" in validation,
        "step_sources": [_step_source(step) for step in steps],
        "executed_steps": len(executed_steps),
        "fallback_steps": fallback_steps,
        "ai_steps": ai_steps,
        "fallback_reason": record.get("fallback_reason"),
        "elapsed_ms": round(float(metrics.get("elapsed_ms") or 0.0), 2),
        "latency_ms": round(elapsed_ms, 2),
        "llm_calls": int(metrics.get("llm_calls") or 0),
        "estimated_cost_aud": float(metrics.get("estimated_cost_aud") or 0.0),
    }
    mismatches = _expect_mismatches(expect, row)
    row["matched"] = not mismatches
    row["mismatches"] = mismatches
    return row


def _summarise(rows: list[dict[str, Any]], mode: str) -> dict[str, Any]:
    total = len(rows)
    effective_modes: dict[str, int] = {}
    for row in rows:
        effective = str(row.get("mode") or "off")
        effective_modes[effective] = effective_modes.get(effective, 0) + 1
    scripted_fixture_count = sum(1 for row in rows if row.get("scripted"))
    found_rows = [row for row in rows if row["found"]]
    validation_rows = [
        row for row in rows if row["validation_passed"] is not None
    ]
    executed_steps = sum(row["executed_steps"] for row in rows)
    fallback_steps = sum(row["fallback_steps"] for row in rows)
    total_edits = sum(row["edit_count"] for row in found_rows)
    total_cost = sum(row["estimated_cost_aud"] for row in rows)
    total_llm_calls = sum(row["llm_calls"] for row in rows)
    latencies = [row["latency_ms"] for row in rows]

    return {
        "mode": mode,
        "requested_mode": mode,
        "effective_modes": dict(sorted(effective_modes.items())),
        "scripted_fixture_count": scripted_fixture_count,
        "fixture_count": total,
        "match_rate": round(
            sum(1 for row in rows if row["matched"]) / total, 4
        ) if total else 0.0,
        "validation_pass_rate": round(
            sum(1 for row in validation_rows if row["validation_passed"])
            / len(validation_rows),
            4,
        ) if validation_rows else 0.0,
        "average_edit_count": round(
            total_edits / len(found_rows), 4
        ) if found_rows else 0.0,
        "total_edit_count": total_edits,
        "fallback_rate": round(
            fallback_steps / executed_steps, 4
        ) if executed_steps else 0.0,
        "run_fallback_rate": round(
            sum(
                1
                for row in rows
                if row["fallback_steps"] or row["fallback_reason"]
            )
            / total,
            4,
        ) if total else 0.0,
        "latency": {
            "average_ms": round(sum(latencies) / total, 2) if total else 0.0,
            "max_ms": round(max(latencies), 2) if latencies else 0.0,
        },
        "cost": {
            "total_estimated_aud": round(total_cost, 6),
            "average_estimated_aud": round(
                total_cost / total, 6
            ) if total else 0.0,
        },
        "llm_calls": total_llm_calls,
        "rows": rows,
    }


def _run_fixture(
    fixture: dict[str, Any],
    *,
    mode: str,
    provider: Any | None,
) -> tuple[dict[str, Any], float]:
    goal = str(fixture.get("goal") or "G1")
    effective_mode = str(fixture.get("mode") or mode)
    ai_spec = fixture.get("ai") if isinstance(fixture.get("ai"), dict) else None
    fixture_provider = _FixtureEvalProvider(ai_spec) if ai_spec else provider
    request = deepcopy(fixture["request"])
    song_yaml = fixture.get("song_yaml")
    if (
        goal in ("G2", "G4")
        and isinstance(song_yaml, dict)
        and "song" not in request
        and "song_yaml" not in request
    ):
        request["song"] = deepcopy(song_yaml)
    slides = (
        fixture.get("saved_slides")
        if isinstance(fixture.get("saved_slides"), list)
        else []
    )

    with ExitStack() as stack:
        stack.enter_context(
            patch("src.agents.planner.list_slides", lambda: deepcopy(slides))
        )
        stack.enter_context(
            patch(
                "src.agents.skills.executors.list_slides",
                lambda: deepcopy(slides),
            )
        )
        started = time.perf_counter()
        record = run_goal(
            {"goal": goal, "mode": effective_mode, "request": request},
            provider=fixture_provider,
        )
        approval = fixture.get("approval")
        if (
            isinstance(approval, dict)
            and record.get("status") == "awaiting_approval"
        ):
            metrics = dict(record.get("metrics") or {})
            metrics["elapsed_ms"] = float(approval.get("pretend_elapsed_ms") or 0.0)
            record["metrics"] = metrics
            limits = dict(record.get("limits") or {})
            if approval.get("max_seconds") is not None:
                limits["max_seconds"] = float(approval["max_seconds"])
            record["limits"] = limits
            write_run(record)
            approved, _error = approve_run(str(record.get("run_id") or ""))
            if approved is not None:
                record = approved
        elapsed_ms = (time.perf_counter() - started) * 1000.0
    return record, elapsed_ms


def evaluate_fixtures(
    fixtures: list[dict[str, Any]] | None = None,
    *,
    fixtures_path: Path | str | None = None,
    mode: str = "off",
    provider: Any | None = None,
    runs_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Run the offline fixtures and return metric rows and a summary."""
    fixture_list = fixtures if fixtures is not None else load_eval_fixtures(fixtures_path)
    search_fn = _fake_search_for(fixture_list)
    rows: list[dict[str, Any]] = []
    with ExitStack() as stack:
        tmpdir = stack.enter_context(TemporaryDirectory(prefix="band-deck-eval-"))
        run_path = Path(runs_dir) if runs_dir else Path(tmpdir) / "runs"
        stack.enter_context(patch("src.agents.runs.RUNS_DIR", run_path))
        stack.enter_context(
            patch("src.agents.skills.executors.search_song", search_fn)
        )
        stack.enter_context(
            patch("src.agents.skills.executors.generate_preview", _fake_preview)
        )
        stack.enter_context(
            patch(
                "src.agents.rights_review.EXPORTS_DIR",
                Path(tmpdir) / "exports",
            )
        )
        for fixture in fixture_list:
            record, elapsed_ms = _run_fixture(
                fixture,
                mode=mode,
                provider=provider,
            )
            rows.append(
                _row_from_record(
                    fixture,
                    record,
                    elapsed_ms,
                    requested_mode=mode,
                )
            )
    return _summarise(rows, mode)


def format_report(summary: dict[str, Any]) -> str:
    """Format a short plain-text report for a summary."""
    latency = summary.get("latency") or {}
    cost = summary.get("cost") or {}
    effective_modes = summary.get("effective_modes") or {}
    modes_text = ", ".join(
        f"{name}={count}" for name, count in sorted(effective_modes.items())
    ) or "none"
    lines = [
        (
            f"Agent offline evaluation (mode={summary.get('mode')}, "
            f"effective modes: {modes_text}, "
            f"scripted fixtures: {summary.get('scripted_fixture_count', 0)}, "
            f"fixtures={summary.get('fixture_count')})"
        ),
        f"match rate: {summary.get('match_rate', 0.0) * 100:.1f}%",
        (
            "validation pass rate: "
            f"{summary.get('validation_pass_rate', 0.0) * 100:.1f}%"
        ),
        (
            "edit count: "
            f"avg {summary.get('average_edit_count', 0.0):.2f}, "
            f"total {summary.get('total_edit_count', 0)}"
        ),
        (
            "fallback rate: "
            f"{summary.get('fallback_rate', 0.0) * 100:.1f}% "
            f"(runs {summary.get('run_fallback_rate', 0.0) * 100:.1f}%)"
        ),
        (
            "latency: "
            f"avg {latency.get('average_ms', 0.0):.1f} ms, "
            f"max {latency.get('max_ms', 0.0):.1f} ms"
        ),
        (
            "cost: "
            f"total A${cost.get('total_estimated_aud', 0.0):.6f}, "
            f"avg A${cost.get('average_estimated_aud', 0.0):.6f}"
        ),
        f"AI calls: {summary.get('llm_calls', 0)}",
    ]
    return "\n".join(lines)
