"""Convert between ``SongYAML`` data and the canonical deck schema.

The canonical deck shape has top-level ``request``, ``metadata``, ``sources``,
``normalised_chordpro``, and ``arrangement`` mappings. This module translates
a ``SongYAML`` into that shape and back without changing lyric text or chord
positions. It also renders canonical YAML through the shared Marp generator.
"""

from __future__ import annotations

from typing import Any

from .chordpro_parser import (
    ChordPosition,
    ChordProLine,
    parse_chordpro,
    scripture_spans_from_payload,
)
from .marp_generator import MarpOptions, generate_marp, normalize_style
from .yaml_models import SongSection, SongYAML


DEFAULT_RENDER_OPTIONS: dict[str, Any] = {
    "mode": "practice",
    "chord_layout": "above_lyrics",
    "show_full_song_map": False,
    "show_pagination": False,
    "overflow_strategy": "split",
    "max_line_pairs_per_slide": 6,
    "continuation_labels": True,
}

ALLOWED_OUTPUT_FORMATS = ("yaml", "marp", "html", "pdf")

_CANONICAL_TYPE_BY_APP = {
    "verse": "verse",
    "chorus": "chorus",
    "bridge": "bridge",
    "intro": "intro",
    "instrumental": "instrumental",
    "tag": "tag",
    "pre-chorus": "pre-chorus",
    "outro": "ending",
    "interlude": "instrumental",
}

_APP_TYPE_BY_CANONICAL = {
    "verse": "verse",
    "chorus": "chorus",
    "bridge": "bridge",
    "intro": "intro",
    "instrumental": "instrumental",
    "tag": "instrumental",
    "pre-chorus": "chorus",
    "ending": "outro",
    "cue": "instrumental",
    "other": "verse",
}

_MISSING_SENTINELS = {"", "unknown", "none", "requires review", "requires-review"}
_INSTRUMENTAL_TYPES = {"intro", "instrumental", "ending"}


