"""Generate Marp markdown slide decks from structured song data."""

import html
import re
from dataclasses import dataclass

from src.utils.brand import (
    brand_data_uri,
    brand_lockup_html,
)
from src.utils.chord_parser import format_chord_inner
from src.utils.chordpro_parser import ChordProLine, format_scripture_html
from src.utils.slide_layout import (
    DEFAULT_LINES_PER_SLIDE,
    clamp_lines_per_slide,
    practice_notes_for_slide,
    split_section_lines,
)
from src.utils.yaml_converter import guess_key_from_sections, is_unknown_key
from src.utils.yaml_models import SongSection, SongYAML


@dataclass
class MarpOptions:
    """Display options for Marp slide generation."""

    show_metadata: bool = True
    show_practice_notes: bool = True
    font_size: str | None = None
    aspect_ratio: str = "16:9"
    max_lines_per_slide: int = DEFAULT_LINES_PER_SLIDE

    def __post_init__(self) -> None:
        self.max_lines_per_slide = clamp_lines_per_slide(self.max_lines_per_slide)


VALID_STYLES = ("musician", "audience")
DEFAULT_STYLE = "musician"

# Default toggle sets per style. Each style is a
# composition of the display toggles plus per-style layout hints
# (optional font_size, sidebar ratio, navigation strip presence).
#
# The dict values are intentionally ``MappingProxyType``-style immutable at
# the application layer: callers go through :func:`_resolved_preset` which
# always returns a shallow ``dict`` copy so a caller mutating the result
# cannot corrupt shared state across slides / render calls.
STYLE_PRESETS: dict[str, dict[str, object]] = {
    # Musician: the practice deck. Chords, metadata, navigation strip, and
    # practice notes in the sidebar.
    "musician": {
        "show_metadata": True,
        "show_practice_notes": True,
        "font_size": "22px",
        "sidebar_ratio": "0.9fr",
        "show_navigation_strip": True,
        "show_general_cue_box": True,
        "show_copyright": True,
        "show_title_branding": True,
        "show_title_metadata": True,
        "show_title_credits": True,
        "show_section_heading": True,
        "lyrics_only": False,
        "paginate": True,
    },
    # Audience: centered lyrics only using the chosen font size. When no font
    # size is given, start with a guess that fits the longest lyric line.
    # Section slides show the copyright and license number at the bottom. The
    # title slide shows only the song title and authors.
    "audience": {
        "show_metadata": False,
        "show_practice_notes": False,
        "sidebar_ratio": "0fr",
        "show_navigation_strip": False,
        "show_general_cue_box": False,
        "show_copyright": True,
        "show_title_branding": False,
        "show_title_metadata": False,
        "show_title_credits": False,
        "show_section_heading": False,
        "lyrics_only": True,
        "paginate": False,
    },
}


def normalize_style(style: object) -> str:
    """Return a supported style name, or the default for unknown names."""
    value = str(style or DEFAULT_STYLE).strip().lower()
    return value if value in STYLE_PRESETS else DEFAULT_STYLE


def _resolve_options(
    style: str, options: MarpOptions | None, song: SongYAML | None = None
) -> MarpOptions:
    """Combine a style preset with any explicit MarpOptions overrides.

    The style preset supplies a baseline configuration. Explicit ``options``
    field values that differ from the dataclass defaults (``MarpOptions()``)
    win so the SongEditor can override per song/band. ``font_size`` defaults to
    ``None`` so an explicit value such as ``22px`` also overrides the preset.
    When an audience deck has no explicit font size and ``song`` is given, the
    starting size is guessed from the longest lyric line.
    Passing other options that match a default is treated as "no override":
    callers wanting to be explicit should pass the field value directly via
    ``MarpOptions(show_metadata=False, ...)``.
    """
    preset = dict(_resolved_preset(style))  # copy — never mutate the global preset
    preset_font_size = preset.get("font_size")
    base = MarpOptions(
        show_metadata=bool(preset["show_metadata"]),
        show_practice_notes=bool(preset["show_practice_notes"]),
        font_size=str(preset_font_size) if preset_font_size is not None else None,
    )
    if options is not None:
        baseline = MarpOptions()
        for field in base.__dataclass_fields__:  # type: ignore[attr-defined]
            if getattr(options, field) != getattr(baseline, field):
                setattr(base, field, getattr(options, field))
    if base.font_size is None and preset.get("lyrics_only") and song is not None:
        base.font_size = f"{_guess_audience_font_size(song, base)}px"
    return base


