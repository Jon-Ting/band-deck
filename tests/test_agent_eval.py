"""Tests for the Phase-5 offline evaluation harness and metrics."""

import json

from src.agents.evaluation import (
    evaluate_fixtures,
    format_report,
    load_eval_fixtures,
)
from src.agents.llm import LLMError
from src.agents.text_request import parse_free_text_request


class GroundedEvalProvider:
    model = "eval-fake"

    def __init__(self):
        self.calls = []

    def complete_json(self, *, system, user, purpose=""):
        self.calls.append(purpose)
        try:
            data = json.loads(user)
        except ValueError:
            data = {}
        if purpose == "request-intake":
            return parse_free_text_request(str(data.get("text") or ""))
        if purpose == "song-research":
            return {"match": "yes", "reason": "Title and artist match."}
        if purpose == "metadata-source":
            source = data.get("source") or {}
            artist = str(source.get("artist") or "").strip()
            return {"authors": [artist]} if artist else {}
        if purpose == "deck-validate":
            return {"fix_notes": ["Check the licence before you share this deck."]}
        if purpose == "arrangement-plan":
            return {"arrangement": []}
        raise AssertionError(f"Unexpected purpose: {purpose}")


class FailingProvider:
    model = "fail-fake"

    def __init__(self):
        self.calls = 0

    def complete_json(self, *, system, user, purpose=""):
        self.calls += 1
        raise LLMError("model down")


def test_offline_eval_fixtures_are_fixed_and_valid():
    fixtures = load_eval_fixtures()

    assert [fixture["id"] for fixture in fixtures] == [
        "g1-amazing-grace-musician",
        "g1-amazing-grace-transposed",
        "g1-holy-holy-holy-audience",
        "g1-long-verse-overflow",
        "g1-missing-song",
        "g2-long-verse-style-fix",
        "g3-two-song-set-proposal",
        "g4-open-deck-rights-review",
        "g1-uncited-source",
        "g1-uncertain-match",
        "g1-unsafe-fix-notes",
        "g1-missing-key",
        "g1-approval-time-limit",
        "g1-retry-metering",
    ]
    assert {fixture["goal"] for fixture in fixtures} == {"G1", "G2", "G3", "G4"}
    by_id = {fixture["id"]: fixture for fixture in fixtures}
    assert by_id["g1-uncertain-match"]["ai"]["responses"]["song-research"]["match"] == "uncertain"
    assert "approval" in by_id["g1-approval-time-limit"]
    for fixture in fixtures:
        assert isinstance(fixture["request"], dict)
        if isinstance(fixture.get("song"), dict):
            assert fixture["song"]["content"]
        if isinstance(fixture.get("song_yaml"), dict):
            assert fixture["song_yaml"]["title"]
            assert fixture["song_yaml"]["sections"]
            assert fixture["song_yaml"]["arrangement"]
        if isinstance(fixture.get("saved_slides"), list):
            assert fixture["saved_slides"]
            assert all(slide["filenames"]["yaml"] for slide in fixture["saved_slides"])


def test_offline_eval_default_run_measures_metrics(tmp_path):
    runs_dir = tmp_path / "runs"
    summary = evaluate_fixtures(mode="off", runs_dir=runs_dir)

    assert summary["fixture_count"] == 14
    assert summary["match_rate"] == 1.0
    assert summary["validation_pass_rate"] == 1.0
    assert summary["total_edit_count"] >= 1
    assert summary["average_edit_count"] < 1.0
    assert summary["fallback_rate"] > 0.0
    assert summary["run_fallback_rate"] > 0.0
    assert summary["llm_calls"] == 8
    assert summary["cost"]["total_estimated_aud"] > 0.0
    assert summary["latency"]["average_ms"] >= 0.0

    rows = {row["fixture_id"]: row for row in summary["rows"]}
    assert all(row["matched"] for row in summary["rows"])
    assert rows["g1-amazing-grace-transposed"]["key_matches"] is True
    assert rows["g1-holy-holy-holy-audience"]["key_matches"] is True
    assert rows["g1-long-verse-overflow"]["edit_count"] >= 1
    assert rows["g1-missing-song"]["found"] is False
    assert rows["g1-missing-song"]["matched"] is True
    assert rows["g1-missing-song"]["status"] == "failed"
    assert rows["g1-amazing-grace-musician"]["status"] == "awaiting_approval"
    assert rows["g1-amazing-grace-musician"]["fallback_steps"] == 0
    assert rows["g1-amazing-grace-musician"]["llm_calls"] == 0

    assert summary["mode"] == "off"
    assert summary["requested_mode"] == "off"
    assert summary["effective_modes"] == {"assist": 3, "off": 11}
    assert summary["scripted_fixture_count"] == 3
    for fixture_id in (
        "g1-uncertain-match",
        "g1-unsafe-fix-notes",
        "g1-retry-metering",
    ):
        assert rows[fixture_id]["mode"] == "assist"
        assert rows[fixture_id]["scripted"] is True
    assert rows["g1-amazing-grace-musician"]["mode"] == "off"
    assert rows["g1-amazing-grace-musician"]["scripted"] is False

    assert len(list(runs_dir.glob("*.json"))) == 14
    report = format_report(summary)
    assert "match rate: 100.0%" in report
    assert "effective modes: assist=3, off=11" in report
    assert "scripted fixtures: 3" in report
    assert "validation pass rate: 100.0%" in report
    assert "AI calls: 8" in report


