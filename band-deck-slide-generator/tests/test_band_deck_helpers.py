import ast
import sys
import unittest
from pathlib import Path

import yaml


SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from band_deck_helpers import generate_practice_marp  # noqa: E402
from band_deck_generator.render_options import (  # noqa: E402
    DEFAULT_FONT_SIZE_PX,
    FONT_SIZE_MAX_PX,
    FONT_SIZE_MIN_PX,
    FONT_SIZE_OPTION_KEYS,
    render_font_size_schema,
)
from band_deck_generator.update_render_docs import planned_updates  # noqa: E402
from band_deck_core.canonical import (  # noqa: E402
    canonical_from_song,
    song_from_canonical,
)
from band_deck_core.chordpro_parser import (  # noqa: E402
    ChordPosition,
    ChordProLine,
    ScriptureSpan,
)
from band_deck_core.marp_generator import MarpOptions, generate_marp  # noqa: E402
from band_deck_core.yaml_models import SongSection, SongYAML  # noqa: E402


def _canonical_deck(
    *,
    lines: list[dict] | None = None,
    arrangement: list[dict] | None = None,
    render: dict | None = None,
    deck: dict | None = None,
    practice_notes: dict | None = None,
) -> dict:
    return {
        "request": {"title": "Shared Style Test"},
        "metadata": {
            "title": "Shared Style Test",
            "authors": ["Example Writer"],
            "target_key": "G",
            "bpm": "unknown",
            "time_signature": "4/4",
            "capo": "none",
        },
        "sources": {
            "metadata": [{"label": "test"}],
            "lyrics_chords": [{"label": "test"}],
        },
        "normalised_chordpro": {
            "sections": {
                "Verse 1": {
                    "type": "verse",
                    "lines": lines or [{"chordpro": "[G]licensed line"}],
                }
            }
        },
        "arrangement": {"sequence": arrangement or [{"section": "Verse 1"}]},
        "render": render or {},
        "deck": deck or {},
        **({"practice_notes": practice_notes} if practice_notes else {}),
    }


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
        },
        arrangement=["Verse 1", "Chorus", "Chorus"],
        practice_notes={"general": ["Keep steady"], "Chorus": ["Watch the hold"]},
        source_urls=["https://example.test/amazing-grace"],
    )


