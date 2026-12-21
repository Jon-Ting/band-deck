"""Tests for the app SongYAML <-> canonical skill-package adapter."""

import ast
from pathlib import Path
import sys

import yaml
from jsonschema import Draft202012Validator

from src.utils.chordpro_parser import (
    ChordPosition,
    ChordProLine,
    ScriptureSpan,
    parse_chordpro,
)
from src.utils.skill_adapter import canonical_from_song, song_from_canonical
from src.utils.yaml_models import SongSection, SongYAML


ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / "band-deck-slide-generator"
SKILL_SCRIPTS = SKILL_DIR / "scripts"


def _song_fixture() -> SongYAML:
    return SongYAML(
        title="Amazing Grace",
        authors=["John Newton"],
        license_number="12345",
        copyright="© 2024 Example Publisher",
        original_key="G",
        target_key="A",
        bpm=72,
        time_signature="3/4",
        capo="2",
        sections={
            "Verse 1": SongSection(
                name="Verse 1",
                type="verse",
                lines=[
                    ChordProLine(
                        text="Amazing grace   ",
                        chords=[
                            ChordPosition("G", 0),
                            ChordPosition("D/F#", 8),
                        ],
                    ),
                    ChordProLine(text="How sweet the sound", chords=[]),
                ],
                notes=["Start soft"],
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
                repeat=2,
            ),
            "Outro": SongSection(
                name="Outro",
                type="outro",
                lines=[
                    ChordProLine(
                        text="   ",
                        chords=[ChordPosition("G", 0)],
                    )
                ],
            ),
        },
        arrangement=["Verse 1", "Chorus", "Chorus", "Outro"],
        practice_notes={"general": ["Keep steady"], "Chorus": ["Watch the hold"]},
        source_urls=["https://example.test/amazing-grace"],
    )


def _schema_errors(canonical: dict) -> list:
    schema = yaml.safe_load(
        (SKILL_DIR / "schema/song-deck.schema.yaml").read_text(encoding="utf-8")
    )
    return list(Draft202012Validator(schema).iter_errors(canonical))


def test_chordpro_line_to_chordpro_text_preserves_whitespace_and_round_trips():
    line = ChordProLine(
        text="Amazing grace   ",
        chords=[ChordPosition("G", 0), ChordPosition("D/F#", 8)],
    )

    text = line.to_chordpro_text()

    assert text == "[G]Amazing [D/F#]grace   "
    reparsed = parse_chordpro(text)
    assert reparsed == line


def test_canonical_from_song_matches_schema_and_skill_package_contract():
    canonical = canonical_from_song(
        _song_fixture(),
        request={"song": "Amazing Grace", "key": "A", "style": "musician"},
    )

    assert _schema_errors(canonical) == []
    assert canonical["metadata"]["target_key"] == "A"
    assert canonical["metadata"]["original_key"] == "G"
    assert canonical["normalised_chordpro"]["sections"]["Verse 1"]["lines"][0][
        "chordpro"
    ] == "[G]Amazing [D/F#]grace   "
    assert canonical["normalised_chordpro"]["sections"]["Outro"]["app_type"] == "outro"

    sys.path.insert(0, str(SKILL_SCRIPTS))
    try:
        from band_deck_helpers import generate_practice_marp, semantic_errors
    finally:
        sys.path.remove(str(SKILL_SCRIPTS))

    assert semantic_errors(canonical) == []
    marp = generate_practice_marp(canonical)
    assert "# Amazing Grace" in marp
    assert "## Verse 1" in marp
    assert "Amazing" in marp


def test_canonical_round_trip_preserves_scripture_spans():
    song = _song_fixture()
    song.sections["Verse 1"].lines[0].scriptures = [ScriptureSpan(8, 13)]

    canonical = canonical_from_song(song)
    chordpro = canonical["normalised_chordpro"]["sections"]["Verse 1"]["lines"][0][
        "chordpro"
    ]
    assert "{{grace}}" in chordpro

    decoded = song_from_canonical(canonical)
    assert decoded.sections["Verse 1"].lines[0].scriptures == [
        ScriptureSpan(8, 13)
    ]


def test_song_from_canonical_round_trips_all_fields_and_whitespace():
    original = _song_fixture()
    canonical = canonical_from_song(
        original,
        request={"song": "Amazing Grace", "key": "A", "style": "musician"},
    )

    decoded = song_from_canonical(canonical)

    assert decoded == original
    assert decoded.sections["Verse 1"].lines[0].text == "Amazing grace   "
    assert decoded.arrangement == ["Verse 1", "Chorus", "Chorus", "Outro"]
    assert decoded.practice_notes == {
        "general": ["Keep steady"],
        "Chorus": ["Watch the hold"],
    }
    assert decoded.source_urls == ["https://example.test/amazing-grace"]


