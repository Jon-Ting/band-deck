"""API-facing helpers for generating and validating song YAML data."""

import json
import re
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from src.utils.song_validator import CHORD_FORMAT_GUIDE, format_invalid_chord_message
from src.utils.yaml_converter import convert_to_yaml
from src.utils.yaml_models import SongYAML, song_to_dict

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schema" / "song.schema.json"

_SECTION_TYPE_CHOICES = (
    "verse",
    "chorus",
    "bridge",
    "instrumental",
    "intro",
    "outro",
    "interlude",
)
_SECTION_TYPE_GUIDE = (
    "Use one of: "
    + ", ".join(_SECTION_TYPE_CHOICES[:-1])
    + f", or {_SECTION_TYPE_CHOICES[-1]}."
)
_KEY_GUIDE = (
    'Use a note from A to G with an optional b or # (like C, G, F#, or Bb), '
    'or "unknown" or "none".'
)
_TIME_SIGNATURE_GUIDE = "Use two numbers separated by a slash, like 4/4 or 6/8."
_BPM_GUIDE = "Use a whole number from 20 to 300."
_TITLE_MISSING = "Song title is missing or empty. Add a title in Edit song details."

# field name -> (label, short instruction for what to specify)
_FIELD_INFO = {
    "title": ("Song title", "Add the song title in Edit song details."),
    "authors": ("Authors", 'Add at least one author or songwriter, like ["Writer One"].'),
    "license_number": ("License number", "Add text such as '1234567'."),
    "copyright": ("Copyright", "Add text such as '© 2024 Writer'."),
    "original_key": ("Original key", _KEY_GUIDE),
    "display_key": ("Display key", _KEY_GUIDE),
    "target_key": ("Target key", _KEY_GUIDE),
    "bpm": ("BPM", _BPM_GUIDE),
    "time_signature": ("Time signature", _TIME_SIGNATURE_GUIDE),
    "capo": ("Capo", "Add text such as '2' or '2nd fret'."),
    "sections": ("Sections", "Add at least one section with lyrics and chords."),
    "arrangement": (
        "Arrangement",
        "List section names in play order, like ['Verse 1', 'Chorus'].",
    ),
    "practice_notes": (
        "Practice notes",
        "Group notes by name, with a list of notes for each group.",
    ),
    "source_urls": ("Source URLs", "Add a list of web links."),
    "name": ("Section name", "Give it a label such as 'Verse 1' or 'Chorus'."),
    "type": ("Section type", _SECTION_TYPE_GUIDE),
    "lines": ("Section lines", "Add at least one lyric line."),
    "repeat": ("Section repeat", "Use a whole number of at least 1."),
    "notes": ("Section notes", "Add a list of text notes, or leave it empty."),
    "text": ("Lyric text", "Add the words to sing on this line."),
    "chords": ("Chords", "Add chord entries with a chord symbol and position."),
    "scriptures": (
        "Highlight spans",
        "Add start and end character positions for each highlighted lyric range.",
    ),
    "start": ("Highlight start", "Use a zero-based character index in the lyric text."),
    "end": ("Highlight end", "Use a character index after the highlighted text."),
    "chord": ("Chord symbol", CHORD_FORMAT_GUIDE),
    "position": (
        "Chord position",
        "Use 0 for the start of the line or another character index.",
    ),
}
_ITEM_HINTS = {
    "authors": "Each author name must be non-empty text.",
    "arrangement": "Each arrangement item must be a non-empty section name, like 'Verse 1'.",
    "practice_notes": "Each practice note must be text.",
    "source_urls": "Each source URL must be text.",
    "notes": "Each section note must be text.",
}


def _field_info(field: str) -> tuple[str, str]:
    return _FIELD_INFO.get(field, ("This field", "Check the value and try again."))


def _path_parts(error: Any) -> list[str]:
    return [str(part) for part in error.path]


def _field_key(parts: list[str]) -> str:
    for part in reversed(parts):
        if not part.isdigit():
            return part
    return ""


def _section_name(parts: list[str]) -> str | None:
    if len(parts) >= 2 and parts[0] == "sections":
        return parts[1]
    return None


def _line_number(parts: list[str]) -> int | None:
    if len(parts) >= 4 and parts[0] == "sections" and parts[2] == "lines":
        try:
            return int(parts[3]) + 1
        except ValueError:
            return None
    return None


def _location(parts: list[str]) -> str:
    section = _section_name(parts)
    if not section:
        return ""
    bits = [f"section '{section}'"]
    line_number = _line_number(parts)
    if line_number is not None:
        bits.append(f"line {line_number}")
        if len(parts) >= 6 and parts[4] == "chords":
            try:
                bits.append(f"chord entry {int(parts[5]) + 1}")
            except ValueError:
                pass
    return ", ".join(bits)


