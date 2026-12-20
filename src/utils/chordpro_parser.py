"""ChordPro parser for band-deck slide generation.

Parses ChordPro notation (e.g., "[G]Morning [D/F#]light") into structured data
with chord symbols and their positions relative to lyric text. Text wrapped in
double curly brackets, such as "We {{sing}} with joy", is stored as a styled
highlight range.
"""

import html
import logging
import re
from dataclasses import dataclass, field
from enum import Enum

from src.utils.chord_parser import (
    format_chord_html,
    normalize_chord_superscripts,
)

logger = logging.getLogger(__name__)


class TokenType(Enum):
    """Token types for ChordPro parsing."""

    TEXT = "text"
    CHORD = "chord"
    SCRIPTURE = "scripture"


@dataclass
class Token:
    """A single token from ChordPro parsing."""

    type: TokenType
    value: str


@dataclass
class ChordPosition:
    """A chord symbol and its character position in the lyric text."""

    chord: str
    position: int


@dataclass
class ScriptureSpan:
    """A styled highlight range in the visible lyric text."""

    start: int
    end: int


@dataclass
class ChordProLine:
    """Parsed ChordPro line with lyrics, chords, and highlight spans."""

    text: str
    chords: list[ChordPosition]
    scriptures: list[ScriptureSpan] = field(default_factory=list)

    def to_chordpro_text(self) -> str:
        """Return this line as ChordPro bracket notation."""
        return reconstruct_brackets(self)


_COMBINED_TOKEN_RE = re.compile(r"\{\{(.+?)\}\}|\[([^\]]+)\]")
_CHORD_TOKEN_RE = re.compile(r"\[([^\]]+)\]")
_SCRIPTURE_TOKEN_RE = re.compile(r"\{\{(.+?)\}\}")


def tokenize_chordpro(raw_line: str) -> list[Token]:
    """Split ChordPro line into chord, highlight, and text tokens.

    Parses notation like "[G]We {{sing}} with [C]joy" into a sequence of
    Text, Chord, and Highlight tokens. Highlight tokens use
    ``TokenType.SCRIPTURE``. Highlight token values contain the text inside
    the double curly brackets.

    Args:
        raw_line: ChordPro-formatted string with chords in brackets and
            highlighted lyric text in double curly brackets.

    Returns:
        List of Token objects (Text, Chord, or highlight tokens).

    Example:
        >>> tokenize_chordpro("Who [Bm]else commands")
        [Token(TEXT, "Who "), Token(CHORD, "Bm"), Token(TEXT, "else commands")]
    """
    return _tokenize(raw_line, include_scripture=True)


def _tokenize(raw_line: str, *, include_scripture: bool) -> list[Token]:
    tokens: list[Token] = []
    pattern = _COMBINED_TOKEN_RE if include_scripture else _CHORD_TOKEN_RE
    last_pos = 0

    for match in pattern.finditer(raw_line):
        if match.start() > last_pos:
            tokens.append(Token(TokenType.TEXT, raw_line[last_pos : match.start()]))

        if include_scripture and match.group(1) is not None:
            tokens.append(Token(TokenType.SCRIPTURE, match.group(1)))
        else:
            chord_raw = match.group(2) if include_scripture else match.group(1)
            # Normalise Unicode chord text (``F\\u266fm7`` -> ``F#m7``) so
            # downstream validation, transposition, and rendering use ASCII.
            chord_inner = normalize_chord_superscripts(chord_raw)
            tokens.append(Token(TokenType.CHORD, chord_inner))
        last_pos = match.end()

    if last_pos < len(raw_line):
        tokens.append(Token(TokenType.TEXT, raw_line[last_pos:]))

    return tokens