def test_canonical_injects_defaults_for_missing_metadata():
    minimal = SongYAML(
        title="Simple Song",
        authors=["Unknown"],
        original_key=None,
        target_key="C",
        sections={
            "Verse": SongSection(
                name="Verse",
                type="verse",
                lines=[ChordProLine(text="Hello", chords=[])],
            )
        },
        arrangement=["Verse"],
    )

    canonical = canonical_from_song(minimal)

    assert _schema_errors(canonical) == []
    metadata = canonical["metadata"]
    assert metadata["license_number"] == "unknown"
    assert metadata["copyright"] == "requires review"
    assert metadata["original_key"] == "unknown"
    assert metadata["capo"] == "none"
    assert canonical["sources"]["metadata"]
    assert canonical["sources"]["lyrics_chords"]
    assert canonical["sources"]["arrangement"]

    decoded = song_from_canonical(canonical)
    assert decoded == minimal


def test_song_from_canonical_uses_unknown_for_missing_target_key():
    minimal = SongYAML(
        title="Simple Song",
        authors=["Unknown"],
        sections={
            "Verse": SongSection(
                name="Verse",
                type="verse",
                lines=[ChordProLine(text="Hello", chords=[])],
            )
        },
        arrangement=["Verse"],
    )
    canonical = canonical_from_song(minimal)

    decoded = song_from_canonical(canonical)

    assert decoded.target_key == "unknown"
    assert any(
        "target key is unknown" in note.lower()
        for note in canonical["metadata"]["notes"]
    )
    assert any(
        "original key is unknown" in note.lower()
        for note in canonical["metadata"]["notes"]
    )


def test_canonical_normalises_unknown_and_none_keys():
    song = _song_fixture()
    song.original_key = " Unknown "
    song.target_key = "none"

    canonical = canonical_from_song(song, request={"key": "A"})

    assert canonical["metadata"]["original_key"] == "unknown"
    assert canonical["metadata"]["target_key"] == "unknown"
    notes = canonical["metadata"]["notes"]
    assert any("original key is unknown" in note.lower() for note in notes)
    assert any("target key is unknown" in note.lower() for note in notes)
    assert canonical["normalised_chordpro"]["transposition"]["review_required"] is True


def test_song_from_canonical_accepts_string_notes_and_numeric_metadata():
    song = _song_fixture()
    canonical = canonical_from_song(song)
    canonical["practice_notes"] = {
        "general": "Keep steady",
        "Chorus": ["Watch the hold"],
    }
    canonical["normalised_chordpro"]["sections"]["Verse 1"]["notes"] = "Start soft"
    canonical["metadata"]["capo"] = 2
    canonical["metadata"]["license_number"] = 12345

    decoded = song_from_canonical(canonical)

    assert decoded.practice_notes == {
        "general": ["Keep steady"],
        "Chorus": ["Watch the hold"],
    }
    assert decoded.sections["Verse 1"].notes == ["Start soft"]
    assert decoded.capo == "2"
    assert decoded.license_number == "12345"


def _imported_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def test_app_skill_and_shared_core_have_no_cross_imports():
    skill_roots = {
        "band_deck_helpers",
        "band_deck_generator",
        "validate_deck",
        "yaml_to_marp",
        "regenerate_outputs",
        "update_render_docs",
    }
    skill_files = [
        path
        for path in SKILL_DIR.rglob("*.py")
        if "__pycache__" not in path.parts
    ]
    assert skill_files
    for path in skill_files:
        roots = _imported_roots(path)
        assert "src" not in roots, f"skill file imports app code: {path}"
        assert "flask" not in roots, f"skill file imports Flask: {path}"

    app_files = list((ROOT / "src").rglob("*.py"))
    assert app_files
    for path in app_files:
        roots = _imported_roots(path)
        assert roots.isdisjoint(skill_roots), f"app file imports skill code: {path}"

    core_files = list((ROOT / "band_deck_core").rglob("*.py"))
    assert core_files
    for path in core_files:
        roots = _imported_roots(path)
        assert "src" not in roots, f"shared core imports app code: {path}"
        assert "flask" not in roots, f"shared core imports Flask: {path}"
        assert roots.isdisjoint(skill_roots), f"shared core imports skill code: {path}"


def test_app_facades_reexport_shared_core_and_brand_assets_match():
    from band_deck_core import brand as core_brand
    from band_deck_core import canonical as core_canonical
    from band_deck_core import marp_generator as core_marp
    from src.utils import brand as app_brand
    from src.utils import marp_generator as app_marp
    from src.utils import skill_adapter as app_adapter

    assert app_brand.BRAND_DIR == core_brand.BRAND_ASSETS_DIR
    assert app_brand.brand_data_uri is core_brand.brand_data_uri
    assert app_marp.generate_marp is core_marp.generate_marp
    assert getattr(app_marp, "_escape") is getattr(core_marp, "_escape")
    assert app_adapter.canonical_from_song is core_canonical.canonical_from_song
    assert (
        ROOT / "src/static/brand/band-deck-stamp.svg"
    ).read_bytes() == (
        ROOT / "band_deck_core/assets/band-deck-stamp.svg"
    ).read_bytes()
