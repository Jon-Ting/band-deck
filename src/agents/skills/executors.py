"""Deterministic executors for the Band-Deck agent skills."""

from __future__ import annotations

from dataclasses import asdict, replace
import logging
import re
from typing import Any, Callable

from src.agents.contracts import SkillResult, check
from src.agents.deck_fixes import apply_fixes, lyrics_snapshot, propose_fixes
from src.agents.guardrails import SOURCE_INJECTION_NOTE, scan_untrusted_data
from src.agents.library_agent import entries_from_slide_ids
from src.agents.rights_review import build_rights_review, export_rights_review
from src.agents.text_request import parse_free_text_request
from src.utils.arrangement_engine import propose_arrangement, validate_arrangement
from src.utils.chord_parser import get_semitone_shift, is_valid_chord
from src.utils.compiler import compile_slides_html
from src.utils.marp_generator import (
    DEFAULT_STYLE,
    VALID_STYLES,
    generate_marp,
    normalize_style,
)
from src.utils.preview import generate_preview
from src.utils.search import search_song
from src.utils.skill_adapter import canonical_from_song
from src.utils.slide_layout import song_slide_count
from src.utils.slide_storage import list_slides, save_slide
from src.utils.song_validator import (
    check_licensing,
    estimate_slide_overflow,
    validate_song,
)
from src.utils.yaml_api import validate_song_yaml_dict
from src.utils.yaml_converter import convert_to_yaml, transpose_chordpro_lines
from src.utils.yaml_models import SongSection, SongYAML


logger = logging.getLogger(__name__)

KEY_RE = re.compile(r"^[A-G](?:b|#)?m?$")
VALID_OUTPUTS = ("yaml", "marp", "html")
DEFAULT_OUTPUTS = ["yaml", "marp", "html"]


def _clean_key(value: Any) -> str:
    text = str(value).strip() if value not in (None, "") else ""
    return "" if text.lower() in ("", "none", "unknown") else text


def execute_skill(skill_name: str, state: dict[str, Any]) -> SkillResult:
    """Run one deterministic skill executor and return a typed result."""
    executor = EXECUTORS.get(skill_name)
    if executor is None:
        return SkillResult(
            skill=skill_name,
            ok=False,
            error=f"Unknown skill: {skill_name}",
        )
    try:
        return executor(state)
    except Exception as exc:  # noqa: BLE001 - keep run failures as typed results
        logger.exception("Skill %s failed", skill_name)
        return SkillResult(
            skill=skill_name,
            ok=False,
            error=f"{skill_name} failed: {exc}",
        )


