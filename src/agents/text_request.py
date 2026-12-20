"""Deterministic parsing for simple free-text deck requests."""

from __future__ import annotations

import re
from typing import Any


KEY_PATTERN = r"[A-G](?:b|#)?m?"


def parse_free_text_request(text: str) -> dict[str, Any]:
    """Extract simple request fields from text without AI.

    Handles common forms such as:
    - ``Make a musician deck for Morning Light in G``
    - ``Make an audience deck for Morning Light in G``
    - ``Morning Light by Traditional in G``
    - ``Morning Light``

    Unknown wording stays in the song field; the caller can ask a question
    when the result is not clear enough.
    """
    original = str(text or "").strip()
    if not original:
        return {}

    cleaned = re.sub(r"\s+", " ", original)
    lower = cleaned.lower()
    parsed: dict[str, Any] = {}

    for style in ("musician", "audience"):
        if re.search(rf"\b{style}\b", lower):
            parsed["style"] = style
            break

    outputs = [
        fmt
        for fmt in ("yaml", "marp", "html")
        if re.search(rf"\b{fmt}\b", lower)
    ]
    if outputs:
        parsed["outputs"] = outputs

    body = cleaned
    body = re.sub(
        r"(?i)^(?:please\s+)?(?:make|create|build|generate|give\s+me)\s+"
        r"(?:me\s+)?(?:a\s+|an\s+)?"
        r"(?:(?:musician|audience|yaml|marp|html)\s+)*"
        r"(?:slide\s+deck|deck|slides?)\s+"
        r"(?:for\s+)?",
        "",
        body,
    ).strip()
    deck_for = re.search(r"(?i)\b(?:deck|slides?)\s+for\s+(.+)$", body)
    if deck_for:
        body = deck_for.group(1).strip()

    if re.search(r"\bsuggest\b.*\b(?:arrangement|order)\b|\b(?:arrangement|order)\b.*\bsuggest\b", lower):
        parsed["suggest_arrangement"] = True
        body = re.sub(
            r"(?i)\bsuggest\s+(?:an?\s+)?(?:arrangement|order)(?:\s+for)?\s*",
            "",
            body,
        ).strip()

    output_word = r"(?:yaml|marp|html)"
    body = re.sub(
        rf"(?i)\s+(?:with|as|in)\s+{output_word}"
        rf"(?:\s*(?:,|/|\band\b)\s*{output_word})*\s*$",
        "",
        body,
    ).strip()

    key_match = re.match(rf"(?i)^(.+?)\s+in\s+({KEY_PATTERN})\s*$", body)
    if not key_match:
        key_match = re.match(
            rf"(?i)^(.+?)\s+key\s+(?:of\s+)?({KEY_PATTERN})\s*$",
            body,
        )
    if key_match:
        body = key_match.group(1).strip()
        parsed["key"] = key_match.group(2)

    artist_match = re.match(r"(?i)^(.+?)\s+by\s+(.+)$", body)
    if artist_match:
        body = artist_match.group(1).strip()
        parsed["artist"] = artist_match.group(2).strip()

    if body:
        parsed["song"] = body
    return parsed
