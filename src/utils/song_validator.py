"""Song validation module for completeness and correctness checks.

Validates song data including arrangement references, chord symbols, section labels,
metadata completeness, licensing information, and slide overflow estimation.

The chord symbol grammar (``is_valid_chord``) is owned by
``src.utils.chord_parser``. The re-export here keeps historical imports
working while letting the parser hold the single source of truth.
"""

import logging
import re
from dataclasses import dataclass

from src.utils.chord_parser import CHORD_GRAMMAR_RE, is_valid_chord
from src.utils.marp_generator import normalize_style
from src.utils.slide_layout import practice_notes_for_slide, split_section_lines
from src.utils.yaml_models import SongYAML

logger = logging.getLogger(__name__)

# Back-compat alias: external callers that previously imported
# ``CHORD_PATTERN`` from this module keep working — the regex points at
# the unified grammar owned by ``src.utils.chord_parser``.
CHORD_PATTERN = CHORD_GRAMMAR_RE

# Placeholder patterns to detect incomplete content
PLACEHOLDER_PATTERNS = [
    re.compile(r"\[.*placeholder.*\]", re.IGNORECASE),
    re.compile(r"\{.*\}", re.IGNORECASE),
    re.compile(r"TODO", re.IGNORECASE),
    re.compile(r"TBD", re.IGNORECASE),
    re.compile(r"XXX", re.IGNORECASE),
]

CHORD_FORMAT_GUIDE = (
    "Write chords like G, Bm, D/F#, Cmaj7, or G7b9: root A-G, optional # or b, "
    "quality or numbers (m, sus4, add9, madd9, 7, b9), and optional bass."
)


def format_invalid_chord_message(chord: str, section_name: str, line_number: int) -> str:
    """Return a plain-language error message for an invalid chord symbol."""
    return (
        f"Invalid chord symbol '{chord}' in section '{section_name}', line {line_number}. "
        f"{CHORD_FORMAT_GUIDE}"
    )


@dataclass
class ValidationResult:
    """Result of song validation containing errors and warnings."""

    is_valid: bool
    errors: list[str]
    warnings: list[str]


@dataclass
class OverflowWarning:
    """Warning about potential slide content overflow."""

    section_name: str
    estimated_lines: int
    max_lines: int
    suggestion: str


def validate_song(song: SongYAML, check_placeholders: bool = False) -> ValidationResult:
    """Validate song data completeness, chord symbols, arrangement references.

    Checks:
    - All arrangement items reference existing sections
    - All chord symbols are valid
    - All sections have clear labels
    - Metadata fields are complete
    - Optional placeholder text detection

    Args:
        song: The SongYAML to validate
        check_placeholders: Whether to check for unresolved placeholder text

    Returns:
        ValidationResult with is_valid flag, errors list, and warnings list
    """
    errors: list[str] = []
    warnings: list[str] = []

    logger.debug(f"Validating song: {song.title}")

    # Verify all arrangement items reference existing sections
    for arrangement_item in song.arrangement:
        if arrangement_item not in song.sections:
            errors.append(
                f"Arrangement references non-existent section: '{arrangement_item}'. "
                "Add a section with that name or remove it from the arrangement."
            )
            logger.warning(f"Invalid arrangement reference: {arrangement_item}")

    # Verify all chord symbols are valid
    for section_name, section in song.sections.items():
        for line_idx, line in enumerate(section.lines):
            for chord_pos in line.chords:
                if not is_valid_chord(chord_pos.chord):
                    errors.append(
                        format_invalid_chord_message(
                            chord_pos.chord, section_name, line_idx + 1
                        )
                    )
                    logger.warning(
                        f"Invalid chord: {chord_pos.chord} in {section_name}"
                    )

    # Verify all sections have clear labels
    for section_name, section in song.sections.items():
        if not section_name or not section_name.strip():
            errors.append(
                "Section has empty or missing label. "
                "Give each section a name, such as 'Verse 1' or 'Chorus'."
            )
            logger.warning("Found section with empty label")

        if not section.name or not section.name.strip():
            errors.append(
                f"Section '{section_name}' has empty name property. "
                f"Set its name to a label, such as '{section_name}'."
            )
            logger.warning(f"Section {section_name} has empty name property")

    # Verify metadata fields are complete
    if not song.title or not song.title.strip():
        errors.append(
            "Song title is missing or empty. Add a title in Edit song details."
        )
        logger.warning("Missing song title")

    if not song.authors or all(not author.strip() for author in song.authors):
        warnings.append(
            "Song authors list is missing or empty. "
            "Add at least one author or songwriter in Edit song details."
        )
        logger.info("Missing song authors")

    original_key = str(song.original_key or "").strip()
    if not original_key:
        warnings.append(
            "Original key is missing or empty. "
            "Check the key before you use this deck."
        )
        logger.info("Missing original key")
    elif original_key.lower() in {"unknown", "none"}:
        warnings.append(
            "Original key is unknown. Check the key before you use this deck."
        )
        logger.info("Unknown original key")

    target_key = str(song.target_key or "").strip()
    if not target_key:
        warnings.append(
            "Target key is missing or empty. "
            "Choose a key such as G, D, or Bb in Edit song details."
        )
        logger.info("Missing target key")
    elif target_key.lower() in {"unknown", "none"}:
        warnings.append(
            "Target key is unknown. Choose a key before you use this deck."
        )
        logger.info("Unknown target key")

    # Optional placeholder text checking
    if check_placeholders:
        placeholder_issues = check_for_placeholders(song)
        if placeholder_issues:
            errors.extend(placeholder_issues)
            logger.warning(f"Found {len(placeholder_issues)} placeholder issues")

    is_valid = len(errors) == 0
    logger.debug(
        f"Validation complete: is_valid={is_valid}, errors={len(errors)}, warnings={len(warnings)}"
    )

    return ValidationResult(is_valid=is_valid, errors=errors, warnings=warnings)


