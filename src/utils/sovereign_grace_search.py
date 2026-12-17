"""Search official Sovereign Grace Music song pages for chord charts."""

from __future__ import annotations

import io
import logging
import re
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from pdfminer.high_level import extract_pages
from pdfminer.layout import LTChar

from src.utils.chord_parser import (
    CHORD_TOKEN_RE,
    get_semitone_shift,
    is_valid_chord,
    normalize_chord_superscripts,
    transpose_chord_string,
)
from src.utils.chordpro_parser import parse_chordpro, reconstruct_scripture_markup
from src.utils.song_matching import (
    artist_matches,
    is_generic_artist,
    normalize_title,
    query_title,
    title_matches,
    unique_section_name,
)
from src.utils.yaml_converter import infer_original_key_for_target


logger = logging.getLogger(__name__)

SITE_BASE = "https://sovereigngracemusic.com"
SEARCH_API_URL = f"{SITE_BASE}/wp-json/wp/v2/search"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
TIMEOUT_SECONDS = 15

_ROW_Y_TOLERANCE = 4.0
_TOKEN_GAP = 1.8
_NOTE_GLYPHS = set("œ˙‰∑ÓŒ♩♫")

_META_PATTERNS = (
    re.compile(r"\bp\.\s*\d+\s+of\s+\d+\b", re.IGNORECASE),
    re.compile(r"^(?:recorded\s+)?key\s+of\b", re.IGNORECASE),
    re.compile(r"^key\s*[:=]", re.IGNORECASE),
    re.compile(r"^capo\b", re.IGNORECASE),
    re.compile(r"^q\s*=", re.IGNORECASE),
    re.compile(r"^♩\s*=", re.IGNORECASE),
    re.compile(
        r"^(?:lyrics and music|music and words|words and music|words)\s+by\b",
        re.IGNORECASE,
    ),
    re.compile(r"^arranged by\b", re.IGNORECASE),
    re.compile(r"^as performed by\b", re.IGNORECASE),
    re.compile(r"^©"),
)
_CREDIT_MARKERS = (
    "all rights reserved",
    "administrated",
    "capitolcmgpublishing",
    "integrity music",
    "sovereigngracemusic",
    "ccli",
    "(bmi)",
    "(ascap)",
    "www.",
)
_CREDIT_PATTERNS = (
    re.compile(
        r"^sovereign grace music(?:$|[,.]|\s+(?:is|all rights|©))",
        re.IGNORECASE,
    ),
    re.compile(r"^©.*sovereign grace", re.IGNORECASE),
    re.compile(r"\bsovereign grace churches\b", re.IGNORECASE),
)

_SECTION_LABEL_RE = re.compile(
    r"^(INTRO|VERSE|PRE[-\s]?CHORUS|CHORUS|BRIDGE|TAG|TURN(?:AROUND)?|"
    r"END(?:ING)?|OUTRO|INTERLUDE|INSTRUMENTAL|VAMP|REFRAIN|SOLO)$"
)
_SECTION_NAMES = {
    "INTRO": "Intro",
    "VERSE": "Verse",
    "PRE-CHORUS": "Pre-Chorus",
    "PRECHORUS": "Pre-Chorus",
    "CHORUS": "Chorus",
    "BRIDGE": "Bridge",
    "TAG": "Tag",
    "TURN": "Turn",
    "TURNAROUND": "Turnaround",
    "END": "End",
    "ENDING": "Ending",
    "OUTRO": "Outro",
    "INTERLUDE": "Interlude",
    "INSTRUMENTAL": "Instrumental",
    "VAMP": "Vamp",
    "REFRAIN": "Refrain",
    "SOLO": "Solo",
}
_CHORD_PRO_SECTION_RE = re.compile(
    r"^(INTRO|VERSE|PRE[-\s]?CHORUS|CHORUS|BRIDGE|TAG|TURN(?:AROUND)?|"
    r"END(?:ING)?|OUTRO|INTERLUDE|INSTRUMENTAL|VAMP|REFRAIN|SOLO)"
    r"(?:\s+(\d+))?\s*:?(?:\s+(.*))?$",
    re.IGNORECASE,
)
_CCLI_RE = re.compile(
    r"CCLI(?:\s*Song)?\s*:?\s*(?:#|No\.?)?\s*(\d{4,})",
    re.IGNORECASE,
)
_ALLOWED_NON_CHORD_RE = re.compile(r"^[|:()\[\].,/0-9xX×~\-–—]+$")
_REPEAT_TOKEN_RE = re.compile(r"^(?:\d+)?x\d+|\d+x$", re.IGNORECASE)
_METADATA_LINE_RE = re.compile(
    r"^(Title|Author|Artist|Key|Tempo|Time|CCLI|Copyright)\s*:",
    re.IGNORECASE,
)