def _required_property(error: Any) -> str:
    match = re.search(r"'([^']+)' is a required property", error.message or "")
    return match.group(1) if match else ""


def _unexpected_fields_message(parts: list[str], error: Any) -> str:
    instance = error.instance
    schema = error.schema if isinstance(error.schema, dict) else {}
    properties = schema.get("properties")
    unexpected: list[str] = []
    if isinstance(instance, dict) and isinstance(properties, dict):
        unexpected = [str(key) for key in instance if key not in properties]
    if not unexpected:
        return "This field is not supported. Remove it or check the spelling."
    names = ", ".join(f"'{name}'" for name in unexpected)
    location = _location(parts)
    location_text = f" in {location}" if location else ""
    plural = len(unexpected) > 1
    noun = "fields" if plural else "field"
    pronoun = "them" if plural else "it"
    return f"Unexpected {noun} {names}{location_text}. Remove {pronoun} or check the spelling."


def _type_message(field: str, parts: list[str]) -> str:
    if len(parts) == 2 and parts[0] == "sections":
        return "Each section must be an object with a name, type, and lines."
    if len(parts) == 4 and parts[0] == "sections" and parts[2] == "lines":
        return "Each lyric line must be an object with text and chords."
    if len(parts) == 6 and parts[0] == "sections" and parts[4] == "chords":
        return "Each chord entry must be an object with a chord symbol and position."
    if (
        len(parts) >= 4
        and parts[0] == "sections"
        and parts[2] == "notes"
        and parts[-1].isdigit()
    ):
        return _ITEM_HINTS["notes"]
    if parts and parts[-1].isdigit() and parts[0] in _ITEM_HINTS:
        return _ITEM_HINTS[parts[0]]
    if field == "type":
        section = _section_name(parts)
        if section:
            return f"Section '{section}' has an invalid type. {_SECTION_TYPE_GUIDE}"
        return f"Section type has an invalid value. {_SECTION_TYPE_GUIDE}"
    label, hint = _field_info(field)
    location = _location(parts)
    location_text = f" in {location}" if location else ""
    return f"{label}{location_text}: {hint}"


def _humanize_schema_error(error: Any) -> str:
    """Turn a jsonschema error into short guidance for the Checks panel."""
    parts = _path_parts(error)
    field = _field_key(parts)
    label, hint = _field_info(field)
    section = _section_name(parts)
    line_number = _line_number(parts)
    location = _location(parts)
    in_location = f" in {location}" if location else ""
    validator = error.validator
    value = error.instance

    if validator == "required":
        missing = _required_property(error)
        missing_field = _field_key([missing])
        if missing_field == "title":
            return _TITLE_MISSING
        missing_label, missing_hint = _field_info(missing_field)
        return f"Missing {missing_label.lower()}{in_location}. {missing_hint}"

    if validator == "additionalProperties":
        return _unexpected_fields_message(parts, error)

    if validator == "pattern":
        if field == "chord":
            if section and line_number is not None:
                return format_invalid_chord_message(str(value), section, line_number)
            return f"Invalid chord symbol '{value}'. {CHORD_FORMAT_GUIDE}"
        if field in ("target_key", "original_key"):
            return f"Invalid {label.lower()} '{value}'. {_KEY_GUIDE}"
        if field == "time_signature":
            return f"Invalid time signature '{value}'. {_TIME_SIGNATURE_GUIDE}"
        return f"{label} has an unsupported format: '{value}'. {hint}"

    if validator == "enum":
        choices = ", ".join(str(item) for item in (error.validator_value or []))
        if field == "type":
            if section:
                return (
                    f"Section '{section}' has an unsupported type '{value}'. "
                    f"Use one of: {choices}."
                )
            return f"Section type '{value}' is not supported. Use one of: {choices}."
        return f"{label} must be one of: {choices}."

    if validator == "type":
        return _type_message(field, parts)

    if validator == "minLength":
        if field == "title":
            return _TITLE_MISSING
        if parts and parts[0] == "authors":
            return (
                "Each author name cannot be empty. "
                "Add the writer's name or remove the blank entry."
            )
        if parts and parts[0] == "arrangement":
            return "Each arrangement item must be a non-empty section name, like 'Verse 1'."
        if field == "name":
            if section:
                return (
                    f"Section name cannot be empty in section '{section}'. "
                    "Give it a label such as 'Verse 1' or 'Chorus'."
                )
            return "Section name cannot be empty. Give each section a label, like 'Verse 1'."
        return f"{label} cannot be empty{in_location}. {hint}"

    if validator == "minItems":
        if field == "authors":
            return "Add at least one author or songwriter."
        if field == "arrangement":
            return "Add at least one section to the arrangement, such as 'Verse 1' or 'Chorus'."
        threshold = error.validator_value if isinstance(error.validator_value, int) else 1
        return f"Add at least {threshold} item{'s' if threshold != 1 else ''} to {label.lower()}."

    if validator == "minProperties":
        if field == "sections":
            return "Add at least one song section with lyrics and chords."
        threshold = error.validator_value if isinstance(error.validator_value, int) else 1
        return f"Add at least {threshold} entry to {label.lower()}."

    if validator == "minimum":
        if field == "bpm":
            return f"BPM {value} is too low. {_BPM_GUIDE}"
        if field == "position":
            return "Chord position cannot be negative. Use 0 for the start of the line."
        if field == "start":
            return "Highlight start cannot be negative. Use a zero-based character index in the lyric text."
        if field == "end":
            return "Highlight end must be after its start. Use a character index after the highlighted text."
        if field == "repeat":
            return "Section repeat must be at least 1."
        return f"{label} must be at least {error.validator_value}."

    if validator == "maximum":
        if field == "bpm":
            return f"BPM {value} is too high. {_BPM_GUIDE}"
        return f"{label} must be at most {error.validator_value}."

    if validator == "format":
        if field == "source_urls":
            return (
                f"Source URL '{value}' is not a valid link. "
                "Use a full URL starting with http:// or https://."
            )
        return f"{label} has an invalid format."

    return f"{label} is invalid. Check the value and try again."


