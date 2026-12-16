"""Tests for the deterministic agent skill layer and API."""

from dataclasses import replace
import json
from pathlib import Path
import subprocess

from flask import Flask
import pytest

from src.agents.config import get_ai_mode
from src.agents.contracts import SkillManifest
from src.agents.skills import (
    EXECUTORS,
    SkillNotFoundError,
    SkillRegistry,
    build_default_registry,
    build_manifests,
    execute_skill,
)
from src.routes.api import api_bp
from src.utils.chordpro_parser import ChordPosition, ChordProLine
from src.utils.song_validator import ValidationResult
from src.utils.yaml_models import SongSection, SongYAML


EXPECTED_SKILLS = [
    "request-intake",
    "song-research",
    "metadata-source",
    "chart-normalise",
    "transpose-key",
    "arrangement-plan",
    "deck-build",
    "deck-validate",
    "deck-fix",
    "library-store",
    "setlist-compile",
    "rights-review",
]


def make_client():
    app = Flask(__name__)
    app.register_blueprint(api_bp, url_prefix="/api")
    return app.test_client()


def _song_fixture() -> SongYAML:
    return SongYAML(
        title="Amazing Grace",
        authors=["Traditional"],
        original_key="G",
        target_key="G",
        sections={
            "Verse 1": SongSection(
                name="Verse 1",
                type="verse",
                lines=[
                    ChordProLine(
                        text="Amazing grace",
                        chords=[
                            ChordPosition("G", 0),
                            ChordPosition("D", 8),
                        ],
                    )
                ],
            ),
            "Chorus": SongSection(
                name="Chorus",
                type="chorus",
                lines=[
                    ChordProLine(
                        text="Praise God",
                        chords=[
                            ChordPosition("C", 0),
                            ChordPosition("G", 6),
                        ],
                    )
                ],
            ),
        },
        arrangement=["Verse 1", "Chorus"],
        source_urls=["https://example.test/amazing-grace"],
    )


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


def _patch_runs(monkeypatch, tmp_path):
    runs_dir = tmp_path / "runs"
    monkeypatch.setattr("src.agents.runs.RUNS_DIR", runs_dir)
    return runs_dir


def _patch_search(monkeypatch, result):
    def fake_search(song_name, artist="", target_key=None, log_mode="preview"):
        assert target_key is None
        return result

    monkeypatch.setattr("src.agents.skills.executors.search_song", fake_search)


def _patch_render_subprocess(monkeypatch):
    def fake_run(cmd, **kwargs):
        output_path = Path(cmd[cmd.index("-o") + 1])
        output_path.write_text(
            "<html><body><h1>Rendered</h1></body></html>", encoding="utf-8"
        )
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)


def _skill_names(plan_payload: dict) -> list[str]:
    return [step["skill"] for step in plan_payload["steps"]]


# ---------------------------------------------------------------------------
# Registry and manifests
# ---------------------------------------------------------------------------


def test_default_registry_contains_expected_valid_skills():
    registry = build_default_registry()

    assert registry.names() == EXPECTED_SKILLS
    assert set(EXECUTORS) == set(registry.names())
    for manifest in registry.all():
        assert isinstance(manifest, SkillManifest)
        assert manifest.goal
        assert manifest.checks
        assert manifest.fallback
        assert manifest.side_effects in ("none", "approval-required")
        json.dumps(manifest.to_dict())
    assert registry.get("transpose-key").ai_allowed is False
    assert registry.get("library-store").side_effects == "approval-required"


def test_registry_rejects_duplicate_and_malformed_manifests():
    registry = SkillRegistry()
    manifest = build_manifests()[0]
    registry.register(manifest)

    with pytest.raises(ValueError):
        registry.register(manifest)
    with pytest.raises(SkillNotFoundError):
        registry.get("missing-skill")

    bad_name = replace(manifest, name="Bad Name")
    with pytest.raises(ValueError):
        registry.register(bad_name)
    bad_side_effect = replace(manifest, name="bad-side-effect", side_effects="silent")
    with pytest.raises(ValueError):
        registry.register(bad_side_effect)


