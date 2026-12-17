"""Tests for the Phase-3 improvement agents, G2 fix flow, and approval endpoint."""

from dataclasses import asdict
from pathlib import Path
import subprocess

from flask import Flask

from src.agents import llm
from src.agents.improvement_agent import (
    ArrangementAgent,
    MetadataAgent,
    ReviewAgent,
    build_fix_notes,
)
from src.agents.llm import LLMError
from src.agents.skills import execute_skill
from src.agents.text_request import parse_free_text_request
from src.routes.api import api_bp
from src.utils.chordpro_parser import ChordPosition, ChordProLine
from src.utils.yaml_models import SongSection, SongYAML


def make_client():
    app = Flask(__name__)
    app.register_blueprint(api_bp, url_prefix="/api")
    return app.test_client()


def _patch_runs(monkeypatch, tmp_path):
    runs_dir = tmp_path / "runs"
    monkeypatch.setattr("src.agents.runs.RUNS_DIR", runs_dir)
    return runs_dir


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
                        chords=[ChordPosition("G", 0), ChordPosition("D", 8)],
                    )
                ],
            ),
            "Chorus": SongSection(
                name="Chorus",
                type="chorus",
                lines=[
                    ChordProLine(
                        text="Praise God",
                        chords=[ChordPosition("C", 0), ChordPosition("G", 6)],
                    )
                ],
            ),
        },
        arrangement=["Verse 1", "Chorus"],
        source_urls=["https://example.test/amazing-grace"],
    )