def _resolved_preset(style: str) -> dict[str, object]:
    """Return a fresh shallow copy of the style preset so callers can
    safely read (and mutate if they need to) without corrupting the
    module-global ``STYLE_PRESETS`` for other render calls.
    """
    return dict(STYLE_PRESETS[normalize_style(style)])


AUDIENCE_FONT_GUESS_MIN_PX = 16
AUDIENCE_FONT_GUESS_MAX_PX = 60
AUDIENCE_STAGE_SIDE_PX = 38
AUDIENCE_WIDTH_SAFETY = 1.04
AUDIENCE_DEFAULT_SLIDE_WIDTH_PX = 1280

# Helvetica/Arial character widths in em, shared with audience_font.js.
_AUDIENCE_CHAR_WIDTHS_EM = {
    char: width
    for width, chars in (
        (0.191, "'"),
        (0.222, "ijl"),
        (0.260, "|"),
        (0.278, " !,.:;/[\\]ftI"),
        (0.333, "()-`r"),
        (0.334, "{}"),
        (0.355, '"'),
        (0.389, "*"),
        (0.469, "^"),
        (0.500, "Jcksvxyz"),
        (0.556, "#$0123456789?L_abdeghnopqu"),
        (0.584, "+<=>~"),
        (0.611, "FTZ"),
        (0.667, "&ABEKPSVXY"),
        (0.722, "CDHNRUw"),
        (0.778, "GOQ"),
        (0.833, "Mm"),
        (0.889, "%"),
        (0.944, "W"),
        (1.015, "@"),
    )
    for char in chars
}


def _audience_text_width_em(text: str) -> float:
    return sum(_AUDIENCE_CHAR_WIDTHS_EM.get(char, 0.62) for char in text)


def _slide_width_px(aspect_ratio: str) -> int:
    """Return the Marp default theme width for an aspect ratio (720px high)."""
    match = re.fullmatch(
        r"\s*(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)\s*",
        str(aspect_ratio or ""),
    )
    if match:
        width = float(match.group(1))
        height = float(match.group(2))
        if width > 0 and height > 0:
            return int(round(720 * width / height))
    return AUDIENCE_DEFAULT_SLIDE_WIDTH_PX


def _guess_audience_font_size(song: SongYAML, options: MarpOptions) -> int:
    """Guess a starting font size that fits the longest lyric line."""
    widest_em = 0.0
    for section_name in song.arrangement:
        section = song.sections.get(section_name)
        if section is None:
            continue
        for line in section.lines:
            text = (line.text or "").strip()
            if text:
                widest_em = max(widest_em, _audience_text_width_em(text))
    if widest_em <= 0:
        return AUDIENCE_FONT_GUESS_MAX_PX
    available_width = max(
        1, _slide_width_px(options.aspect_ratio) - 2 * AUDIENCE_STAGE_SIDE_PX
    )
    guess = available_width / (widest_em * AUDIENCE_WIDTH_SAFETY)
    return max(
        AUDIENCE_FONT_GUESS_MIN_PX,
        min(AUDIENCE_FONT_GUESS_MAX_PX, int(guess)),
    )