def test_ai_mode_defaults_to_off_and_accepts_known_modes(monkeypatch):
    monkeypatch.delenv("BAND_DECK_AI_MODE", raising=False)
    assert get_ai_mode() == "off"
    assert get_ai_mode("assist") == "assist"
    assert get_ai_mode("not-a-mode") == "off"
    monkeypatch.setenv("BAND_DECK_AI_MODE", "agent")
    assert get_ai_mode() == "agent"


# ---------------------------------------------------------------------------
# Skill contracts
# ---------------------------------------------------------------------------


def test_request_intake_normalizes_request_and_validates_fields():
    result = execute_skill(
        "request-intake",
        {"payload": {"request": {"song": "Amazing Grace"}}},
    )

    assert result.ok is True
    assert result.source == "deterministic"
    request = result.data["request"]
    assert request["song"] == "Amazing Grace"
    assert request["style"] == "practice"
    assert request["outputs"] == ["yaml", "marp", "html"]
    assert result.data["ready"] is True
    assert result.data["questions"] == []

    bad = execute_skill(
        "request-intake",
        {"payload": {"song": "Amazing Grace", "key": "H"}},
    )
    assert bad.ok is False
    assert bad.data["questions"][0]["field"] == "key"

    missing = execute_skill("request-intake", {"payload": {}})
    assert missing.ok is False
    assert missing.data["questions"][0]["field"] == "song"


def test_song_research_finds_song_and_reports_missing_song(monkeypatch):
    _patch_search(monkeypatch, _raw_song())
    found = execute_skill(
        "song-research",
        {"request": {"song": "Amazing Grace", "artist": "Traditional"}},
    )
    assert found.ok is True
    assert found.data["raw_song"]["original_key"] == "G"
    assert found.data["source_records"][0]["url"] == "https://example.test/amazing-grace"
    assert found.data["review_items"]

    _patch_search(monkeypatch, None)
    missing = execute_skill(
        "song-research",
        {"request": {"song": "Missing Song"}},
    )
    assert missing.ok is False
    assert "could not find" in missing.error

    uncited_raw = dict(_raw_song())
    uncited_raw.pop("source_url")
    _patch_search(monkeypatch, uncited_raw)
    uncited = execute_skill(
        "song-research",
        {"request": {"song": "Amazing Grace", "artist": "Traditional"}},
    )
    assert uncited.ok is False
    assert uncited.data["questions"][0]["field"] == "source"
    checks = {check["name"]: check["passed"] for check in uncited.checks}
    assert checks["source_url_recorded"] is False


def test_metadata_source_uses_only_source_fields():
    result = execute_skill(
        "metadata-source",
        {
            "request": {"song": "Amazing Grace", "artist": ""},
            "raw_song": _raw_song(),
        },
    )

    assert result.ok is True
    metadata = result.data["metadata"]
    assert metadata["title"] == "Amazing Grace"
    assert metadata["authors"] == ["Traditional"]
    assert metadata["original_key"] == "G"
    assert metadata["license_number"] is None
    assert result.data["sources"]["metadata"]
    assert result.data["sources"]["lyrics_chords"]


def test_missing_keys_stay_unknown_without_c_default():
    raw = _raw_song()
    raw.pop("original_key", None)
    raw.pop("key", None)
    metadata = execute_skill(
        "metadata-source",
        {
            "request": {"song": "Amazing Grace", "artist": "Traditional"},
            "raw_song": raw,
        },
    )
    assert metadata.ok is True
    assert metadata.data["metadata"]["original_key"] == "unknown"
    assert metadata.data["metadata"]["target_key"] == "unknown"
    assert any(
        "key is unknown" in item.lower()
        for item in metadata.data["review_items"]
    )

    normalised = execute_skill(
        "chart-normalise",
        {
            "request": {"song": "Amazing Grace"},
            "raw_song": raw,
            "metadata": metadata.data["metadata"],
            "sources": metadata.data["sources"],
        },
    )
    assert normalised.ok is True
    song = normalised.data["song"]
    assert song.original_key == "unknown"
    assert song.target_key == "unknown"
    assert any(
        "key is unknown" in item.lower()
        for item in normalised.data["review_items"]
    )