def _clean_key(value: Any) -> str | None:
    """Return a normalised chord key such as ``Bb``, or ``None``."""
    text = normalize_chord_superscripts(str(value or "")).strip()
    match = re.match(r"^([A-Ga-g][#b]?)(?![A-Za-z])", text)
    if not match:
        return None
    key = match.group(1)
    return key[0].upper() + key[1:]


def _key_from_text(text: str) -> str | None:
    match = re.search(
        r"(?:recorded\s+)?key\s+of\s+([A-G][#b♯♭]?)(?![A-Za-z])",
        text or "",
        re.IGNORECASE,
    )
    if match:
        return _clean_key(match.group(1))
    match = re.search(
        r"\bkey\s*[:=]\s*([A-G][#b♯♭]?)(?![A-Za-z])",
        text or "",
        re.IGNORECASE,
    )
    return _clean_key(match.group(1)) if match else None


def _key_from_label(label: str) -> str | None:
    text = normalize_chord_superscripts(label or "")
    match = re.search(
        r"\(([A-G][#b]?)(?:\s*[-–][^)]*)?\)",
        text,
    )
    if match:
        return _clean_key(match.group(1))
    match = re.search(r"\bkey\s*[:=]?\s*\(?([A-G][#b]?)\)?", text, re.IGNORECASE)
    return _clean_key(match.group(1)) if match else None


def _extract_ccli(text: str) -> str | None:
    match = _CCLI_RE.search(text or "")
    return match.group(1) if match else None


def _extract_pdf_rows(pdf_bytes: bytes) -> list[tuple[float, list[tuple[str, float, float]]]]:
    """Extract positioned tokens grouped into visual rows from a PDF."""
    rows: list[tuple[float, list[tuple[str, float, float]]]] = []
    for page in extract_pages(io.BytesIO(pdf_bytes)):
        chars: list[tuple[float, float, float, str]] = []

        def walk(element: Any) -> None:
            if isinstance(element, LTChar):
                text = element.get_text()
                if text and not text.isspace():
                    chars.append((element.y0, element.x0, element.x1, text))
            elif hasattr(element, "__iter__"):
                for child in element:
                    walk(child)

        walk(page)
        chars.sort(key=lambda item: -item[0])
        groups: list[list[Any]] = []
        for char in chars:
            if groups and abs(groups[-1][0] - char[0]) <= _ROW_Y_TOLERANCE:
                groups[-1][1].append(char)
            else:
                groups.append([char[0], [char]])
        for row_y, row_chars in groups:
            row_chars.sort(key=lambda item: item[1])
            tokens: list[tuple[str, float, float]] = []
            current: list[tuple[float, float, float, str]] = []
            previous_end: float | None = None
            for _y, x0, x1, text in row_chars:
                if current and previous_end is not None and x0 - previous_end > _TOKEN_GAP:
                    tokens.append(
                        (
                            "".join(item[3] for item in current),
                            current[0][1],
                            current[-1][2],
                        )
                    )
                    current = []
                current.append((_y, x0, x1, text))
                previous_end = x1
            if current:
                tokens.append(
                    (
                        "".join(item[3] for item in current),
                        current[0][1],
                        current[-1][2],
                    )
                )
            if tokens:
                rows.append((row_y, tokens))
    return rows


