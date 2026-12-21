"""Reusable helpers for the band-deck skill scripts.

Canonical validation stays in the skill package. Marp generation delegates to
the shared renderer through :func:`band_deck_core.canonical.marp_from_canonical`,
so both the app and the skill package use the same slide styles and layout.
The shared core has no imports from either the app or this skill package.
"""

from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from band_deck_core.canonical import marp_from_canonical


def load_yaml(path: Path) -> dict[str, Any]:
    """Load a YAML mapping from ``path``."""
    with path.open("r", encoding="utf-8") as yaml_file:
        data = yaml.safe_load(yaml_file) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a YAML mapping")
    return data


def write_text(path: Path, content: str) -> None:
    """Write UTF-8 text, creating parent directories when needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def schema_errors(
    deck: dict[str, Any], schema: dict[str, Any]
) -> list[ValidationError]:
    """Return sorted JSON Schema validation errors."""
    validator = Draft202012Validator(schema)
    return sorted(validator.iter_errors(deck), key=lambda error: list(error.path))


def format_error_path(error: ValidationError) -> str:
    """Return a compact dotted path for a jsonschema error."""
    parts = [str(part) for part in error.absolute_path]
    return ".".join(parts) if parts else "<root>"


def semantic_errors(deck: dict[str, Any]) -> list[str]:
    """Return cross-field errors that JSON Schema cannot express cleanly."""
    require_canonical_deck_shape(deck)
    sections = get_sections(deck)
    section_names = set(sections)
    errors: list[str] = []

    for index, entry in enumerate(get_arrangement_sequence(deck), start=1):
        section_name = arrangement_section_name(entry)
        if section_name and section_name not in section_names and not entry.get("cue"):
            errors.append(
                f"arrangement.sequence[{index}] references missing section "
                f"{section_name!r}"
            )

    return errors


def require_canonical_deck_shape(deck: dict[str, Any]) -> None:
    """Reject legacy top-level shapes and require the canonical deck contract."""
    request = deck.get("request")
    metadata = deck.get("metadata")
    sources = deck.get("sources")
    normalised = deck.get("normalised_chordpro")
    arrangement = deck.get("arrangement")

    if not isinstance(request, dict):
        raise ValueError(
            "Deck must use the canonical deck shape with a top-level 'request' mapping."
        )
    if not isinstance(metadata, dict):
        raise ValueError(
            "Deck must use the canonical deck shape with a top-level 'metadata' mapping."
        )
    if not isinstance(sources, dict):
        raise ValueError(
            "Deck must use the canonical deck shape with a top-level 'sources' mapping."
        )
    if not isinstance(normalised, dict) or not isinstance(
        normalised.get("sections"), dict
    ):
        raise ValueError(
            "Deck must use the canonical deck shape with "
            "'normalised_chordpro.sections'."
        )
    if not isinstance(arrangement, dict) or not isinstance(
        arrangement.get("sequence"), list
    ):
        raise ValueError(
            "Deck must use the canonical deck shape with 'arrangement.sequence'."
        )


def get_metadata(deck: dict[str, Any]) -> dict[str, Any]:
    """Return canonical metadata."""
    metadata = deck.get("metadata")
    if not isinstance(metadata, dict):
        raise ValueError("Deck metadata must be a mapping.")
    return metadata


def get_sections(deck: dict[str, Any]) -> dict[str, Any]:
    """Return the section map from canonical deck YAML."""
    normalised = deck.get("normalised_chordpro")
    if isinstance(normalised, dict) and isinstance(normalised.get("sections"), dict):
        return normalised["sections"]

    return {}


def get_arrangement_sequence(deck: dict[str, Any]) -> list[dict[str, Any]]:
    """Return canonical arrangement entries in normalised dict form."""
    arrangement = deck.get("arrangement") or {}
    raw_sequence: Any = (
        arrangement.get("sequence", []) if isinstance(arrangement, dict) else []
    )

    sequence: list[dict[str, Any]] = []
    for item in raw_sequence:
        if isinstance(item, str):
            sequence.append({"section": item})
        elif isinstance(item, dict):
            section = str(item.get("section") or item.get("name") or "").strip()
            entry = dict(item)
            if section:
                entry["section"] = section
            sequence.append(entry)
    return sequence


def arrangement_section_name(entry: dict[str, Any]) -> str:
    """Return the section name for an arrangement entry."""
    return str(entry.get("section") or "").strip()


def generate_practice_marp(deck: dict[str, Any]) -> str:
    """Generate a Band-Deck Marp deck from canonical YAML.

    The function name is kept for skill script compatibility. Layout, CSS,
    styles, splitting, practice notes, and credits come from
    :func:`band_deck_core.marp_generator.generate_marp`.
    """
    require_canonical_deck_shape(deck)
    return marp_from_canonical(deck)