def test_chart_normalise_builds_sections_and_fails_on_empty_content():
    result = execute_skill(
        "chart-normalise",
        {
            "request": {"song": "Amazing Grace"},
            "raw_song": _raw_song(),
            "metadata": {
                "title": "Amazing Grace",
                "authors": ["Traditional"],
                "original_key": "G",
            },
            "sources": {"lyrics_chords": [{"url": "https://example.test/amazing-grace"}]},
        },
    )

    assert result.ok is True
    song = result.data["song"]
    assert isinstance(song, SongYAML)
    assert list(song.sections) == ["Verse 1", "Chorus"]
    assert song.target_key == "G"
    assert song.sections["Verse 1"].lines[0].chords[0].chord == "G"
    assert song.sections["Verse 1"].lines[0].text == "Amazing grace how sweet the sound"
    assert song.source_urls == ["https://example.test/amazing-grace"]

    empty_raw = dict(_raw_song(), content="")
    empty = execute_skill(
        "chart-normalise",
        {
            "request": {"song": "Amazing Grace"},
            "raw_song": empty_raw,
            "metadata": {},
        },
    )
    assert empty.ok is False
    assert "sections" in empty.error or "parse" in empty.error


def test_transpose_key_transposes_and_flags_unknown_source_key():
    result = execute_skill(
        "transpose-key",
        {"request": {"key": "A"}, "song": _song_fixture()},
    )

    assert result.ok is True
    transposition = result.data["transposition"]
    assert transposition["changed"] is True
    assert transposition["semitones"] == 2
    updated = result.data["song"]
    assert updated.target_key == "A"
    assert updated.sections["Verse 1"].lines[0].chords[0].chord == "A"
    assert updated.sections["Verse 1"].lines[0].chords[1].chord == "E"

    unknown_song = replace(_song_fixture(), original_key=None)
    unknown = execute_skill(
        "transpose-key",
        {"request": {"key": "A"}, "song": unknown_song},
    )
    assert unknown.ok is True
    assert unknown.data["transposition"]["changed"] is False
    assert unknown.data["transposition"]["review_required"] is True
    assert "not transposed" in unknown.data["review_items"][0]
    assert unknown.data["song"].sections["Verse 1"].lines[0].chords[0].chord == "G"


def test_arrangement_plan_preserves_user_order_and_rejects_missing_section():
    result = execute_skill(
        "arrangement-plan",
        {
            "request": {"arrangement": ["Chorus", "Verse 1"]},
            "song": _song_fixture(),
        },
    )
    assert result.ok is True
    assert result.data["arrangement"] == ["Chorus", "Verse 1"]
    assert result.data["arrangement_source"] == "user-supplied"
    assert result.data["song"].arrangement == ["Chorus", "Verse 1"]

    bad = execute_skill(
        "arrangement-plan",
        {
            "request": {"arrangement": ["Verse 1", "Missing"]},
            "song": _song_fixture(),
        },
    )
    assert bad.ok is False
    assert "Missing" in bad.error