def _is_metadata_row(
    text: str,
    song_name: str,
    *,
    allow_title: bool = True,
) -> bool:
    stripped = text.strip()
    if not stripped:
        return True
    if allow_title and title_matches(stripped, song_name):
        return True
    lowered = stripped.lower()
    if any(marker in lowered for marker in _CREDIT_MARKERS):
        return True
    if any(pattern.search(stripped) for pattern in _CREDIT_PATTERNS):
        return True
    if any(pattern.search(stripped) for pattern in _META_PATTERNS):
        return True
    return any(char in _NOTE_GLYPHS for char in stripped)


def _split_section_label(
    tokens: list[tuple[str, float, float]],
) -> tuple[str | None, list[tuple[str, float, float]]]:
    if not tokens:
        return None, tokens
    first = tokens[0][0].strip(":").strip()
    if not first or first != first.upper():
        return None, tokens
    keyword = re.sub(r"\s+", " ", first.upper())
    match = _SECTION_LABEL_RE.fullmatch(keyword)
    if not match:
        return None, tokens
    consumed = 1
    number = None
    if consumed < len(tokens):
        maybe_number = tokens[consumed][0].strip(":")
        if re.fullmatch(r"\d{1,2}", maybe_number):
            number = maybe_number
            consumed += 1
    key_name = keyword.replace(" ", "-")
    base_name = _SECTION_NAMES.get(key_name, key_name.title())
    name = f"{base_name} {number}" if number else base_name
    return name, tokens[consumed:]


def _parse_chord_token(text: str) -> str | None:
    cleaned = normalize_chord_superscripts(text.strip("|:();,.{}[]"))
    if cleaned.upper() in {"N.C.", "NC"}:
        return None
    return cleaned if is_valid_chord(cleaned) else None


def _chord_row(
    tokens: list[tuple[str, float, float]],
) -> list[tuple[float, str]] | None:
    chords: list[tuple[float, str]] = []
    for text, x0, _x1 in tokens:
        chord = _parse_chord_token(text)
        if chord:
            chords.append((x0, chord))
            continue
        trimmed = text.strip()
        lowered = trimmed.lower()
        allowed = (
            _ALLOWED_NON_CHORD_RE.match(trimmed)
            or lowered in {"(intro)", "intro", "n.c.", "nc"}
            or bool(_REPEAT_TOKEN_RE.fullmatch(trimmed))
        )
        if not allowed:
            return None
    return chords or None


def _build_lyric_line(
    tokens: list[tuple[str, float, float]],
) -> tuple[str, list[tuple[float, int]]]:
    parts: list[str] = []
    positions: list[tuple[float, int]] = []
    length = 0
    for text, x0, _x1 in tokens:
        separator = ""
        if (
            parts
            and not parts[-1].endswith("-")
            and not text.startswith(("-", "'", ",", ".", "!", "?", ";", ":"))
        ):
            separator = " "
        if separator:
            parts.append(separator)
            length += len(separator)
        positions.append((x0, length))
        parts.append(text)
        length += len(text)
    lyric = re.sub(r"\s+", " ", "".join(parts)).strip()
    return lyric, positions


def _nearest_position(positions: list[tuple[float, int]], x0: float) -> int:
    if not positions:
        return 0
    return min(positions, key=lambda item: abs(item[0] - x0))[1]


def _transposed_chord(chord: str, semitones: int, use_flats: bool) -> str:
    if semitones:
        return transpose_chord_string(chord, semitones, use_flats)
    return chord


def _render_chord_only(
    chords: list[tuple[float, str]],
    semitones: int,
    use_flats: bool,
) -> str:
    ordered = sorted(chords, key=lambda item: item[0])
    return " ".join(
        _transposed_chord(chord, semitones, use_flats)
        for _x0, chord in ordered
    )


def _render_chord_above_lyric(
    chords: list[tuple[float, str]],
    positions: list[tuple[float, int]],
    semitones: int,
    use_flats: bool,
) -> str:
    chord_line = ""
    cursor = 0
    for x0, raw_chord in sorted(chords, key=lambda item: item[0]):
        chord = _transposed_chord(raw_chord, semitones, use_flats)
        column = _nearest_position(positions, x0)
        target = max(column, cursor + 1) if chord_line else column
        chord_line += " " * (target - cursor)
        chord_line += chord
        cursor = target + len(chord)
    return chord_line.rstrip()


