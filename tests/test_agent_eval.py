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
        "g1-amazing-grace-practice",
        "g1-amazing-grace-transposed",
        "g1-holy-holy-holy-simple",
        "g1-long-verse-overflow",
        "g1-missing-song",
    ]
    for fixture in fixtures:
        assert fixture["goal"] == "G1"
        assert isinstance(fixture["request"], dict)
        if fixture["song"] is not None:
            assert fixture["song"]["content"]
            assert fixture["song"]["original_key"]


def test_offline_eval_with_ai_off_measures_metrics(tmp_path):
    runs_dir = tmp_path / "runs"
    summary = evaluate_fixtures(mode="off", runs_dir=runs_dir)

    assert summary["fixture_count"] == 5
    assert summary["match_rate"] == 1.0
    assert summary["validation_pass_rate"] == 1.0
    assert summary["total_edit_count"] >= 1
    assert summary["average_edit_count"] < 1.0
    assert summary["fallback_rate"] == 0.0
    assert summary["run_fallback_rate"] == 0.0
    assert summary["llm_calls"] == 0
    assert summary["cost"]["total_estimated_usd"] == 0.0
    assert summary["latency"]["average_ms"] >= 0.0

    rows = {row["fixture_id"]: row for row in summary["rows"]}
    assert rows["g1-amazing-grace-transposed"]["key_matches"] is True
    assert rows["g1-holy-holy-holy-simple"]["key_matches"] is True
    assert rows["g1-long-verse-overflow"]["edit_count"] >= 1
    assert rows["g1-missing-song"]["found"] is False
    assert rows["g1-missing-song"]["matched"] is True
    assert rows["g1-missing-song"]["status"] == "failed"
    assert rows["g1-amazing-grace-practice"]["status"] == "awaiting_approval"
    assert rows["g1-amazing-grace-practice"]["fallback_steps"] == 0

    assert len(list(runs_dir.glob("*.json"))) == 5
    report = format_report(summary)
    assert "match rate: 100.0%" in report
    assert "validation pass rate: 100.0%" in report
    assert "AI calls: 0" in report


def test_offline_eval_with_fake_ai_assist_reports_cost(tmp_path):
    provider = GroundedEvalProvider()
    summary = evaluate_fixtures(
        mode="assist", provider=provider, runs_dir=tmp_path / "runs"
    )

    assert summary["match_rate"] == 1.0
    assert summary["validation_pass_rate"] == 1.0
    assert summary["fallback_rate"] == 0.0
    assert summary["run_fallback_rate"] == 0.0
    assert summary["llm_calls"] > 0
    assert summary["cost"]["total_estimated_usd"] > 0.0
    assert "request-intake" in provider.calls
    assert "song-research" in provider.calls
    assert "metadata-source" in provider.calls
    assert "deck-validate" in provider.calls


def test_offline_eval_reports_fallback_when_provider_fails(tmp_path):
    summary = evaluate_fixtures(
        mode="assist",
        provider=FailingProvider(),
        runs_dir=tmp_path / "runs",
    )

    assert summary["match_rate"] == 1.0
    assert summary["validation_pass_rate"] == 1.0
    assert summary["fallback_rate"] > 0.0
    assert summary["run_fallback_rate"] == 1.0
    rows = {row["fixture_id"]: row for row in summary["rows"]}
    assert "AI request parsing failed" in rows["g1-amazing-grace-practice"][
        "fallback_reason"
    ]
    assert summary["llm_calls"] > 0
