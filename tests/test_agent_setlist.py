"""Tests for the Phase-4 library/setlist (G3) and rights review (G4) flows."""

from dataclasses import asdict
import json
from pathlib import Path

from flask import Flask

from src.agents import llm
from src.agents.library_agent import (
    LibraryAgent,
    parse_rights_text,
    parse_setlist_text,
)
from src.agents.llm import LLMError
from src.agents.skills import execute_skill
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


def _song_fixture(title: str = "Amazing Grace") -> SongYAML:
    return SongYAML(
        title=title,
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
            )
        },
        arrangement=["Verse 1"],
        source_urls=["https://example.test/amazing-grace"],
    )


def _slides() -> list[dict]:
    return [
        {
            "id": "s1",
            "title": "Amazing Grace",
            "artist": "Traditional",
            "key": "G",
            "filenames": {"yaml": "s1.yaml", "marp": "s1.marp.md", "html": "s1.html"},
        },
        {
            "id": "s2",
            "title": "Holy Holy Holy",
            "artist": "Reginald Heber",
            "key": "D",
            "filenames": {"yaml": "s2.yaml", "marp": "s2.marp.md", "html": "s2.html"},
        },
    ]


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


def _patch_slides(monkeypatch):
    monkeypatch.setattr("src.agents.planner.list_slides", _slides)
    monkeypatch.setattr("src.agents.skills.executors.list_slides", _slides)


# ---------------------------------------------------------------------------
# Deterministic text parsing and slide resolution
# ---------------------------------------------------------------------------


def test_parse_setlist_and_rights_text():
    parsed = parse_setlist_text("Build a set with Amazing Grace and Holy Holy Holy")
    assert parsed["songs"] == ["Amazing Grace", "Holy Holy Holy"]
    assert "suggest_order" not in parsed

    suggested = parse_setlist_text("Suggest an order for Amazing Grace and Holy Holy Holy")
    assert suggested["suggest_order"] is True
    assert suggested["songs"] == ["Amazing Grace", "Holy Holy Holy"]

    rights = parse_rights_text("Check sources and rights for Amazing Grace")
    assert rights["songs"] == ["Amazing Grace"]
    assert parse_rights_text("Check sources and rights") == {}
    assert parse_rights_text("Check sources and rights for this deck") == {}


def test_setlist_compile_propose_lists_slides_and_validates(monkeypatch):
    monkeypatch.setattr("src.agents.skills.executors.list_slides", _slides)

    proposed = execute_skill(
        "setlist-compile",
        {"request": {"slide_ids": ["s1", "s2"], "propose": True}},
    )
    assert proposed.ok is True
    assert proposed.data["slide_ids"] == ["s1", "s2"]
    assert [entry["title"] for entry in proposed.data["setlist"]] == [
        "Amazing Grace",
        "Holy Holy Holy",
    ]
    assert proposed.data["setlist_order_source"] == "given"

    unknown = execute_skill(
        "setlist-compile",
        {"request": {"slide_ids": ["missing"], "propose": True}},
    )
    assert unknown.ok is False
    assert "was not found" in unknown.error

    no_propose = execute_skill("setlist-compile", {"slide_ids": ["s1"]})
    assert no_propose.ok is False
    assert "Approval" in no_propose.error


# ---------------------------------------------------------------------------
# Library agent order suggestions
# ---------------------------------------------------------------------------


def test_library_agent_suggests_order_only_when_asked_and_validates(monkeypatch):
    monkeypatch.setattr("src.agents.skills.executors.list_slides", _slides)
    provider = FakeProvider(responses={"setlist-order": {"slide_ids": ["s2", "s1"]}})

    state = {
        "request": {"slide_ids": ["s1", "s2"], "suggest_order": False},
        "slide_ids": ["s1", "s2"],
    }
    plain = LibraryAgent(provider).propose(state)
    assert plain.ok is True
    assert plain.source == "deterministic"
    assert plain.data["slide_ids"] == ["s1", "s2"]
    assert provider.calls == []

    asked_state = {
        "request": {"slide_ids": ["s1", "s2"], "suggest_order": True},
        "slide_ids": ["s1", "s2"],
    }
    suggested = LibraryAgent(provider).propose(asked_state)
    assert suggested.ok is True
    assert suggested.source == "ai-assist"
    assert suggested.data["slide_ids"] == ["s2", "s1"]
    assert [entry["title"] for entry in suggested.data["setlist"]] == [
        "Holy Holy Holy",
        "Amazing Grace",
    ]
    assert suggested.data["setlist_order_source"] == "ai-suggested"
    assert provider.calls == ["setlist-order"]
    assert any(
        check["name"] == "ai_order_valid" and check["passed"]
        for check in suggested.checks
    )