def _transposition(
    original_key: str | None,
    target_key: str | None,
) -> tuple[int, bool]:
    clean_target = _clean_key(target_key) if target_key else None
    if original_key and clean_target and original_key != clean_target:
        return get_semitone_shift(original_key, clean_target), "b" in clean_target
    return 0, False


_SECTION_SPLIT_TOLERANCE = 12.0


def _chord_spans(
    tokens: list[tuple[str, float, float]],
) -> list[tuple[float, float, str]]:
    spans: list[tuple[float, float, str]] = []
    for text, x0, x1 in tokens:
        chord = _parse_chord_token(text)
        if chord:
            spans.append((x0, x1, chord))
    return spans


def _split_tokens_at(
    tokens: list[tuple[str, float, float]],
    boundary_x: float,
) -> tuple[list[tuple[str, float, float]], list[tuple[str, float, float]]]:
    left = [token for token in tokens if token[1] < boundary_x]
    right = [token for token in tokens if token[1] >= boundary_x]
    return left, right


def _rows_to_sections(
    rows: list[tuple[float, list[tuple[str, float, float]]]],
    *,
    song_name: str,
    original_key: str | None,
    target_key: str | None,
) -> list[tuple[str, list[str]]]:
    semitones, use_flats = _transposition(original_key, target_key)

    sections: list[tuple[str, list[str]]] = []
    used_names: set[str] = set()
    current_name = ""
    current_lines: list[str] = []
    pending_chords: list[tuple[float, str]] | None = None
    pending_section: tuple[str, float] | None = None
    pending_split: tuple[
        list[tuple[float, str]],
        list[tuple[float, str]],
        float,
    ] | None = None
    pending_lyric_prefix: tuple[list[str], str] | None = None

    def flush_section() -> None:
        nonlocal current_name, current_lines
        if current_lines:
            name = unique_section_name(current_name or "Verse", used_names)
            sections.append((name, current_lines))
        current_name = ""
        current_lines = []

    def set_section(name: str) -> None:
        nonlocal current_name, pending_lyric_prefix
        if name and name != current_name:
            flush_section()
            current_name = name
            pending_lyric_prefix = None

    def resolve_section_name(name: str) -> str:
        if name != "Verse":
            return name
        counter = 1
        while (
            f"Verse {counter}" in used_names
            or current_name == f"Verse {counter}"
        ):
            counter += 1
        return f"Verse {counter}"

    def flush_pending_chords() -> None:
        nonlocal pending_chords
        if pending_chords:
            current_lines.append(
                _render_chord_only(pending_chords, semitones, use_flats)
            )
            pending_chords = None

    def reset_pending_section() -> None:
        nonlocal pending_section, pending_split
        pending_section = None
        pending_split = None

    def trailing_hyphenated_syllable() -> str | None:
        if not current_lines:
            return None
        line = current_lines[-1].rstrip()
        if not line.endswith("-"):
            return None
        _head, _separator, token = line.rpartition(" ")
        if (
            not token
            or not re.search(r"[A-Za-z]", token)
            or _parse_chord_token(token)
        ):
            return None
        return token

    def apply_pending_prefix(
        lyric: str,
        positions: list[tuple[float, int]],
    ) -> tuple[str, list[tuple[float, int]]]:
        nonlocal pending_lyric_prefix
        pending = pending_lyric_prefix
        if not pending:
            return lyric, positions
        pending_lyric_prefix = None
        previous_lines, prefix = pending
        if not lyric or not lyric[0].islower():
            return lyric, positions
        if previous_lines:
            line = previous_lines[-1].rstrip()
            if line.endswith(prefix):
                head = line[: -len(prefix)].rstrip()
                if head:
                    previous_lines[-1] = head
                else:
                    previous_lines.pop()
        shifted = [
            (x0, position + len(prefix))
            for x0, position in positions
        ]
        return f"{prefix}{lyric}", shifted

    def append_lyric_with_chords(
        lyric_tokens: list[tuple[str, float, float]],
        chords: list[tuple[float, str]] | None,
    ) -> bool:
        lyric, positions = _build_lyric_line(lyric_tokens)
        if not re.search(r"[A-Za-z]{2,}", lyric):
            return False
        lyric, positions = apply_pending_prefix(lyric, positions)
        if chords:
            current_lines.append(
                _render_chord_above_lyric(
                    chords,
                    positions,
                    semitones,
                    use_flats,
                )
            )
        current_lines.append(lyric)
        return True

    for _row_y, tokens in rows:
        row_text = " ".join(token[0] for token in tokens)
        allow_title = not current_name and not sections
        if _is_metadata_row(row_text, song_name, allow_title=allow_title):
            continue
        section_name, body = _split_section_label(tokens)
        body_chords = _chord_row(body) if body else None

        if section_name:
            section_name = resolve_section_name(section_name)
            if pending_chords and (not body or body_chords is not None):
                flush_pending_chords()
            if not body:
                pending_section = (section_name, tokens[0][1])
                pending_split = None
                continue

            previous_lines = current_lines
            prefix = None
            if body_chords is None and section_name != current_name:
                preview, _preview_positions = _build_lyric_line(body)
                if preview and preview[0].islower():
                    prefix = trailing_hyphenated_syllable()
            set_section(section_name)
            reset_pending_section()
            if prefix:
                pending_lyric_prefix = (previous_lines, prefix)
            if body_chords is not None:
                current_lines.append(
                    _render_chord_only(body_chords, semitones, use_flats)
                )
                continue
            if append_lyric_with_chords(body, pending_chords):
                pending_chords = None
            continue

        if pending_section:
            label_name, label_x = pending_section
            if body_chords is not None:
                spans = _chord_spans(tokens)
                threshold = label_x - _SECTION_SPLIT_TOLERANCE
                left_spans = [span for span in spans if span[0] < threshold]
                right_spans = [span for span in spans if span[0] >= threshold]
                if left_spans and right_spans:
                    pending_split = (
                        [(x0, chord) for x0, _x1, chord in left_spans],
                        [(x0, chord) for x0, _x1, chord in right_spans],
                        (left_spans[-1][1] + right_spans[0][0]) / 2.0,
                    )
                    continue
                if not left_spans:
                    previous_lines = current_lines
                    prefix = None
                    if label_name != current_name:
                        prefix = trailing_hyphenated_syllable()
                    set_section(label_name)
                    reset_pending_section()
                    if prefix:
                        pending_lyric_prefix = (previous_lines, prefix)
                    pending_chords = body_chords
                    continue
                pending_split = (
                    [(x0, chord) for x0, _x1, chord in left_spans],
                    [],
                    label_x,
                )
                continue

            lyric_preview, _positions = _build_lyric_line(tokens)
            if not re.search(r"[A-Za-z]{2,}", lyric_preview):
                continue
            if pending_split:
                left_chords, right_chords, boundary = pending_split
            else:
                left_chords, right_chords, boundary = None, None, label_x
            left_tokens, right_tokens = _split_tokens_at(tokens, boundary)
            if left_tokens and right_tokens:
                if pending_chords:
                    flush_pending_chords()
                append_lyric_with_chords(left_tokens, left_chords)
                set_section(label_name)
                reset_pending_section()
                append_lyric_with_chords(right_tokens, right_chords)
                continue
            if right_tokens:
                if pending_chords:
                    flush_pending_chords()
                if left_chords:
                    current_lines.append(
                        _render_chord_only(
                            left_chords, semitones, use_flats
                        )
                    )
                set_section(label_name)
                reset_pending_section()
                append_lyric_with_chords(right_tokens, right_chords)
                continue
            append_lyric_with_chords(left_tokens, left_chords)
            pending_split = None
            continue

        if not body:
            continue
        if body_chords is not None:
            if pending_chords:
                flush_pending_chords()
            pending_chords = body_chords
            continue
        if append_lyric_with_chords(body, pending_chords):
            pending_chords = None

    if pending_chords:
        current_lines.append(
            _render_chord_only(pending_chords, semitones, use_flats)
        )
    flush_section()
    return sections