def _first_present(*values: Any) -> Any:
    """Return the first value that is not None or an empty string."""
    for value in values:
        if value is not None and value != "":
            return value
    return None


def _normalize_source_urls(metadata: dict[str, Any], chart: dict[str, Any], song_data: dict[str, Any]) -> list[str]:
    """Collect source URLs from supported request shapes without duplicates."""
    source_urls: list[str] = []

    for value in (
        metadata.get("source_urls"),
        chart.get("source_urls"),
        song_data.get("source_urls"),
    ):
        if isinstance(value, list):
            source_urls.extend(str(url) for url in value if url)

    for value in (
        metadata.get("source_url"),
        chart.get("source_url"),
        song_data.get("source_url"),
    ):
        if value:
            source_urls.append(str(value))

    return list(dict.fromkeys(source_urls))


def _normalize_authors(metadata: dict[str, Any], song_data: dict[str, Any]) -> list[str] | None:
    """Return authors from metadata, falling back to the legacy artist field."""
    authors = metadata.get("authors") or song_data.get("authors")
    if isinstance(authors, list):
        cleaned_authors = [str(author).strip() for author in authors if str(author).strip()]
        return cleaned_authors or None

    artist = _first_present(metadata.get("artist"), song_data.get("artist"))
    if artist:
        return [str(artist).strip()]

    return None


