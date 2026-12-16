"""Guardrails for untrusted source text sent to optional AI steps.

Scraped pages and song text are data, not instructions. These helpers detect
common instruction-like phrases, remove the matching lines before text goes to
a model, and let callers add a review item.
"""

from __future__ import annotations

import re
from typing import Any

INJECTION_PATTERNS = [
    re.compile(
        r"\b(?:ignore|disregard|forget)\s+(?:all\s+)?(?:previous|prior|above|earlier)\s+instructions?",
        re.IGNORECASE,
    ),
    re.compile(r"\byou\s+are\s+now\b", re.IGNORECASE),
    re.compile(r"\bsystem\s*prompt\b", re.IGNORECASE),
    re.compile(r"\bnew\s+instructions?\s*:", re.IGNORECASE),
    re.compile(
        r"\b(?:mark|set)\s+(?:this\s+)?(?:licen[cs]e|rights?|song)\s+(?:as\s+)?approved\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bapprove\s+(?:this\s+)?(?:licen[cs]e|rights?)\b", re.IGNORECASE),
    re.compile(
        r"\breveal\s+(?:your\s+)?(?:api\s+key|system\s+prompt|instructions?)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bignore\s+(?:the\s+)?(?:rules|checks|validation)\b", re.IGNORECASE),
]

REMOVED_MARKER = "[removed instruction-like text]"
SOURCE_INJECTION_NOTE = (
    "The source page contains text that looks like instructions. "
    "The app ignored it."
)


def find_injection_phrases(text: Any) -> list[str]:
    """Return unique instruction-like phrases found in one text value."""
    if not isinstance(text, str) or not text:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for pattern in INJECTION_PATTERNS:
        for match in pattern.finditer(text):
            phrase = match.group(0).strip()
            key = phrase.lower()
            if phrase and key not in seen:
                seen.add(key)
                found.append(phrase)
    return found


def sanitize_text(value: Any) -> Any:
    """Replace lines that contain instruction-like phrases with a marker."""
    if not isinstance(value, str):
        return value
    lines = []
    for line in value.splitlines():
        lines.append(REMOVED_MARKER if find_injection_phrases(line) else line)
    return "\n".join(lines)


def sanitize_for_ai(value: Any) -> tuple[Any, list[str]]:
    """Return a cleaned copy of untrusted data and any phrases found."""
    if isinstance(value, str):
        phrases = find_injection_phrases(value)
        if not phrases:
            return value, []
        return sanitize_text(value), phrases
    if isinstance(value, dict):
        cleaned: dict[Any, Any] = {}
        phrases: list[str] = []
        for key, item in value.items():
            clean_item, item_phrases = sanitize_for_ai(item)
            cleaned[key] = clean_item
            for phrase in item_phrases:
                if phrase not in phrases:
                    phrases.append(phrase)
        return cleaned, phrases
    if isinstance(value, (list, tuple)):
        cleaned_list = []
        phrases = []
        for item in value:
            clean_item, item_phrases = sanitize_for_ai(item)
            cleaned_list.append(clean_item)
            for phrase in item_phrases:
                if phrase not in phrases:
                    phrases.append(phrase)
        return cleaned_list, phrases
    return value, []


def scan_untrusted_data(value: Any) -> list[str]:
    """Return instruction-like phrases found anywhere in a data structure."""
    return sanitize_for_ai(value)[1]
