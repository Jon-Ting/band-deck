"""Offline evaluation harness for the Band-Deck agent layer.

Runs a fixed set of song requests with offline song fixtures. No network calls
and no Marp CLI calls are made. The harness reports match rate, validation
pass rate, edit count, fallback rate, latency, and estimated AI cost.
"""

from __future__ import annotations

from contextlib import ExitStack
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from typing import Any
from unittest.mock import patch

from src.agents.runtime import run_goal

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


def _step_source(step: dict[str, Any]) -> str:
    result = step.get("result") if isinstance(step.get("result"), dict) else None
    if result:
        return str(result.get("source") or step.get("source") or "")
    return str(step.get("source") or "")


def _row_from_record(
    fixture: dict[str, Any],
    record: dict[str, Any],
    elapsed_ms: float,
) -> dict[str, Any]:
    expect = fixture.get("expect") if isinstance(fixture.get("expect"), dict) else {}
    expect_found = bool(expect.get("found", True))
    artefacts = record.get("artefacts") if isinstance(record.get("artefacts"), dict) else {}
    validation = artefacts.get("validation") if isinstance(artefacts.get("validation"), dict) else {}
    steps = record.get("steps") if isinstance(record.get("steps"), list) else []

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
    found = bool(
        research_step
        and research_step.get("status") == "done"
        and research_result.get("ok", True)
    )
    song_yaml = artefacts.get("song_yaml") if isinstance(artefacts.get("song_yaml"), dict) else {}
    found_title = str(song_yaml.get("title") or raw_song.get("title") or "").strip()

    expected_title = str(expect.get("title") or "").strip()
    if expect_found:
        title_matches = bool(
            found
            and (
                not expected_title
                or found_title.casefold() == expected_title.casefold()
            )
        )
    else:
        title_matches = not found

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

    return {
        "fixture_id": str(fixture.get("id") or ""),
        "goal": str(fixture.get("goal") or "G1"),
        "status": str(record.get("status") or ""),
        "found": found,
        "expect_found": expect_found,
        "matched": title_matches,
        "found_title": found_title,
        "validation_passed": validation_passed,
        "edit_count": edit_count,
        "key_matches": key_matches,
        "executed_steps": len(executed_steps),
        "fallback_steps": fallback_steps,
        "ai_steps": ai_steps,
        "fallback_reason": record.get("fallback_reason"),
        "latency_ms": round(elapsed_ms, 2),
        "llm_calls": int(metrics.get("llm_calls") or 0),
        "estimated_cost_usd": float(metrics.get("estimated_cost_usd") or 0.0),
    }


def _summarise(rows: list[dict[str, Any]], mode: str) -> dict[str, Any]:
    total = len(rows)
    found_rows = [row for row in rows if row["found"]]
    validation_rows = [
        row for row in found_rows if row["validation_passed"] is not None
    ]
    executed_steps = sum(row["executed_steps"] for row in rows)
    fallback_steps = sum(row["fallback_steps"] for row in rows)
    total_edits = sum(row["edit_count"] for row in found_rows)
    total_cost = sum(row["estimated_cost_usd"] for row in rows)
    total_llm_calls = sum(row["llm_calls"] for row in rows)
    latencies = [row["latency_ms"] for row in rows]

    return {
        "mode": mode,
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
            "total_estimated_usd": round(total_cost, 6),
            "average_estimated_usd": round(
                total_cost / total, 6
            ) if total else 0.0,
        },
        "llm_calls": total_llm_calls,
        "rows": rows,
    }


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
        for fixture in fixture_list:
            payload = {
                "goal": fixture.get("goal") or "G1",
                "mode": mode,
                "request": fixture["request"],
            }
            started = time.perf_counter()
            record = run_goal(payload, provider=provider)
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            rows.append(_row_from_record(fixture, record, elapsed_ms))
    return _summarise(rows, mode)


def format_report(summary: dict[str, Any]) -> str:
    """Format a short plain-text report for a summary."""
    latency = summary.get("latency") or {}
    cost = summary.get("cost") or {}
    lines = [
        (
            f"Agent offline evaluation (mode={summary.get('mode')}, "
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
            f"total ${cost.get('total_estimated_usd', 0.0):.6f}, "
            f"avg ${cost.get('average_estimated_usd', 0.0):.6f}"
        ),
        f"AI calls: {summary.get('llm_calls', 0)}",
    ]
    return "\n".join(lines)
