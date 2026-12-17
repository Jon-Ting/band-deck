"""Shared title and artist matching for song search sources."""

from __future__ import annotations

import re
import unicodedata
from typing import Any


GENERIC_ARTISTS = {
    "anonymous",
    "believers hymnal",
    "believers hymn book",
    "believers hymnbook",
    "classic hymn",
    "complete mission praise",
    "folk",
    "hymn",
    "hymn book",
    "hymnbook",
    "hymnal",
    "hymns",
    "mission praise",
    "old hymn",
    "older hymn",
    "public domain",
    "the believers hymn book",
    "traditional",
    "traditional hymn",
    "traditional hymns",
    "unknown",
    "various",
}

_CANONICAL_ARTIST_ALIASES = {
    "cityalight": {"cityalight", "city alight"},
    "emu music": {"emu", "emu music"},
    "sovereign grace music": {
        "sgm",
        "sovereign grace",
        "sovereign grace ministries",
        "sovereign grace music",
    },
}
_CANONICAL_ARTIST_NAMES = {
    "cityalight": "CityAlight",
    "emu music": "Emu Music",
    "sovereign grace music": "Sovereign Grace Music",
}
_ALIAS_TO_CANONICAL = {
    alias: canonical
    for canonical, aliases in _CANONICAL_ARTIST_ALIASES.items()
    for alias in aliases
}


def _base_text(value: Any) -> str:
    """Return lowercase ASCII text with normalised apostrophes and dashes."""
    text = str(value or "")
    text = (
        text.replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u2013", "-")
        .replace("\u2014", "-")
    )
    text = text.replace("'", "")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    return text.lower().replace("&", " and ")


def normalize_text(value: Any) -> str:
    """Return a punctuation- and case-insensitive artist or label key."""
    text = _base_text(value)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " ".join(text.split())


def normalize_title(value: Any) -> str:
    """Return a title key that also ignores digit-group separators.

    ``10,000 Reasons`` and ``10000 Reasons`` produce the same key.
    ``The Battle & The Blessing`` and ``The Battle and The Blessing``
    also produce the same key.
    """
    text = _base_text(value)
    text = re.sub(r"(?<=\d)[,\s]+(?=\d)", "", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " ".join(text.split())


def query_title(value: Any) -> str:
    """Return title text for a search request.

    Replaces ``&`` with ``and`` so search engines treat both forms the same.
    """
    text = str(value or "").replace("&", " and ")
    return " ".join(text.split())


def title_base(value: Any) -> str:
    """Return a title without a trailing parenthetical subtitle."""
    return re.sub(r"\s*[\(\[][^\)\]]*[\)\]]\s*$", "", str(value or "")).strip()


def title_matches(left: Any, right: Any) -> bool:
    """Return whether two song titles are the same after normalisation.

    A trailing parenthetical subtitle on a numbered title is ignored, so
    ``Psalm 23`` also matches ``Psalm 23 (The Lord's My Shepherd)``. Two
    different parenthetical subtitles do not match each other.
    """
    left_key = normalize_title(left)
    right_key = normalize_title(right)
    if bool(left_key) and left_key == right_key:
        return True
    left_raw = str(left or "").strip()
    right_raw = str(right or "").strip()
    left_base_raw = title_base(left_raw)
    right_base_raw = title_base(right_raw)
    left_has_subtitle = left_base_raw != left_raw
    right_has_subtitle = right_base_raw != right_raw
    if left_has_subtitle == right_has_subtitle:
        return False
    left_base = normalize_title(left_base_raw)
    right_base = normalize_title(right_base_raw)
    if not left_base or left_base != right_base:
        return False
    return any(char.isdigit() for char in left_base)


def unique_section_name(name: str, used: set[str]) -> str:
    """Return a section name that remains distinct in the parsed song dict."""
    base_name = (name or "Verse").strip() or "Verse"
    if base_name not in used:
        used.add(base_name)
        return base_name
    counter = 2
    while f"{base_name} {counter}" in used:
        counter += 1
    unique = f"{base_name} {counter}"
    used.add(unique)
    return unique


def canonical_artist_key(value: Any) -> str:
    """Return the known artist group key, or an empty string."""
    return _ALIAS_TO_CANONICAL.get(normalize_text(value), "")


def display_artist(value: Any) -> str:
    """Return the preferred search label for a known artist alias."""
    key = canonical_artist_key(value)
    if key:
        return _CANONICAL_ARTIST_NAMES[key]
    return str(value or "").strip()


def is_generic_artist(value: Any) -> bool:
    """Return whether an artist value is a family or hymnbook label.

    Generic labels do not restrict matches to one writer or performer.
    """
    normalized = normalize_text(value)
    return (
        not normalized
        or normalized in GENERIC_ARTISTS
        or normalized.startswith("traditional ")
    )


def artist_matches(wanted: Any, candidate: Any) -> bool:
    """Return whether a candidate artist satisfies the wanted artist."""
    if is_generic_artist(wanted):
        return True

    candidate_normalized = normalize_text(candidate)
    if not candidate_normalized:
        return False

    wanted_key = canonical_artist_key(wanted)
    candidate_key = canonical_artist_key(candidate)
    if wanted_key and wanted_key == candidate_key:
        return True

    wanted_normalized = normalize_text(wanted)
    if wanted_normalized == candidate_normalized:
        return True
    if wanted_normalized.replace(" ", "") == candidate_normalized.replace(" ", ""):
        return True

    wanted_list = wanted_normalized.split()
    candidate_list = candidate_normalized.split()
    wanted_tokens = set(wanted_list)
    candidate_tokens = set(candidate_list)
    if len(wanted_tokens) == 1:
        return (
            len(candidate_list) <= 3
            and candidate_list[0] == wanted_normalized
            and wanted_tokens <= candidate_tokens
        )
    if len(candidate_tokens) == 1:
        return False
    return wanted_tokens <= candidate_tokens or candidate_tokens <= wanted_tokens


def query_artist(value: Any) -> str:
    """Return the artist text to send to a public search engine."""
    if is_generic_artist(value):
        return ""
    return display_artist(value)