def test_library_agent_rejects_invalid_ai_order(monkeypatch):
    monkeypatch.setattr("src.agents.skills.executors.list_slides", _slides)
    state = {
        "request": {"slide_ids": ["s1", "s2"], "suggest_order": True},
        "slide_ids": ["s1", "s2"],
    }

    incomplete = LibraryAgent(
        FakeProvider(responses={"setlist-order": {"slide_ids": ["s1"]}})
    ).propose(state)
    assert incomplete.ok is True
    assert incomplete.source == "deterministic-fallback"
    assert "AI order suggestion failed" in incomplete.fallback_reason
    assert incomplete.data["slide_ids"] == ["s1", "s2"]

    extra = LibraryAgent(
        FakeProvider(responses={"setlist-order": {"slide_ids": ["s1", "s2", "s9"]}})
    ).propose(state)
    assert extra.source == "deterministic-fallback"

    failed = LibraryAgent(FakeProvider(fail_on="setlist-order")).propose(state)
    assert failed.source == "deterministic-fallback"
    assert "fake provider failure" in failed.fallback_reason


# ---------------------------------------------------------------------------
# G3 plan, run, approval, and compiled deck download
# ---------------------------------------------------------------------------


def test_g3_plan_resolves_songs_and_asks_when_unknown(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    _patch_slides(monkeypatch)
    client = make_client()

    payload = client.post(
        "/api/agent/plan",
        json={
            "goal": "G3",
            "request": {"text": "Build a set with Amazing Grace and Holy Holy Holy"},
        },
    ).get_json()
    assert payload["status"] == "planned"
    assert payload["goal"] == "G3"
    assert [step["skill"] for step in payload["steps"]] == [
        "setlist-compile",
        "setlist-compile",
    ]
    assert payload["steps"][1]["requires_approval"] is True
    assert payload["request"]["slide_ids"] == ["s1", "s2"]
    assert [entry["title"] for entry in payload["request"]["setlist"]] == [
        "Amazing Grace",
        "Holy Holy Holy",
    ]
    assert payload["steps"][0]["result"] is None

    unknown = client.post(
        "/api/agent/plan",
        json={"goal": "G3", "request": {"songs": ["Missing Song"]}},
    ).get_json()
    assert unknown["status"] == "needs_input"
    assert unknown["questions"][0]["field"] == "songs"

    empty = client.post("/api/agent/plan", json={"goal": "G3"}).get_json()
    assert empty["status"] == "needs_input"
    assert empty["questions"][0]["field"] == "songs"


def test_g3_run_stops_for_approval_and_approve_compiles(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    _patch_slides(monkeypatch)
    compile_calls = []
    compiled_file = tmp_path / "compiled.html"

    def fake_compile(slide_ids):
        compile_calls.append(list(slide_ids))
        compiled_file.write_text("<html><body>Setlist</body></html>", encoding="utf-8")
        return str(compiled_file)

    monkeypatch.setattr(
        "src.agents.skills.executors.compile_slides_html", fake_compile
    )
    client = make_client()

    run = client.post(
        "/api/agent/runs",
        json={"goal": "G3", "request": {"slide_ids": ["s1", "s2"]}},
    ).get_json()
    assert run["status"] == "awaiting_approval"
    assert run["pending_step"] == 2
    assert run["steps"][0]["status"] == "done"
    assert run["steps"][0]["source"] == "deterministic"
    assert run["steps"][1]["skill"] == "setlist-compile"
    assert run["steps"][1]["status"] == "awaiting_approval"
    assert compile_calls == []
    assert run["artefacts"]["compiled_path"] is None
    assert [entry["slide_id"] for entry in run["artefacts"]["setlist"]] == [
        "s1",
        "s2",
    ]

    early_download = client.get(f"/api/agent/runs/{run['run_id']}/compiled")
    assert early_download.status_code == 409

    approved = client.post(f"/api/agent/runs/{run['run_id']}/approve")
    assert approved.status_code == 200
    payload = approved.get_json()
    assert payload["status"] == "completed"
    assert compile_calls == [["s1", "s2"]]
    assert payload["artefacts"]["compiled_path"] == str(compiled_file)
    assert payload["steps"][1]["status"] == "done"

    download = client.get(f"/api/agent/runs/{run['run_id']}/compiled")
    assert download.status_code == 200
    assert download.mimetype == "text/html"
    assert "Setlist" in download.get_data(as_text=True)

    again = client.post(f"/api/agent/runs/{run['run_id']}/approve")
    assert again.status_code == 409


def test_g3_ai_order_suggestion_reorders_before_approval(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    _patch_slides(monkeypatch)
    compile_calls = []

    def fake_compile(slide_ids):
        compile_calls.append(list(slide_ids))
        return str(tmp_path / "compiled.html")

    monkeypatch.setattr(
        "src.agents.skills.executors.compile_slides_html", fake_compile
    )
    provider = FakeProvider(responses={"setlist-order": {"slide_ids": ["s2", "s1"]}})
    monkeypatch.setattr(llm, "get_provider_from_env", lambda: provider)
    client = make_client()

    run = client.post(
        "/api/agent/runs",
        json={
            "goal": "G3",
            "mode": "assist",
            "request": {
                "songs": ["Amazing Grace", "Holy Holy Holy"],
                "suggest_order": True,
            },
        },
    ).get_json()
    assert run["status"] == "awaiting_approval"
    assert run["fallback_reason"] is None
    assert provider.calls == ["setlist-order"]
    assert run["steps"][0]["source"] == "ai-assist"
    assert run["artefacts"]["slide_ids"] == ["s2", "s1"]
    assert run["artefacts"]["setlist_order_source"] == "ai-suggested"
    assert compile_calls == []

    approved = client.post(f"/api/agent/runs/{run['run_id']}/approve").get_json()
    assert approved["status"] == "completed"
    assert compile_calls == [["s2", "s1"]]


def test_g3_ai_order_failure_keeps_given_order(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    _patch_slides(monkeypatch)
    compile_calls = []

    def fake_compile(slide_ids):
        compile_calls.append(list(slide_ids))
        return str(tmp_path / "compiled.html")

    monkeypatch.setattr(
        "src.agents.skills.executors.compile_slides_html", fake_compile
    )
    provider = FakeProvider(fail_on="setlist-order")
    monkeypatch.setattr(llm, "get_provider_from_env", lambda: provider)
    client = make_client()

    run = client.post(
        "/api/agent/runs",
        json={
            "goal": "G3",
            "mode": "assist",
            "request": {
                "songs": ["Amazing Grace", "Holy Holy Holy"],
                "suggest_order": True,
            },
        },
    ).get_json()
    assert run["status"] == "awaiting_approval"
    assert run["steps"][0]["source"] == "deterministic-fallback"
    assert "AI order suggestion failed" in run["steps"][0]["result"]["fallback_reason"]
    assert run["artefacts"]["slide_ids"] == ["s1", "s2"]

    approved = client.post(f"/api/agent/runs/{run['run_id']}/approve").get_json()
    assert approved["status"] == "completed"
    assert compile_calls == [["s1", "s2"]]


# ---------------------------------------------------------------------------
# G4 source and rights review, approval, and export download
# ---------------------------------------------------------------------------


def test_g4_rights_review_and_export_on_approval(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    exports_dir = tmp_path / "exports"
    monkeypatch.setattr("src.agents.rights_review.EXPORTS_DIR", exports_dir)
    client = make_client()

    song = _song_fixture()
    run = client.post(
        "/api/agent/runs",
        json={"goal": "G4", "request": {"song": asdict(song)}},
    ).get_json()
    assert run["status"] == "awaiting_approval"
    assert run["goal"] == "G4"
    assert [step["skill"] for step in run["steps"]] == [
        "rights-review",
        "rights-review",
    ]
    assert run["steps"][1]["requires_approval"] is True
    review = run["artefacts"]["rights_review"]
    assert review["song_count"] == 1
    entry = review["songs"][0]
    assert entry["title"] == "Amazing Grace"
    assert entry["license_status"] == "missing"
    assert entry["copyright_status"] == "missing"
    assert entry["sources"][0]["url"] == "https://example.test/amazing-grace"
    assert entry["sources"][0]["confidence"] == "uncertain"
    assert any("License number is missing" in item for item in entry["items_needing_review"])
    assert any("Copyright information is incomplete" in item for item in entry["items_needing_review"])
    assert any("Amazing Grace:" in item for item in run["artefacts"]["review_items"])
    assert run["artefacts"]["export_path"] is None
    assert not exports_dir.exists()

    early_export = client.get(f"/api/agent/runs/{run['run_id']}/export")
    assert early_export.status_code == 409

    approved = client.post(f"/api/agent/runs/{run['run_id']}/approve")
    assert approved.status_code == 200
    payload = approved.get_json()
    assert payload["status"] == "completed"
    export_path = Path(payload["artefacts"]["export_path"])
    assert export_path.is_file()
    assert export_path.parent == exports_dir
    exported = json.loads(export_path.read_text(encoding="utf-8"))
    assert exported["song_count"] == 1
    assert exported["songs"][0]["license_status"] == "missing"
    assert "exported_at" in exported

    download = client.get(f"/api/agent/runs/{run['run_id']}/export")
    assert download.status_code == 200
    assert download.mimetype == "application/json"
    assert download.get_json()["songs"][0]["title"] == "Amazing Grace"

    again = client.post(f"/api/agent/runs/{run['run_id']}/approve")
    assert again.status_code == 409


def test_g4_uses_open_deck_when_text_contains_for(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    song = _song_fixture()

    run = make_client().post(
        "/api/agent/runs",
        json={
            "goal": "G4",
            "request": {
                "text": "Check sources and rights for this deck",
                "song": asdict(song),
            },
        },
    ).get_json()

    assert run["status"] == "awaiting_approval"
    assert run["request"]["song_yaml"]["title"] == "Amazing Grace"
    entry = run["artefacts"]["rights_review"]["songs"][0]
    assert entry["title"] == "Amazing Grace"
    assert entry["license_status"] == "missing"


def test_g4_supports_saved_slides_and_asks_when_missing(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    _patch_slides(monkeypatch)
    monkeypatch.setattr(
        "src.agents.runtime._load_song_yaml",
        lambda slide_id: _song_fixture("Amazing Grace"),
    )
    client = make_client()

    run = client.post(
        "/api/agent/runs",
        json={"goal": "G4", "request": {"songs": ["Amazing Grace"]}},
    ).get_json()
    assert run["status"] == "awaiting_approval"
    assert run["request"]["slide_ids"] == ["s1"]
    assert run["artefacts"]["rights_review"]["songs"][0]["title"] == "Amazing Grace"

    missing = client.post("/api/agent/plan", json={"goal": "G4"}).get_json()
    assert missing["status"] == "needs_input"
    assert missing["questions"][0]["field"] == "song"

    unknown = client.post(
        "/api/agent/plan",
        json={"goal": "G4", "request": {"slide_id": "missing"}},
    ).get_json()
    assert unknown["status"] == "needs_input"
    assert unknown["questions"][0]["field"] == "slide_ids"


def test_agent_download_endpoints_return_404_for_unknown_run(monkeypatch, tmp_path):
    _patch_runs(monkeypatch, tmp_path)
    client = make_client()
    assert client.get("/api/agent/runs/not-a-run-id/compiled").status_code == 404
    assert client.get("/api/agent/runs/not-a-run-id/export").status_code == 404
