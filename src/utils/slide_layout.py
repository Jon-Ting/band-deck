"""Helpers for splitting sections into slides and targeting slide notes."""

from __future__ import annotations

from src.utils.chordpro_parser import ChordProLine
from src.utils.yaml_models import SongSection, SongYAML

TITLE_SLIDE_NOTE_KEY = "general"
MIN_LINES_PER_SLIDE = 2
MAX_LINES_PER_SLIDE = 10
DEFAULT_LINES_PER_SLIDE = 6


def clamp_lines_per_slide(value: object, default: int = DEFAULT_LINES_PER_SLIDE) -> int:
    """Clamp a max-lines value to the supported 2-10 range."""
    if isinstance(value, bool) or value is None:
        return default
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return min(MAX_LINES_PER_SLIDE, max(MIN_LINES_PER_SLIDE, parsed))


def is_blank_line(line: ChordProLine | None) -> bool:
    """Return whether a parsed line marks a slide break."""
    if line is None:
        return True
    return not (line.text or "").strip() and not line.chords


def split_section_lines(
    lines: list[ChordProLine] | None,
    max_lines_per_slide: int | None = None,
) -> list[list[ChordProLine]]:
    """Split a section into slide parts at blank lines.

    One or more consecutive blank lines act as one slide break. Leading and
    trailing blank lines are ignored. When ``max_lines_per_slide`` is a positive
    number, each part is split again into chunks of that many lines. A section
    without content still returns one empty part so it keeps a slide.
    """
    parts: list[list[ChordProLine]] = []
    current: list[ChordProLine] = []

    for line in lines or []:
        if is_blank_line(line):
            if current:
                parts.append(current)
                current = []
            continue
        current.append(line)

    if current:
        parts.append(current)

    if not parts:
        return [[]]

    if not isinstance(max_lines_per_slide, int) or max_lines_per_slide < 1:
        return parts

    chunked: list[list[ChordProLine]] = []
    for part in parts:
        chunked.extend(
            part[index : index + max_lines_per_slide]
            for index in range(0, len(part), max_lines_per_slide)
        )
    return chunked


def slide_note_key(
    section_name: str,
    part_number: int = 1,
    occurrence_number: int = 1,
    occurrence_total: int = 1,
) -> str:
    """Return the practice_notes key for one section slide.

    Sections that appear once keep the plain section name for the first part
    and use a suffix for split parts such as ``Verse 1 (slide 2)``. Repeated
    sections use occurrence-specific keys such as ``Verse 1 (repeat 2)`` or
    ``Verse 1 (repeat 2, slide 2)``.
    """
    if occurrence_total > 1:
        if part_number <= 1:
            return f"{section_name} (repeat {occurrence_number})"
        return f"{section_name} (repeat {occurrence_number}, slide {part_number})"
    if part_number <= 1:
        return section_name
    return f"{section_name} (slide {part_number})"


def practice_notes_for_slide(
    practice_notes: dict[str, list[str]] | None,
    section_name: str,
    part_number: int = 1,
    occurrence_number: int = 1,
    occurrence_total: int = 1,
) -> list[str]:
    """Return the practice notes attached to one rendered slide.

    When a section repeats, plain section/part keys still apply to every
    repeat for compatibility. Occurrence-specific keys add notes to one slide.
    """
    if not isinstance(practice_notes, dict):
        return []

    keys: list[str] = []
    if occurrence_total > 1:
        if part_number <= 1:
            keys.append(section_name)
        else:
            keys.append(f"{section_name} (slide {part_number})")
    keys.append(
        slide_note_key(
            section_name,
            part_number,
            occurrence_number,
            occurrence_total,
        )
    )

    notes: list[str] = []
    for key in dict.fromkeys(keys):
        raw_notes = practice_notes.get(key) or []
        if not isinstance(raw_notes, list):
            continue
        notes.extend(
            str(note) for note in raw_notes if str(note).strip()
        )
    return notes


def section_slide_count(
    section: SongSection, max_lines_per_slide: int | None = None
) -> int:
    """Return how many slides a section produces after splitting."""
    return len(split_section_lines(section.lines, max_lines_per_slide))


def song_slide_count(
    song: SongYAML,
    max_lines_per_slide: int | None = None,
    *,
    lyrics_only: bool = False,
) -> int:
    """Return the total slide count, including the title slide.

    When ``lyrics_only`` is true, parts without lyric text (chord-only
    instrumental parts) do not produce a slide.
    """
    count = 1
    for section_name in song.arrangement:
        section = song.sections.get(section_name)
        if section is None:
            continue
        if lyrics_only:
            parts = split_section_lines(section.lines, max_lines_per_slide)
            count += sum(
                1
                for part in parts
                if any((line.text or "").strip() for line in part)
            )
        else:
            count += section_slide_count(section, max_lines_per_slide)
    return count
