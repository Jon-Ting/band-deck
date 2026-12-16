"""Generate Marp markdown slide decks from structured song data."""

import html
from dataclasses import dataclass

from src.utils.brand import (
    brand_data_uri,
    brand_lockup_html,
    brand_stamp_html,
)
from src.utils.chord_parser import format_chord_inner
from src.utils.chordpro_parser import ChordProLine
from src.utils.slide_layout import (
    DEFAULT_LINES_PER_SLIDE,
    clamp_lines_per_slide,
    practice_notes_for_slide,
    split_section_lines,
)
from src.utils.yaml_models import SongSection, SongYAML


@dataclass
class MarpOptions:
    """Display options for Marp slide generation."""

    show_metadata: bool = True
    show_practice_notes: bool = True
    font_size: str = "22px"
    aspect_ratio: str = "16:9"
    max_lines_per_slide: int = DEFAULT_LINES_PER_SLIDE

    def __post_init__(self) -> None:
        self.max_lines_per_slide = clamp_lines_per_slide(self.max_lines_per_slide)


# Default toggle sets per style. Each style is a
# composition of the display toggles plus per-style layout hints
# (font_size, sidebar ratio, navigation strip presence).
#
# The dict values are intentionally ``MappingProxyType``-style immutable at
# the application layer: callers go through :func:`_resolved_preset` which
# always returns a shallow ``dict`` copy so a caller mutating the result
# cannot corrupt shared state across slides / render calls.
STYLE_PRESETS: dict[str, dict[str, object]] = {
    # Practice: metadata + practice notes in the sidebar.
    "practice": {
        "show_metadata": True,
        "show_practice_notes": True,
        "font_size": "22px",
        "sidebar_ratio": "0.9fr",
        "show_navigation_strip": True,
        "show_general_cue_box": True,
        "show_copyright": True,
    },
    # Performance: emphasize lyrics, minimize metadata.
    "performance": {
        "show_metadata": False,
        "show_practice_notes": False,
        "font_size": "28px",
        "sidebar_ratio": "0.6fr",
        "show_navigation_strip": False,
        "show_general_cue_box": False,
        "show_copyright": True,
    },
    # Simple: minimal formatting, no metadata bar.
    "simple": {
        "show_metadata": False,
        "show_practice_notes": False,
        "font_size": "30px",
        "sidebar_ratio": "0fr",
        "show_navigation_strip": False,
        "show_general_cue_box": False,
        "show_copyright": True,
    },
}


def _resolve_options(style: str, options: MarpOptions | None) -> MarpOptions:
    """Combine a style preset with any explicit MarpOptions overrides.

    The style preset supplies a baseline configuration. Explicit ``options`` field values that differ
    from the dataclass defaults (``MarpOptions()``) win so the
    SongEditor can override per song/band. Passing options that happen to
    match a default is treated the same as "no override": callers
    wanting to be explicit should hit the field directly via
    ``MarpOptions(show_metadata=False, ...)``.
    """
    preset = dict(_resolved_preset(style))  # copy — never mutate the global preset
    base = MarpOptions(
        show_metadata=bool(preset["show_metadata"]),
        show_practice_notes=bool(preset["show_practice_notes"]),
        font_size=str(preset["font_size"]),
    )
    if options is None:
        return base
    baseline = MarpOptions()
    for field in base.__dataclass_fields__:  # type: ignore[attr-defined]
        if getattr(options, field) != getattr(baseline, field):
            setattr(base, field, getattr(options, field))
    return base


def _resolved_preset(style: str) -> dict[str, object]:
    """Return a fresh shallow copy of the style preset so callers can
    safely read (and mutate if they need to) without corrupting the
    module-global ``STYLE_PRESETS`` for other render calls.
    """
    return dict(STYLE_PRESETS.get(style, STYLE_PRESETS["practice"]))


def generate_marp(
    song: SongYAML,
    style: str = "practice",
    options: MarpOptions | None = None,
) -> str:
    """Generate Marp markdown from structured song data.

    Honors the slide ``style`` preset and any
    explicit ``MarpOptions`` overrides supplied by the caller.
    """
    resolved_options = _resolve_options(style, options)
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
            f'<span class="lyric">{_escape(line.text)}</span>'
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
    sidebar_ratio = str(_resolved_preset(style).get("sidebar_ratio", "0.9fr"))
    frontmatter = "\n".join(
        [
            "---",
            "marp: true",
            "theme: default",
            "paginate: true",
            f"size: {options.aspect_ratio}",
            "---",
            "",
            _css_template(options, sidebar_ratio),
            "",
        ]
    )
    return frontmatter + "\n\n---\n\n".join(slides)