def generate_marp(
    song: SongYAML,
    style: str = DEFAULT_STYLE,
    options: MarpOptions | None = None,
) -> str:
    """Generate Marp markdown from structured song data.

    Honors the slide ``style`` preset and any
    explicit ``MarpOptions`` overrides supplied by the caller.
    """
    resolved_options = _resolve_options(style, options, song)
    preset = _resolved_preset(style)
    slides = [_generate_title_slide(song, resolved_options, preset)]
    slides.extend(_generate_arrangement_slides(song, resolved_options, preset))

    return _assemble_marp_document(slides, resolved_options, style)


def _generate_arrangement_slides(
    song: SongYAML, options: MarpOptions, preset: dict[str, object]
) -> list[str]:
    """Build every section slide, including blank-line split parts."""
    slides: list[str] = []
    occurrence_totals: dict[str, int] = {}
    for section_name in song.arrangement:
        if section_name in song.sections:
            occurrence_totals[section_name] = (
                occurrence_totals.get(section_name, 0) + 1
            )
    occurrence_seen: dict[str, int] = {}

    for current_index, section_name in enumerate(song.arrangement):
        section = song.sections.get(section_name)
        if section is None:
            continue

        occurrence_seen[section_name] = occurrence_seen.get(section_name, 0) + 1
        occurrence_number = occurrence_seen[section_name]
        occurrence_total = occurrence_totals[section_name]
        parts = split_section_lines(section.lines, options.max_lines_per_slide)
        part_total = len(parts)
        for part_index, part_lines in enumerate(parts, start=1):
            if preset.get("lyrics_only"):
                part_lines = [
                    line for line in part_lines if (line.text or "").strip()
                ]
                if not part_lines:
                    continue
            slides.append(
                _generate_section_slide(
                    song=song,
                    section=section,
                    current_index=current_index,
                    options=options,
                    preset=preset,
                    lines=part_lines,
                    part_number=part_index,
                    part_total=part_total,
                    occurrence_number=occurrence_number,
                    occurrence_total=occurrence_total,
                )
            )

    return slides


def format_chordpro_line(line: ChordProLine) -> str:
    """Render a ChordPro line as aligned chord and lyric rows.

    The chord row is built from prettified inner markup for each chord
    token, then wrapped in a single ``<span class="chord">``. Extensions
    (``7``, ``b9``, ``#11`` etc.) carry through ``<sup>`` tags so they
    render smaller and raised, and slash-bass portions carry
    ``<span class="bass">`` for distinct styling. The row's monospace
    column alignment is preserved because every character of a chord
    still occupies exactly one column.
    """
    rows: list[str] = []

    if line.chords:
        rows.append(
            '<div class="chord-row">'
            f'<span class="chord">{_format_chord_row(line)}</span>'
            "</div>"
        )

    if line.text or not line.chords:
        rows.append(
            '<div class="lyric-row">'
            f'<span class="lyric">{format_scripture_html(line.text, line.scriptures)}</span>'
            "</div>"
        )

    return "".join(rows)


def _format_chord_row(line: ChordProLine) -> str:
    """Build a monospace chord row from character positions.

    Each chord token runs through :func:`src.utils.chord_parser.format_chord_inner`
    so its components render prettily (extensions as ``<sup>``, bass as
    ``<span class="bass">``, accidentals as ``\u266f`` / ``\u266d``).
    The output is wrapped in one ``<span class="chord">`` by the caller
    so the row keeps a single colour/weight block while inner markup
    still positions each component.
    """
    chord_parts: list[str] = []
    last_pos = 0

    for chord_pos in sorted(line.chords, key=lambda c: c.position):
        chord_parts.append(" " * max(chord_pos.position - last_pos, 0))
        chord_parts.append(format_chord_inner(chord_pos.chord))
        last_pos = chord_pos.position + len(chord_pos.chord)

    return "".join(chord_parts)