# ``is_valid_chord`` is re-exported from ``src.utils.chord_parser`` at the top
# of this module so test code and the canonical validator both rely on a
# single grammar. The function below is intentionally not overridden here.
__all__ = [
    "ValidationResult",
    "OverflowWarning",
    "validate_song",
    "is_valid_chord",
    "estimate_slide_overflow",
    "check_licensing",
]  # noqa: F822


def check_for_placeholders(song: SongYAML) -> list[str]:
    """Check for unresolved placeholder text in song data.

    Detects patterns like [placeholder], {value}, TODO, TBD, XXX.

    Args:
        song: The SongYAML to check

    Returns:
        List of error messages for each placeholder found
    """
    issues: list[str] = []

    hint = "Replace draft markers like TODO, TBD, XXX, {...}, or [placeholder]"

    # Check title
    if contains_placeholder(song.title):
        issues.append(
            f"Placeholder detected in title: '{song.title}'. {hint} with the final title."
        )

    # Check authors
    for author in song.authors:
        if contains_placeholder(author):
            issues.append(
                f"Placeholder detected in author: '{author}'. {hint} with the writer's name."
            )

    # Check copyright
    if song.copyright and contains_placeholder(song.copyright):
        issues.append(
            f"Placeholder detected in copyright: '{song.copyright}'. {hint} with the copyright notice."
        )

    # Check sections
    for section_name, section in song.sections.items():
        if contains_placeholder(section_name):
            issues.append(
                f"Placeholder detected in section name: '{section_name}'. {hint} with the final section name."
            )

        for line_idx, line in enumerate(section.lines):
            if contains_placeholder(line.text):
                issues.append(
                    f"Placeholder detected in section '{section_name}', line {line_idx + 1}: "
                    f"'{line.text}'. {hint} with the final lyric."
                )

    return issues


def contains_placeholder(text: str) -> bool:
    """Check if text contains placeholder patterns.

    Args:
        text: The text to check

    Returns:
        True if any placeholder pattern is found
    """
    if not text:
        return False

    for pattern in PLACEHOLDER_PATTERNS:
        if pattern.search(text):
            return True

    return False