def calculate_positions(tokens: list[Token]) -> ChordProLine:
    """Calculate character positions for chords and highlight spans.

    Converts tokens into a ChordProLine with plain visible text, positioned
    chords, and styled highlight ranges. Chords inside a highlight span keep
    their positions relative to the visible text.

    Args:
        tokens: List of Token objects from tokenize_chordpro().

    Returns:
        ChordProLine with text, positioned chords, and highlight spans.

    Example:
        >>> tokens = [Token(TEXT, "Who "), Token(CHORD, "Bm"), Token(TEXT, "else")]
        >>> calculate_positions(tokens)
        ChordProLine(text="Who else", chords=[ChordPosition(chord="Bm", position=4)])
    """
    text_parts: list[str] = []
    chords: list[ChordPosition] = []
    scriptures: list[ScriptureSpan] = []
    current_pos = 0

    for token in tokens:
        if token.type == TokenType.TEXT:
            text_parts.append(token.value)
            current_pos += len(token.value)
        elif token.type == TokenType.CHORD:
            chords.append(ChordPosition(chord=token.value, position=current_pos))
        elif token.type == TokenType.SCRIPTURE:
            span_start = current_pos
            inner = calculate_positions(_tokenize(token.value, include_scripture=False))
            for chord_pos in inner.chords:
                chords.append(
                    ChordPosition(
                        chord=chord_pos.chord,
                        position=current_pos + chord_pos.position,
                    )
                )
            if inner.text:
                text_parts.append(inner.text)
                current_pos += len(inner.text)
                scriptures.append(ScriptureSpan(start=span_start, end=current_pos))

    return ChordProLine(
        text="".join(text_parts),
        chords=chords,
        scriptures=scriptures,
    )


def parse_chordpro(raw_line: str) -> ChordProLine:
    """Parse ChordPro notation into structured data (main entry point).

    Converts ChordPro notation like "[G]We {{sing}} with [C]joy" into a
    ChordProLine with plain text, positioned chord symbols, and highlight
    ranges.

    Args:
        raw_line: ChordPro-formatted string with chords in brackets and
            highlighted lyric text in double curly brackets.

    Returns:
        ChordProLine with text, positioned chords, and highlight spans.

    Example:
        >>> parse_chordpro("[G]We {{sing}} with [C]joy")
        ChordProLine(
            text="We sing with joy",
            chords=[
                ChordPosition(chord="G", position=0),
                ChordPosition(chord="C", position=13),
            ],
            scriptures=[ScriptureSpan(start=3, end=7)]
        )
    """
    logger.debug(f"Parsing ChordPro line: {raw_line}")

    tokens = tokenize_chordpro(raw_line)
    result = calculate_positions(tokens)

    logger.debug(
        "Parsed text: '%s', chords: %s, scriptures: %s",
        result.text,
        result.chords,
        result.scriptures,
    )

    return result


def parse_scripture_text(raw_text: str) -> tuple[str, list[ScriptureSpan]]:
    """Strip ``{{...}}`` markers from plain lyric text and return its spans.

    Used for sectioned chart content where chords are stored on a separate
    aligned row and lyric lines do not contain inline chord brackets.
    """
    if not raw_text or "{{" not in raw_text:
        return raw_text or "", []

    parts: list[str] = []
    spans: list[ScriptureSpan] = []
    last_pos = 0
    visible_pos = 0

    for match in _SCRIPTURE_TOKEN_RE.finditer(raw_text):
        if match.start() > last_pos:
            chunk = raw_text[last_pos : match.start()]
            parts.append(chunk)
            visible_pos += len(chunk)
        inner = match.group(1)
        spans.append(ScriptureSpan(start=visible_pos, end=visible_pos + len(inner)))
        parts.append(inner)
        visible_pos += len(inner)
        last_pos = match.end()

    if last_pos < len(raw_text):
        parts.append(raw_text[last_pos:])

    return "".join(parts), spans


def _clamp_position(value: object, max_pos: int) -> int:
    """Clamp a character position to the visible text bounds."""
    try:
        position = int(value)
    except (TypeError, ValueError):
        return 0
    return max(0, min(position, max_pos))


def _clamped_span(
    span: ScriptureSpan, max_pos: int
) -> tuple[int, int] | None:
    """Return clamped ``(start, end)`` for a non-empty highlight span."""
    try:
        start = _clamp_position(span.start, max_pos)
        end = _clamp_position(span.end, max_pos)
    except AttributeError:
        return None
    if end <= start:
        return None
    return start, end


