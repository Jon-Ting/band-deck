"""Deterministic fix proposals and validation for a song deck.

Fixes never change lyric text. Each proposed fix is a small typed change that
is checked again before it is applied.
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from src.utils.arrangement_engine import validate_arrangement
from src.utils.song_validator import estimate_slide_overflow
from src.utils.yaml_models import SongYAML


STYLE_CAPACITY_ORDER = ("practice", "performance", "simple")
KEY_RE = re.compile(r"^[A-G](?:b|#)?m?$")


def lyrics_snapshot(song: SongYAML) -> list[str]:
    """Return every lyric line in section order for a before/after check."""
    return [
        line.text
        for section in song.sections.values()
        for line in section.lines
    ]


def propose_fixes(
    song: SongYAML,
    style: str,
    validation: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Return deterministic fixes for the issues found by ``deck-validate``."""
    validation = validation if isinstance(validation, dict) else {}
    fixes: list[dict[str, Any]] = []

    missing_sections = [name for name in song.arrangement if name not in song.sections]
    if missing_sections:
        kept = [name for name in song.arrangement if name in song.sections]
        if kept and validate_arrangement(kept, song.sections)[0]:
            fixes.append(
                {
                    "id": f"fix-{len(fixes) + 1}",
                    "kind": "arrangement-prune",
                    "description": (
                        "Remove missing section references from the arrangement: "
                        + ", ".join(missing_sections)
                        + "."
                    ),
                    "changes": {"remove_from_arrangement": missing_sections},
                    "validated": True,
                }
            )

    warnings = validation.get("warnings") or []
    original_key = str(song.original_key or "").strip()
    target_key = str(song.target_key or "").strip()
    if (
        any("Target key is missing" in str(warning) for warning in warnings)
        and original_key
        and KEY_RE.fullmatch(original_key)
        and not target_key
    ):
        fixes.append(
            {
                "id": f"fix-{len(fixes) + 1}",
                "kind": "target-key",
                "description": f"Set the target key to the song's original key ({original_key}).",
                "changes": {"target_key": original_key},
                "validated": True,
            }
        )

    overflow = validation.get("overflow") or []
    if overflow and style in STYLE_CAPACITY_ORDER:
        current_index = STYLE_CAPACITY_ORDER.index(style)
        for candidate in STYLE_CAPACITY_ORDER[current_index + 1:]:
            candidate_overflow = estimate_slide_overflow(song, candidate)
            if len(candidate_overflow) < len(overflow):
                fixes.append(
                    {
                        "id": f"fix-{len(fixes) + 1}",
                        "kind": "style-switch",
                        "description": (
                            f"Switch the deck type from {style} to {candidate}. "
                            "This gives long sections more room."
                        ),
                        "changes": {"style": candidate},
                        "validated": True,
                    }
                )
                break

    return fixes


def apply_fixes(
    song: SongYAML,
    style: str,
    fixes: list[dict[str, Any]] | None,
) -> tuple[SongYAML, str, list[dict[str, Any]]]:
    """Apply only recognized fixes after a deterministic check of each one.

    Unknown fix kinds, malformed changes, and changes that would not improve
    the deck are skipped and marked ``applied: false``.
    """
    current = song
    current_style = style if style in STYLE_CAPACITY_ORDER else "practice"
    applied: list[dict[str, Any]] = []

    for fix in fixes or []:
        if not isinstance(fix, dict):
            continue
        kind = fix.get("kind")
        changes = fix.get("changes") if isinstance(fix.get("changes"), dict) else {}
        entry: dict[str, Any] = {
            "id": fix.get("id"),
            "kind": kind,
            "description": str(fix.get("description") or ""),
            "applied": False,
        }

        if kind == "arrangement-prune":
            remove = [str(name) for name in changes.get("remove_from_arrangement") or []]
            if (
                remove
                and all(name not in current.sections for name in remove)
            ):
                new_arrangement = [
                    name
                    for name in current.arrangement
                    if name not in remove and name in current.sections
                ]
                if new_arrangement and validate_arrangement(new_arrangement, current.sections)[0]:
                    current = replace(current, arrangement=new_arrangement)
                    entry["applied"] = True

        elif kind == "target-key":
            value = str(changes.get("target_key") or "").strip()
            original = str(current.original_key or "").strip()
            if value and value == original and KEY_RE.fullmatch(value):
                current = replace(current, target_key=value)
                entry["applied"] = True

        elif kind == "style-switch":
            candidate = str(changes.get("style") or "").strip().lower()
            if (
                candidate in STYLE_CAPACITY_ORDER
                and STYLE_CAPACITY_ORDER.index(candidate)
                > STYLE_CAPACITY_ORDER.index(current_style)
            ):
                before = len(estimate_slide_overflow(current, current_style))
                after = len(estimate_slide_overflow(current, candidate))
                if after < before:
                    current_style = candidate
                    entry["applied"] = True

        applied.append(entry)

    return current, current_style, applied