def _sections_to_content(sections: list[tuple[str, list[str]]]) -> str:
    return "\n\n".join(
        f"{name}\n" + "\n".join(lines) for name, lines in sections if lines
    )


def _build_sgm_result(
    *,
    song_name: str,
    title: str,
    artist: str,
    content: str,
    source_url: str,
    original_key: str | None,
    license_number: str | None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "title": title or song_name,
        "search_name": song_name,
        "artist": artist.strip() or "Sovereign Grace Music",
        "content": content,
        "source_url": source_url,
        "original_key": original_key,
        "source_name": "Sovereign Grace Music",
    }
    if license_number:
        result["license_number"] = license_number
    return result


def parse_sgm_pdf_chart(
    pdf_bytes: bytes,
    *,
    song_name: str,
    title: str = "",
    artist: str = "",
    target_key: str | None = None,
    source_url: str = "",
    key_hint: str | None = None,
) -> dict[str, Any] | None:
    """Parse an official Sovereign Grace Music chart PDF."""
    rows = _extract_pdf_rows(pdf_bytes)
    if not rows:
        return None
    raw_text = " ".join(token[0] for _y, tokens in rows for token in tokens)
    original_key = _key_from_text(raw_text) or _clean_key(key_hint)
    sections = _rows_to_sections(
        rows,
        song_name=song_name,
        original_key=original_key,
        target_key=target_key,
    )
    content = _sections_to_content(sections)
    if not content.strip():
        return None
    original_key, content = infer_original_key_for_target(
        content, original_key, target_key
    )
    return _build_sgm_result(
        song_name=song_name,
        title=title,
        artist=artist,
        content=content,
        source_url=source_url,
        original_key=original_key,
        license_number=_extract_ccli(raw_text),
    )