def _assemble_marp_document(slides: list[str], options: MarpOptions, style: str) -> str:
    preset = _resolved_preset(style)
    sidebar_ratio = str(preset.get("sidebar_ratio", "0.9fr"))
    paginate = "true" if preset.get("paginate", True) else "false"
    frontmatter = "\n".join(
        [
            "---",
            "marp: true",
            "theme: default",
            f"paginate: {paginate}",
            f"size: {options.aspect_ratio}",
            "---",
            "",
            _css_template(options, sidebar_ratio, preset),
            "",
        ]
    )
    return frontmatter + "\n\n---\n\n".join(slides)


def _font_size_css(options: MarpOptions) -> str:
    """Return the escaped font size CSS value from resolved options."""
    raw = str(options.font_size) if options.font_size is not None else "22px"
    return html.escape(raw, quote=False) or "22px"


def _css_template(
    options: MarpOptions,
    sidebar_ratio: str,
    preset: dict[str, object],
) -> str:
    font_size_css = _font_size_css(options)
    brand_stamp = brand_data_uri()
    if preset.get("lyrics_only"):
        style_rules = f"""
.audience-stage {{ position: absolute; inset: 26px 38px 58px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 0.25em; font-family: Arial, sans-serif; font-size: {font_size_css}; text-align: center; }}
.audience-stage .line {{ font-family: Arial, sans-serif; font-size: 1em; line-height: 1.15; margin: 0; width: 100%; }}
.line--lyrics {{ font-family: Arial, sans-serif; line-height: 1.15; }}
.audience-stage .line--lyrics .lyric-row {{ line-height: 1.15; white-space: pre-wrap; overflow-wrap: anywhere; }}
.audience-stage--title {{ inset: 34px 42px; gap: 0.4em; }}
.audience-stage--title h1 {{ font-size: 2em; line-height: 1.1; margin: 0; }}
.audience-stage--title p {{ font-size: 0.9em; line-height: 1.25; margin: 0; }}
.slide-footer {{ left: 50%; transform: translateX(-50%); justify-content: center; text-align: center; max-width: calc(100% - 64px); }}
"""
    else:
        style_rules = f"""
.meta {{ display: flex; flex-wrap: wrap; gap: 18px; font-size: 18px; font-weight: 700; color: #4338ca; border-bottom: 1px solid rgba(79, 70, 229, 0.2); padding-bottom: 8px; margin-bottom: 16px; }}
.layout {{ display: grid; grid-template-columns: 2.1fr {sidebar_ratio}; gap: 22px; }}
.layout--solo {{ display: block; }}
.line--lyrics {{ font-family: Arial, sans-serif; line-height: 1.35; }}
.line--lyrics .lyric-row {{ white-space: pre-wrap; }}
.chord-row, .lyric-row {{ white-space: pre; }}
.chord-row {{ min-height: 1em; line-height: 1; }}
.chord {{ color: #9a3412; font-weight: 800; }}
.chord sup {{ font-size: 0.65em; line-height: 0; vertical-align: baseline; position: relative; top: -0.4em; }}
.chord .bass {{ color: #4b5563; font-weight: 700; }}
.slide-sidebar {{ font-size: 18px; line-height: 1.5; }}
.current {{ background: #e0e7ff; color: #3730a3; font-weight: 800; padding: 2px 8px; border-radius: 999px; }}
.cue-box {{ background: rgba(255, 255, 255, 0.74); border-left: 5px solid #4f46e5; border-radius: 0 10px 10px 0; padding: 12px 14px; font-size: 21px; line-height: 1.35; box-shadow: inset 0 0 0 1px rgba(79, 70, 229, 0.1), 0 12px 26px -24px rgba(30, 27, 75, 0.55); }}
.notes {{ margin-top: 14px; font-size: 20px; line-height: 1.35; color: #52525b; }}
.credits {{ display: flex; flex-wrap: wrap; gap: 10px 18px; align-items: baseline; }}
.brand-lockup {{ margin: 0 0 18px; }}
.brand-lockup::before {{ content: ""; display: block; width: 159px; height: 25px; background: var(--brand-stamp) center / contain no-repeat; }}
.navigation-strip {{ display: flex; flex-wrap: wrap; gap: 14px; font-size: 16px; color: #3f3f46; background: rgba(255, 255, 255, 0.7); padding: 8px 12px; border-radius: 12px; margin-bottom: 12px; box-shadow: inset 0 0 0 1px rgba(79, 70, 229, 0.13), 0 10px 22px -22px rgba(30, 27, 75, 0.45); }}
.navigation-strip .current {{ background: linear-gradient(135deg, #4f46e5 0%, #6d28d9 100%); color: #ffffff; box-shadow: 0 6px 14px -8px rgba(79, 70, 229, 0.8); }}
"""

    return f"""<style>
/* Override Marp's default theme ``body {{ background: #000; }}``. Our CSS is
appended after Marp's in document order, so this wins by cascade and keeps
the embedded preview iframe on a light surface even where slide SVGs don't
fully cover the viewport. */
body {{ background: #ffffff; color: #1f2937; }}
section {{
  --brand-stamp: url("{brand_stamp}");
  font-family: Arial, sans-serif;
  color: #1f2937;
  padding: 34px 42px;
  position: relative;
  background-color: #faf7f1;
  background-image:
    linear-gradient(90deg, #4f46e5 0%, #7c3aed 46%, #f59e0b 100%),
    radial-gradient(ellipse 48% 72% at 94% 4%, rgba(99, 102, 241, 0.16), rgba(124, 58, 237, 0.05) 44%, transparent 72%),
    radial-gradient(ellipse 46% 64% at 4% 96%, rgba(245, 158, 11, 0.14), transparent 70%),
    radial-gradient(ellipse 58% 58% at 28% 18%, rgba(255, 255, 255, 0.72), transparent 72%),
    linear-gradient(155deg, #fffdf9 0%, #f7f2e8 60%, #f3ecdf 100%);
  background-repeat: no-repeat;
  background-size: 100% 6px, 100% 100%, 100% 100%, 100% 100%, 100% 100%;
  background-position: top left, center, center, center, center;
  -webkit-print-color-adjust: exact;
  print-color-adjust: exact;
}}
/* Quiet corner motif: warm centre and fine rings like a record groove or
sound wave. It stays inside the slide bounds and fades into the paper. */
section::before {{
  content: "";
  position: absolute;
  right: 0;
  bottom: 0;
  width: 360px;
  height: 320px;
  background:
    radial-gradient(circle at 100% 100%, rgba(245, 158, 11, 0.2) 0 30px, transparent 31px),
    repeating-radial-gradient(circle at 100% 100%, rgba(79, 70, 229, 0.075) 0 2px, transparent 2px 30px);
  -webkit-mask-image: radial-gradient(circle at 100% 100%, #000 0 200px, transparent 350px);
  mask-image: radial-gradient(circle at 100% 100%, #000 0 200px, transparent 350px);
  opacity: 0.9;
  pointer-events: none;
  z-index: 0;
}}
section > * {{ position: relative; z-index: 1; }}
section::after {{ color: #3730a3; font-family: Arial, sans-serif; font-size: 14px; font-weight: 800; }}
h1 {{ color: #312e81; font-size: 44px; margin: 0 0 12px; letter-spacing: -0.02em; }}
h2 {{ color: #312e81; font-size: 36px; margin: 0 0 10px; letter-spacing: -0.015em; }}
.line {{ font-family: "Courier New", monospace; font-size: {font_size_css}; line-height: 1.25; margin: 10px 0; }}
.lyric-row {{ line-height: 1.25; }}
.lyric {{ color: #1f2937; }}
.scripture {{ color: #7c3aed; font-style: italic; font-weight: 700; }}
.line--lyrics .scripture {{ font-family: Georgia, "Times New Roman", serif; font-weight: 600; }}
.slide-footer {{ position: absolute; left: 42px; bottom: 13px; z-index: 2; margin: 0; display: flex; flex-wrap: wrap; gap: 0 12px; font-family: Arial, sans-serif; font-size: 12px; line-height: 1.2; color: #52525b; max-width: 60%; }}
{style_rules}</style>"""


