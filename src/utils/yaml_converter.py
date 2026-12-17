"""Convert current search results into structured song YAML models."""

import re

from src.utils.chord_parser import (
    CHORD_BRACKET_RE,
    CHORD_TOKEN_RE,
    get_semitone_shift,
    transpose_chord_line_string,
    transpose_chord_string,
)
from src.utils.chordpro_parser import ChordPosition, ChordProLine, parse_scripture_text
from src.utils.yaml_models import SongSection, SongYAML



def infer_section_type(section_name: str) -> str:
    """Infer the schema-supported section type from a display section name."""
    normalized = section_name.strip().lower().rstrip(".")

    if normalized.startswith("verse"):
        return "verse"
    if normalized.startswith("pre-chorus") or normalized.startswith("chorus"):
        return "chorus"
    if normalized.startswith("bridge"):
        return "bridge"
    if normalized.startswith("intro"):
        return "intro"
    if normalized.startswith("outro"):
        return "outro"
    if normalized.startswith("interlude"):
        return "interlude"
    if normalized.startswith(("instrumental", "tag")):
        return "instrumental"

    return "verse"


def _extract_chord_positions(chord_line: str) -> list[ChordPosition]:
    """Return chord tokens from an aligned chord line with their start columns."""
    chords: list[ChordPosition] = []

    for token_match in re.finditer(r"\S+", chord_line.rstrip()):
        token = token_match.group(0)
        chord_match = CHORD_TOKEN_RE.fullmatch(token.strip("|"))
        if chord_match:
            token_offset = token.find(chord_match.group(0))
            chords.append(
                ChordPosition(
                    chord=chord_match.group(0),
                    position=token_match.start() + max(token_offset, 0),
                )
            )

    return chords


def _looks_like_chord_line(line: str) -> bool:
    """Return whether a row looks like aligned chord notation."""
    stripped_line = line.strip()
    if not stripped_line:
        return False

    tokens = re.findall(r"\S+", stripped_line)
    return bool(tokens) and all(CHORD_TOKEN_RE.fullmatch(token.strip("|")) for token in tokens)


def combine_chord_and_lyric_lines(chord_line: str, lyric_line: str) -> ChordProLine:
    """Combine aligned chord and lyric rows into positioned ChordPro data."""
    text, scriptures = parse_scripture_text(lyric_line.rstrip())
    return ChordProLine(
        text=text,
        chords=_extract_chord_positions(chord_line),
        scriptures=scriptures,
    )


def _chord_only_line(chord_line: str) -> ChordProLine:
    """Represent an instrumental chord row against a spacing-only text row."""
    stripped_line = chord_line.rstrip()
    return ChordProLine(
        text=" " * len(stripped_line),
        chords=_extract_chord_positions(stripped_line),
    )


def parse_sections_from_content(content: str) -> dict[str, SongSection]:
    """Parse blank-line-separated current search content into song sections."""
    sections: dict[str, SongSection] = {}

    for section_block in re.split(r"\n\s*\n", content or ""):
        lines = [line.rstrip() for line in section_block.splitlines() if line.strip()]
        if not lines:
            continue

        section_name = lines[0].strip()
        body_lines = lines[1:]
        section_type = infer_section_type(section_name)
        parsed_lines: list[ChordProLine] = []

        index = 0
        while index < len(body_lines):
            current_line = body_lines[index]
            next_line = body_lines[index + 1] if index + 1 < len(body_lines) else ""

            if _looks_like_chord_line(current_line) and next_line and not _looks_like_chord_line(next_line):
                parsed_lines.append(combine_chord_and_lyric_lines(current_line, next_line))
                index += 2
            elif _looks_like_chord_line(current_line):
                parsed_lines.append(_chord_only_line(current_line))
                index += 1
            else:
                text, scriptures = parse_scripture_text(current_line.rstrip())
                parsed_lines.append(
                    ChordProLine(text=text, chords=[], scriptures=scriptures)
                )
                index += 1

        sections[section_name] = SongSection(
            name=section_name,
            type=section_type,
            lines=parsed_lines,
        )

    return sections


def is_unknown_key(value: str | None) -> bool:
    """Return whether a key value is missing or a placeholder."""
    text = str(value or "").strip()
    return not text or text.lower() in {"unknown", "none"}


def guess_key_from_sections(
    sections: dict[str, SongSection],
    arrangement: list[str] | None = None,
) -> str | None:
    """Guess the key from the first chord root in song order."""
    ordered_sections: list[SongSection] = []
    seen: set[str] = set()
    for name in arrangement or []:
        section = sections.get(name)
        if section is not None and name not in seen:
            ordered_sections.append(section)
            seen.add(name)
    for name, section in sections.items():
        if name not in seen:
            ordered_sections.append(section)
            seen.add(name)
    for section in ordered_sections:
        for line in section.lines:
            for chord_pos in sorted(line.chords, key=lambda item: item.position):
                chord = str(chord_pos.chord or "").strip()
                if not chord or not CHORD_TOKEN_RE.fullmatch(chord):
                    continue
                root_match = re.match(r"^([A-G](?:#|b)?)", chord)
                if root_match:
                    return root_match.group(1)
    return None


def _is_chord_only_row(line: str) -> bool:
    """Return whether a line is a row of chord symbols and bars."""
    tokens = re.findall(r"\S+", str(line or "").strip())
    if not tokens:
        return False
    has_chord = False
    for token in tokens:
        cleaned = token.strip("|.,;:()[]{}")
        if not cleaned or cleaned.upper() in {"NC", "N.C."}:
            continue
        if re.fullmatch(r"(?:\d+)?[xX×]\d*", cleaned):
            continue
        if CHORD_TOKEN_RE.fullmatch(cleaned):
            has_chord = True
            continue
        return False
    return has_chord