def test_offline_eval_with_fake_ai_assist_reports_cost(tmp_path):
    provider = GroundedEvalProvider()
    summary = evaluate_fixtures(
        mode="assist", provider=provider, runs_dir=tmp_path / "runs"
    )

    assert summary["match_rate"] == 1.0
    assert summary["validation_pass_rate"] == 1.0
    assert summary["fallback_rate"] > 0.0
    assert summary["run_fallback_rate"] > 0.0
    assert summary["llm_calls"] > 0
    assert summary["cost"]["total_estimated_aud"] > 0.0
    assert "request-intake" in provider.calls
    assert "song-research" in provider.calls
    assert "metadata-source" in provider.calls
    assert "deck-validate" in provider.calls
    rows = {row["fixture_id"]: row for row in summary["rows"]}
    assert rows["g1-amazing-grace-musician"]["fallback_steps"] == 0
    assert summary["effective_modes"] == {"assist": 14}
    assert summary["scripted_fixture_count"] == 3
    assert rows["g1-amazing-grace-musician"]["mode"] == "assist"
    assert rows["g1-amazing-grace-musician"]["scripted"] is False


def test_offline_eval_reports_fallback_when_provider_fails(tmp_path):
    summary = evaluate_fixtures(
        mode="assist",
        provider=FailingProvider(),
        runs_dir=tmp_path / "runs",
    )

    assert summary["match_rate"] == 1.0
    assert summary["validation_pass_rate"] == 1.0
    assert summary["fallback_rate"] > 0.0
    assert summary["run_fallback_rate"] > 0.0
    rows = {row["fixture_id"]: row for row in summary["rows"]}
    assert "AI request parsing failed" in rows["g1-amazing-grace-musician"][
        "fallback_reason"
    ]
    assert summary["llm_calls"] > 0


def test_offline_eval_covers_g2_g3_g4_and_failure_paths(tmp_path):
    summary = evaluate_fixtures(mode="off", runs_dir=tmp_path / "runs")
    rows = {row["fixture_id"]: row for row in summary["rows"]}

    assert summary["match_rate"] == 1.0
    assert rows["g2-long-verse-style-fix"]["goal"] == "G2"
    assert rows["g2-long-verse-style-fix"]["status"] == "awaiting_approval"
    assert rows["g2-long-verse-style-fix"]["fixes_count"] >= 1
    assert rows["g2-long-verse-style-fix"]["validation_passed"] is True

    assert rows["g3-two-song-set-proposal"]["goal"] == "G3"
    assert rows["g3-two-song-set-proposal"]["status"] == "awaiting_approval"
    assert rows["g3-two-song-set-proposal"]["slide_ids"] == ["s1", "s2"]

    assert rows["g4-open-deck-rights-review"]["goal"] == "G4"
    assert rows["g4-open-deck-rights-review"]["status"] == "awaiting_approval"
    assert rows["g4-open-deck-rights-review"]["rights_song_count"] == 1
    assert rows["g4-open-deck-rights-review"]["rights_license_status"] == "missing"

    assert rows["g1-uncited-source"]["status"] == "needs_input"
    assert rows["g1-uncited-source"]["question_field"] == "source"
    assert "no url" in rows["g1-uncited-source"]["error"].lower()

    assert rows["g1-uncertain-match"]["status"] == "needs_input"
    assert rows["g1-uncertain-match"]["question_field"] == "song"
    assert "could not confirm" in rows["g1-uncertain-match"]["error"].lower()
    assert rows["g1-uncertain-match"]["llm_calls"] >= 1

    unsafe = rows["g1-unsafe-fix-notes"]
    assert unsafe["status"] == "awaiting_approval"
    assert unsafe["plain_fix_notes_present"] is False
    assert "rejected" in unsafe["fallback_reason"].lower()
    assert unsafe["fallback_steps"] >= 1

    missing_key = rows["g1-missing-key"]
    assert missing_key["status"] == "awaiting_approval"
    assert missing_key["key_matches"] is True
    assert any("key is unknown" in item.lower() for item in missing_key["review_items"])

    timed = rows["g1-approval-time-limit"]
    assert timed["status"] == "failed"
    assert "time limit" in timed["error"].lower()
    assert timed["elapsed_ms"] >= 1500.0

    retried = rows["g1-retry-metering"]
    assert retried["status"] == "awaiting_approval"
    assert retried["llm_calls"] == 4
    assert retried["estimated_cost_aud"] > 0.0
    assert retried["fallback_reason"] is None