def _generate_title_slide(
    song: SongYAML, options: MarpOptions, preset: dict[str, object]
) -> str:
    title = f"# {_escape(song.title)}"
    if preset.get("lyrics_only"):
        return (
            '<div class="audience-stage audience-stage--title">\n\n'
            f"{title}\n\n"
            f"**Authors:** {_escape(_authors(song))}  \n\n"
            "</div>"
        ).strip()
    if preset.get("show_title_branding", True):
        parts = [brand_lockup_html(), title]
    else:
        parts = [title]

    if options.show_metadata and preset.get("show_title_metadata", True):
        parts.append(_metadata_bar(song))

    parts.append(f"**Authors:** {_escape(_authors(song))}  ")

    if (
        options.show_practice_notes
        and preset.get("show_general_cue_box", True)
        and preset.get("show_title_metadata", True)
    ):
        general_notes = _practice_notes(song, "general")
        if general_notes:
            parts.append(_cue_box(general_notes))

    credit_parts: list[str] = []
    if preset.get("show_title_credits", True):
        if preset.get("show_copyright", True) and song.copyright:
            credit_parts.append(f"<span>{_escape(song.copyright)}</span>")
        if song.license_number:
            credit_parts.append(
                f"<span>License: {_escape(song.license_number)}</span>"
            )
    if credit_parts:
        parts.append(f'<div class="notes credits">{" ".join(credit_parts)}</div>')

    return "\n\n".join(parts).strip()