def guess_key_from_content(content: str | None) -> str | None:
    """Guess a key from the first chord in sectioned chart content."""
    for raw_line in str(content or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        for bracket_chord in CHORD_BRACKET_RE.findall(line):
            if CHORD_TOKEN_RE.fullmatch(bracket_chord):
                root = re.match(r"^([A-G](?:#|b)?)", bracket_chord)
                if root:
                    return root.group(1)
        if not _is_chord_only_row(line):
            continue
        for token in re.findall(r"\S+", line):
            cleaned = token.strip("|.,;:()[]{}")
            if CHORD_TOKEN_RE.fullmatch(cleaned):
                root = re.match(r"^([A-G](?:#|b)?)", cleaned)
                if root:
                    return root.group(1)
    return None


def transpose_content(content: str, from_key: str | None, to_key: str | None) -> str:
    """Transpose chord rows in sectioned content while preserving layout."""
    if not from_key or not to_key or from_key == to_key:
        return content
    semitones = get_semitone_shift(from_key, to_key)
    if semitones == 0:
        return content
    use_flats = "b" in to_key
    lines = str(content or "").split("\n")
    return "\n".join(
        transpose_chord_line_string(line, semitones, use_flats)
        if _is_chord_only_row(line)
        else line
        for line in lines
    )


def transpose_content_to_target(content: str, target_key: str | None) -> str:
    """Infer the chart key from its first chord and transpose to target key."""
    if is_unknown_key(target_key):
        return content
    source_key = guess_key_from_content(content)
    if not source_key:
        return content
    return transpose_content(content, source_key, target_key)


def infer_original_key_for_target(
    content: str,
    original_key: str | None,
    target_key: str | None,
) -> tuple[str | None, str]:
    """Infer a missing source key when a target key is requested, then transpose."""
    if not is_unknown_key(original_key) or is_unknown_key(target_key):
        return original_key, content
    inferred_key = guess_key_from_content(content)
    if not inferred_key:
        return original_key, content
    return inferred_key, transpose_content(content, inferred_key, target_key)


def transpose_chordpro_lines(
    lines: list[ChordProLine],
    from_key: str | None,
    to_key: str | None,
) -> list[ChordProLine]:
    """Transpose chords in parsed lines while preserving text and positions."""
    if not from_key or not to_key or from_key == to_key:
        return lines

    semitones = get_semitone_shift(from_key, to_key)
    if semitones == 0:
        return lines

    use_flats = "b" in to_key
    return [
        ChordProLine(
            text=line.text,
            chords=[
                ChordPosition(
                    chord=transpose_chord_string(chord_pos.chord, semitones, use_flats),
                    position=chord_pos.position,
                )
                for chord_pos in line.chords
            ],
            scriptures=list(line.scriptures),
        )
        for line in lines
    ]


def compute_capo(display_key: str | None, target_key: str | None) -> str | None:
    """Return the capo fret between the displayed key and target key."""
    source = str(display_key or "").strip()
    target = str(target_key or "").strip()
    key_pattern = r"^[A-G][b#]?$"
    if not re.fullmatch(key_pattern, source) or not re.fullmatch(key_pattern, target):
        return None
    semitones = get_semitone_shift(source, target)
    if semitones == 0:
        return None
    return str(semitones)


def capitalize_words(text: str) -> str:
    """Capitalize the first letter of each whitespace-separated word."""
    return re.sub(
        r"(^|\s)([^\W\d_])",
        lambda match: match.group(1) + match.group(2).upper(),
        text or "",
    )


def convert_to_yaml(song_data: dict, target_key: str | None = None) -> SongYAML:
    """Convert a current search result dictionary into structured YAML data."""
    sections = parse_sections_from_content(song_data.get("content", ""))

    original_key = str(song_data.get("original_key") or "").strip() or "unknown"
    content = song_data.get("content", "")
    content_key = song_data.get("key") or song_data.get("target_key") or original_key
    resolved_target_key = target_key or song_data.get("key") or original_key
    if is_unknown_key(content_key) and not is_unknown_key(resolved_target_key):
        content_key = guess_key_from_content(content) or content_key
    explicit_display_key = str(
        song_data.get("display_key") or song_data.get("key") or ""
    ).strip()
    has_explicit_display_key = not is_unknown_key(explicit_display_key)
    if has_explicit_display_key:
        # Search results already contain chords in the Display Key. Keep
        # those chords and let the capo bridge to the Target Key.
        display_key = explicit_display_key
    elif not is_unknown_key(resolved_target_key):
        display_key = resolved_target_key
    else:
        display_key = guess_key_from_content(content) or "unknown"

    if not has_explicit_display_key and content_key != resolved_target_key:
        for section in sections.values():
            section.lines = transpose_chordpro_lines(
                section.lines,
                from_key=content_key,
                to_key=resolved_target_key,
            )

    title = capitalize_words(
        (song_data.get("search_name") or song_data.get("title") or "Unknown Title").strip()
    )
    artist = (song_data.get("artist") or "").strip()
    source_url = (song_data.get("source_url") or "").strip()
    explicit_capo = str(song_data.get("capo") or "").strip()
    capo = explicit_capo or compute_capo(display_key, resolved_target_key)

    return SongYAML(
        title=title,
        authors=[artist] if artist else ["Unknown"],
        original_key=original_key,
        display_key=display_key,
        target_key=resolved_target_key,
        capo=capo,
        sections=sections,
        arrangement=list(sections),
        source_urls=[source_url] if source_url else [],
    )