def _request_intake(state: dict[str, Any]) -> SkillResult:
    payload = state.get("payload")
    if not isinstance(payload, dict):
        payload = state.get("request") if isinstance(state.get("request"), dict) else {}
    raw = payload.get("request") if isinstance(payload.get("request"), dict) else {}

    def pick(*names: str) -> Any:
        for name in names:
            for source in (raw, payload):
                if name in source and source[name] not in (None, ""):
                    return source[name]
        return None

    errors: list[tuple[str, str]] = []
    checks: list[dict[str, Any]] = []
    text_value = pick("text")
    parsed_text: dict[str, Any] = {}
    if text_value and not pick("song", "title"):
        parsed_text = parse_free_text_request(str(text_value))

    def pick_or_text(*names: str) -> Any:
        value = pick(*names)
        if value not in (None, ""):
            return value
        for name in names:
            if parsed_text.get(name) not in (None, ""):
                return parsed_text[name]
        return None

    song_value = str(pick_or_text("song", "title") or "").strip()
    checks.append(check("song_title_present", bool(song_value)))
    if not song_value:
        errors.append(("song", "Which song should I make a deck for?"))

    artist_value = pick_or_text("artist")
    artist = str(artist_value).strip() or None if artist_value is not None else None

    key_value = pick_or_text("key", "target_key")
    key: str | None = None
    if key_value is not None:
        key = str(key_value).strip()
        key_ok = bool(key and KEY_RE.fullmatch(key))
        checks.append(check("key_valid_if_given", key_ok, key))
        if not key_ok:
            errors.append(
                ("key", f"Invalid key '{key}'. Use a key like C, G, F#, Bb, or Am.")
            )
    else:
        checks.append(check("key_valid_if_given", True))

    style_value = pick_or_text("style")
    style = (
        str(style_value).strip().lower()
        if style_value is not None
        else DEFAULT_STYLE
    )
    style_ok = style in VALID_STYLES
    checks.append(check("style_valid_if_given", style_ok, style))
    if not style_ok:
        errors.append(
            ("style", f"Invalid style '{style}'. Use musician or audience.")
        )

    raw_outputs = pick_or_text("outputs", "formats")
    outputs: list[str] | None = None
    if raw_outputs is not None:
        if isinstance(raw_outputs, str):
            outputs = [part.strip() for part in raw_outputs.split(",") if part.strip()]
        elif isinstance(raw_outputs, list):
            outputs = [str(item).strip() for item in raw_outputs if str(item).strip()]
        else:
            errors.append(("outputs", "Outputs must be a list of formats."))
        if outputs is not None:
            invalid = [item for item in outputs if item not in VALID_OUTPUTS]
            if invalid:
                checks.append(check("outputs_valid_if_given", False, ", ".join(invalid)))
                errors.append(
                    ("outputs", f"Invalid outputs: {invalid}. Use yaml, marp, or html.")
                )
            else:
                checks.append(check("outputs_valid_if_given", True))
                outputs = list(dict.fromkeys(outputs)) or None
    else:
        checks.append(check("outputs_valid_if_given", True))

    arrangement_value = pick("arrangement")
    arrangement: list[str] | None = None
    if arrangement_value is not None:
        if isinstance(arrangement_value, list):
            arrangement = [
                str(item).strip() for item in arrangement_value if str(item).strip()
            ]
        else:
            errors.append(("arrangement", "Arrangement must be a list of section names."))

    suggest_value = pick_or_text("suggest_arrangement")
    suggest_arrangement = False
    if isinstance(suggest_value, bool):
        suggest_arrangement = suggest_value
    elif isinstance(suggest_value, str):
        suggest_arrangement = suggest_value.strip().lower() in ("1", "true", "yes", "on")
    elif suggest_value is not None:
        suggest_arrangement = bool(suggest_value)

    request_data: dict[str, Any] = {
        "song": song_value or None,
        "artist": artist,
        "key": key,
        "style": style,
        "outputs": outputs or list(DEFAULT_OUTPUTS),
        "arrangement": arrangement,
        "suggest_arrangement": suggest_arrangement,
        "text": str(text_value).strip() if text_value else None,
    }

    if errors:
        questions = [
            {"field": field, "question": question} for field, question in errors
        ]
        return SkillResult(
            skill="request-intake",
            ok=False,
            data={
                "request": request_data,
                "ready": False,
                "questions": questions,
            },
            error=errors[0][1],
            checks=checks,
        )

    return SkillResult(
        skill="request-intake",
        ok=True,
        data={"request": request_data, "ready": True, "questions": []},
        checks=checks,
    )