def _chordpro_section_name(line: str) -> tuple[str | None, str]:
    stripped = line.strip()
    if not stripped:
        return None, ""
    match = _CHORD_PRO_SECTION_RE.fullmatch(stripped)
    if match and match.group(3) is None:
        keyword = match.group(1).upper()
        key_name = keyword.replace(" ", "-")
        base_name = _SECTION_NAMES.get(key_name, keyword.title())
        number = match.group(2)
        name = f"{base_name} {number}" if number else base_name
        return name, ""
    if stripped == stripped.upper():
        match = _CHORD_PRO_SECTION_RE.fullmatch(stripped)
        if match:
            keyword = match.group(1).upper()
            key_name = keyword.replace(" ", "-")
            base_name = _SECTION_NAMES.get(key_name, keyword.title())
            number = match.group(2)
            name = f"{base_name} {number}" if number else base_name
            return name, (match.group(3) or "").strip()
    return None, stripped


def _append_chordpro_remainder(
    remainder: str,
    current_lines: list[str],
    semitones: int,
    use_flats: bool,
) -> None:
    chords = [
        match.group(0)
        for match in CHORD_TOKEN_RE.finditer(
            normalize_chord_superscripts(remainder)
        )
        if is_valid_chord(match.group(0))
    ]
    if chords:
        current_lines.append(
            " ".join(
                _transposed_chord(chord, semitones, use_flats)
                for chord in chords
            )
        )


