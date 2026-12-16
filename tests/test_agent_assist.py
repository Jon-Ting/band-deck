"""Tests for the Phase-2 AI assist adapter, free-text parsing, and fallback."""

from pathlib import Path
import subprocess

from flask import Flask
import pytest

from src.agents import llm
from src.agents.llm import (
    LLMError,
    OpenAICompatibleProvider,
    get_provider_from_env,
    parse_json_object,
)
from src.agents.research_agent import ResearchAgent
from src.agents.text_request import parse_free_text_request
from src.routes.api import api_bp


def make_client():
    app = Flask(__name__)
    app.register_blueprint(api_bp, url_prefix="/api")
    return app.test_client()


def _patch_runs(monkeypatch, tmp_path):
    runs_dir = tmp_path / "runs"
    monkeypatch.setattr("src.agents.runs.RUNS_DIR", runs_dir)
    return runs_dir


def _raw_song() -> dict:
    return {
        "title": "Amazing Grace",
        "search_name": "Amazing Grace",
        "artist": "Traditional",
        "content": (
            "Verse 1\n"
            "G       D\n"
            "Amazing grace how sweet the sound\n"
            "\n"
            "Chorus\n"
            "C       G\n"
            "Praise God forever\n"
        ),
        "source_url": "https://example.test/amazing-grace",
        "original_key": "G",
    }


def _patch_search(monkeypatch, result):
    def fake_search(song_name, artist="", target_key=None, log_mode="preview"):
        assert target_key is None
        return result

    monkeypatch.setattr("src.agents.skills.executors.search_song", fake_search)


def _patch_render(monkeypatch):
    def fake_run(cmd, **kwargs):
        output_path = Path(cmd[cmd.index("-o") + 1])
        output_path.write_text(
            "<html><body><h1>Rendered</h1></body></html>", encoding="utf-8"
        )
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)


class FakeProvider:
    model = "fake-model"

    def __init__(self, request_data=None, research_verdict=None, fail_on=None):
        self.calls = []
        self.request_data = request_data or {
            "song": "Amazing Grace",
            "artist": "Traditional",
            "key": "A",
            "style": "practice",
            "outputs": ["yaml", "marp", "html"],
        }
        self.research_verdict = research_verdict or {
            "match": "yes",
            "reason": "Title and artist match.",
        }
        self.fail_on = fail_on

    def complete_json(self, *, system, user, purpose=""):
        self.calls.append(purpose)
        if purpose == self.fail_on:
            raise LLMError("fake provider failure")
        if purpose == "request-intake":
            return dict(self.request_data)
        if purpose == "song-research":
            return dict(self.research_verdict)
        if purpose == "metadata-source":
            return {"authors": ["Traditional"]}
        if purpose == "deck-validate":
            return {"fix_notes": ["Check the licence details before you use this deck."]}
        raise AssertionError(f"Unexpected purpose: {purpose}")


def test_parse_free_text_request_handles_common_patterns():
    first = parse_free_text_request("Make a practice deck for Amazing Grace in G")
    assert first["song"] == "Amazing Grace"
    assert first["key"] == "G"
    assert first["style"] == "practice"

    second = parse_free_text_request("Amazing Grace by Traditional in G")
    assert second["song"] == "Amazing Grace"
    assert second["artist"] == "Traditional"
    assert second["key"] == "G"

    third = parse_free_text_request("Amazing Grace")
    assert third == {"song": "Amazing Grace"}