def _generate_section_slide(
    song: SongYAML,
    section: SongSection,
    current_index: int,
    options: MarpOptions,
    preset: dict[str, object],
    lines: list[ChordProLine] | None = None,
    part_number: int = 1,
    part_total: int = 1,
    occurrence_number: int = 1,
    occurrence_total: int = 1,
) -> str:
    slide_lines = section.lines if lines is None else lines
    if preset.get("lyrics_only"):
        visible_lines = [
            line for line in slide_lines if (line.text or "").strip()
        ]
        lyrics_html = "\n".join(
            '<div class="line line--lyrics">'
            f'<div class="lyric-row"><span class="lyric">'
            f"{format_scripture_html(line.text or '', line.scriptures)}</span></div>"
            "</div>"
            for line in visible_lines
        )
        parts: list[str] = [
            '<div class="audience-stage audience-stage--lyrics">\n'
            f"{lyrics_html}\n"
            "</div>"
        ]
        footer = _credit_footer(song, preset)
        if footer:
            parts.append(footer)
        return "\n\n".join(parts).strip()

    heading = (
        section.name
        if part_total <= 1
        else f"{section.name} ({part_number} of {part_total})"
    )
    parts: list[str] = []
    if preset.get("show_section_heading", True):
        parts.append(f"## {_escape(heading)}")

    # Navigation strip showing the section order with the current section
    # highlighted. The musician style shows it; audience hides it.
    if preset.get("show_navigation_strip", True) and song.arrangement:
        parts.append(_navigation_strip(song.arrangement, current_index))

    if options.show_metadata:
        parts.append(_metadata_bar(song))

    lines_html = "\n".join(
        f'<div class="line">{format_chordpro_line(line)}</div>'
        for line in slide_lines
    )

    notes = _section_notes(
        song,
        section,
        part_number,
        occurrence_number,
        occurrence_total,
    )
    main_parts: list[str] = []
    if lines_html:
        main_parts.append(lines_html)
    main_html = "\n".join(main_parts)

    sidebar_parts: list[str] = []
    if options.show_practice_notes and notes:
        sidebar_parts.append(_cue_box(notes, extra_class="slide-notes"))

    sidebar_ratio = str(preset.get("sidebar_ratio", "0.9fr"))
    has_sidebar = sidebar_ratio != "0fr" and bool(sidebar_parts)
    layout_class = "layout" if has_sidebar else "layout layout--solo"
    if has_sidebar:
        sidebar_html = "\n".join(sidebar_parts)
        parts.append(
            "\n".join(
                [
                    f'<div class="{layout_class}">',
                    "<div>",
                    main_html,
                    "</div>",
                    '<div class="slide-sidebar">',
                    sidebar_html,
                    "</div>",
                    "</div>",
                ]
            )
        )
    else:
        parts.append(
            "\n".join(
                [
                    f'<div class="{layout_class}">',
                    main_html,
                    "</div>",
                ]
            )
        )

    footer = _credit_footer(song, preset)
    if footer:
        parts.append(footer)
    return "\n\n".join(parts).strip()