def canonical_from_song(
    song: SongYAML,
    *,
    request: dict[str, Any] | None = None,
    sources: dict[str, Any] | None = None,
    validation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Translate a ``SongYAML`` dataclass into the canonical deck shape.

    Args:
        song: The ``SongYAML`` model to translate.
        request: Optional request fields (artist, key, outputs, style).
        sources: Optional source records keyed by metadata/lyrics_chords/arrangement.
        validation: Optional validation fields to include in the canonical block.

    Returns:
        A dictionary with the canonical top-level blocks. Missing metadata
        fields are filled with ``unknown`` or review markers so the strict
        canonical contract accepts the result.
    """
    request_data = dict(request or {})
    title = str(song.title or "").strip() or "Unknown Title"
    authors = [str(author) for author in song.authors if str(author).strip()] or ["Unknown"]
    source_urls = list(dict.fromkeys(str(url) for url in song.source_urls if url))

    original_key = _canonical_key(song.original_key)
    target_key = _canonical_key(song.target_key)
    outputs = _normalized_outputs(request_data.get("outputs") or request_data.get("formats"))
    style = normalize_style(request_data.get("style"))
    search_name = str(request_data.get("song") or request_data.get("search_name") or title)
    artist = request_data.get("artist") or (
        song.authors[0] if song.authors else None
    )

    supplied_sources = sources if isinstance(sources, dict) else {}
    metadata_sources = supplied_sources.get("metadata") or _source_records(
        source_urls, "Song source"
    )
    lyrics_sources = supplied_sources.get("lyrics_chords") or _source_records(
        source_urls, "Song source"
    )
    arrangement_sources = supplied_sources.get("arrangement") or [
        {
            "label": "Derived from song sections",
            "url": None,
            "confidence": "uncertain",
            "copyright_sensitive": False,
        }
    ]

    metadata_notes: list[str] = []
    if any(
        isinstance(item, dict) and item.get("copyright_sensitive") is True
        for item in lyrics_sources
    ):
        metadata_notes.append("Internet-sourced lyrics and chords need copyright and licence review.")
    for label, value in (
        ("license number", song.license_number),
        ("copyright", song.copyright),
    ):
        if value in (None, ""):
            metadata_notes.append(f"The {label} is unknown and needs review.")
    for label, value in (
        ("original key", original_key),
        ("target key", target_key),
    ):
        if value == "unknown":
            metadata_notes.append(f"The {label} is unknown and needs review.")


    metadata_block: dict[str, Any] = {
        "title": title,
        "search_name": search_name,
        "artist": artist,
        "canonical_title": title,
        "alternate_titles": [],
        "authors": authors,
        "license_number": song.license_number if song.license_number not in (None, "") else "unknown",
        "copyright": song.copyright if song.copyright not in (None, "") else "requires review",
        "original_key": original_key,
        "target_key": target_key,
        "bpm": song.bpm if song.bpm is not None else "unknown",
        "time_signature": song.time_signature if song.time_signature not in (None, "") else "unknown",
        "capo": song.capo if song.capo not in (None, "") else "none",
        "confidence": "requires-review",
        "source_urls": source_urls,
        "notes": metadata_notes,
    }

    sections: dict[str, Any] = {}
    for section_name, section in song.sections.items():
        canonical_type = _CANONICAL_TYPE_BY_APP.get(str(section.type).lower(), "other")
        section_payload: dict[str, Any] = {
            "type": canonical_type,
            "label": section.name or section_name,
            "display_title": section.name or section_name,
            "lyric_status": "instrumental" if canonical_type in _INSTRUMENTAL_TYPES else "unknown",
            "lines": [_canonical_line(line) for line in section.lines],
            "repeat": max(int(section.repeat or 1), 1),
        }
        if str(section.type) != canonical_type:
            section_payload["app_type"] = str(section.type)
        if section.notes is not None:
            section_payload["notes"] = [str(note) for note in section.notes]
        sections[str(section.name or section_name)] = section_payload

    sequence = [
        {"section": str(name)}
        for name in song.arrangement
        if str(name).strip()
    ]
    if not sequence:
        sequence = [{"section": str(name)} for name in sections]
    if not sequence:
        raise ValueError("Song requires at least one section to build a canonical deck.")

    request_block = {
        "title": title,
        "artist": artist,
        "search_name": search_name,
        "style": style,
        "requested_key": _canonical_key(
            request_data.get("key") or request_data.get("target_key") or target_key
        ),
        "requested_outputs": outputs,
        "provided_metadata": {
            key: value
            for key, value in request_data.items()
            if key not in {"song", "title", "artist", "key", "target_key", "style", "outputs", "formats"}
        },
    }

    transposition_requested = bool(
        request_data.get("key")
        or request_data.get("target_key")
        or (
            original_key != target_key
            and original_key != "unknown"
            and target_key != "unknown"
        )
    )
    transposition_review = bool(
        transposition_requested
        and (original_key == "unknown" or target_key == "unknown")
    )

    validation_block = _validation_block(validation, metadata_notes, lyrics_sources)

    canonical: dict[str, Any] = {
        "request": request_block,
        "metadata": metadata_block,
        "sources": {
            "metadata": metadata_sources,
            "lyrics_chords": lyrics_sources,
            "arrangement": arrangement_sources,
        },
        "normalised_chordpro": {
            "source_format": "structured",
            "transposition": {
                "requested": transposition_requested,
                "from_key": original_key,
                "to_key": target_key,
                "method": "semitone shift" if transposition_requested and not transposition_review else None,
                "review_required": transposition_review,
            },
            "sections": sections,
        },
        "arrangement": {
            "source": "source-derived",
            "sequence": sequence,
        },
        "render": dict(DEFAULT_RENDER_OPTIONS),
        "deck": {
            "output_formats": outputs,
            "style": style,
            "slides": {
                "include_overview": True,
                "include_final_review": False,
                "density": "standard",
            },
        },
        "validation": validation_block,
        "verification": {
            "lyrics": "unverified",
            "chords": "unverified",
            "ccli": "unverified",
            "checked_by": None,
            "checked_date": None,
        },
    }
    if song.practice_notes:
        canonical["practice_notes"] = {
            str(key): [str(note) for note in notes]
            for key, notes in song.practice_notes.items()
            if notes
        }
    return canonical


def marp_from_canonical(
    canonical: dict[str, Any],
    *,
    style: str | None = None,
    options: MarpOptions | None = None,
) -> str:
    """Render canonical deck YAML with the shared Marp generator.

    The shared renderer is the single source of truth for slide layout.
    Canonical ``request.style`` or ``deck.style`` selects the style
    (``musician`` by default). Top-level ``render`` supports the global
    options ``max_line_pairs_per_slide`` and ``font_size_px`` (or
    ``chart_font_px``). Other legacy render options remain accepted in YAML
    for compatibility but do not change the layout.
    """
    song = song_from_canonical(canonical)
    resolved_style = normalize_style(
        style if style is not None else _canonical_style(canonical)
    )
    resolved_options = (
        options if options is not None else _canonical_marp_options(canonical)
    )
    return generate_marp(song, style=resolved_style, options=resolved_options)


def song_from_canonical(canonical: dict[str, Any]) -> SongYAML:
    """Translate a canonical deck mapping back into a ``SongYAML`` dataclass."""
    if not isinstance(canonical, dict):
        raise ValueError("Canonical deck must be a mapping")

    request = canonical.get("request")
    metadata = canonical.get("metadata")
    sources = canonical.get("sources")
    normalised = canonical.get("normalised_chordpro")
    arrangement = canonical.get("arrangement")

    if not isinstance(request, dict):
        raise ValueError("Canonical deck requires a 'request' mapping")
    if not isinstance(metadata, dict):
        raise ValueError("Canonical deck requires a 'metadata' mapping")
    if not isinstance(sources, dict):
        raise ValueError("Canonical deck requires a 'sources' mapping")
    if not isinstance(normalised, dict) or not isinstance(normalised.get("sections"), dict):
        raise ValueError("Canonical deck requires 'normalised_chordpro.sections'")
    if not isinstance(arrangement, dict) or not isinstance(arrangement.get("sequence"), list):
        raise ValueError("Canonical deck requires 'arrangement.sequence'")

    title_value = metadata.get("title") or request.get("title")
    title = str(title_value or "").strip()
    if not title:
        raise ValueError("Canonical deck title is required")

    raw_authors = metadata.get("authors")
    if isinstance(raw_authors, list):
        authors = [str(author).strip() for author in raw_authors if str(author).strip()]
    elif raw_authors:
        authors = [str(raw_authors).strip()]
    else:
        authors = []
    authors = authors or ["Unknown"]

    sections: dict[str, SongSection] = {}
    for section_key, section_payload in normalised["sections"].items():
        if not isinstance(section_payload, dict):
            continue
        canonical_type = str(section_payload.get("type") or "other").lower()
        section_type = str(
            section_payload.get("app_type")
            or _APP_TYPE_BY_CANONICAL.get(canonical_type, "verse")
        )
        section_name = str(
            section_payload.get("label")
            or section_payload.get("display_title")
            or section_key
        )
        lines = _lines_from_section_payload(section_payload)
        notes_payload = section_payload.get("notes")
        notes = _optional_string_list(notes_payload)
        sections[section_name] = SongSection(
            name=section_name,
            type=section_type,
            lines=lines,
            repeat=max(int(section_payload.get("repeat") or 1), 1),
            notes=notes,
        )

    sequence: list[str] = []
    for entry in arrangement["sequence"]:
        if isinstance(entry, str) and entry.strip():
            sequence.append(entry.strip())
        elif isinstance(entry, dict):
            section_name = str(entry.get("section") or entry.get("name") or "").strip()
            if section_name:
                sequence.append(section_name)
    if not sequence:
        sequence = list(sections)

    practice_notes: dict[str, list[str]] | None = None
    raw_notes = canonical.get("practice_notes")
    if isinstance(raw_notes, dict):
        cleaned_notes = {
            str(key): notes
            for key, value in raw_notes.items()
            if (notes := _string_list(value))
        }
        practice_notes = cleaned_notes or None

    source_urls = _source_urls_from_canonical(metadata, sources)
    original_key = _decoded_optional(metadata.get("original_key"))
    target_key = _decoded_optional(metadata.get("target_key")) or "unknown"

    return SongYAML(
        title=title,
        authors=authors,
        license_number=_decoded_optional(metadata.get("license_number")),
        copyright=_decoded_optional(metadata.get("copyright")),
        original_key=original_key,
        target_key=str(target_key),
        bpm=_decoded_bpm(metadata.get("bpm")),
        time_signature=_decoded_optional(metadata.get("time_signature")),
        capo=_decoded_optional(metadata.get("capo")),
        sections=sections,
        arrangement=sequence,
        practice_notes=practice_notes,
        source_urls=source_urls,
    )


def _canonical_style(canonical: dict[str, Any]) -> str | None:
    request = canonical.get("request")
    if isinstance(request, dict) and request.get("style"):
        return str(request["style"])
    deck = canonical.get("deck")
    if isinstance(deck, dict) and deck.get("style"):
        return str(deck["style"])
    return None


def _canonical_marp_options(canonical: dict[str, Any]) -> MarpOptions | None:
    render: dict[str, Any] = {}
    deck = canonical.get("deck")
    if isinstance(deck, dict) and isinstance(deck.get("render"), dict):
        render.update(deck["render"])
    if isinstance(canonical.get("render"), dict):
        render.update(canonical["render"])

    kwargs: dict[str, Any] = {}
    max_lines = _positive_int(render.get("max_line_pairs_per_slide"))
    if max_lines is not None:
        kwargs["max_lines_per_slide"] = max_lines

    font_size = _font_size_css(
        render.get("font_size_px", render.get("chart_font_px"))
    )
    if font_size is not None:
        kwargs["font_size"] = font_size

    if isinstance(render.get("show_metadata"), bool):
        kwargs["show_metadata"] = render["show_metadata"]
    if isinstance(render.get("show_practice_notes"), bool):
        kwargs["show_practice_notes"] = render["show_practice_notes"]
    aspect_ratio = render.get("aspect_ratio")
    if isinstance(aspect_ratio, str) and aspect_ratio.strip():
        kwargs["aspect_ratio"] = aspect_ratio.strip()

    return MarpOptions(**kwargs) if kwargs else None


def _positive_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _font_size_css(value: Any) -> str | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return f"{int(value)}px"
    text = str(value).strip()
    if not text:
        return None
    return f"{text}px" if text.isdigit() else text


def _canonical_key(value: Any) -> str:
    if value in (None, ""):
        return "unknown"
    text = str(value).strip()
    if not text or text.lower() in {"unknown", "none"}:
        return "unknown"
    return text


def _normalized_outputs(raw: Any) -> list[str]:
    if raw is None:
        values = ["yaml", "marp", "html"]
    elif isinstance(raw, str):
        values = [part.strip() for part in raw.split(",") if part.strip()]
    elif isinstance(raw, list):
        values = [str(item).strip() for item in raw if str(item).strip()]
    else:
        values = []
    outputs = [item for item in dict.fromkeys(values) if item in ALLOWED_OUTPUT_FORMATS]
    return outputs or ["yaml", "marp", "html"]


def _source_records(urls: list[str], label: str) -> list[dict[str, Any]]:
    records = [
        {
            "label": label,
            "url": url or None,
            "confidence": "uncertain",
            "copyright_sensitive": True,
        }
        for url in urls
    ]
    if records:
        return records
    return [
        {
            "label": f"{label} (source not recorded)",
            "url": None,
            "confidence": "unknown",
            "copyright_sensitive": True,
        }
    ]


def _canonical_line(line: ChordProLine) -> dict[str, Any]:
    return {"chordpro": line.to_chordpro_text()}


def _validation_block(
    validation: dict[str, Any] | None,
    metadata_notes: list[str],
    lyrics_sources: list[Any],
) -> dict[str, Any]:
    notes = list(metadata_notes)
    for source in lyrics_sources:
        if not isinstance(source, dict):
            continue
        if str(source.get("copyright_sensitive", "")).lower() == "true":
            note = "Verify copyright and licence for internet-sourced lyrics and chords."
            if note not in notes:
                notes.append(note)
    block: dict[str, Any] = {
        "status": "draft",
        "warnings": [],
        "human_review_required": notes,
        "fit_checks": [],
        "copyright_checks": [],
        "render_checks": [],
    }
    if isinstance(validation, dict):
        for key, value in validation.items():
            if key == "human_review_required":
                existing = [str(item) for item in (value or []) if str(item).strip()]
                block["human_review_required"] = list(dict.fromkeys([*existing, *notes]))
            elif value is not None:
                block[key] = value
    return block


def _lines_from_section_payload(section_payload: dict[str, Any]) -> list[ChordProLine]:
    lines = [
        _line_from_canonical(line_payload)
        for line_payload in (section_payload.get("lines") or [])
    ]
    bar_lines = _bar_lines_from_section(section_payload)
    if not bar_lines:
        return lines
    if not lines:
        return bar_lines

    keys = list(section_payload.keys())
    if (
        "bars" in keys
        and "lines" in keys
        and keys.index("bars") > keys.index("lines")
    ):
        return [*lines, *bar_lines]
    return [*bar_lines, *lines]


def _bar_lines_from_section(section_payload: dict[str, Any]) -> list[ChordProLine]:
    bars = section_payload.get("bars")
    if not isinstance(bars, list) or not bars:
        return []

    section_render = section_payload.get("render")
    bars_per_line = 1
    if isinstance(section_render, dict):
        bars_per_line = _positive_int(section_render.get("bars_per_line")) or 1

    rows: list[str] = []
    for index in range(0, len(bars), bars_per_line):
        chunk = bars[index : index + bars_per_line]
        if len(chunk) == 1:
            rows.append(_single_bar_text(chunk[0]))
            continue
        cells = [_bar_cell_text(bar) for bar in chunk]
        rows.append("| " + " | ".join(cells) + " |" if any(cells) else "| |")

    return [ChordProLine(text=row, chords=[]) for row in rows]


def _bar_cell_text(bar: Any) -> str:
    if isinstance(bar, list):
        return " ".join(str(cell) for cell in bar)
    if bar is None:
        return ""
    return str(bar)


def _single_bar_text(bar: Any) -> str:
    if isinstance(bar, list):
        if not bar:
            return "| |"
        return f"| {' '.join(str(cell) for cell in bar)} |"
    if bar is None:
        return "| |"
    return str(bar)


def _line_from_canonical(line_payload: Any) -> ChordProLine:
    if isinstance(line_payload, str):
        return parse_chordpro(line_payload)
    if not isinstance(line_payload, dict):
        raise ValueError(f"Unsupported canonical line: {line_payload!r}")

    chordpro = line_payload.get("chordpro")
    if isinstance(chordpro, str):
        return parse_chordpro(chordpro)

    text = str(line_payload.get("text") or "")
    chords: list[ChordPosition] = []
    for chord_payload in line_payload.get("chords") or []:
        if isinstance(chord_payload, dict):
            chords.append(
                ChordPosition(
                    chord=str(chord_payload.get("chord") or ""),
                    position=int(chord_payload.get("position") or 0),
                )
            )
        elif isinstance(chord_payload, str) and chord_payload.strip():
            chords.append(ChordPosition(chord=chord_payload.strip(), position=0))
    return ChordProLine(
        text=text,
        chords=chords,
        scriptures=scripture_spans_from_payload(line_payload.get("scriptures")),
    )


def _string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    if isinstance(value, str):
        text = value.strip()
        return [text] if text else []
    if value is None:
        return []
    text = str(value).strip()
    return [text] if text else []


def _optional_string_list(value: Any) -> list[str] | None:
    notes = _string_list(value)
    return notes or None


def _decoded_optional(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        if text.lower() in _MISSING_SENTINELS:
            return None
        return text
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return value


def _decoded_bpm(value: Any) -> Any:
    decoded = _decoded_optional(value)
    if decoded is None:
        return None
    try:
        return int(decoded)
    except (TypeError, ValueError):
        return None


def _source_urls_from_canonical(metadata: dict[str, Any], sources: dict[str, Any]) -> list[str]:
    urls: list[str] = []
    metadata_urls = metadata.get("source_urls")
    if isinstance(metadata_urls, list):
        urls.extend(str(url) for url in metadata_urls if url)
    for category in ("metadata", "lyrics_chords"):
        records = sources.get(category)
        if not isinstance(records, list):
            continue
        for record in records:
            if isinstance(record, dict) and record.get("url"):
                urls.append(str(record["url"]))
    return list(dict.fromkeys(urls))