def _merged_scripture_ranges(
    text_length: int, scriptures: list[ScriptureSpan] | None
) -> list[tuple[int, int]]:
    """Clamp and merge overlapping or adjacent highlight ranges."""
    ranges: list[tuple[int, int]] = []
    for span in scriptures or []:
        clamped = _clamped_span(span, text_length)
        if clamped is not None:
            ranges.append(clamped)

    ranges.sort()
    merged: list[tuple[int, int]] = []
    for start, end in ranges:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _join_markers(
    text: str,
    events: list[tuple[int, int, int, str]],
) -> str:
    """Insert markup events into visible text in a stable canonical order."""
    if not events:
        return text

    events.sort(key=lambda item: (item[0], item[1], item[2]))
    parts: list[str] = []
    cursor = 0
    for position, _priority, _index, marker in events:
        if position > cursor:
            parts.append(text[cursor:position])
            cursor = position
        parts.append(marker)
    parts.append(text[cursor:])
    return "".join(parts)


def reconstruct_brackets(line: ChordProLine) -> str:
    """Reconstruct ChordPro notation from parsed data.

    Converts a ChordProLine back into ChordPro format with ``[Chord]``
    brackets and ``{{highlight}}`` markers. This enables round-trip
    conversion: parse → reconstruct → parse.

    Args:
        line: ChordProLine with text, positioned chords, and highlight spans.

    Returns:
        ChordPro-formatted string with chords in brackets and highlighted
        text in double curly brackets.

    Example:
        >>> line = ChordProLine(text="Who else", chords=[ChordPosition("Bm", 4)])
        >>> reconstruct_brackets(line)
        "Who [Bm]else"
    """
    text = line.text or ""
    events: list[tuple[int, int, int, str]] = []

    for index, chord_pos in enumerate(line.chords):
        position = _clamp_position(chord_pos.position, len(text))
        # Priority 1: chords sit between a closing and an opening highlight
        # marker at the same visible position.
        events.append((position, 1, index, f"[{chord_pos.chord}]"))

    # Merge overlapping or adjacent spans so marker ordering stays valid and
    # re-parsing gives the same visible styling.
    for index, (start, end) in enumerate(
        _merged_scripture_ranges(len(text), line.scriptures)
    ):
        # Closing markers (priority 0) come first, then chords, then opening
        # markers (priority 2) at the same character boundary.
        events.append((end, 0, index, "}}"))
        events.append((start, 2, index, "{{"))

    return _join_markers(text, events)


def reconstruct_scripture_markup(
    text: str,
    scriptures: list[ScriptureSpan] | None = None,
) -> str:
    """Reinsert ``{{...}}`` markers around highlight spans in plain text."""
    text = text or ""
    events: list[tuple[int, int, int, str]] = []
    for index, (start, end) in enumerate(
        _merged_scripture_ranges(len(text), scriptures)
    ):
        events.append((end, 0, index, "}}"))
        events.append((start, 2, index, "{{"))
    return _join_markers(text, events)


def format_scripture_html(
    text: str,
    scriptures: list[ScriptureSpan] | None = None,
) -> str:
    """Escape lyric text and wrap highlight spans in styled HTML.

    Overlapping or adjacent spans merge into one ``<span class="scripture">``
    block. Out-of-range positions are clamped to the visible text so malformed
    programmatic data cannot break the rendered line.
    """
    if not text:
        return ""

    merged = _merged_scripture_ranges(len(text), scriptures)
    if not merged:
        return html.escape(text)

    parts: list[str] = []
    cursor = 0
    for start, end in merged:
        if start > cursor:
            parts.append(html.escape(text[cursor:start]))
        parts.append(f'<span class="scripture">{html.escape(text[start:end])}</span>')
        cursor = end
    if cursor < len(text):
        parts.append(html.escape(text[cursor:]))
    return "".join(parts)


def scripture_spans_from_payload(raw_spans: object) -> list[ScriptureSpan]:
    """Build highlight spans from a YAML/JSON ``scriptures`` list."""
    if not isinstance(raw_spans, (list, tuple)):
        return []

    spans: list[ScriptureSpan] = []
    for item in raw_spans:
        if isinstance(item, ScriptureSpan):
            spans.append(item)
            continue
        if not isinstance(item, dict):
            continue
        start = item.get("start")
        end = item.get("end")
        if isinstance(start, bool) or isinstance(end, bool):
            continue
        try:
            start_int = int(start)
            end_int = int(end)
        except (TypeError, ValueError):
            continue
        spans.append(ScriptureSpan(start=start_int, end=end_int))
    return spans


