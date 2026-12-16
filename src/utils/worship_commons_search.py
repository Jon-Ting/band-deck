"""Search the public WorshipCommons (ChurchApps) song catalog."""

from __future__ import annotations

import logging
import re
from typing import Any

import requests

from src.utils.chord_parser import get_semitone_shift, transpose_chord_string
from src.utils.chordpro_parser import parse_chordpro


logger = logging.getLogger(__name__)

API_BASE = "https://api.churchapps.org/commons"
SITE_BASE = "https://worshipcommons.org/songs"
TIMEOUT_SECONDS = 15
GENERIC_ARTISTS = {
    "anonymous",
    "folk",
    "public domain",
    "traditional",
    "traditional hymn",
    "unknown",
    "various",
}


def _normalize(value: Any) -> str:
    """Normalise a title or artist for a case- and punctuation-insensitive match."""
    text = str(value or "").lower().replace("\u2019", "'")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " ".join(text.split())


def _render_chordpro_line(
    raw_line: str,
    *,
    semitones: int = 0,
    use_flats: bool = False,
) -> list[str]:
    """Convert one ChordPro line into aligned chord and lyric rows."""
    parsed = parse_chordpro(raw_line)
    chords = sorted(parsed.chords, key=lambda item: item.position)
    lyric_line = parsed.text.rstrip()

    if not chords:
        return [lyric_line] if lyric_line.strip() else []

    chord_parts: list[str] = []
    cursor = 0
    for chord_pos in chords:
        chord = chord_pos.chord
        if semitones:
            chord = transpose_chord_string(chord, semitones, use_flats)
        target = max(chord_pos.position, cursor)
        chord_parts.append(" " * (target - cursor))
        chord_parts.append(chord)
        cursor = target + len(chord)
    chord_line = "".join(chord_parts).rstrip()

    if lyric_line.strip():
        return [chord_line, lyric_line]
    return [chord_line]


def chordpro_to_content(
    chordpro: str,
    *,
    original_key: str | None = None,
    target_key: str | None = None,
) -> str:
    """Convert ChordPro text into the sectioned plain-text search shape."""
    semitones = 0
    use_flats = False
    if original_key and target_key and original_key != target_key:
        semitones = get_semitone_shift(original_key, target_key)
        use_flats = "b" in target_key

    sections: list[str] = []
    for block in re.split(r"\n\s*\n", str(chordpro or "").strip()):
        raw_lines = [line.rstrip() for line in block.splitlines() if line.strip()]
        if not raw_lines:
            continue

        header = raw_lines[0].strip()
        comment_match = re.match(r"^\{\s*comment\s*:\s*(.+?)\s*\}$", header, re.I)
        if comment_match:
            section_name = comment_match.group(1).strip()
            body_lines = raw_lines[1:]
        elif header.startswith("{") and header.endswith("}"):
            continue
        elif "[" in header and "]" in header:
            section_name = "Verse"
            body_lines = raw_lines
        else:
            section_name = header
            body_lines = raw_lines[1:]

        section_lines = [section_name]
        for body_line in body_lines:
            stripped = body_line.strip()
            if stripped.startswith("{") and stripped.endswith("}"):
                continue
            section_lines.extend(
                _render_chordpro_line(
                    body_line,
                    semitones=semitones,
                    use_flats=use_flats,
                )
            )
        if len(section_lines) > 1:
            sections.append("\n".join(section_lines))

    return "\n\n".join(sections)


def _pick_candidate(
    candidates: list[dict[str, Any]],
    song_name: str,
    artist: str,
) -> dict[str, Any] | None:
    """Pick an exact title match, and filter by artist when one is given."""
    wanted_title = _normalize(song_name)
    wanted_artist = _normalize(artist)
    ignore_artist = wanted_artist in ("", *GENERIC_ARTISTS)

    exact_matches = [
        candidate
        for candidate in candidates
        if isinstance(candidate, dict)
        and _normalize(candidate.get("title")) == wanted_title
    ]
    if not exact_matches:
        return None

    if not ignore_artist:
        artist_matches = [
            candidate
            for candidate in exact_matches
            if wanted_artist in _normalize(candidate.get("writer"))
            or _normalize(candidate.get("writer")) in wanted_artist
        ]
        if not artist_matches:
            return None
        return artist_matches[0]
    return exact_matches[0]


def search_worship_commons(
    song_name: str,
    artist: str = "",
    target_key: str | None = None,
) -> dict[str, Any] | None:
    """Search WorshipCommons for a song and return the search-result shape.

    Returns ``None`` when the network request fails, the catalog has no exact
    title match, or an explicit artist does not match the song writer.
    """
    try:
        response = requests.get(
            f"{API_BASE}/songs",
            params={"q": song_name},
            headers={"User-Agent": "Band-Deck/1.0"},
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        candidates = response.json()
        if not isinstance(candidates, list):
            return None

        candidate = _pick_candidate(candidates, song_name, artist)
        if candidate is None:
            return None
        song_id = str(candidate.get("id") or "").strip()
        if not song_id:
            return None

        detail_response = requests.get(
            f"{API_BASE}/songs/{song_id}",
            headers={"User-Agent": "Band-Deck/1.0"},
            timeout=TIMEOUT_SECONDS,
        )
        detail_response.raise_for_status()
        detail = detail_response.json()
        if not isinstance(detail, dict):
            return None

        chordpro = str(detail.get("chordPro") or "")
        if not chordpro.strip():
            return None
        original_key = detail.get("songKey") or candidate.get("songKey")
        content = chordpro_to_content(
            chordpro,
            original_key=original_key,
            target_key=target_key,
        )
        if not content.strip():
            return None

        writer = str(
            detail.get("writer") or candidate.get("writer") or artist or ""
        ).strip()
        title = str(detail.get("title") or candidate.get("title") or song_name).strip()
        raw_song: dict[str, Any] = {
            "title": title,
            "search_name": song_name,
            "artist": writer,
            "content": content,
            "source_url": f"{SITE_BASE}/{song_id}/",
            "original_key": original_key,
            "source_name": "WorshipCommons",
        }
        ccli = detail.get("ccli")
        if ccli not in (None, ""):
            raw_song["license_number"] = str(ccli)
        return raw_song
    except (requests.RequestException, ValueError) as exc:
        logger.error("Error searching WorshipCommons: %s", exc)
        return None
    except Exception as exc:  # noqa: BLE001 - keep search failures as None
        logger.error("Error parsing WorshipCommons song data: %s", exc)
        return None