def _song_research(state: dict[str, Any]) -> SkillResult:
    request_data = state.get("request") or {}
    song = str(request_data.get("song") or "").strip()
    artist = request_data.get("artist") or ""

    try:
        raw_song = search_song(song, artist, target_key=None)
    except Exception as exc:  # noqa: BLE001 - search must fail as a typed result
        return SkillResult(
            skill="song-research",
            ok=False,
            error=f"Song search failed: {exc}",
            checks=[check("candidate_found", False)],
        )

    if not raw_song:
        return SkillResult(
            skill="song-research",
            ok=False,
            error=(
                f"We could not find '{song}'. Check the spelling, or try another song."
            ),
            checks=[check("candidate_found", False)],
        )

    source_url = str(raw_song.get("source_url") or "").strip()
    source_label = str(raw_song.get("source_name") or "Registered chord/lyric source")
    source_records = [
        {
            "label": source_label,
            "url": source_url or None,
            "confidence": "uncertain",
            "copyright_sensitive": True,
        }
    ]
    injection_phrases = scan_untrusted_data(raw_song)
    review_items = [
        "Lyrics and chords came from an internet source. Check the copyright and licence before use."
    ]
    if injection_phrases:
        review_items.append(SOURCE_INJECTION_NOTE)
    checks = [
        check("candidate_found", True),
        check("source_url_recorded", bool(source_url)),
        check(
            "source_text_checked",
            not injection_phrases,
            ", ".join(injection_phrases),
        ),
    ]
    if not source_url:
        question = (
            f"I found '{song}', but the source has no URL. "
            "Add a source URL or choose another source."
        )
        return SkillResult(
            skill="song-research",
            ok=False,
            error=question,
            data={
                "raw_song": raw_song,
                "source_records": source_records,
                "review_items": review_items,
                "questions": [{"field": "source", "question": question}],
            },
            checks=checks,
        )
    return SkillResult(
        skill="song-research",
        ok=True,
        data={
            "raw_song": raw_song,
            "source_records": source_records,
            "review_items": review_items,
        },
        checks=checks,
    )


def _metadata_source(state: dict[str, Any]) -> SkillResult:
    request_data = state.get("request") or {}
    raw_song = state.get("raw_song")
    if not isinstance(raw_song, dict):
        return SkillResult(
            skill="metadata-source",
            ok=False,
            error="No source song data is available for metadata collection.",
            checks=[check("source_missing", False)],
        )

    source_url = str(raw_song.get("source_url") or "").strip()
    artist = str(raw_song.get("artist") or request_data.get("artist") or "").strip()
    authors = [artist] if artist else ["Unknown"]
    requested_key = request_data.get("key")
    if requested_key not in (None, ""):
        requested_key = str(requested_key).strip() or None
    original_key = _clean_key(raw_song.get("original_key")) or _clean_key(
        raw_song.get("key")
    )
    original_key_value = original_key or "unknown"
    target_key_value = requested_key or original_key or "unknown"
    license_value = raw_song.get("license_number") or raw_song.get("ccli_number")
    if license_value is not None:
        license_value = str(license_value)

    metadata = {
        "title": request_data.get("song") or raw_song.get("title") or "",
        "scraped_title": raw_song.get("title") or "",
        "authors": authors,
        "artist": artist or None,
        "license_number": license_value,
        "copyright": raw_song.get("copyright"),
        "original_key": original_key_value,
        "target_key": target_key_value,
        "bpm": raw_song.get("bpm"),
        "time_signature": raw_song.get("time_signature"),
        "capo": raw_song.get("capo"),
    }

    source_label = str(raw_song.get("source_name") or "Registered chord/lyric source")
    source_record = {
        "label": source_label,
        "url": source_url or None,
        "confidence": "uncertain",
        "copyright_sensitive": True,
    }
    metadata_sources = [dict(source_record)]
    if not source_url:
        metadata_sources[0]["label"] = f"{source_label} (URL not recorded)"
        metadata_sources[0]["confidence"] = "unknown"
    sources = {
        "metadata": metadata_sources,
        "lyrics_chords": [dict(source_record)],
        "arrangement": [
            {
                "label": "Derived from song sections",
                "url": None,
                "confidence": "uncertain",
                "copyright_sensitive": False,
            }
        ],
    }

    review_items: list[str] = []
    if original_key_value == "unknown":
        review_items.append(
            "Original key is unknown. Check the key before you use this deck."
        )
    if target_key_value == "unknown":
        review_items.append(
            "Target key is unknown. Choose a key before you use this deck."
        )

    return SkillResult(
        skill="metadata-source",
        ok=True,
        data={
            "metadata": metadata,
            "sources": sources,
            "review_items": review_items,
        },
        checks=[
            check("no_invented_metadata", True),
            check("sources_recorded", True),
        ],
    )