def parse_sgm_chordpro(
    chordpro_text: str,
    *,
    song_name: str,
    title: str = "",
    artist: str = "",
    target_key: str | None = None,
    source_url: str = "",
    key_hint: str | None = None,
) -> dict[str, Any] | None:
    """Parse an official Sovereign Grace Music ChordPro text chart."""
    text = str(chordpro_text or "").replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        return None
    original_key = _key_from_text(text) or _clean_key(key_hint)
    semitones, use_flats = _transposition(original_key, target_key)

    sections: list[tuple[str, list[str]]] = []
    used_names: set[str] = set()
    current_name = ""
    current_lines: list[str] = []

    def flush_section() -> None:
        nonlocal current_name, current_lines
        if current_lines:
            name = unique_section_name(current_name or "Verse", used_names)
            sections.append((name, current_lines))
        current_name = ""
        current_lines = []

    def set_section(name: str) -> None:
        nonlocal current_name
        if name and name != current_name:
            flush_section()
            current_name = name

    for raw_line in text.split("\n"):
        line = raw_line.strip()
        if not line:
            continue
        directive = re.fullmatch(
            r"\{\s*([A-Za-z_]+)\s*(?::\s*(.*?))?\s*\}", line
        )
        if directive:
            name = directive.group(1).lower()
            value = (directive.group(2) or "").strip()
            if name in {"comment", "c", "section"} and value:
                section_name, remainder = _chordpro_section_name(value)
                if section_name:
                    set_section(section_name)
                    if remainder:
                        _append_chordpro_remainder(
                            remainder, current_lines, semitones, use_flats
                        )
            elif name.startswith("start_of_"):
                section_key = (
                    name[len("start_of_") :]
                    .replace("_", " ")
                    .upper()
                    .replace(" ", "-")
                )
                if section_key in _SECTION_NAMES:
                    set_section(_SECTION_NAMES[section_key])
            continue
        if _METADATA_LINE_RE.match(line) or title_matches(line, song_name):
            continue
        lowered = line.lower()
        if any(marker in lowered for marker in _CREDIT_MARKERS):
            continue
        if any(pattern.search(line) for pattern in _CREDIT_PATTERNS):
            continue

        section_name, remainder = _chordpro_section_name(line)
        if section_name:
            set_section(section_name)
            if remainder:
                _append_chordpro_remainder(
                    remainder, current_lines, semitones, use_flats
                )
            continue

        if "[" not in line:
            if re.search(r"[A-Za-z]{2,}", line):
                current_lines.append(re.sub(r"\s+", " ", line))
            continue

        parsed = parse_chordpro(line)
        raw_text_line = parsed.text
        leading = len(raw_text_line) - len(raw_text_line.lstrip(" "))
        lyric = raw_text_line.strip()
        lyric_markup = reconstruct_scripture_markup(
            raw_text_line, parsed.scriptures
        ).strip()
        chords: list[tuple[int, str]] = []
        for chord_position in parsed.chords:
            parts = [
                part
                for part in re.split(r"[\s|]+", chord_position.chord)
                if part and is_valid_chord(part)
            ]
            if not parts:
                parts = [chord_position.chord] if is_valid_chord(chord_position.chord) else []
            base_position = max(chord_position.position - leading, 0)
            for offset, part in enumerate(parts):
                chords.append((base_position + offset, part))
        if chords:
            chord_line = ""
            cursor = 0
            for position, chord in sorted(chords, key=lambda item: item[0]):
                transposed = _transposed_chord(chord, semitones, use_flats)
                target = max(position, cursor + 1) if chord_line else position
                chord_line += " " * (target - cursor)
                chord_line += transposed
                cursor = target + len(transposed)
            current_lines.append(chord_line.rstrip())
        if lyric:
            current_lines.append(lyric_markup)

    flush_section()
    content = _sections_to_content(sections)
    if not content.strip():
        return None
    original_key, content = infer_original_key_for_target(
        content, original_key, target_key
    )
    return _build_sgm_result(
        song_name=song_name,
        title=title,
        artist=artist,
        content=content,
        source_url=source_url,
        original_key=original_key,
        license_number=_extract_ccli(text),
    )


def _pick_song_candidate(payload: Any, song_name: str) -> dict[str, str] | None:
    if not isinstance(payload, list):
        return None
    candidates: list[tuple[int, int, dict[str, str]]] = []
    for order, item in enumerate(payload):
        if not isinstance(item, dict) or item.get("subtype") != "song":
            continue
        title = " ".join(str(item.get("title") or "").split())
        url = str(item.get("url") or "").strip()
        if not title or not url:
            continue
        if not title_matches(title, song_name):
            continue
        exact_rank = int(normalize_title(title) != normalize_title(song_name))
        candidates.append((exact_rank, order, {"title": title, "url": url}))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1]))
    return candidates[0][2]


