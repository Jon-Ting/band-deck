"""Preview generation helpers for HTML slide decks."""

import re
import tempfile
from pathlib import Path
from typing import Any

from src.utils.chordpro_parser import (
    ChordPosition,
    ChordProLine,
    parse_chordpro,
    scripture_spans_from_payload,
)
from src.utils.html_renderer import render_html
from src.utils.marp_generator import MarpOptions, generate_marp, normalize_style
from src.utils.slide_layout import clamp_lines_per_slide, song_slide_count
from src.utils.yaml_models import SongSection, SongYAML, song_to_dict


def generate_preview(payload: dict[str, Any]) -> dict[str, Any]:
    """Generate rendered HTML preview content from request JSON."""
    if not isinstance(payload, dict):
        raise ValueError("JSON body is required")

    song = _song_from_payload(payload)
    return _render_song_preview(song, payload)


def generate_regeneration(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate edited song YAML and regenerate rendered HTML preview content."""
    if not isinstance(payload, dict):
        raise ValueError("JSON body is required")

    song = _song_from_payload(payload)
    validation = _validate_song_for_regeneration(song)
    if not validation["valid"]:
        raise SongValidationError(validation)

    result = _render_song_preview(song, payload)
    result["validation"] = validation
    return result


class SongValidationError(ValueError):
    """Raised when edited song YAML is structurally invalid."""

    def __init__(self, validation: dict[str, Any]):
        super().__init__("Invalid song YAML")
        self.validation = validation


class SavedSlideNotFoundError(LookupError):
    """Raised when a requested saved slide does not exist."""


class SavedSlidePreviewError(ValueError):
    """Raised when a saved slide has no artefact that can be previewed."""

    def __init__(self, message: str, available_formats: list[str] | None = None):
        super().__init__(message)
        self.available_formats = available_formats or []


def generate_saved_slide_preview(slide_id: str) -> dict[str, Any]:
    """Build preview data for a saved slide.

    Prefers the stored HTML artefact. When the slide was saved without HTML,
    the preview is rebuilt from the stored YAML or Marp markdown so every
    saved song can be reviewed in the app.
    """
    from src.utils.slide_storage import get_slide, get_slide_file

    if not isinstance(slide_id, str) or not slide_id:
        raise SavedSlideNotFoundError("Slide not found")

    meta = get_slide(slide_id)
    if not meta:
        raise SavedSlideNotFoundError("Slide not found")

    title = meta.get("title") or "Untitled"

    html_path = get_slide_file(slide_id, "html")
    if html_path:
        html_content = Path(html_path).read_text(encoding="utf-8")
        return {
            "id": meta.get("id", slide_id),
            "title": title,
            "html_content": _inject_preview_css_overrides(html_content),
            "slide_count": _count_rendered_slides(html_content),
            "warnings": [],
            "source": "html",
        }

    if get_slide_file(slide_id, "yaml"):
        from src.utils.compiler import _load_song_yaml

        song = _load_song_yaml(slide_id)
        payload: dict[str, Any] = {"style": meta.get("style")}
        saved_options = meta.get("display_options")
        if isinstance(saved_options, dict) and saved_options:
            payload["options"] = saved_options
        result = _render_song_preview(song, payload)
        result.update({
            "id": meta.get("id", slide_id),
            "title": title,
            "source": "yaml",
        })
        return result

    marp_path = get_slide_file(slide_id, "marp")
    if marp_path:
        marp_markdown = Path(marp_path).read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory(prefix="band-deck-saved-preview-") as tmpdir:
            html_path = Path(tmpdir) / "preview.html"
            rendered_path = render_html(marp_markdown, output_path=html_path)
            html_content = Path(rendered_path).read_text(encoding="utf-8")
        return {
            "id": meta.get("id", slide_id),
            "title": title,
            "html_content": _inject_preview_css_overrides(html_content),
            "slide_count": _count_rendered_slides(html_content),
            "warnings": [],
            "source": "marp",
        }

    available_formats = sorted((meta.get("filenames") or {}).keys())
    raise SavedSlidePreviewError(
        "No previewable format is available for this slide",
        available_formats=available_formats,
    )


def _count_rendered_slides(html_content: str) -> int:
    """Count slide wrappers in a rendered Marp HTML deck."""
    svg_matches = re.findall(r"<svg\b[^>]*data-marpit-svg", html_content)
    if svg_matches:
        return len(svg_matches)
    section_matches = re.findall(r"<section\b", html_content)
    return max(len(section_matches), 1)


def _render_song_preview(song: SongYAML, payload: dict[str, Any]) -> dict[str, Any]:
    options = _options_from_payload(payload.get("options"))
    style = normalize_style(payload.get("style"))
    warnings = _preview_warnings(song)

    marp_markdown = generate_marp(song, style=style, options=options)

    with tempfile.TemporaryDirectory(prefix="band-deck-preview-") as tmpdir:
        html_path = Path(tmpdir) / "preview.html"
        rendered_path = render_html(marp_markdown, output_path=html_path)
        html_content = Path(rendered_path).read_text(encoding="utf-8")

    # Marp CLI strips body-selector rules from the frontmatter `<style>`
    # block (they never reach the rendered HTML), so we inject a fresh
    # <style> just before </head> after rendering. Without this override
    # the iframe body inherits Marp's default-theme ``#000`` and the
    # in-app preview looks like a black rectangle.
    html_content = _inject_preview_css_overrides(html_content)

    return {
        "html_content": html_content,
        "marp_markdown": marp_markdown,
        "warnings": warnings,
        "slide_count": _slide_count(song, options, style),
    }


def _inject_preview_css_overrides(html_content: str) -> str:
    """Pin the embedded preview iframe body to a light surface.

    Idempotent: does nothing if the override block is already present.
    Falls back to ``<body`` / end-of-document insertion when the rendered
    HTML lacks a ``</head>`` tag.
    """
    override_block = (
        '<style>body { background: #ffffff; color: #111827; }</style>'
    )
    if override_block in html_content:
        return html_content

    lowered = html_content.lower()
    head_end = lowered.find("</head>")
    if head_end != -1:
        return html_content[:head_end] + override_block + html_content[head_end:]

    body_start = lowered.find("<body")
    if body_start != -1:
        insert_at = body_start + len("<body")
        if html_content[insert_at] in (">", " "):
            return html_content[: insert_at + 1] + override_block + html_content[insert_at + 1:]

    return html_content + override_block


def _validate_song_for_regeneration(song: SongYAML) -> dict[str, Any]:
    from src.utils.yaml_api import validate_song_yaml_dict

    return validate_song_yaml_dict(song_to_dict(song))


def _song_from_payload(payload: dict[str, Any]) -> SongYAML:
    song_payload = payload.get("song")

    if song_payload is None and "title" in payload:
        song_payload = payload

    if not isinstance(song_payload, dict):
        raise ValueError("Song data is required")

    merged_song = dict(song_payload)

    for key in ("sections", "arrangement", "practice_notes"):
        if key not in merged_song and key in payload:
            merged_song[key] = payload[key]

    sections = _sections_from_payload(merged_song.get("sections"))
    arrangement = _arrangement_from_payload(merged_song.get("arrangement"), sections)
    arrangement = _expand_section_repeats(
        arrangement,
        _section_repeats_from_payload(merged_song.get("section_repeats")),
    )

    title = str(merged_song.get("title") or "").strip()
    if not title:
        raise ValueError("Song title is required")

    authors = _string_list(merged_song.get("authors")) or ["Unknown"]

    return SongYAML(
        title=title,
        authors=authors,
        license_number=_optional_string(merged_song.get("license_number")) or _optional_string(merged_song.get("ccli_number")),
        copyright=_optional_string(merged_song.get("copyright")),
        original_key=_optional_string(merged_song.get("original_key")) or "unknown",
        display_key=_optional_string(merged_song.get("display_key")),
        target_key=str(merged_song.get("target_key") or "unknown").strip() or "unknown",
        bpm=merged_song.get("bpm"),
        time_signature=_optional_string(merged_song.get("time_signature")),
        capo=_optional_string(merged_song.get("capo")),
        sections=sections,
        arrangement=arrangement,
        practice_notes=_practice_notes_from_payload(merged_song.get("practice_notes")),
        source_urls=_string_list(merged_song.get("source_urls")),
    )


def _sections_from_payload(sections_payload: Any) -> dict[str, SongSection]:
    if not isinstance(sections_payload, dict) or not sections_payload:
        raise ValueError("Song sections are required")

    sections: dict[str, SongSection] = {}
    for section_key, section_payload in sections_payload.items():
        if not isinstance(section_payload, dict):
            raise ValueError(f"Section '{section_key}' must be an object")

        name = str(section_payload.get("name") or section_payload.get("label") or section_key)
        section_type = str(section_payload.get("type") or _infer_section_type(name))
        lines_payload = section_payload.get("lines") or []
        lines = [_line_from_payload(line_payload) for line_payload in lines_payload]

        sections[name] = SongSection(
            name=name,
            type=section_type,
            lines=lines,
            repeat=int(section_payload.get("repeat") or 1),
            notes=_string_list(section_payload.get("notes")) or None,
        )

    return sections


def _line_from_payload(line_payload: Any) -> ChordProLine:
    if isinstance(line_payload, str):
        return parse_chordpro(line_payload)

    if not isinstance(line_payload, dict):
        raise ValueError("Section lines must be objects or ChordPro strings")

    chordpro_line = line_payload.get("chordpro") or line_payload.get("raw")
    if chordpro_line is not None:
        return parse_chordpro(str(chordpro_line))

    text = str(line_payload.get("text") or "")
    chords = [
        ChordPosition(
            chord=str(chord_payload.get("chord") or ""),
            position=int(chord_payload.get("position") or 0),
        )
        for chord_payload in line_payload.get("chords") or []
        if isinstance(chord_payload, dict)
    ]

    return ChordProLine(
        text=text,
        chords=chords,
        scriptures=scripture_spans_from_payload(line_payload.get("scriptures")),
    )


def _arrangement_from_payload(
    arrangement_payload: Any,
    sections: dict[str, SongSection],
) -> list[str]:
    if isinstance(arrangement_payload, dict):
        arrangement_payload = arrangement_payload.get("sequence")

    if arrangement_payload is None:
        return list(sections)

    if not isinstance(arrangement_payload, list):
        raise ValueError("Song arrangement must be a list")

    arrangement = [str(section_name) for section_name in arrangement_payload if section_name]
    if not arrangement:
        raise ValueError("Song arrangement is required")

    return arrangement


def _section_repeats_from_payload(repeats_payload: Any) -> dict[str, int]:
    """Read the editor's per-section repeat counts, clamped to 1-9."""
    if not isinstance(repeats_payload, dict):
        return {}
    counts: dict[str, int] = {}
    for section_name, raw_count in repeats_payload.items():
        if not section_name:
            continue
        try:
            count = int(raw_count)
        except (TypeError, ValueError):
            continue
        if count < 2:
            continue
        counts[str(section_name)] = min(count, 9)
    return counts


def _expand_section_repeats(
    arrangement: list[str],
    section_repeats: dict[str, int],
) -> list[str]:
    """Repeat each arrangement entry according to its section repeat count."""
    if not section_repeats:
        return arrangement
    expanded: list[str] = []
    for section_name in arrangement:
        expanded.extend([section_name] * section_repeats.get(section_name, 1))
    return expanded


def _options_from_payload(options_payload: Any) -> MarpOptions | None:
    if options_payload is None:
        return None

    if not isinstance(options_payload, dict):
        raise ValueError("Preview options must be an object")

    allowed_keys = {
        "show_metadata",
        "show_practice_notes",
        "font_size",
        "aspect_ratio",
        "max_lines_per_slide",
    }
    cleaned = {
        key: value for key, value in options_payload.items() if key in allowed_keys
    }
    font_size = cleaned.get("font_size")
    if isinstance(font_size, (int, float)) and not isinstance(font_size, bool):
        cleaned["font_size"] = f"{int(font_size)}px"
    elif isinstance(font_size, str):
        stripped = font_size.strip()
        if stripped.isdigit():
            cleaned["font_size"] = f"{stripped}px"
    max_lines = cleaned.get("max_lines_per_slide")
    if isinstance(max_lines, (int, float, str)) and not isinstance(max_lines, bool):
        try:
            parsed_lines = int(str(max_lines).strip())
        except (TypeError, ValueError):
            cleaned.pop("max_lines_per_slide", None)
        else:
            cleaned["max_lines_per_slide"] = clamp_lines_per_slide(parsed_lines)
    else:
        cleaned.pop("max_lines_per_slide", None)
    return MarpOptions(**cleaned)


def _preview_warnings(song: SongYAML) -> list[str]:
    missing_sections = [
        section_name for section_name in song.arrangement if section_name not in song.sections
    ]
    return [
        f"Arrangement references missing section: {section_name}"
        for section_name in missing_sections
    ]


def _slide_count(
    song: SongYAML,
    options: MarpOptions | None = None,
    style: str = "musician",
) -> int:
    resolved = options or MarpOptions()
    return song_slide_count(
        song,
        resolved.max_lines_per_slide,
        lyrics_only=normalize_style(style) == "audience",
    )


def _practice_notes_from_payload(practice_notes_payload: Any) -> dict[str, list[str]] | None:
    if not isinstance(practice_notes_payload, dict):
        return None

    return {
        str(key): _string_list(value)
        for key, value in practice_notes_payload.items()
        if _string_list(value)
    }


def _string_list(value: Any) -> list[str]:
    if value is None:
        return []

    if isinstance(value, list):
        return [str(item) for item in value if item is not None]

    if isinstance(value, str) and value.strip():
        return [value.strip()]

    return []


def _optional_string(value: Any) -> str | None:
    if value is None:
        return None

    resolved = str(value).strip()
    return resolved or None


def _infer_section_type(section_name: str) -> str:
    normalized = section_name.strip().lower().rstrip(".")

    if normalized.startswith("chorus") or normalized.startswith("pre-chorus"):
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