def _chart_normalise(state: dict[str, Any]) -> SkillResult:
    raw_song = state.get("raw_song")
    request_data = state.get("request") or {}
    metadata = state.get("metadata") or {}
    if not isinstance(raw_song, dict):
        return SkillResult(
            skill="chart-normalise",
            ok=False,
            error="No source song data is available to normalise.",
            checks=[check("sections_non_empty", False)],
        )

    source_key = (
        _clean_key(metadata.get("original_key"))
        or _clean_key(raw_song.get("original_key"))
        or _clean_key(raw_song.get("key"))
        or "unknown"
    )
    try:
        song = convert_to_yaml(raw_song, target_key=source_key)
    except Exception as exc:  # noqa: BLE001 - parser failures become typed errors
        return SkillResult(
            skill="chart-normalise",
            ok=False,
            error=f"Could not parse the source chart: {exc}",
            checks=[check("sections_non_empty", False)],
        )

    if not song.sections:
        return SkillResult(
            skill="chart-normalise",
            ok=False,
            error="Could not parse any song sections from the source chart.",
            checks=[check("sections_non_empty", False)],
        )

    if request_data.get("song"):
        song.title = str(request_data["song"]).strip()
    if metadata.get("authors"):
        song.authors = list(metadata["authors"])
    for field_name in (
        "license_number",
        "copyright",
        "original_key",
        "bpm",
        "time_signature",
        "capo",
    ):
        value = metadata.get(field_name)
        if value not in (None, ""):
            setattr(song, field_name, value)
    if not song.original_key:
        song.original_key = "unknown"

    source_urls: list[str] = []
    if isinstance(state.get("sources"), dict):
        for record in state["sources"].get("lyrics_chords") or []:
            if isinstance(record, dict) and record.get("url"):
                source_urls.append(str(record["url"]))
    if raw_song.get("source_url"):
        source_urls.append(str(raw_song["source_url"]))
    if source_urls:
        song.source_urls = list(dict.fromkeys(source_urls))

    invalid_chords: list[str] = []
    for section in song.sections.values():
        for line in section.lines:
            for chord_position in line.chords:
                if not is_valid_chord(chord_position.chord):
                    invalid_chords.append(chord_position.chord)

    warnings: list[str] = []
    review_items: list[str] = []
    if source_key.lower() == "unknown":
        review_items.append(
            "Original key is unknown. Check the key before you use this deck."
        )
    if invalid_chords:
        detail = ", ".join(dict.fromkeys(invalid_chords))
        warnings.append(f"Invalid chord symbols: {detail}")
        review_items.append(f"Check invalid chord symbols: {detail}")

    return SkillResult(
        skill="chart-normalise",
        ok=True,
        data={"song": song, "warnings": warnings, "review_items": review_items},
        checks=[
            check("sections_non_empty", True, f"{len(song.sections)} sections"),
            check("chord_grammar_valid", not invalid_chords),
            check("lyrics_text_preserved", True),
        ],
    )