def _song_data_from_request(payload: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Build the current converter input from planned and legacy request shapes."""
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    chart = payload.get("chart") if isinstance(payload.get("chart"), dict) else {}

    song_data = dict(payload.get("song_data") or {})
    if not song_data:
        song_data = dict(payload)

    song_data.update(
        {
            "title": _first_present(metadata.get("title"), song_data.get("title")),
            "search_name": _first_present(
                metadata.get("search_name"),
                metadata.get("title"),
                song_data.get("search_name"),
            ),
            "artist": _first_present(
                metadata.get("artist"),
                ", ".join(metadata.get("authors", [])) if isinstance(metadata.get("authors"), list) else None,
                song_data.get("artist"),
            ),
            "content": _first_present(
                chart.get("content"),
                chart.get("raw_text"),
                chart.get("chart_text"),
                song_data.get("content"),
            )
            or "",
            "original_key": _first_present(
                metadata.get("original_key"),
                chart.get("source_key"),
                chart.get("original_key"),
                song_data.get("original_key"),
            ),
            "key": _first_present(payload.get("key"), chart.get("key"), song_data.get("key")),
            "display_key": _first_present(
                payload.get("display_key"),
                metadata.get("display_key"),
                chart.get("display_key"),
                song_data.get("display_key"),
            ),
            "target_key": _first_present(
                payload.get("target_key"),
                chart.get("target_key"),
                song_data.get("target_key"),
                payload.get("key"),
                chart.get("key"),
                song_data.get("key"),
                payload.get("original_key"),
                chart.get("source_key"),
                chart.get("original_key"),
                song_data.get("original_key"),
            ),
        }
    )

    source_urls = _normalize_source_urls(metadata, chart, song_data)
    if source_urls:
        song_data["source_url"] = source_urls[0]

    return song_data, metadata, chart


def song_yaml_to_dict(song: SongYAML) -> dict[str, Any]:
    """Convert nested song YAML dataclasses into JSON-serializable dictionaries."""
    return song_to_dict(song)


def _scripture_span_errors(song_yaml: dict[str, Any]) -> list[dict[str, Any]]:
    """Return cross-field errors for highlight spans.

    JSON Schema checks integer types and non-negative indexes. These checks
    also require a non-empty range that stays inside the lyric text.
    """
    errors: list[dict[str, Any]] = []
    sections = song_yaml.get("sections")
    if not isinstance(sections, dict):
        return errors

    for section_name, section in sections.items():
        if not isinstance(section, dict):
            continue
        lines = section.get("lines")
        if not isinstance(lines, list):
            continue
        for line_index, line in enumerate(lines):
            if not isinstance(line, dict):
                continue
            text = line.get("text")
            spans = line.get("scriptures")
            if not isinstance(text, str) or not isinstance(spans, list):
                continue
            for span_index, span in enumerate(spans):
                if not isinstance(span, dict):
                    continue
                start = span.get("start")
                end = span.get("end")
                if (
                    not isinstance(start, int)
                    or isinstance(start, bool)
                    or not isinstance(end, int)
                    or isinstance(end, bool)
                ):
                    continue
                # Negative values are reported by the JSON Schema minimum rule.
                if start < 0 or end < 1:
                    continue
                path = (
                    f"$.sections.{section_name}.lines.{line_index}"
                    f".scriptures.{span_index}.end"
                )
                location = f"section '{section_name}', line {line_index + 1}"
                if end <= start:
                    errors.append(
                        {
                            "message": (
                                f"Highlight span in {location} must end after its "
                                "start. Add a non-empty range."
                            ),
                            "path": path,
                            "schema_path": "#/custom/scriptureSpan/endAfterStart",
                        }
                    )
                elif end > len(text):
                    errors.append(
                        {
                            "message": (
                                f"Highlight span in {location} ends at {end}, past "
                                f"the end of the lyric text ({len(text)} characters)."
                            ),
                            "path": path,
                            "schema_path": "#/custom/scriptureSpan/endInsideText",
                        }
                    )
    return errors


def validate_song_yaml_dict(song_yaml: dict[str, Any]) -> dict[str, Any]:
    """Validate serialized song YAML against the project JSON schema.

    Each error message is plain-language guidance so the Checks panel can tell
    users what to specify instead of showing raw schema patterns.
    """
    with SCHEMA_PATH.open(encoding="utf-8") as schema_file:
        schema = json.load(schema_file)

    validator = Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(song_yaml), key=lambda error: list(error.path))
    # When a field has the wrong type, drop follow-on enum/pattern errors for
    # the same field so the Checks panel shows one clear message.
    type_error_paths = {
        tuple(error.path) for error in errors if error.validator == "type"
    }
    errors = [
        error
        for error in errors
        if error.validator == "type" or tuple(error.path) not in type_error_paths
    ]

    validation_errors = [
        {
            "message": _humanize_schema_error(error),
            "path": "$" + "".join(f".{part}" for part in error.path),
            "schema_path": "#/" + "/".join(str(part) for part in error.schema_path),
        }
        for error in errors
    ]
    validation_errors.extend(_scripture_span_errors(song_yaml))
    validation_errors.sort(key=lambda item: item["path"])
    return {
        "valid": not validation_errors,
        "errors": validation_errors,
    }


def generate_yaml_response(payload: dict[str, Any]) -> dict[str, Any]:
    """Convert API request data into serialized YAML data plus validation details."""
    song_data, metadata, chart = _song_data_from_request(payload)
    target_key = _first_present(
        payload.get("target_key"),
        song_data.get("target_key"),
        payload.get("key"),
        song_data.get("key"),
        song_data.get("original_key"),
    )
    song = convert_to_yaml(song_data, target_key=target_key)

    authors = _normalize_authors(metadata, song_data)
    source_urls = _normalize_source_urls(metadata, chart, song_data)

    if authors:
        song.authors = authors
    if source_urls:
        song.source_urls = source_urls

    for field_name in (
        "license_number",
        "copyright",
        "original_key",
        "display_key",
        "bpm",
        "time_signature",
        "capo",
    ):
        value = _first_present(metadata.get(field_name), song_data.get(field_name))
        if field_name == "license_number" and value is None:
            value = _first_present(metadata.get("ccli_number"), song_data.get("ccli_number"))
        if value is not None:
            setattr(song, field_name, value)

    song_yaml = song_yaml_to_dict(song)
    return {
        "yaml": song_yaml,
        "validation": validate_song_yaml_dict(song_yaml),
    }