def test_plan_free_text_with_ai_off_parses_deterministically(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    monkeypatch.delenv("BAND_DECK_AI_MODE", raising=False)
    payload = make_client().post(
        "/api/agent/plan",
        json={"request": {"text": "Make a practice deck for Amazing Grace in G"}},
    ).get_json()

    assert payload["status"] == "planned"
    assert payload["mode"] == "off"
    assert payload["request"]["song"] == "Amazing Grace"
    assert payload["request"]["key"] == "G"
    assert payload["request"]["style"] == "practice"


def test_plan_assist_records_model_on_intake_step(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    provider = FakeProvider()
    monkeypatch.setattr(llm, "get_provider_from_env", lambda: provider)

    payload = make_client().post(
        "/api/agent/plan",
        json={
            "goal": "G1",
            "mode": "assist",
            "request": {"text": "What is that hymn in A?"},
        },
    ).get_json()

    assert payload["status"] == "planned"
    assert payload["model"] == "fake-model"
    assert payload["prompt_version"] == "v1"
    assert payload["steps"][0]["source"] == "ai-assist"
    assert payload["steps"][0]["model"] == "fake-model"
    assert payload["steps"][0]["prompt_version"] == "v1"


def test_plan_assist_without_provider_marks_fallback(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    monkeypatch.setattr(llm, "get_provider_from_env", lambda: None)
    payload = make_client().post(
        "/api/agent/plan",
        json={
            "mode": "assist",
            "request": {"text": "Make a practice deck for Amazing Grace in G"},
        },
    ).get_json()

    assert payload["status"] == "planned"
    assert payload["mode"] == "off"
    assert payload["requested_mode"] == "assist"
    assert "AI provider is not configured" in payload["fallback_reason"]
    assert payload["request"]["song"] == "Amazing Grace"
    assert all(step["source"] == "deterministic-fallback" for step in payload["steps"])


def test_llm_json_parser_and_provider_configuration(monkeypatch):
    assert parse_json_object('{"match": "yes"}') == {"match": "yes"}
    assert parse_json_object('```json\n{"match": "no"}\n```') == {"match": "no"}
    with pytest.raises(LLMError):
        parse_json_object("not json")
    with pytest.raises(LLMError):
        parse_json_object("[1, 2, 3]")

    for name in (
        "BAND_DECK_AI_BASE_URL",
        "BAND_DECK_AI_API_KEY",
        "BAND_DECK_AI_MODEL",
        "BAND_DECK_AI_TIMEOUT",
    ):
        monkeypatch.delenv(name, raising=False)
    assert get_provider_from_env() is None

    monkeypatch.setenv("BAND_DECK_AI_BASE_URL", "https://api.example.test/v1/")
    monkeypatch.setenv("BAND_DECK_AI_API_KEY", "test-key")
    monkeypatch.setenv("BAND_DECK_AI_MODEL", "test-model")
    provider = get_provider_from_env()
    assert isinstance(provider, OpenAICompatibleProvider)
    assert provider.base_url == "https://api.example.test/v1"
    assert provider.model == "test-model"


def test_openai_compatible_provider_posts_expected_payload():
    calls = []

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": '{"match": "yes"}'}}]}

    def fake_post(url, json, headers, timeout):
        calls.append({"url": url, "json": json, "headers": headers, "timeout": timeout})
        return FakeResponse()

    provider = OpenAICompatibleProvider(
        base_url="https://api.example.test/v1/",
        api_key="test-key",
        model="test-model",
        timeout=5,
        http_post=fake_post,
    )
    result = provider.complete_json(system="sys", user="usr", purpose="test")

    assert result == {"match": "yes"}
    assert calls[0]["url"] == "https://api.example.test/v1/chat/completions"
    assert calls[0]["json"]["model"] == "test-model"
    assert calls[0]["json"]["response_format"] == {"type": "json_object"}
    assert calls[0]["headers"]["Authorization"] == "Bearer test-key"
    assert calls[0]["timeout"] == 5


def test_assist_run_uses_provider_for_request_and_research(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    provider = FakeProvider()
    monkeypatch.setattr(llm, "get_provider_from_env", lambda: provider)
    _patch_search(monkeypatch, _raw_song())
    _patch_render(monkeypatch)

    payload = make_client().post(
        "/api/agent/runs",
        json={
            "goal": "G1",
            "mode": "assist",
            "request": {"text": "What is that hymn in A?"},
        },
    ).get_json()

    assert payload["status"] == "awaiting_approval"
    assert payload["mode"] == "assist"
    assert payload["requested_mode"] == "assist"
    assert payload["model"] == "fake-model"
    assert payload["prompt_version"] == "v1"
    assert payload["fallback_reason"] is None
    assert payload["request"]["song"] == "Amazing Grace"
    assert payload["request"]["key"] == "A"
    assert provider.calls == [
        "request-intake",
        "song-research",
        "metadata-source",
        "deck-validate",
    ]
    assert payload["steps"][0]["source"] == "ai-assist"
    assert payload["steps"][0]["result"]["source"] == "ai-assist"
    assert payload["steps"][1]["result"]["source"] == "ai-assist"
    assert payload["steps"][2]["source"] == "ai-assist"
    assert payload["steps"][7]["skill"] == "deck-validate"
    assert payload["steps"][7]["source"] == "ai-assist"
    assert payload["steps"][0]["model"] == "fake-model"
    assert payload["steps"][0]["prompt_version"] == "v1"
    for step in payload["steps"]:
        assert "model" in step
        assert "prompt_version" in step
        assert "duration_ms" in step
        if step["status"] == "done":
            assert isinstance(step["duration_ms"], (int, float))
            assert step["duration_ms"] >= 0
    build_step = next(
        step for step in payload["steps"] if step["skill"] == "deck-build"
    )
    assert build_step["model"] is None
    assert build_step["prompt_version"] is None
    assert any(
        check["name"] == "ai_candidate_check"
        for check in payload["steps"][1]["result"]["checks"]
    )
    assert payload["artefacts"]["song_yaml"]["target_key"] == "A"
    assert payload["artefacts"]["sources"]["lyrics_chords"]
    assert payload["artefacts"]["html_content"].startswith("<html>")
    assert payload["artefacts"]["validation"]["fix_notes"]
    assert payload["artefacts"]["validation"]["plain_fix_notes"] == [
        "Check the licence details before you use this deck."
    ]


def test_assist_run_falls_back_when_provider_fails_at_request(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    provider = FakeProvider(fail_on="request-intake")
    monkeypatch.setattr(llm, "get_provider_from_env", lambda: provider)
    _patch_search(monkeypatch, _raw_song())
    _patch_render(monkeypatch)

    payload = make_client().post(
        "/api/agent/runs",
        json={
            "mode": "assist",
            "request": {"text": "Make a practice deck for Amazing Grace in G"},
        },
    ).get_json()

    assert payload["status"] == "awaiting_approval"
    assert payload["mode"] == "assist"
    assert payload["requested_mode"] == "assist"
    assert "AI request parsing failed" in payload["fallback_reason"]
    assert payload["request"]["song"] == "Amazing Grace"
    assert payload["request"]["key"] == "G"
    assert provider.calls == [
        "request-intake",
        "song-research",
        "metadata-source",
        "deck-validate",
    ]
    steps = {step["skill"]: step for step in payload["steps"]}
    assert steps["request-intake"]["source"] == "deterministic-fallback"
    assert steps["request-intake"]["result"]["source"] == "deterministic-fallback"
    assert steps["request-intake"]["model"] == "fake-model"
    assert steps["request-intake"]["prompt_version"] == "v1"
    assert steps["song-research"]["source"] == "ai-assist"
    assert steps["metadata-source"]["source"] == "ai-assist"
    assert steps["deck-validate"]["source"] == "ai-assist"
    assert steps["deck-build"]["source"] == "deterministic"


def test_assist_research_failure_falls_back_and_continues(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    provider = FakeProvider(fail_on="song-research")
    monkeypatch.setattr(llm, "get_provider_from_env", lambda: provider)
    _patch_search(monkeypatch, _raw_song())
    _patch_render(monkeypatch)

    payload = make_client().post(
        "/api/agent/runs",
        json={
            "mode": "assist",
            "request": {"text": "What is that hymn in A?"},
        },
    ).get_json()

    assert payload["status"] == "awaiting_approval"
    assert "AI research check failed" in payload["fallback_reason"]
    assert payload["steps"][1]["skill"] == "song-research"
    assert payload["steps"][1]["status"] == "done"
    assert payload["steps"][1]["source"] == "deterministic-fallback"
    assert payload["steps"][1]["result"]["source"] == "deterministic-fallback"
    assert provider.calls == [
        "request-intake",
        "song-research",
        "metadata-source",
        "deck-validate",
    ]


def _clear_ai_env(monkeypatch):
    for name in (
        "BAND_DECK_AI_MODE",
        "BAND_DECK_AI_BASE_URL",
        "BAND_DECK_AI_API_KEY",
        "BAND_DECK_AI_MODEL",
        "BAND_DECK_AI_TIMEOUT",
    ):
        monkeypatch.delenv(name, raising=False)


def test_ai_status_reports_off_when_mode_is_off(monkeypatch):
    _clear_ai_env(monkeypatch)

    response = make_client().get("/api/ai/status")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["available"] is False
    assert payload["mode"] == "off"
    assert payload["configured"] is False
    assert payload["reason"] == "mode_off"


def test_ai_status_reports_missing_provider(monkeypatch):
    _clear_ai_env(monkeypatch)
    monkeypatch.setenv("BAND_DECK_AI_MODE", "assist")

    payload = make_client().get("/api/ai/status").get_json()

    assert payload["available"] is False
    assert payload["mode"] == "assist"
    assert payload["configured"] is False
    assert payload["reason"] == "provider_not_configured"


def test_ai_status_reports_partial_provider_as_not_configured(monkeypatch):
    _clear_ai_env(monkeypatch)
    monkeypatch.setenv("BAND_DECK_AI_MODE", "assist")
    monkeypatch.setenv("BAND_DECK_AI_BASE_URL", "https://api.example.test/v1")
    monkeypatch.setenv("BAND_DECK_AI_MODEL", "test-model")

    payload = make_client().get("/api/ai/status").get_json()

    assert payload["available"] is False
    assert payload["configured"] is False
    assert payload["reason"] == "provider_not_configured"


def test_ai_status_stays_off_when_mode_is_off_and_provider_is_set(monkeypatch):
    _clear_ai_env(monkeypatch)
    monkeypatch.setenv("BAND_DECK_AI_MODE", "off")
    monkeypatch.setenv("BAND_DECK_AI_BASE_URL", "https://api.example.test/v1")
    monkeypatch.setenv("BAND_DECK_AI_API_KEY", "secret-test-key")
    monkeypatch.setenv("BAND_DECK_AI_MODEL", "test-model")

    payload = make_client().get("/api/ai/status").get_json()

    assert payload["available"] is False
    assert payload["mode"] == "off"
    assert payload["configured"] is True
    assert payload["reason"] == "mode_off"


def test_ai_status_reports_available_without_exposing_key(monkeypatch):
    _clear_ai_env(monkeypatch)
    monkeypatch.setenv("BAND_DECK_AI_MODE", "assist")
    monkeypatch.setenv("BAND_DECK_AI_BASE_URL", "https://api.example.test/v1")
    monkeypatch.setenv("BAND_DECK_AI_API_KEY", "secret-test-key")
    monkeypatch.setenv("BAND_DECK_AI_MODEL", "test-model")

    response = make_client().get("/api/ai/status")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["available"] is True
    assert payload["mode"] == "assist"
    assert payload["configured"] is True
    assert payload["reason"] == "ready"
    assert "same fixed steps" in payload["message"]
    assert "built-in steps" in payload["message"]
    assert "secret-test-key" not in response.get_data(as_text=True)


def test_ai_status_reports_agent_mode_as_available(monkeypatch):
    _clear_ai_env(monkeypatch)
    monkeypatch.setenv("BAND_DECK_AI_MODE", "agent")
    monkeypatch.setenv("BAND_DECK_AI_BASE_URL", "https://api.example.test/v1")
    monkeypatch.setenv("BAND_DECK_AI_API_KEY", "secret-test-key")
    monkeypatch.setenv("BAND_DECK_AI_MODEL", "test-model")

    payload = make_client().get("/api/ai/status").get_json()

    assert payload["available"] is True
    assert payload["mode"] == "agent"
    assert payload["reason"] == "ready"
    assert "same fixed steps" in payload["message"]


def test_assist_and_agent_modes_run_the_same_pipeline(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    providers = []

    def make_provider():
        provider = FakeProvider()
        providers.append(provider)
        return provider

    monkeypatch.setattr(llm, "get_provider_from_env", make_provider)
    _patch_search(monkeypatch, _raw_song())
    _patch_render(monkeypatch)

    request_body = {"goal": "G1", "request": {"text": "What is that hymn in A?"}}
    assist = make_client().post(
        "/api/agent/runs",
        json={**request_body, "mode": "assist"},
    ).get_json()
    agent = make_client().post(
        "/api/agent/runs",
        json={**request_body, "mode": "agent"},
    ).get_json()

    assert assist["status"] == agent["status"] == "awaiting_approval"
    assert assist["mode"] == "assist"
    assert agent["mode"] == "agent"
    assert [step["skill"] for step in assist["steps"]] == [
        step["skill"] for step in agent["steps"]
    ]
    assert [
        (step["skill"], step["source"], step["status"], step["requires_approval"])
        for step in assist["steps"]
    ] == [
        (step["skill"], step["source"], step["status"], step["requires_approval"])
        for step in agent["steps"]
    ]
    assert assist["artefacts"] == agent["artefacts"]
    assert providers[0].calls == providers[1].calls == [
        "request-intake",
        "song-research",
        "metadata-source",
        "deck-validate",
    ]


def test_research_agent_rejects_mismatch_from_provider(monkeypatch):
    _patch_search(monkeypatch, _raw_song())
    provider = FakeProvider(
        research_verdict={"match": "no", "reason": "Different artist."}
    )
    agent = ResearchAgent(provider)

    result = agent.research(
        {"song": "Other Song", "artist": "Someone Else"},
        {"request": {"song": "Other Song", "artist": "Someone Else"}},
    )

    assert result.ok is False
    assert "AI could not match" in result.error
    assert result.source == "ai-assist"


def test_research_agent_asks_when_provider_is_uncertain(monkeypatch):
    _patch_search(monkeypatch, _raw_song())
    provider = FakeProvider(
        research_verdict={"match": "uncertain", "reason": "Artist is unclear."}
    )

    result = ResearchAgent(provider).research(
        {"song": "Amazing Grace", "artist": "Traditional"},
        {"request": {"song": "Amazing Grace", "artist": "Traditional"}},
    )

    assert result.ok is False
    assert result.source == "ai-assist"
    assert result.model == "fake-model"
    assert result.prompt_version == "v1"
    assert "could not confirm" in result.error.lower()
    assert ".." not in result.error
    assert result.data["questions"][0]["field"] == "song"


def test_assist_run_asks_when_research_is_uncertain(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    provider = FakeProvider(
        research_verdict={"match": "uncertain", "reason": "Artist is unclear."}
    )
    monkeypatch.setattr(llm, "get_provider_from_env", lambda: provider)
    _patch_search(monkeypatch, _raw_song())
    _patch_render(monkeypatch)

    payload = make_client().post(
        "/api/agent/runs",
        json={
            "mode": "assist",
            "request": {
                "song": "Amazing Grace",
                "artist": "Traditional",
                "key": "G",
            },
        },
    ).get_json()

    assert payload["status"] == "needs_input"
    assert payload["questions"][0]["field"] == "song"
    assert payload["steps"][1]["skill"] == "song-research"
    assert payload["steps"][1]["status"] == "failed"
    assert payload["steps"][1]["source"] == "ai-assist"
    assert payload["steps"][2]["status"] == "planned"