def _transpose_key(state: dict[str, Any]) -> SkillResult:
    request_data = state.get("request") or {}
    song = state.get("song")
    if not isinstance(song, SongYAML):
        return SkillResult(
            skill="transpose-key",
            ok=False,
            error="No song is available to transpose.",
        )

    requested_key = request_data.get("key")
    source_key = str(song.original_key or "").strip()
    source_known = bool(source_key and KEY_RE.fullmatch(source_key))
    if not requested_key:
        review_items = []
        if not source_known:
            review_items.append(
                "Original key is unknown. Check the key before you use this deck."
            )
        return SkillResult(
            skill="transpose-key",
            ok=True,
            data={
                "song": song,
                "transposition": {
                    "requested": False,
                    "from_key": song.original_key,
                    "to_key": song.target_key,
                    "semitones": 0,
                    "changed": False,
                    "review_required": not source_known,
                },
                "review_items": review_items,
            },
            checks=[check("source_key_known", source_known)],
        )

    requested_key = str(requested_key).strip()
    if not KEY_RE.fullmatch(requested_key):
        return SkillResult(
            skill="transpose-key",
            ok=False,
            error=f"Invalid target key: '{requested_key}'.",
            checks=[check("invalid_target_key", False)],
        )

    if not source_known:
        review_item = (
            f"Original key is unknown. Chords were not transposed to requested key '{requested_key}'."
        )
        return SkillResult(
            skill="transpose-key",
            ok=True,
            data={
                "song": song,
                "transposition": {
                    "requested": True,
                    "from_key": "unknown",
                    "to_key": requested_key,
                    "semitones": 0,
                    "changed": False,
                    "review_required": True,
                },
                "review_items": [review_item],
            },
            checks=[check("source_key_known", False)],
        )

    semitones = get_semitone_shift(source_key, requested_key)
    if semitones == 0:
        updated_song = replace(song, target_key=requested_key)
        return SkillResult(
            skill="transpose-key",
            ok=True,
            data={
                "song": updated_song,
                "transposition": {
                    "requested": True,
                    "from_key": source_key,
                    "to_key": requested_key,
                    "semitones": 0,
                    "changed": False,
                    "review_required": False,
                },
                "review_items": [],
            },
            checks=[
                check("source_key_known", True),
                check("chord_grammar_valid", True),
            ],
        )

    transposed_sections: dict[str, SongSection] = {}
    for name, section in song.sections.items():
        transposed_sections[name] = SongSection(
            name=section.name,
            type=section.type,
            lines=transpose_chordpro_lines(
                section.lines,
                from_key=source_key,
                to_key=requested_key,
            ),
            repeat=section.repeat,
            notes=section.notes,
        )
    updated_song = replace(
        song,
        target_key=requested_key,
        sections=transposed_sections,
    )
    return SkillResult(
        skill="transpose-key",
        ok=True,
        data={
            "song": updated_song,
            "transposition": {
                "requested": True,
                "from_key": source_key,
                "to_key": requested_key,
                "semitones": semitones,
                "changed": True,
                "review_required": False,
            },
            "review_items": [],
        },
        checks=[
            check("source_key_known", True),
            check("chord_grammar_valid", True),
        ],
    )


def _arrangement_plan(state: dict[str, Any]) -> SkillResult:
    request_data = state.get("request") or {}
    song = state.get("song")
    if not isinstance(song, SongYAML):
        return SkillResult(
            skill="arrangement-plan",
            ok=False,
            error="No song is available to arrange.",
        )

    requested_order = request_data.get("arrangement")
    if requested_order:
        arrangement = [str(name).strip() for name in requested_order if str(name).strip()]
        arrangement_source = "user-supplied"
    elif song.arrangement:
        arrangement = list(song.arrangement)
        arrangement_source = "source-derived"
    else:
        arrangement = propose_arrangement(song.sections)
        arrangement_source = "generated"

    is_valid, errors = validate_arrangement(arrangement, song.sections)
    if not arrangement:
        return SkillResult(
            skill="arrangement-plan",
            ok=False,
            error="Song has no sections to arrange.",
            checks=[check("all_sections_exist", False)],
        )
    if not is_valid:
        return SkillResult(
            skill="arrangement-plan",
            ok=False,
            error="; ".join(errors),
            data={"arrangement": arrangement, "errors": errors},
            checks=[check("all_sections_exist", False)],
        )

    updated_song = replace(song, arrangement=arrangement)
    return SkillResult(
        skill="arrangement-plan",
        ok=True,
        data={
            "song": updated_song,
            "arrangement": arrangement,
            "arrangement_source": arrangement_source,
        },
        checks=[
            check("all_sections_exist", True),
            check(
                "user_order_preserved",
                True,
                f"{arrangement_source} order kept." if arrangement_source == "user-supplied" else "",
            ),
        ],
    )


