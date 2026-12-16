"""Tests for slide splitting and slide-targeted practice note keys."""

from src.utils.chordpro_parser import ChordPosition, ChordProLine
from src.utils.slide_layout import (
    practice_notes_for_slide,
    slide_note_key,
    song_slide_count,
    split_section_lines,
)
from src.utils.yaml_models import SongSection, SongYAML


def _line(text: str, chord: str | None = None) -> ChordProLine:
    return ChordProLine(
        text=text,
        chords=[ChordPosition(chord=chord, position=0)] if chord else [],
    )


def _song(lines: list[ChordProLine]) -> SongYAML:
    return SongYAML(
        title="Example Song",
        authors=["Example Writer"],
        target_key="D",
        sections={
            "Verse 1": SongSection(name="Verse 1", type="verse", lines=lines),
            "Chorus": SongSection(
                name="Chorus",
                type="chorus",
                lines=[_line("Chorus line", "G")],
            ),
        },
        arrangement=["Verse 1", "Chorus"],
    )


def test_split_section_lines_uses_blank_lines_as_breaks():
    lines = [
        _line(""),
        _line("   "),
        _line("First slide line", "D"),
        _line(""),
        _line("   "),
        _line("Second slide line", "G"),
        _line(""),
    ]

    parts = split_section_lines(lines)

    assert [[line.text for line in part] for part in parts] == [
        ["First slide line"],
        ["Second slide line"],
    ]

    # A chord-only line has chords, so it is content, not a break.
    chord_only = split_section_lines([_line("", "D"), _line("Lyric")])
    assert [[line.text for line in part] for part in chord_only] == [["", "Lyric"]]


def test_split_section_lines_keeps_one_empty_part_for_empty_section():
    assert split_section_lines([]) == [[]]
    assert split_section_lines([_line("")]) == [[]]


def test_slide_note_key_and_legacy_section_note_compatibility():
    assert slide_note_key("Verse 1", 1) == "Verse 1"
    assert slide_note_key("Verse 1", 2) == "Verse 1 (slide 2)"
    # The old explicit first-slide alias is not used by the UI.
    assert practice_notes_for_slide(
        {"Verse 1 (slide 1)": ["Alias note"]}, "Verse 1", 1
    ) == []

    notes = {
        "Verse 1": ["First slide note"],
        "Verse 1 (slide 2)": ["Second slide note"],
        "Chorus": ["Chorus note"],
    }

    assert practice_notes_for_slide(notes, "Verse 1", 1) == ["First slide note"]
    assert practice_notes_for_slide(notes, "Verse 1", 2) == ["Second slide note"]
    assert practice_notes_for_slide(notes, "Chorus", 1) == ["Chorus note"]
    assert practice_notes_for_slide(None, "Verse 1", 2) == []


def test_repeated_section_note_keys_target_one_occurrence():
    assert slide_note_key("Verse 1", 1, 2, 2) == "Verse 1 (repeat 2)"
    assert (
        slide_note_key("Verse 1", 2, 2, 2)
        == "Verse 1 (repeat 2, slide 2)"
    )

    notes = {
        "Verse 1": ["Legacy all repeats"],
        "Verse 1 (repeat 2)": ["Second repeat only"],
        "Verse 1 (repeat 2, slide 2)": ["Second repeat part two"],
    }

    assert practice_notes_for_slide(notes, "Verse 1", 1, 1, 2) == [
        "Legacy all repeats"
    ]
    assert practice_notes_for_slide(notes, "Verse 1", 1, 2, 2) == [
        "Legacy all repeats",
        "Second repeat only",
    ]
    assert practice_notes_for_slide(notes, "Verse 1", 2, 2, 2) == [
        "Second repeat part two"
    ]


def test_song_slide_count_counts_split_slides():
    song = _song(
        [
            _line("Part one", "D"),
            _line(""),
            _line("Part two", "G"),
        ]
    )

    assert song_slide_count(song) == 4  # title + 2 Verse 1 slides + Chorus