def _raw_song(**extra) -> dict:
    raw = {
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
    raw.update(extra)
    return raw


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

    def __init__(self, responses=None, fail_on=None):
        self.calls = []
        self.responses = responses or {}
        self.fail_on = fail_on

    def complete_json(self, *, system, user, purpose=""):
        self.calls.append(purpose)
        if purpose == self.fail_on:
            raise LLMError("fake provider failure")
        if purpose not in self.responses:
            raise AssertionError(f"Unexpected purpose: {purpose}")
        return self.responses[purpose]


# ---------------------------------------------------------------------------
# Metadata agent
# ---------------------------------------------------------------------------


def test_metadata_agent_applies_only_grounded_fields():
    provider = FakeProvider(
        responses={
            "metadata-source": {
                "authors": ["John Newton"],
                "copyright": "Public Domain",
            }
        }
    )
    raw = _raw_song(artist="", writer="John Newton", page_copyright="Public Domain")
    result = MetadataAgent(provider).source(
        {"song": "Amazing Grace", "artist": ""},
        {"request": {"song": "Amazing Grace"}, "raw_song": raw},
    )

    assert result.ok is True
    assert result.source == "ai-assist"
    assert result.data["metadata"]["authors"] == ["John Newton"]
    assert result.data["metadata"]["copyright"] == "Public Domain"
    assert set(result.data["ai_fields"]) == {"authors", "copyright"}
    assert any(
        check["name"] == "ai_metadata_grounded" and check["passed"]
        for check in result.checks
    )


def test_metadata_agent_rejects_key_found_only_in_song_text():
    provider = FakeProvider(responses={"metadata-source": {"original_key": "G"}})
    raw = _raw_song(original_key="")
    assert "G" in raw["content"]
    assert "g" in raw["title"].lower()

    result = MetadataAgent(provider).source(
        {"song": "Amazing Grace", "artist": "Traditional"},
        {
            "request": {"song": "Amazing Grace", "artist": "Traditional"},
            "raw_song": raw,
        },
    )

    assert result.ok is True
    assert result.source == "deterministic-fallback"
    assert "original_key is not in the source" in result.fallback_reason
    metadata = result.data["metadata"]
    assert metadata["original_key"] == "unknown"
    assert metadata["target_key"] == "unknown"
    assert any(
        "key is unknown" in item.lower()
        for item in result.data["review_items"]
    )


def test_metadata_agent_rejects_author_found_only_in_title():
    provider = FakeProvider(responses={"metadata-source": {"authors": ["Grace"]}})
    raw = _raw_song(artist="", writer="")

    result = MetadataAgent(provider).source(
        {"song": "Amazing Grace", "artist": ""},
        {"request": {"song": "Amazing Grace"}, "raw_song": raw},
    )

    assert result.ok is True
    assert result.source == "deterministic-fallback"
    assert "author is not in the source" in result.fallback_reason
    assert result.data["metadata"]["authors"] == ["Unknown"]


def test_metadata_agent_rejects_bpm_found_only_in_song_text():
    provider = FakeProvider(responses={"metadata-source": {"bpm": 72}})
    raw = _raw_song(bpm=None, content="Amazing Grace 72")

    result = MetadataAgent(provider).source(
        {"song": "Amazing Grace"},
        {"request": {"song": "Amazing Grace"}, "raw_song": raw},
    )

    assert result.ok is True
    assert result.source == "deterministic-fallback"
    assert "bpm is not in the source" in result.fallback_reason
    assert result.data["metadata"]["bpm"] is None


def test_metadata_agent_accepts_values_from_matching_source_fields():
    provider = FakeProvider(
        responses={
            "metadata-source": {
                "authors": ["Traditional"],
                "original_key": "G",
                "bpm": 72,
            }
        }
    )
    raw = _raw_song(original_key="G", bpm=72)

    result = MetadataAgent(provider).source(
        {"song": "Amazing Grace", "artist": "Traditional"},
        {
            "request": {"song": "Amazing Grace", "artist": "Traditional"},
            "raw_song": raw,
        },
    )

    assert result.ok is True
    assert result.source == "ai-assist"
    assert result.fallback_reason is None
    assert result.data["metadata"]["original_key"] == "G"
    assert result.data["metadata"]["bpm"] == 72


def test_metadata_agent_rejects_invented_or_invalid_values():
    provider = FakeProvider(responses={"metadata-source": {"license_number": "99999"}})
    raw = _raw_song()
    result = MetadataAgent(provider).source(
        {"song": "Amazing Grace"},
        {"request": {"song": "Amazing Grace"}, "raw_song": raw},
    )

    assert result.ok is True
    assert result.source == "deterministic-fallback"
    assert "AI metadata extraction failed" in result.fallback_reason
    assert result.data["metadata"]["license_number"] is None
    assert any(
        check["name"] == "ai_metadata_grounded" and not check["passed"]
        for check in result.checks
    )

    bad_key = FakeProvider(responses={"metadata-source": {"original_key": "H"}})
    raw_with_h = _raw_song(original_key="H")
    rejected = MetadataAgent(bad_key).source(
        {"song": "Amazing Grace"},
        {"request": {"song": "Amazing Grace"}, "raw_song": raw_with_h},
    )
    assert rejected.source == "deterministic-fallback"
    assert rejected.data["metadata"]["original_key"] == "H"

    failing = FakeProvider(fail_on="metadata-source")
    failed = MetadataAgent(failing).source(
        {"song": "Amazing Grace"},
        {"request": {"song": "Amazing Grace"}, "raw_song": _raw_song()},
    )
    assert failed.source == "deterministic-fallback"
    assert "fake provider failure" in failed.fallback_reason


# ---------------------------------------------------------------------------
# Arrangement agent
# ---------------------------------------------------------------------------


def test_arrangement_agent_only_asks_ai_when_requested_and_validates_order():
    provider = FakeProvider(
        responses={"arrangement-plan": {"arrangement": ["Verse 1", "Chorus", "Verse 1"]}}
    )
    state = {"request": {"song": "Amazing Grace"}, "song": _song_fixture()}

    plain = ArrangementAgent(provider).plan({"song": "Amazing Grace"}, state)
    assert provider.calls == []
    assert plain.source == "deterministic"
    assert plain.data["arrangement_source"] == "source-derived"

    suggested = ArrangementAgent(provider).plan(
        {"song": "Amazing Grace", "suggest_arrangement": True}, state
    )
    assert provider.calls == ["arrangement-plan"]
    assert suggested.ok is True
    assert suggested.source == "ai-assist"
    assert suggested.data["arrangement"] == ["Verse 1", "Chorus", "Verse 1"]
    assert suggested.data["arrangement_source"] == "ai-suggested"
    assert suggested.data["song"].arrangement == ["Verse 1", "Chorus", "Verse 1"]


def test_arrangement_agent_rejects_invalid_ai_order():
    unknown = FakeProvider(
        responses={"arrangement-plan": {"arrangement": ["Verse 1", "Chorus", "Nope"]}}
    )
    state = {"request": {"song": "Amazing Grace"}, "song": _song_fixture()}
    result = ArrangementAgent(unknown).plan(
        {"song": "Amazing Grace", "suggest_arrangement": True}, state
    )
    assert result.ok is True
    assert result.source == "deterministic-fallback"
    assert "AI arrangement suggestion failed" in result.fallback_reason
    assert result.data["arrangement_source"] == "source-derived"
    assert all(name in state["song"].sections for name in result.data["arrangement"])

    missing_section = FakeProvider(
        responses={"arrangement-plan": {"arrangement": ["Chorus"]}}
    )
    incomplete = ArrangementAgent(missing_section).plan(
        {"song": "Amazing Grace", "suggest_arrangement": True}, state
    )
    assert incomplete.source == "deterministic-fallback"
    assert "missing sections" in incomplete.fallback_reason


# ---------------------------------------------------------------------------
# Review agent
# ---------------------------------------------------------------------------


def test_review_agent_adds_fix_notes_without_changing_verdict():
    song = _song_fixture()
    song.sections["Verse 1"].lines[0].chords[0] = ChordPosition("H", 0)
    state = {"request": {"style": "musician"}, "song": song}

    plain = ReviewAgent().validate(state)
    plain_validation = plain.data["validation"]
    assert plain_validation["is_valid"] is False
    assert plain_validation["fix_notes"]
    assert "plain_fix_notes" not in plain_validation

    provider = FakeProvider(
        responses={"deck-validate": {"fix_notes": ["Change the chord H to a valid chord."]}}
    )
    assisted = ReviewAgent(provider).validate(state)
    validation = assisted.data["validation"]
    assert assisted.source == "ai-assist"
    assert validation["is_valid"] is False
    assert validation["errors"] == plain_validation["errors"]
    assert validation["warnings"] == plain_validation["warnings"]
    assert validation["fix_notes"] == plain_validation["fix_notes"]
    assert validation["plain_fix_notes"] == ["Change the chord H to a valid chord."]
    assert any(
        check["name"] == "ai_fix_notes" and check["passed"]
        for check in assisted.checks
    )


def test_review_agent_falls_back_when_ai_notes_fail():
    state = {"request": {"style": "musician"}, "song": _song_fixture()}

    failing = ReviewAgent(FakeProvider(fail_on="deck-validate")).validate(state)
    assert failing.source == "deterministic-fallback"
    assert "AI fix notes failed" in failing.fallback_reason
    assert failing.data["validation"]["fix_notes"]
    assert "plain_fix_notes" not in failing.data["validation"]

    empty = ReviewAgent(
        FakeProvider(responses={"deck-validate": {"fix_notes": []}})
    ).validate(state)
    assert empty.source == "deterministic-fallback"
    assert "plain_fix_notes" not in empty.data["validation"]


def test_build_fix_notes_includes_errors_warnings_and_overflow():
    notes = build_fix_notes(
        {
            "errors": ["Invalid chord symbol 'H'."],
            "warnings": ["Target key is missing or empty."],
            "overflow": [
                {
                    "section_name": "Verse 1",
                    "estimated_lines": 20,
                    "max_lines": 12,
                    "suggestion": "Split it.",
                }
            ],
            "licensing_warnings": ["License number is missing."],
        }
    )
    assert len(notes) == 4
    assert any("Invalid chord symbol 'H'." in note for note in notes)
    assert any("Verse 1" in note and "Split it." in note for note in notes)


def test_free_text_parser_reads_arrangement_suggestion_request():
    parsed = parse_free_text_request(
        "Suggest an arrangement for Amazing Grace in G"
    )
    assert parsed["suggest_arrangement"] is True
    assert parsed["song"] == "Amazing Grace"
    assert parsed["key"] == "G"


# ---------------------------------------------------------------------------
# Deck-fix skill
# ---------------------------------------------------------------------------


def _broken_song(overflow_lines: int = 18) -> SongYAML:
    song = _song_fixture()
    song.arrangement = ["Verse 1", "Missing", "Chorus"]
    song.sections["Verse 1"].lines = [
        ChordProLine(text=f"Line {index}", chords=[ChordPosition("G", 0)])
        for index in range(overflow_lines)
    ]
    return song


def test_deck_fix_restores_unknown_target_key_from_original():
    song = _song_fixture()
    song.target_key = "unknown"
    validation = execute_skill(
        "deck-validate", {"request": {"style": "musician"}, "song": song}
    ).data["validation"]
    assert any(
        "target key is unknown" in warning.lower()
        for warning in validation["warnings"]
    )

    propose = execute_skill(
        "deck-fix",
        {
            "request": {"style": "musician"},
            "song": song,
            "validation": validation,
        },
    )

    assert propose.ok is True
    assert [fix["kind"] for fix in propose.data["fixes"]] == ["target-key"]
    assert propose.data["fixes"][0]["changes"] == {"target_key": "G"}


def test_deck_fix_proposes_and_applies_only_validated_fixes():
    song = _broken_song()
    validation = execute_skill(
        "deck-validate", {"request": {"style": "musician"}, "song": song}
    ).data["validation"]
    propose = execute_skill(
        "deck-fix",
        {
            "request": {"style": "musician"},
            "song": song,
            "validation": validation,
        },
    )
    assert propose.ok is True
    kinds = [fix["kind"] for fix in propose.data["fixes"]]
    assert kinds == ["arrangement-prune", "style-switch"]
    assert all(fix["validated"] for fix in propose.data["fixes"])
    assert song.arrangement == ["Verse 1", "Missing", "Chorus"]

    applied = execute_skill(
        "deck-fix",
        {
            "request": {"style": "musician"},
            "song": song,
            "validation": validation,
            "fixes": propose.data["fixes"],
            "approval_granted": True,
        },
    )
    assert applied.ok is True
    updated = applied.data["song"]
    assert updated.arrangement == ["Verse 1", "Chorus"]
    assert applied.data["style"] == "audience"
    assert all(entry["applied"] for entry in applied.data["applied_fixes"])
    assert applied.data["validation"]["errors"] == []
    checks = {check["name"]: check["passed"] for check in applied.checks}
    assert checks["lyrics_preserved"] is True
    assert checks["validation_not_worse"] is True
    assert [line.text for line in updated.sections["Verse 1"].lines][:1] == ["Line 0"]


def test_deck_fix_skips_forged_or_harmful_fixes():
    song = _broken_song(overflow_lines=2)
    song.arrangement = ["Verse 1", "Missing", "Chorus"]
    forged = [
        {
            "id": "fix-x",
            "kind": "arrangement-prune",
            "description": "Remove a real section.",
            "changes": {"remove_from_arrangement": ["Chorus"]},
        },
        {
            "id": "fix-y",
            "kind": "style-switch",
            "description": "Downgrade capacity.",
            "changes": {"style": "musician"},
        },
        {
            "id": "fix-z",
            "kind": "unknown-kind",
            "description": "Not a known fix.",
            "changes": {"lyrics": "rewritten"},
        },
    ]
    result = execute_skill(
        "deck-fix",
        {
            "request": {"style": "musician"},
            "song": song,
            "validation": {"errors": [], "warnings": [], "overflow": []},
            "fixes": forged,
            "approval_granted": True,
        },
    )
    assert result.ok is True
    updated = result.data["song"]
    assert updated.arrangement == ["Verse 1", "Missing", "Chorus"]
    assert result.data["style"] == "musician"
    assert all(not entry["applied"] for entry in result.data["applied_fixes"])
    lyrics = [line.text for line in updated.sections["Verse 1"].lines]
    assert "rewritten" not in lyrics


# ---------------------------------------------------------------------------
# G2 endpoints and approval
# ---------------------------------------------------------------------------


def _g2_song_dict() -> dict:
    return asdict(_broken_song())


def test_g2_plan_lists_validate_fix_and_build_steps(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    payload = make_client().post(
        "/api/agent/plan",
        json={"goal": "G2", "request": {"song": _g2_song_dict(), "style": "musician"}},
    ).get_json()

    assert payload["status"] == "planned"
    assert payload["goal"] == "G2"
    assert [step["skill"] for step in payload["steps"]] == [
        "deck-validate",
        "deck-fix",
        "deck-fix",
        "deck-build",
    ]
    assert payload["steps"][2]["requires_approval"] is True
    assert payload["request"]["style"] == "musician"

    missing = make_client().post(
        "/api/agent/plan", json={"goal": "fix a deck"}
    ).get_json()
    assert missing["status"] == "needs_input"
    assert missing["questions"][0]["field"] == "song"

    monkeypatch.setattr("src.agents.planner.get_slide", lambda slide_id: None)
    unknown_slide = make_client().post(
        "/api/agent/plan",
        json={"goal": "G2", "request": {"slide_id": "missing-slide"}},
    ).get_json()
    assert unknown_slide["status"] == "needs_input"
    assert unknown_slide["questions"][0]["field"] == "slide_id"


def test_g2_run_stops_for_approval_and_approve_applies_fixes(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    _patch_render(monkeypatch)
    client = make_client()

    run = client.post(
        "/api/agent/runs",
        json={"goal": "G2", "request": {"song": _g2_song_dict(), "style": "musician"}},
    ).get_json()

    assert run["status"] == "awaiting_approval"
    assert run["pending_step"] == 3
    assert run["steps"][2]["skill"] == "deck-fix"
    assert run["steps"][2]["status"] == "awaiting_approval"
    assert run["steps"][3]["status"] == "planned"
    fixes = run["artefacts"]["fixes"]
    assert [fix["kind"] for fix in fixes] == ["arrangement-prune", "style-switch"]
    assert run["artefacts"]["song_yaml"]["arrangement"] == [
        "Verse 1",
        "Missing",
        "Chorus",
    ]
    assert run["artefacts"]["html_content"] is None

    approved = client.post(f"/api/agent/runs/{run['run_id']}/approve")
    assert approved.status_code == 200
    payload = approved.get_json()
    assert payload["status"] == "completed"
    assert payload["artefacts"]["song_yaml"]["arrangement"] == ["Verse 1", "Chorus"]
    assert payload["artefacts"]["style"] == "audience"
    assert payload["artefacts"]["validation"]["is_valid"] is True
    assert payload["artefacts"]["validation"]["errors"] == []
    assert payload["artefacts"]["html_content"].startswith("<html>")
    assert all(
        entry["applied"] for entry in payload["artefacts"]["applied_fixes"]
    )
    assert payload["steps"][3]["status"] == "done"

    again = client.post(f"/api/agent/runs/{run['run_id']}/approve")
    assert again.status_code == 409
    assert "no pending action" in again.get_json()["error"]


def test_g2_approval_updates_saved_slide_when_slide_id_given(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    _patch_render(monkeypatch)
    monkeypatch.setattr(
        "src.agents.planner.get_slide",
        lambda slide_id: {"id": slide_id, "title": "Amazing Grace"},
    )
    monkeypatch.setattr(
        "src.agents.runtime._load_song_yaml",
        lambda slide_id: _song_fixture(),
    )
    updates = []

    def fake_update(slide_id, request_data):
        updates.append((slide_id, request_data))
        return {"id": slide_id, "title": "Amazing Grace", "filenames": {"yaml": "x.yaml"}}

    monkeypatch.setattr("src.agents.runtime.update_slide", fake_update)
    client = make_client()

    run = client.post(
        "/api/agent/runs",
        json={"goal": "G2", "request": {"slide_id": "slide-1", "style": "musician"}},
    ).get_json()
    assert run["status"] == "awaiting_approval"
    assert run["artefacts"]["fixes"] == []

    approved = client.post(f"/api/agent/runs/{run['run_id']}/approve").get_json()
    assert approved["status"] == "completed"
    assert approved["artefacts"]["saved_slide"]["id"] == "slide-1"
    assert len(updates) == 1
    assert updates[0][0] == "slide-1"
    assert updates[0][1]["song"]["title"] == "Amazing Grace"


def test_approve_unknown_run_returns_404(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    client = make_client()
    assert client.post("/api/agent/runs/not-a-run-id/approve").status_code == 404


def test_g1_approval_saves_the_slide(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    _patch_render(monkeypatch)

    def fake_search(song_name, artist="", target_key=None, log_mode="preview"):
        return _raw_song()

    monkeypatch.setattr("src.agents.skills.executors.search_song", fake_search)
    saved = []

    def fake_save(song_data, formats=None):
        saved.append({"song_data": song_data, "formats": formats})
        return {"id": "saved-1", "formats": formats}

    monkeypatch.setattr("src.agents.skills.executors.save_slide", fake_save)
    client = make_client()

    run = client.post(
        "/api/agent/runs",
        json={"goal": "G1", "request": {"song": "Amazing Grace", "key": "G"}},
    ).get_json()
    assert run["status"] == "awaiting_approval"
    assert saved == []

    approved = client.post(f"/api/agent/runs/{run['run_id']}/approve")
    assert approved.status_code == 200
    payload = approved.get_json()
    assert payload["status"] == "completed"
    assert payload["artefacts"]["saved_slide"]["id"] == "saved-1"
    assert payload["steps"][-1]["status"] == "done"
    assert len(saved) == 1
    assert isinstance(saved[0]["song_data"]["sections"], dict)
    assert saved[0]["formats"] == ["yaml", "marp", "html"]

    again = client.post(f"/api/agent/runs/{run['run_id']}/approve")
    assert again.status_code == 409


def test_assist_run_uses_all_phase3_agents(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    _patch_render(monkeypatch)
    raw = _raw_song(artist="", writer="John Newton")

    def fake_search(song_name, artist="", target_key=None, log_mode="preview"):
        return raw

    monkeypatch.setattr("src.agents.skills.executors.search_song", fake_search)
    provider = FakeProvider(
        responses={
            "song-research": {"match": "yes", "reason": "Title matches."},
            "metadata-source": {"authors": ["John Newton"]},
            "arrangement-plan": {"arrangement": ["Verse 1", "Chorus", "Verse 1"]},
            "deck-validate": {
                "fix_notes": ["Add a licence number before you share this deck."]
            },
        }
    )
    monkeypatch.setattr(llm, "get_provider_from_env", lambda: provider)

    payload = make_client().post(
        "/api/agent/runs",
        json={
            "goal": "G1",
            "mode": "assist",
            "request": {
                "song": "Amazing Grace",
                "artist": "",
                "suggest_arrangement": True,
            },
        },
    ).get_json()

    assert payload["status"] == "awaiting_approval"
    assert payload["fallback_reason"] is None
    assert provider.calls == [
        "song-research",
        "metadata-source",
        "arrangement-plan",
        "deck-validate",
    ]
    steps = {step["skill"]: step for step in payload["steps"]}
    assert steps["song-research"]["source"] == "ai-assist"
    assert steps["metadata-source"]["source"] == "ai-assist"
    assert steps["arrangement-plan"]["source"] == "ai-assist"
    assert steps["deck-validate"]["source"] == "ai-assist"
    artefacts = payload["artefacts"]
    assert artefacts["song_yaml"]["authors"] == ["John Newton"]
    assert artefacts["song_yaml"]["arrangement"] == ["Verse 1", "Chorus", "Verse 1"]
    assert artefacts["arrangement_source"] == "ai-suggested"
    assert artefacts["validation"]["plain_fix_notes"] == [
        "Add a licence number before you share this deck."
    ]