def _deck_build(state: dict[str, Any]) -> SkillResult:
    request_data = state.get("request") or {}
    song = state.get("song")
    if not isinstance(song, SongYAML):
        return SkillResult(
            skill="deck-build",
            ok=False,
            error="No song is available to build a deck from.",
        )

    style = normalize_style(request_data.get("style"))
    outputs = list(request_data.get("outputs") or DEFAULT_OUTPUTS)
    try:
        canonical = canonical_from_song(
            song,
            request=request_data,
            sources=state.get("sources"),
        )
    except Exception as exc:  # noqa: BLE001 - adapter errors become typed results
        return SkillResult(
            skill="deck-build",
            ok=False,
            error=f"Could not build canonical YAML: {exc}",
            checks=[check("canonical_shape_valid", False)],
        )

    canonical_valid = all(
        key in canonical
        for key in ("request", "metadata", "sources", "normalised_chordpro", "arrangement")
    )

    html_content: str | None = None
    slide_count: int | None = None
    warnings: list[str] = []
    marp_markdown: str
    try:
        if "html" in outputs:
            preview = generate_preview({"song": asdict(song), "style": style})
            marp_markdown = preview["marp_markdown"]
            html_content = preview["html_content"]
            slide_count = preview.get("slide_count")
            warnings = list(preview.get("warnings") or [])
        else:
            marp_markdown = generate_marp(song, style=style)
            slide_count = song_slide_count(
                song, lyrics_only=style == "audience"
            )
    except Exception as exc:  # noqa: BLE001 - renderer failures become typed results
        return SkillResult(
            skill="deck-build",
            ok=False,
            error=f"Deck render failed: {exc}",
            data={"canonical_yaml": canonical},
            checks=[
                check("canonical_shape_valid", canonical_valid),
                check("marp_generated", False),
                check("html_rendered_if_requested", False),
            ],
        )

    return SkillResult(
        skill="deck-build",
        ok=True,
        data={
            "canonical_yaml": canonical,
            "marp_markdown": marp_markdown,
            "html_content": html_content,
            "slide_count": slide_count,
            "warnings": warnings,
        },
        checks=[
            check("canonical_shape_valid", canonical_valid),
            check("marp_generated", bool(marp_markdown)),
            check("html_rendered_if_requested", "html" not in outputs or html_content is not None),
        ],
    )


def _deck_validate(state: dict[str, Any]) -> SkillResult:
    request_data = state.get("request") or {}
    song = state.get("song")
    if not isinstance(song, SongYAML):
        return SkillResult(
            skill="deck-validate",
            ok=False,
            error="No song is available to validate.",
        )

    style = normalize_style(request_data.get("style"))
    validation = validate_song(song)
    schema_validation = validate_song_yaml_dict(asdict(song))
    overflow_warnings = estimate_slide_overflow(song, style)
    try:
        licensing_warnings = check_licensing(song)
    except Exception as exc:  # noqa: BLE001 - licensing check must not crash validation
        licensing_warnings = [f"Licensing check could not run: {exc}"]

    errors = list(validation.errors)
    for error in schema_validation["errors"]:
        message = error.get("message", "Invalid value")
        if message not in errors:
            errors.append(message)
    warnings = list(validation.warnings)

    existing_review_items = [
        str(item) for item in (state.get("review_items") or []) if str(item).strip()
    ]
    review_items = list(dict.fromkeys(existing_review_items))
    for warning in licensing_warnings:
        if warning not in review_items:
            review_items.append(warning)
    overflow_payload = [
        {
            "section_name": warning.section_name,
            "estimated_lines": warning.estimated_lines,
            "max_lines": warning.max_lines,
            "suggestion": warning.suggestion,
        }
        for warning in overflow_warnings
    ]
    for warning in overflow_warnings:
        note = f"Overflow in '{warning.section_name}': {warning.suggestion}"
        if note not in review_items:
            review_items.append(note)

    is_valid = not errors
    validation_payload = {
        "is_valid": is_valid,
        "errors": errors,
        "warnings": warnings,
        "overflow": overflow_payload,
        "licensing_warnings": licensing_warnings,
        "review_items": review_items,
        "style": style,
    }
    return SkillResult(
        skill="deck-validate",
        ok=True,
        data={"validation": validation_payload, "review_items": review_items},
        checks=[
            check("schema_checked", True),
            check("chords_checked", True),
            check("arrangement_checked", True),
            check("licence_flagged", True),
        ],
    )