def _chart_candidates(soup: BeautifulSoup) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    order = 0
    for anchor in soup.find_all("a", href=True):
        href = urljoin(SITE_BASE, anchor["href"]).split("?")[0]
        label = " ".join(anchor.get_text(" ", strip=True).split())
        if not label or href in seen_urls:
            continue
        lowered = label.lower()
        href_lower = href.lower()
        if "lyrics" in lowered:
            continue
        if (
            "chordpro" in lowered
            or href_lower.endswith((".cho", ".chordpro"))
            or ("chordpro" in href_lower and href_lower.endswith(".txt"))
        ):
            kind = "chordpro"
            priority = 0
        elif href_lower.endswith(".pdf") and "guitar" in lowered:
            kind = "guitar"
            priority = 1
        elif href_lower.endswith(".pdf") and "lead sheet" in lowered:
            kind = "lead"
            priority = 2
        elif href_lower.endswith(".pdf") and (
            "piano" in lowered or "score" in lowered
        ):
            kind = "score"
            priority = 3
        else:
            continue
        seen_urls.add(href)
        candidates.append(
            {
                "url": href,
                "label": label,
                "kind": kind,
                "priority": priority,
                "order": order,
                "key_hint": _key_from_label(label),
            }
        )
        order += 1
    candidates.sort(key=lambda item: (item["priority"], item["order"]))
    return candidates


def _page_title(soup: BeautifulSoup) -> str:
    heading = soup.find("h1")
    if heading:
        title = " ".join(heading.get_text(" ", strip=True).split())
        if title:
            return title
    if soup.title:
        title = soup.title.get_text(" ", strip=True)
        return re.split(r"\s*[|–—]\s*", title)[0].strip()
    return ""


def search_sovereign_grace(
    song_name: str,
    artist: str = "",
    target_key: str | None = None,
) -> dict[str, Any] | None:
    """Search official Sovereign Grace Music charts for one exact song match."""
    try:
        if (
            artist
            and not is_generic_artist(artist)
            and not artist_matches(artist, "Sovereign Grace Music")
        ):
            return None

        search_response = requests.get(
            SEARCH_API_URL,
            params={"search": query_title(song_name), "per_page": 10},
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
        )
        search_response.raise_for_status()
        candidate = _pick_song_candidate(search_response.json(), song_name)
        if not candidate:
            return None

        page_response = requests.get(
            candidate["url"],
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
        )
        page_response.raise_for_status()
        page_html = getattr(page_response, "text", "")
        soup = BeautifulSoup(page_html, "html.parser")
        page_title = _page_title(soup)
        if page_title and not title_matches(page_title, song_name):
            logger.warning(
                "Sovereign Grace Music page %s does not match title %s",
                candidate["url"],
                song_name,
            )
            return None

        charts = _chart_candidates(soup)
        if not charts:
            return None
        page_ccli = _extract_ccli(soup.get_text(" ", strip=True))

        for chart in charts[:6]:
            try:
                chart_response = requests.get(
                    chart["url"],
                    headers={"User-Agent": USER_AGENT},
                    timeout=TIMEOUT_SECONDS,
                )
                chart_response.raise_for_status()
            except requests.RequestException as exc:
                logger.info(
                    "Sovereign Grace Music chart download failed for %s: %s",
                    chart["url"],
                    exc,
                )
                continue

            if chart["kind"] == "chordpro":
                chart_text = getattr(chart_response, "text", "")
                if not chart_text:
                    content = getattr(chart_response, "content", b"") or b""
                    chart_text = content.decode("utf-8", errors="ignore")
                result = parse_sgm_chordpro(
                    chart_text,
                    song_name=song_name,
                    title=candidate["title"],
                    artist=artist,
                    target_key=target_key,
                    source_url=candidate["url"],
                    key_hint=chart["key_hint"],
                )
            else:
                pdf_bytes = getattr(chart_response, "content", None)
                if pdf_bytes is None:
                    chart_text = getattr(chart_response, "text", "")
                    pdf_bytes = (
                        chart_text.encode("latin-1", errors="ignore")
                        if isinstance(chart_text, str)
                        else b""
                    )
                result = parse_sgm_pdf_chart(
                    pdf_bytes,
                    song_name=song_name,
                    title=candidate["title"],
                    artist=artist,
                    target_key=target_key,
                    source_url=candidate["url"],
                    key_hint=chart["key_hint"],
                )
            if result:
                if page_ccli and not result.get("license_number"):
                    result["license_number"] = page_ccli
                result["source_url"] = candidate["url"]
                return result
        return None
    except requests.RequestException as exc:
        logger.info("Sovereign Grace Music search failed for %r: %s", song_name, exc)
        return None
    except Exception as exc:  # noqa: BLE001 - keep source failures as None
        logger.error("Error parsing Sovereign Grace Music song data: %s", exc)
        return None