def format_two_line_display(line: ChordProLine) -> str:
    """Format ChordPro line as two-line display for terminal output.

    Creates a chord line above the lyric line with proper alignment.

    Args:
        line: ChordProLine with text and positioned chords

    Returns:
        Two-line string with chords above lyrics

    Example:
        >>> line = ChordProLine(text="Who else", chords=[ChordPosition("Bm", 4)])
        >>> print(format_two_line_display(line))
            Bm
        Who else
    """
    if not line.chords:
        # No chords, just return the text
        return line.text

    # Build chord line with proper spacing
    chord_line_parts: list[str] = []
    last_pos = 0

    sorted_chords = sorted(line.chords, key=lambda c: c.position)

    for chord_pos in sorted_chords:
        # Add spacing to reach chord position
        spacing = chord_pos.position - last_pos
        chord_line_parts.append(" " * spacing)
        chord_line_parts.append(chord_pos.chord)
        last_pos = chord_pos.position + len(chord_pos.chord)

    chord_line = "".join(chord_line_parts)

    return f"{chord_line}\n{line.text}"


def _format_text_slice_html(
    text: str,
    start: int,
    end: int,
    scriptures: list[ScriptureSpan] | None,
) -> str:
    """Format a text slice, translating highlight spans to slice offsets."""
    relative_spans: list[ScriptureSpan] = []
    for span in scriptures or []:
        clamped = _clamped_span(span, len(text))
        if clamped is None:
            continue
        span_start, span_end = clamped
        overlap_start = max(span_start, start)
        overlap_end = min(span_end, end)
        if overlap_end > overlap_start:
            relative_spans.append(
                ScriptureSpan(
                    start=overlap_start - start,
                    end=overlap_end - start,
                )
            )
    return format_scripture_html(text[start:end], relative_spans)


def pretty_print_chordpro(line: ChordProLine, format: str = "html") -> str:
    """Generate styled output with chords inline with lyrics.

    Converts a ChordProLine into various display formats suitable for
    different output targets (HTML slides, terminal, round-trip conversion).

    Args:
        line: ChordProLine with text, positioned chords, and highlight spans
        format: Output format - "html", "plain", or "chordpro"

    Returns:
        Formatted string in the requested format

    Raises:
        ValueError: If format is not one of the supported options

    Examples:
        >>> line = ChordProLine(text="Morning light", chords=[ChordPosition("G", 0)])
        >>> pretty_print_chordpro(line, "html")
        '<span class="chord">G</span>Morning light'
        >>> pretty_print_chordpro(line, "chordpro")
        '[G]Morning light'
        >>> print(pretty_print_chordpro(line, "plain"))
        G
        Morning light
    """
    if format == "chordpro":
        # Reconstruct bracket notation for round-trip
        return reconstruct_brackets(line)

    elif format == "html":
        # Generate HTML with <span class="chord"> tags. Each chord goes
        # through ``format_chord_html`` so its components render prettily
        # (extensions as ``<sup>``, slash-bass in ``<span class="bass">``,
        # accidentals as ``\u266f`` / ``\u266d`` music typography). Highlight
        # spans in the lyric text become ``<span class="scripture">`` blocks.
        result: list[str] = []
        text = line.text or ""
        last_pos = 0

        sorted_chords = sorted(line.chords, key=lambda c: c.position)

        for chord_pos in sorted_chords:
            position = max(last_pos, _clamp_position(chord_pos.position, len(text)))
            # Add text before chord (HTML-escaped, with highlight styling)
            if position > last_pos:
                result.append(
                    _format_text_slice_html(
                        text,
                        last_pos,
                        position,
                        line.scriptures,
                    )
                )
            # Add chord with span tag. ``format_chord_html`` handles
            # HTML escaping internally for valid chords and falls back to
            # escaped raw text when the input is not a recognised chord.
            result.append(format_chord_html(chord_pos.chord))
            last_pos = position

        # Add remaining text (HTML-escaped, with highlight styling)
        if last_pos < len(text):
            result.append(
                _format_text_slice_html(
                    text,
                    last_pos,
                    len(text),
                    line.scriptures,
                )
            )

        return "".join(result)

    elif format == "plain":
        # Terminal-friendly: chord line above lyric line
        return format_two_line_display(line)

    else:
        raise ValueError(
            f"Unsupported format '{format}'. Must be 'html', 'plain', or 'chordpro'."
        )