def estimate_slide_overflow(song: SongYAML, style: str) -> list[OverflowWarning]:
    """Estimate if any slides will overflow based on content length.

    Different styles have different capacity:
    - musician: ~12 lines (includes metadata and navigation strip)
    - audience: ~18 lines (lyrics only, no chords or notes)

    Args:
        song: The SongYAML to check
        style: The slide style ("musician" or "audience")

    Returns:
        List of OverflowWarning for sections that may overflow
    """
    warnings: list[OverflowWarning] = []
    normalized_style = normalize_style(style)

    # Define max lines per style
    max_lines_by_style = {
        "musician": 12,
        "audience": 18,
    }

    max_lines = max_lines_by_style.get(normalized_style, 12)

    logger.debug(
        f"Estimating overflow for style '{normalized_style}' (max {max_lines} lines)"
    )

    occurrence_totals: dict[str, int] = {}
    for section_name in song.arrangement:
        if section_name in song.sections:
            occurrence_totals[section_name] = (
                occurrence_totals.get(section_name, 0) + 1
            )
    occurrence_seen: dict[str, int] = {}

    for section_name in song.arrangement:
        if section_name not in song.sections:
            # Skip invalid references (handled by validate_song)
            continue

        section = song.sections[section_name]
        occurrence_seen[section_name] = occurrence_seen.get(section_name, 0) + 1
        occurrence_number = occurrence_seen[section_name]
        occurrence_total = occurrence_totals[section_name]
        parts = split_section_lines(section.lines)
        part_total = len(parts)

        for part_number, part_lines in enumerate(parts, start=1):
            if normalized_style == "audience":
                lyric_lines = [
                    line for line in part_lines if (line.text or "").strip()
                ]
                if not lyric_lines:
                    continue
                line_count = len(lyric_lines)
            else:
                line_count = len(part_lines)

                # Add extra lines for section notes and slide notes if present.
                if section.notes:
                    line_count += len(section.notes)
                line_count += len(
                    practice_notes_for_slide(
                        song.practice_notes,
                        section.name,
                        part_number,
                        occurrence_number,
                        occurrence_total,
                    )
                )

            if line_count > max_lines:
                warning_name = section_name
                if occurrence_total > 1 and part_total > 1:
                    warning_name = (
                        f"{section_name} (repeat {occurrence_number} of "
                        f"{occurrence_total}, slide {part_number} of {part_total})"
                    )
                elif occurrence_total > 1:
                    warning_name = (
                        f"{section_name} (repeat {occurrence_number} of "
                        f"{occurrence_total})"
                    )
                elif part_total > 1:
                    warning_name = (
                        f"{section_name} ({part_number} of {part_total})"
                    )
                suggestion = _generate_overflow_suggestion(
                    warning_name, line_count, max_lines
                )
                warnings.append(
                    OverflowWarning(
                        section_name=warning_name,
                        estimated_lines=line_count,
                        max_lines=max_lines,
                        suggestion=suggestion,
                    )
                )
                logger.info(
                    f"Overflow warning: {warning_name} has {line_count} lines (max {max_lines})"
                )

    return warnings


def _generate_overflow_suggestion(
    section_name: str, estimated_lines: int, max_lines: int
) -> str:
    """Generate a helpful suggestion for handling overflow.

    Args:
        section_name: Name of the overflowing section
        estimated_lines: Number of lines in the section
        max_lines: Maximum recommended lines

    Returns:
        Suggestion string
    """
    excess = estimated_lines - max_lines

    if excess <= 3:
        return "Consider slightly reducing font size or removing non-essential notes"
    elif excess <= 6:
        return f"Consider splitting '{section_name}' into two slides (e.g., '{section_name} (1)' and '{section_name} (2)')"
    else:
        return f"Strongly recommend splitting '{section_name}' into multiple slides or reducing content significantly"


def check_licensing(song: SongYAML) -> list[str]:
    """Return licensing warnings if information incomplete.

    Checks for:
    - Missing license number
    - Incomplete copyright information
    - License permission reminder

    Args:
        song: The SongYAML to check

    Returns:
        List of warning messages about licensing
    """
    warnings: list[str] = []

    logger.debug(f"Checking licensing for song: {song.title}")

    # Missing license number warning
    if not song.license_number or not song.license_number.strip():
        warnings.append(
            "License number is missing. Please verify licensing information before use."
        )
        logger.info("Missing license number")

    # Incomplete copyright warning
    if not song.copyright or not song.copyright.strip():
        warnings.append(
            "Copyright information is incomplete. Please add copyright details."
        )
        logger.info("Missing copyright information")

    # Permission reminder (always included)
    warnings.append(
        "Reminder: Please verify that you have permission to use this song before use."
    )

    return warnings