def test_deck_build_creates_canonical_marp_and_html(monkeypatch):
    _patch_render_subprocess(monkeypatch)
    result = execute_skill(
        "deck-build",
        {
            "request": {
                "song": "Amazing Grace",
                "artist": "Traditional",
                "key": "A",
                "style": "practice",
                "outputs": ["yaml", "marp", "html"],
            },
            "song": replace(_song_fixture(), target_key="A"),
            "sources": {
                "metadata": [{"label": "Test source", "url": "https://example.test"}],
                "lyrics_chords": [{"label": "Test source", "url": "https://example.test"}],
            },
        },
    )

    assert result.ok is True
    data = result.data
    assert all(
        key in data["canonical_yaml"]
        for key in ("request", "metadata", "sources", "normalised_chordpro", "arrangement")
    )
    assert "# Amazing Grace" in data["marp_markdown"]
    assert data["html_content"].startswith("<html>")
    assert data["slide_count"] == 3


def test_deck_validate_reports_validation_overflow_and_licensing():
    result = execute_skill(
        "deck-validate",
        {
            "request": {"style": "practice"},
            "song": _song_fixture(),
            "review_items": ["Source came from the internet."],
        },
    )

    assert result.ok is True
    validation = result.data["validation"]
    assert validation["is_valid"] is True
    assert validation["errors"] == []
    assert any("permission" in warning for warning in validation["licensing_warnings"])
    assert validation["review_items"]

    long_song = _song_fixture()
    long_song.sections["Verse 1"].lines = [
        ChordProLine(text=f"Line {index}", chords=[ChordPosition("G", 0)])
        for index in range(18)
    ]
    overflow = execute_skill(
        "deck-validate",
        {"request": {"style": "practice"}, "song": long_song},
    )
    assert any(
        entry["section_name"] == "Verse 1"
        for entry in overflow.data["validation"]["overflow"]
    )

    invalid_song = _song_fixture()
    invalid_song.sections["Verse 1"].lines[0].chords[0] = ChordPosition("H", 0)
    invalid = execute_skill(
        "deck-validate",
        {"request": {"style": "practice"}, "song": invalid_song},
    )
    assert invalid.data["validation"]["is_valid"] is False
    assert any("Invalid chord" in error for error in invalid.data["validation"]["errors"])


def test_library_store_and_setlist_compile_require_approval(monkeypatch):
    song = _song_fixture()
    no_approval = execute_skill(
        "library-store",
        {"request": {"song": "Amazing Grace"}, "song": song},
    )
    assert no_approval.ok is False
    assert "Approval" in no_approval.error

    monkeypatch.setattr(
        "src.agents.skills.executors.save_slide",
        lambda song_data, formats=None: {"id": "saved-1", "formats": formats},
    )
    approved = execute_skill(
        "library-store",
        {
            "request": {"song": "Amazing Grace", "outputs": ["yaml", "marp"]},
            "song": song,
            "approval_granted": True,
        },
    )
    assert approved.ok is True
    assert approved.data["saved_slide"]["id"] == "saved-1"

    compile_no_approval = execute_skill(
        "setlist-compile",
        {"slide_ids": ["slide-1"]},
    )
    assert compile_no_approval.ok is False
    assert "Approval" in compile_no_approval.error

    monkeypatch.setattr(
        "src.agents.skills.executors.compile_slides_html",
        lambda slide_ids: Path("/tmp/compiled.html"),
    )
    compiled = execute_skill(
        "setlist-compile",
        {"slide_ids": ["slide-1"], "approval_granted": True},
    )
    assert compiled.ok is True
    assert compiled.data["compiled_path"] == "/tmp/compiled.html"


# ---------------------------------------------------------------------------
# HTTP endpoints
# ---------------------------------------------------------------------------