class AppRendererParityTests(unittest.TestCase):
    def test_skill_generator_matches_shared_musician_deck(self) -> None:
        song = _song_fixture()
        canonical = canonical_from_song(
            song,
            request={"song": "Amazing Grace", "key": "A", "style": "musician"},
        )

        skill_marp = generate_practice_marp(canonical)
        shared_marp = generate_marp(song, style="musician")

        self.assertEqual(skill_marp, shared_marp)
        self.assertIn("brand-lockup", skill_marp)
        self.assertIn('<div class="navigation-strip">', skill_marp)
        self.assertIn("Start soft", skill_marp)
        self.assertIn("Watch the hold", skill_marp)
        self.assertIn("slide-footer", skill_marp)
        self.assertNotIn("context-label", skill_marp)
        self.assertNotIn("Song map:", skill_marp)

    def test_skill_generator_matches_shared_audience_deck(self) -> None:
        song = _song_fixture()
        canonical = canonical_from_song(
            song,
            request={"song": "Amazing Grace", "key": "A", "style": "audience"},
        )

        skill_marp = generate_practice_marp(canonical)
        shared_marp = generate_marp(song, style="audience")

        self.assertEqual(skill_marp, shared_marp)
        self.assertIn("audience-stage", skill_marp)
        self.assertNotIn("brand-lockup", skill_marp)
        self.assertNotIn('class="chord-row"', skill_marp)
        self.assertIn("© 2024 Example Publisher", skill_marp)
        self.assertIn("License: 12345", skill_marp)

    def test_canonical_deck_style_selects_audience_style(self) -> None:
        deck = _canonical_deck(deck={"style": "audience"})

        marp = generate_practice_marp(deck)

        self.assertIn("audience-stage", marp)
        self.assertNotIn("brand-lockup", marp)
        self.assertNotIn("navigation-strip", marp)

    def test_canonical_request_style_selects_audience_style(self) -> None:
        deck = _canonical_deck()
        deck["request"]["style"] = "audience"

        marp = generate_practice_marp(deck)

        self.assertIn("audience-stage", marp)

    def test_default_is_musician_style(self) -> None:
        deck = _canonical_deck()

        marp = generate_practice_marp(deck)

        self.assertIn("brand-lockup", marp)
        self.assertIn("navigation-strip", marp)
        self.assertIn('class="chord-row"', marp)
        self.assertIn('class="lyric-row"', marp)

    def test_split_headings_use_shared_numbering(self) -> None:
        deck = _canonical_deck(
            lines=[
                {"chordpro": f"[G]licensed line {line_number}"}
                for line_number in range(1, 8)
            ],
            render={"max_line_pairs_per_slide": 3},
        )

        marp = generate_practice_marp(deck)

        self.assertIn("## Verse 1 (1 of 3)", marp)
        self.assertIn("## Verse 1 (2 of 3)", marp)
        self.assertIn("## Verse 1 (3 of 3)", marp)
        self.assertNotIn("cont.", marp)

    def test_top_level_render_options_map_to_shared_options(self) -> None:
        deck = _canonical_deck(
            lines=[
                {"chordpro": f"[G]licensed line {line_number}"}
                for line_number in range(1, 6)
            ],
            render={
                "max_line_pairs_per_slide": 2,
                "font_size_px": 30,
            },
        )

        skill_marp = generate_practice_marp(deck)
        shared_marp = generate_marp(
            song_from_canonical(deck),
            options=MarpOptions(max_lines_per_slide=2, font_size="30px"),
        )

        self.assertEqual(skill_marp, shared_marp)
        self.assertIn("font-size: 30px", skill_marp)
        self.assertIn("## Verse 1 (1 of 3)", skill_marp)

    def test_practice_notes_and_section_notes_render_in_sidebar(self) -> None:
        deck = _canonical_deck(
            practice_notes={"general": ["Intro cue"], "Verse 1": ["Sidebar cue"]}
        )
        deck["normalised_chordpro"]["sections"]["Verse 1"]["notes"] = [
            "Section cue"
        ]

        marp = generate_practice_marp(deck)

        self.assertIn("Intro cue", marp)
        self.assertIn("<div class=\"cue-box\">", marp)
        self.assertIn("Sidebar cue", marp)
        self.assertIn("Section cue", marp)
        self.assertIn('class="slide-sidebar"', marp)

    def test_chord_scripture_and_superscript_markup_match_shared_renderer(self) -> None:
        song = SongYAML(
            title="Markup Test",
            authors=["Example"],
            original_key="G",
            target_key="G",
            sections={
                "Verse 1": SongSection(
                    name="Verse 1",
                    type="verse",
                    lines=[
                        ChordProLine(
                            text="For God so loved",
                            chords=[
                                ChordPosition("G7", 0),
                                ChordPosition("D/F#", 4),
                            ],
                            scriptures=[ScriptureSpan(4, 7)],
                        )
                    ],
                )
            },
            arrangement=["Verse 1"],
        )
        canonical = canonical_from_song(song)

        marp = generate_practice_marp(canonical)

        self.assertEqual(marp, generate_marp(song))
        self.assertIn("<sup>7</sup>", marp)
        self.assertIn('<span class="bass">/F\u266f</span>', marp)
        self.assertIn(
            '<span class="scripture">God</span>', marp
        )

    def test_canonical_bars_render_as_escaped_chart_lines(self) -> None:
        deck = _canonical_deck()
        deck["normalised_chordpro"]["sections"] = {
            "Intro": {
                "type": "instrumental",
                "bars": [
                    ["Em", "-", "E", "-"],
                    ["A", "D", "G", "D"],
                    ["<script>alert(1)</script>"],
                ],
                "render": {"bars_per_line": 2},
            }
        }
        deck["arrangement"] = {"sequence": [{"section": "Intro"}]}

        marp = generate_practice_marp(deck)

        self.assertIn("| Em - E - | A D G D |", marp)
        self.assertNotIn("<script>", marp)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", marp)

    def test_rejects_legacy_top_level_shape(self) -> None:
        legacy_deck = {
            "title": "Legacy Shape",
            "authors": ["Example"],
            "arrangement": ["Verse 1"],
            "sections": {
                "Verse 1": {
                    "type": "verse",
                    "lines": [{"chordpro": "[G]licensed line"}],
                }
            },
        }

        with self.assertRaisesRegex(ValueError, "canonical deck shape"):
            generate_practice_marp(legacy_deck)


class SkillIndependenceTests(unittest.TestCase):
    def test_skill_python_files_do_not_import_app_or_flask(self) -> None:
        skill_root = Path(__file__).resolve().parents[1]
        python_files = [
            path
            for path in skill_root.rglob("*.py")
            if "__pycache__" not in path.parts
        ]
        self.assertTrue(python_files)

        for path in python_files:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            roots: set[str] = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    roots.update(alias.name.split(".")[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    roots.add(node.module.split(".")[0])
            self.assertNotIn("src", roots, f"{path} imports app code")
            self.assertNotIn("flask", roots, f"{path} imports Flask")


class RenderOptionConfigurationTests(unittest.TestCase):
    def test_schema_font_size_definition_uses_shared_constants(self) -> None:
        schema_path = Path(__file__).resolve().parents[1] / "schema/song-deck.schema.yaml"
        schema = yaml.safe_load(schema_path.read_text(encoding="utf-8"))

        self.assertEqual(
            {
                "type": "integer",
                "minimum": FONT_SIZE_MIN_PX,
                "maximum": FONT_SIZE_MAX_PX,
            },
            schema["$defs"]["fontSizePx"],
        )

        render_properties = schema["$defs"]["renderOptions"]["properties"]
        for option_key in FONT_SIZE_OPTION_KEYS:
            self.assertEqual(
                {"$ref": "#/$defs/fontSizePx"},
                render_properties[option_key],
            )

    def test_render_font_size_schema_is_generated_from_shared_constants(self) -> None:
        self.assertEqual(
            {
                "type": "integer",
                "minimum": FONT_SIZE_MIN_PX,
                "maximum": FONT_SIZE_MAX_PX,
            },
            render_font_size_schema(),
        )

    def test_render_docs_updates_include_shared_font_numbers(self) -> None:
        updates = planned_updates()
        rendered_text = "\n".join(update.replacement for update in updates)

        self.assertIn(f"font_size_px: {DEFAULT_FONT_SIZE_PX}", rendered_text)
        self.assertIn(
            f"Supported chart font sizes: {FONT_SIZE_MIN_PX}–{FONT_SIZE_MAX_PX}px.",
            rendered_text,
        )


if __name__ == "__main__":
    unittest.main()