def _credit_footer(song: SongYAML, preset: dict[str, object]) -> str:
    """Return the bottom-left copyright and licensing line for section slides."""
    credit_parts: list[str] = []
    if preset.get("show_copyright", True) and song.copyright:
        credit_parts.append(f"<span>{_escape(song.copyright)}</span>")
    if song.license_number:
        credit_parts.append(f"<span>License: {_escape(song.license_number)}</span>")
    if not credit_parts:
        return ""
    return f'<div class="slide-footer">{" ".join(credit_parts)}</div>'


def _metadata_bar(song: SongYAML) -> str:
    guessed_key = guess_key_from_sections(song.sections, song.arrangement)
    display_key = song.display_key
    display_key_guessed = False
    if is_unknown_key(display_key):
        if not is_unknown_key(song.target_key):
            display_key = song.target_key
        elif guessed_key:
            display_key = guessed_key
            display_key_guessed = True
    elif (
        is_unknown_key(song.target_key)
        and guessed_key
        and display_key == guessed_key
    ):
        display_key_guessed = True
    if display_key_guessed:
        display_key = f"{display_key} (guessed)"
    metadata = [
        ("Display Key", display_key),
        ("Target Key", song.target_key),
        ("BPM", str(song.bpm) if song.bpm is not None else None),
        ("Time", song.time_signature),
        ("Capo", song.capo or "none"),
    ]
    spans = [
        f"<span>{label}: {_escape(value)}</span>" for label, value in metadata if value
    ]
    return f'<div class="meta">{"".join(spans)}</div>'


def _navigation_strip(arrangement: list[str], current_index: int) -> str:
    """Section order strip placed at the top of each section slide."""
    items = []
    for index, section_name in enumerate(arrangement):
        escaped_name = _escape(section_name)
        if index == current_index:
            items.append(f'<span class="current">{escaped_name}</span>')
        else:
            items.append(f'<span>{escaped_name}</span>')
    return f'<div class="navigation-strip">{"".join(items)}</div>'


def _section_notes(
    song: SongYAML,
    section: SongSection,
    part_number: int = 1,
    occurrence_number: int = 1,
    occurrence_total: int = 1,
) -> list[str]:
    notes: list[str] = list(section.notes or [])
    notes.extend(
        practice_notes_for_slide(
            song.practice_notes,
            section.name,
            part_number,
            occurrence_number,
            occurrence_total,
        )
    )
    return notes


def _practice_notes(song: SongYAML, key: str) -> list[str]:
    if not song.practice_notes:
        return []

    return song.practice_notes.get(key, [])


def _cue_box(notes: list[str], extra_class: str = "") -> str:
    escaped_notes = "<br>".join(_escape(note) for note in notes)
    class_name = f"cue-box {extra_class}".strip()
    return f'<div class="{class_name}">{escaped_notes}</div>'


def _authors(song: SongYAML) -> str:
    return ", ".join(song.authors) if song.authors else "Unknown"


def _escape(value: str) -> str:
    return html.escape(value, quote=True)