def test_agent_plan_endpoint_returns_g1_plan_with_ai_off(monkeypatch, tmp_path):
    runs_dir = _patch_runs(monkeypatch, tmp_path)
    client = make_client()

    response = client.post(
        "/api/agent/plan",
        json={
            "goal": "G1",
            "request": {
                "song": "Amazing Grace",
                "artist": "Traditional",
                "key": "G",
                "style": "practice",
                "outputs": ["yaml", "marp", "html"],
            },
        },
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["status"] == "planned"
    assert payload["mode"] == "off"
    assert payload["requested_mode"] == "off"
    assert payload["fallback_reason"] is None
    assert _skill_names(payload) == [
        "request-intake",
        "song-research",
        "metadata-source",
        "chart-normalise",
        "transpose-key",
        "arrangement-plan",
        "deck-build",
        "deck-validate",
        "library-store",
    ]
    for step in payload["steps"]:
        assert step["mode"] == "deterministic"
        assert step["source"] == "deterministic"
        assert step["status"] == "planned"
    assert payload["steps"][-1]["skill"] == "library-store"
    assert payload["steps"][-1]["requires_approval"] is True
    assert (runs_dir / f"{payload['run_id']}.json").is_file()

    no_key = client.post(
        "/api/agent/plan",
        json={"request": {"song": "Amazing Grace"}},
    ).get_json()
    assert "transpose-key" not in _skill_names(no_key)


def test_agent_plan_endpoint_returns_questions_when_song_missing(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    response = make_client().post("/api/agent/plan", json={})

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["status"] == "needs_input"
    assert payload["steps"] == []
    assert payload["questions"]
    assert payload["questions"][0]["field"] == "song"


def test_agent_plan_endpoint_rejects_non_object_body(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    response = make_client().post("/api/agent/plan", json=["not", "an", "object"])

    assert response.status_code == 400
    assert "JSON object" in response.get_json()["error"]


def test_agent_plan_marks_fallback_when_ai_mode_requested(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    payload = make_client().post(
        "/api/agent/plan",
        json={"goal": "G1", "mode": "assist", "request": {"song": "Amazing Grace"}},
    ).get_json()

    assert payload["status"] == "planned"
    assert payload["mode"] == "off"
    assert payload["requested_mode"] == "assist"
    assert "AI provider is not configured" in payload["fallback_reason"]
    assert all(step["source"] == "deterministic-fallback" for step in payload["steps"])


def test_agent_run_endpoint_executes_g1_deterministically(monkeypatch, tmp_path):
    runs_dir = _patch_runs(monkeypatch, tmp_path)
    _patch_search(monkeypatch, _raw_song())
    _patch_render_subprocess(monkeypatch)
    client = make_client()

    response = client.post(
        "/api/agent/runs",
        json={
            "goal": "G1",
            "request": {
                "song": "Amazing Grace",
                "artist": "Traditional",
                "key": "A",
                "style": "practice",
                "outputs": ["yaml", "marp", "html"],
            },
        },
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["status"] == "awaiting_approval"
    assert payload["mode"] == "off"
    assert payload["pending_step"] == payload["steps"][-1]["step_id"]
    assert payload["steps"][-1]["skill"] == "library-store"
    assert payload["steps"][-1]["status"] == "awaiting_approval"
    assert all(
        step["status"] == "done"
        for step in payload["steps"][:-1]
    )
    assert all(
        step["result"]["source"] == "deterministic"
        for step in payload["steps"][:-1]
    )

    artefacts = payload["artefacts"]
    assert artefacts["canonical_yaml"]["metadata"]["title"] == "Amazing Grace"
    assert artefacts["canonical_yaml"]["metadata"]["target_key"] == "A"
    assert artefacts["transposition"]["changed"] is True
    assert artefacts["transposition"]["from_key"] == "G"
    assert artefacts["validation"]["is_valid"] is True
    assert artefacts["review_items"]
    assert "# Amazing Grace" in artefacts["marp_markdown"]
    assert artefacts["html_content"].startswith("<html>")
    assert (runs_dir / f"{payload['run_id']}.json").is_file()

    fetched = client.get(f"/api/agent/runs/{payload['run_id']}")
    assert fetched.status_code == 200
    assert fetched.get_json()["status"] == "awaiting_approval"


def test_agent_run_reports_failure_when_song_not_found(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    _patch_search(monkeypatch, None)

    payload = make_client().post(
        "/api/agent/runs",
        json={"request": {"song": "Missing Song"}},
    ).get_json()

    assert payload["status"] == "failed"
    assert "could not find" in payload["error"]
    assert payload["steps"][1]["skill"] == "song-research"
    assert payload["steps"][1]["status"] == "failed"
    assert payload["steps"][2]["status"] == "planned"


def test_agent_run_asks_when_source_is_uncited(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    raw = _raw_song()
    raw.pop("source_url")
    _patch_search(monkeypatch, raw)

    payload = make_client().post(
        "/api/agent/runs",
        json={"request": {"song": "Amazing Grace", "artist": "Traditional"}},
    ).get_json()

    assert payload["status"] == "needs_input"
    assert payload["questions"][0]["field"] == "source"
    assert payload["steps"][1]["skill"] == "song-research"
    assert payload["steps"][1]["status"] == "failed"
    assert payload["steps"][1]["result"]["ok"] is False
    assert payload["steps"][2]["status"] == "planned"


def test_agent_run_keeps_unknown_key_and_flags_review(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    raw = _raw_song()
    raw.pop("original_key")
    _patch_search(monkeypatch, raw)
    _patch_render_subprocess(monkeypatch)

    payload = make_client().post(
        "/api/agent/runs",
        json={"request": {"song": "Amazing Grace", "artist": "Traditional"}},
    ).get_json()

    assert payload["status"] == "awaiting_approval"
    assert payload["artefacts"]["song_yaml"]["original_key"] == "unknown"
    assert payload["artefacts"]["song_yaml"]["target_key"] == "unknown"
    assert any(
        "key is unknown" in item.lower()
        for item in payload["artefacts"]["review_items"]
    )


def test_agent_run_unknown_source_key_with_target_does_not_transpose(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    raw = _raw_song()
    raw.pop("original_key")
    _patch_search(monkeypatch, raw)
    _patch_render_subprocess(monkeypatch)

    payload = make_client().post(
        "/api/agent/runs",
        json={
            "request": {
                "song": "Amazing Grace",
                "artist": "Traditional",
                "key": "A",
            }
        },
    ).get_json()

    assert payload["status"] == "awaiting_approval"
    artefacts = payload["artefacts"]
    assert artefacts["song_yaml"]["original_key"] == "unknown"
    assert artefacts["song_yaml"]["target_key"] == "unknown"
    transposition = artefacts["transposition"]
    assert transposition["changed"] is False
    assert transposition["review_required"] is True
    assert transposition["from_key"] == "unknown"
    assert any(
        "not transposed to requested key 'A'" in item
        for item in artefacts["review_items"]
    )
    chords = artefacts["song_yaml"]["sections"]["Verse 1"]["lines"][0]["chords"]
    assert chords[0]["chord"] == "G"


def test_agent_run_returns_needs_input_when_song_missing(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    payload = make_client().post("/api/agent/runs", json={}).get_json()

    assert payload["status"] == "needs_input"
    assert payload["questions"]
    assert payload["steps"] == []


def test_agent_run_stops_for_review_when_validation_fails(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    _patch_search(monkeypatch, _raw_song())
    _patch_render_subprocess(monkeypatch)
    monkeypatch.setattr(
        "src.agents.skills.executors.validate_song",
        lambda song, check_placeholders=False: ValidationResult(
            is_valid=False,
            errors=["Broken chord data"],
            warnings=[],
        ),
    )

    payload = make_client().post(
        "/api/agent/runs",
        json={"request": {"song": "Amazing Grace", "key": "G"}},
    ).get_json()

    assert payload["status"] == "needs_review"
    assert payload["pending_step"] is None
    assert payload["steps"][-1]["status"] == "blocked"
    assert payload["steps"][-1]["skill"] == "library-store"


def test_get_unknown_run_returns_404(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    response = make_client().get("/api/agent/runs/not-a-run-id")
    assert response.status_code == 404