def _css_template(options: MarpOptions, sidebar_ratio: str) -> str:
    font_size_raw = str(options.font_size) if options.font_size is not None else "24"
    font_size_css = html.escape(font_size_raw, quote=False) or "24px"
    brand_stamp = brand_data_uri()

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
.meta {{ display: flex; flex-wrap: wrap; gap: 18px; font-size: 18px; font-weight: 700; color: #4338ca; border-bottom: 1px solid rgba(79, 70, 229, 0.2); padding-bottom: 8px; margin-bottom: 16px; }}
.layout {{ display: grid; grid-template-columns: 2.1fr {sidebar_ratio}; gap: 22px; }}
.layout--solo {{ display: block; }}
.line {{ font-family: "Courier New", monospace; font-size: {font_size_css}; line-height: 1.25; margin: 10px 0; }}
.chord-row, .lyric-row {{ white-space: pre; }}
.chord-row {{ min-height: 1em; line-height: 1; }}
.lyric-row {{ line-height: 1.25; }}
.chord {{ color: #9a3412; font-weight: 800; }}
.chord sup {{ font-size: 0.65em; line-height: 0; vertical-align: baseline; position: relative; top: -0.4em; }}
.chord .bass {{ color: #4b5563; font-weight: 700; }}
.lyric {{ color: #1f2937; }}
.slide-sidebar {{ font-size: 18px; line-height: 1.5; }}
.current {{ background: #e0e7ff; color: #3730a3; font-weight: 800; padding: 2px 8px; border-radius: 999px; }}
.cue-box {{ background: rgba(255, 255, 255, 0.74); border-left: 5px solid #4f46e5; border-radius: 0 10px 10px 0; padding: 12px 14px; font-size: 21px; line-height: 1.35; box-shadow: inset 0 0 0 1px rgba(79, 70, 229, 0.1), 0 12px 26px -24px rgba(30, 27, 75, 0.55); }}
.notes {{ margin-top: 14px; font-size: 20px; line-height: 1.35; color: #52525b; }}
.credits {{ display: flex; flex-wrap: wrap; gap: 10px 18px; align-items: baseline; }}
.brand-lockup {{ margin: 0 0 18px; }}
.brand-lockup::before {{ content: ""; display: block; width: 159px; height: 25px; background: var(--brand-stamp) center / contain no-repeat; }}
.brand-stamp {{ position: absolute; left: 42px; bottom: 13px; z-index: 2; margin: 0; }}
.brand-stamp::before {{ content: ""; display: block; width: 95px; height: 15px; background: var(--brand-stamp) center / contain no-repeat; opacity: 0.78; }}
.navigation-strip {{ display: flex; flex-wrap: wrap; gap: 14px; font-size: 16px; color: #3f3f46; background: rgba(255, 255, 255, 0.7); padding: 8px 12px; border-radius: 12px; margin-bottom: 12px; box-shadow: inset 0 0 0 1px rgba(79, 70, 229, 0.13), 0 10px 22px -22px rgba(30, 27, 75, 0.45); }}
.navigation-strip .current {{ background: linear-gradient(135deg, #4f46e5 0%, #6d28d9 100%); color: #ffffff; box-shadow: 0 6px 14px -8px rgba(79, 70, 229, 0.8); }}
</style>"""


def _generate_title_slide(
    song: SongYAML, options: MarpOptions, preset: dict[str, object]
) -> str:
    parts = [brand_lockup_html(), f"# {_escape(song.title)}"]

    if options.show_metadata:
        parts.append(_metadata_bar(song))

    parts.append(f"**Authors:** {_escape(_authors(song))}  ")

    if options.show_practice_notes and preset.get("show_general_cue_box", True):
        general_notes = _practice_notes(song, "general")
        if general_notes:
            parts.append(_cue_box(general_notes))

    credit_parts: list[str] = []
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
    heading = (
        section.name
        if part_total <= 1
        else f"{section.name} ({part_number} of {part_total})"
    )
    parts = [f"## {_escape(heading)}"]

    # Navigation strip showing the section order with the current section
    # highlighted. Practice style shows it; other styles hide it by preset.
    if preset.get("show_navigation_strip", True) and song.arrangement:
        parts.append(_navigation_strip(song.arrangement, current_index))

    if options.show_metadata:
        parts.append(_metadata_bar(song))

    slide_lines = section.lines if lines is None else lines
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

    parts.append(brand_stamp_html())
    return "\n\n".join(parts).strip()


def _metadata_bar(song: SongYAML) -> str:
    metadata = [
        ("Key", song.target_key),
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