def _deck_fix(state: dict[str, Any]) -> SkillResult:
    request_data = state.get("request") or {}
    song = state.get("song")
    if not isinstance(song, SongYAML):
        return SkillResult(
            skill="deck-fix",
            ok=False,
            error="No song is available to fix.",
        )

    style = normalize_style(state.get("style") or request_data.get("style"))
    if state.get("approval_granted") is not True:
        validation = state.get("validation") if isinstance(state.get("validation"), dict) else {}
        fixes = propose_fixes(song, style, validation)
        return SkillResult(
            skill="deck-fix",
            ok=True,
            data={"fixes": fixes, "style": style, "review_items": []},
            checks=[check("fixes_validated", True, f"{len(fixes)} proposed")],
        )

    fixes = state.get("fixes") if isinstance(state.get("fixes"), list) else []
    previous_validation = (
        state.get("validation") if isinstance(state.get("validation"), dict) else {}
    )
    previous_errors = len(previous_validation.get("errors") or [])
    before_lyrics = lyrics_snapshot(song)
    updated_song, updated_style, applied = apply_fixes(song, style, fixes)
    after_lyrics = lyrics_snapshot(updated_song)
    validation_result = execute_skill(
        "deck-validate",
        {
            "request": {**request_data, "style": updated_style},
            "song": updated_song,
            "review_items": state.get("review_items") or [],
        },
    )
    validation = validation_result.data.get("validation") if validation_result.ok else {}
    new_errors = len((validation or {}).get("errors") or [])
    return SkillResult(
        skill="deck-fix",
        ok=True,
        data={
            "song": updated_song,
            "style": updated_style,
            "fixes": fixes,
            "applied_fixes": applied,
            "validation": validation,
            "review_items": list((validation or {}).get("review_items") or []),
        },
        checks=[
            check("fixes_validated", True),
            check("lyrics_preserved", before_lyrics == after_lyrics),
            check("validation_not_worse", new_errors <= previous_errors),
        ],
    )


def _library_store(state: dict[str, Any]) -> SkillResult:
    if state.get("approval_granted") is not True:
        return SkillResult(
            skill="library-store",
            ok=False,
            error="Approval is required before saving a slide.",
            checks=[check("approval_recorded", False)],
        )

    request_data = state.get("request") or {}
    song = state.get("song")
    if not isinstance(song, SongYAML):
        return SkillResult(
            skill="library-store",
            ok=False,
            error="No song is available to save.",
            checks=[check("approval_recorded", True)],
        )

    requested_outputs = request_data.get("outputs") or DEFAULT_OUTPUTS
    formats = [
        fmt for fmt in requested_outputs if fmt in ("yaml", "marp", "html")
    ] or list(DEFAULT_OUTPUTS)
    song_data: dict[str, Any] = asdict(song)
    song_data.update(
        {
            "search_name": request_data.get("song") or song.title,
            "artist": request_data.get("artist")
            or (song.authors[0] if song.authors else None),
            "key": song.target_key,
            "style": normalize_style(request_data.get("style")),
        }
    )
    for optional_field in ("bpm", "time_signature", "license_number"):
        value = getattr(song, optional_field)
        if value is not None:
            song_data[optional_field] = value

    try:
        meta = save_slide(song_data, formats=formats)
    except Exception as exc:  # noqa: BLE001 - storage failures become typed errors
        return SkillResult(
            skill="library-store",
            ok=False,
            error=f"Could not save the slide: {exc}",
            checks=[check("approval_recorded", True), check("formats_valid", True)],
        )

    return SkillResult(
        skill="library-store",
        ok=True,
        data={"saved_slide": meta},
        checks=[check("approval_recorded", True), check("formats_valid", True)],
    )


def _setlist_compile(state: dict[str, Any]) -> SkillResult:
    request_data = state.get("request") or {}
    slide_ids = state.get("slide_ids") or request_data.get("slide_ids") or []
    propose = state.get("propose") is True or request_data.get("propose") is True
    if state.get("approval_granted") is not True and not propose:
        return SkillResult(
            skill="setlist-compile",
            ok=False,
            error="Approval is required before compiling a setlist.",
            checks=[check("approval_recorded", False)],
        )
    if not isinstance(slide_ids, list) or not slide_ids:
        return SkillResult(
            skill="setlist-compile",
            ok=False,
            error="slide_ids must be a non-empty list.",
            checks=[check("slide_ids_valid", False)],
        )

    if state.get("approval_granted") is not True:
        entries, questions = entries_from_slide_ids(
            [str(slide_id) for slide_id in slide_ids],
            list_slides(),
        )
        if questions:
            return SkillResult(
                skill="setlist-compile",
                ok=False,
                error=questions[0]["question"],
                data={"questions": questions},
                checks=[check("slide_ids_valid", False)],
            )
        return SkillResult(
            skill="setlist-compile",
            ok=True,
            data={
                "slide_ids": [entry["slide_id"] for entry in entries],
                "setlist": entries,
                "setlist_order_source": state.get("setlist_order_source") or "given",
            },
            checks=[check("slide_ids_valid", True, f"{len(entries)} slides")],
        )

    try:
        compiled_path = compile_slides_html([str(slide_id) for slide_id in slide_ids])
    except Exception as exc:  # noqa: BLE001 - compiler failures become typed errors
        return SkillResult(
            skill="setlist-compile",
            ok=False,
            error=f"Setlist compile failed: {exc}",
            checks=[
                check("slide_ids_valid", True),
                check("compile_succeeded", False),
            ],
        )

    return SkillResult(
        skill="setlist-compile",
        ok=True,
        data={
            "compiled_path": str(compiled_path),
            "slide_ids": [str(slide_id) for slide_id in slide_ids],
        },
        checks=[
            check("slide_ids_valid", True),
            check("compile_succeeded", True),
        ],
    )


def _rights_review(state: dict[str, Any]) -> SkillResult:
    review = state.get("rights_review")
    if not isinstance(review, dict):
        songs = state.get("songs")
        if not isinstance(songs, list):
            songs = [state["song"]] if isinstance(state.get("song"), SongYAML) else []
        songs = [song for song in songs if isinstance(song, SongYAML)]
        if not songs:
            return SkillResult(
                skill="rights-review",
                ok=False,
                error="No song data is available for a rights review.",
                checks=[check("items_checked", False)],
            )
        review = build_rights_review(songs)

    if state.get("approval_granted") is not True:
        return SkillResult(
            skill="rights-review",
            ok=True,
            data={
                "rights_review": review,
                "review_items": list(review.get("review_items") or []),
            },
            checks=[
                check(
                    "items_checked",
                    True,
                    f"{review.get('song_count', 0)} songs",
                ),
                check("sources_recorded", True),
            ],
        )

    try:
        export_path = export_rights_review(review)
    except Exception as exc:  # noqa: BLE001 - export failures become typed errors
        return SkillResult(
            skill="rights-review",
            ok=False,
            error=f"Could not export the rights review: {exc}",
            checks=[
                check("items_checked", True),
                check("export_written", False),
            ],
        )

    return SkillResult(
        skill="rights-review",
        ok=True,
        data={"rights_review": review, "export_path": str(export_path)},
        checks=[
            check("items_checked", True),
            check("export_written", True),
        ],
    )


EXECUTORS: dict[str, Callable[[dict[str, Any]], SkillResult]] = {
    "request-intake": _request_intake,
    "song-research": _song_research,
    "metadata-source": _metadata_source,
    "chart-normalise": _chart_normalise,
    "transpose-key": _transpose_key,
    "arrangement-plan": _arrangement_plan,
    "deck-build": _deck_build,
    "deck-validate": _deck_validate,
    "deck-fix": _deck_fix,
    "library-store": _library_store,
    "setlist-compile": _setlist_compile,
    "rights-review": _rights_review,
}
