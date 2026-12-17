"""Search public chord charts on Ultimate Guitar."""

from __future__ import annotations

import html as html_lib
import json
import logging
import re
from typing import Any

import requests
from bs4 import BeautifulSoup

from src.utils.chord_parser import (
    get_semitone_shift,
    is_valid_chord,
    normalize_chord_superscripts,
    transpose_chord_string,
)
from src.utils.yaml_converter import infer_original_key_for_target
from src.utils.song_matching import (
    artist_matches,
    is_generic_artist,
    normalize_title,
    query_artist,
    query_title,
    title_matches,
    unique_section_name,
)


logger = logging.getLogger(__name__)

SEARCH_URL = "https://www.ultimate-guitar.com/search.php"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
TIMEOUT_SECONDS = 15

_CH_TAG_RE = re.compile(r"\[ch\](.*?)\[/ch\]", re.IGNORECASE)
_SECTION_RE = re.compile(
    r"^\[((?:"
    r"Intro|Verse|Pre[-\s]?Chorus|Chorus|Bridge|"
    r"Interlude|Instrumental|Outro|Tag|"
    r"Turnaround|Ending|Vamp|Refrain|"
    r"Post[-\s]?Chorus|Solo|Break"
    r")[^\]]*)\]$",
    re.IGNORECASE,
)
_REPEAT_MARKER_RE = re.compile(r"\s*[\(\[]?\s*(?:[xXx]\s*\d+|\d+\s*[xXx])\s*[\)\]]?\s*")
_LEADING_METADATA_RE = re.compile(
    r"^(?:(?:capo|key|tuning|bpm|tempo|difficulty|artist|album)\s*[:=\-]|"
    r"capo\s+\d|(?:tabbed|transcribed|submitted)\s+by\b)",
    re.IGNORECASE,
)
_REPEAT_TOKEN_RE = re.compile(r"^(?:[xX×]\s*\d+|\d+\s*[xX×]|\(?(?:[xX×]\s*\d+|\d+\s*[xX×])\)?)$")
_ALLOWED_NON_CHORD_TOKENS = {"|", "/", "-", "–", "—", ":", ".", "..", "...", "N.C.", "NC"}


def _extract_store(html: str) -> dict[str, Any] | None:
    soup = BeautifulSoup(html, "html.parser")
    element = soup.select_one(".js-store[data-content]")
    if not element:
        element = soup.select_one("[data-content]")
    if not element:
        return None
    try:
        data = json.loads(element.get("data-content") or "")
    except (TypeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _search_results(html: str) -> list[dict[str, Any]]:
    data = _extract_store(html) or {}
    results = (
        data.get("store", {})
        .get("page", {})
        .get("data", {})
        .get("results", [])
    )
    return results if isinstance(results, list) else []


def _pick_candidate(
    results: list[dict[str, Any]],
    song_name: str,
    artist: str,
) -> dict[str, Any] | None:
    matches: list[dict[str, Any]] = []
    for result in results:
        if not isinstance(result, dict):
            continue
        if result.get("type") != "Chords":
            continue
        if result.get("tab_access_type") not in (None, "public"):
            continue
        if result.get("marketing_type"):
            continue
        tab_url = str(result.get("tab_url") or "")
        if not tab_url.startswith("https://tabs.ultimate-guitar.com/tab/"):
            continue
        if not title_matches(result.get("song_name"), song_name):
            continue
        if not is_generic_artist(artist) and not artist_matches(
            artist, result.get("artist_name")
        ):
            continue
        matches.append(result)

    if not matches:
        return None

    def score(result: dict[str, Any]) -> tuple[int, int, float]:
        artist_exact = int(
            bool(artist)
            and not is_generic_artist(artist)
            and artist_matches(artist, result.get("artist_name"))
        )
        try:
            votes = int(result.get("votes") or 0)
        except (TypeError, ValueError):
            votes = 0
        try:
            rating = float(result.get("rating") or 0)
        except (TypeError, ValueError):
            rating = 0.0
        return (artist_exact, votes, rating)

    return max(matches, key=score)


def _normalize_chord(raw: str) -> str:
    return normalize_chord_superscripts(html_lib.unescape(str(raw or "")).strip())


def _transpose_chord(chord: str, semitones: int, use_flats: bool) -> str:
    normalized = _normalize_chord(chord)
    if not is_valid_chord(normalized):
        return ""
    if semitones:
        return transpose_chord_string(normalized, semitones, use_flats)
    return normalized


def _clean_section_name(raw_name: str) -> str:
    name = re.sub(r"\s+", " ", raw_name.strip()).strip(" -:")
    name = _REPEAT_MARKER_RE.sub(" ", name)
    name = re.sub(r"\s+", " ", name).strip(" -:")
    if not name:
        return "Verse"
    keyword_match = re.match(
        r"^(intro|verse|pre[\s-]?chorus|chorus|bridge|interlude|instrumental|"
        r"outro|tag|turnaround|ending|vamp|refrain|post[\s-]?chorus|solo|break)"
        r"(.*)$",
        name,
        re.IGNORECASE,
    )
    if keyword_match:
        keyword = keyword_match.group(1).title()
        keyword = keyword.replace("Prechorus", "Pre-Chorus").replace(
            "Postchorus", "Post-Chorus"
        )
        remainder = keyword_match.group(2).strip()
        name = f"{keyword} {remainder}".strip()
    return name


def _is_leading_metadata(
    line: str,
    *,
    song_name: str = "",
    artist: str = "",
) -> bool:
    stripped = line.strip()
    if _LEADING_METADATA_RE.match(stripped):
        return True
    if len(stripped) >= 120 or "|" in stripped:
        return False
    if not re.search(r"\s+[-–—]\s+", stripped):
        return False
    if not song_name or not artist:
        return False
    line_key = normalize_title(stripped)
    title_key = normalize_title(song_name)
    artist_key = normalize_title(artist)
    return bool(
        title_key
        and artist_key
        and title_key in line_key
        and artist_key in line_key
    )


def _has_lyric_text(text: str) -> bool:
    without_repeats = re.sub(r"\b(?:[xX×]\s*\d+|\d+\s*[xX×])\b", " ", text)
    return bool(re.search(r"[A-Za-z]", without_repeats))


def _is_allowed_non_chord_token(token: str) -> bool:
    stripped = token.strip("()[]{}.,;:")
    return (
        token in _ALLOWED_NON_CHORD_TOKENS
        or stripped.upper() in {"NC", "N.C."}
        or bool(_REPEAT_TOKEN_RE.match(token))
    )


def _render_chord_row(
    line: str,
    *,
    semitones: int,
    use_flats: bool,
) -> str | None:
    """Return a transposed, parser-safe chord row, or None."""
    def raw_chord_or_space(match: re.Match[str]) -> str:
        raw_chord = _normalize_chord(match.group(1))
        return raw_chord if is_valid_chord(raw_chord) else " "

    plain = _CH_TAG_RE.sub(raw_chord_or_space, html_lib.unescape(line))
    plain = plain.replace("|", " ")

    chords: list[tuple[int, str]] = []
    for match in re.finditer(r"\S+", plain):
        token = match.group(0)
        candidate = token.strip("()[]{}.,;:|")
        if is_valid_chord(candidate):
            chord = _transpose_chord(candidate, semitones, use_flats)
            if chord:
                offset = token.find(candidate)
                chords.append((match.start() + max(offset, 0), chord))
        elif not _is_allowed_non_chord_token(token):
            return None

    if not chords:
        return None

    row = ""
    cursor = 0
    for position, chord in sorted(chords, key=lambda item: item[0]):
        target = max(position, cursor + 1) if row else position
        row += " " * (target - cursor)
        row += chord
        cursor = target + len(chord)
    return row.rstrip()


def _render_inline_line(
    line: str,
    *,
    semitones: int,
    use_flats: bool,
) -> list[str]:
    """Convert one ChordPro-like UG line into aligned chord/lyric rows."""
    lyric_parts: list[str] = []
    chords: list[tuple[int, str]] = []
    lyric_length = 0
    cursor = 0

    for match in _CH_TAG_RE.finditer(line):
        segment = line[cursor:match.start()]
        lyric_parts.append(segment)
        lyric_length += len(segment)
        chord = _transpose_chord(match.group(1), semitones, use_flats)
        if chord:
            chords.append((lyric_length, chord))
        cursor = match.end()
    lyric_parts.append(line[cursor:])
    lyric_raw = "".join(lyric_parts)

    if not chords:
        lyric = lyric_raw.strip()
        return [lyric] if lyric else []

    leading = len(lyric_raw) - len(lyric_raw.lstrip(" "))
    lyric = lyric_raw.strip()
    adjusted = [(max(position - leading, 0), chord) for position, chord in chords]

    chord_line = ""
    cursor_pos = 0
    for position, chord in sorted(adjusted, key=lambda item: item[0]):
        target = max(position, cursor_pos + 1) if chord_line else position
        chord_line += " " * (target - cursor_pos)
        chord_line += chord
        cursor_pos = target + len(chord)

    return [chord_line.rstrip(), lyric] if lyric else [chord_line.rstrip()]


def _line_to_nodes(
    line: str,
    *,
    semitones: int,
    use_flats: bool,
) -> list[str]:
    stripped = line.strip()
    if not stripped:
        return []

    if _CH_TAG_RE.search(line):
        outside = _CH_TAG_RE.sub(" ", line)
        if _has_lyric_text(outside):
            return _render_inline_line(line, semitones=semitones, use_flats=use_flats)
        chord_row = _render_chord_row(line, semitones=semitones, use_flats=use_flats)
        return [chord_row] if chord_row else []

    chord_row = _render_chord_row(line, semitones=semitones, use_flats=use_flats)
    if chord_row:
        return [chord_row]
    return [stripped]


def convert_ug_wiki_to_content(
    wiki_content: str,
    *,
    original_key: str | None = None,
    target_key: str | None = None,
    song_name: str = "",
    artist: str = "",
) -> str:
    """Convert Ultimate Guitar wiki tab text into sectioned chord/lyric text."""
    semitones = 0
    use_flats = False
    if original_key and target_key and original_key != target_key:
        semitones = get_semitone_shift(original_key, target_key)
        use_flats = "b" in target_key

    text = html_lib.unescape(str(wiki_content or ""))
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\[tab\]", "\n__TAB_START__\n", text, flags=re.IGNORECASE)
    text = re.sub(r"\[/tab\]", "\n__TAB_END__\n", text, flags=re.IGNORECASE)

    sections: list[tuple[str, list[str]]] = []
    used_names: set[str] = set()
    current_name = ""
    current_lines: list[str] = []
    has_started = False

    def flush_section() -> None:
        nonlocal current_name, current_lines
        if current_lines:
            sections.append(
                (unique_section_name(current_name or "Verse", used_names), current_lines)
            )
        current_name = ""
        current_lines = []

    def add_nodes(nodes: list[str]) -> None:
        nonlocal current_name, has_started
        if not nodes:
            return
        has_started = True
        if not current_name:
            current_name = "Verse"
        current_lines.extend(nodes)

    def process_tab_block(tab_lines: list[str]) -> None:
        pending_chord: str | None = None
        for raw_line in tab_lines:
            line = raw_line.rstrip()
            if not line.strip():
                continue
            if _CH_TAG_RE.search(line):
                outside = _CH_TAG_RE.sub(" ", line)
                if _has_lyric_text(outside):
                    if pending_chord:
                        add_nodes([pending_chord])
                        pending_chord = None
                    add_nodes(
                        _render_inline_line(
                            line, semitones=semitones, use_flats=use_flats
                        )
                    )
                    continue
                chord_row = _render_chord_row(
                    line, semitones=semitones, use_flats=use_flats
                )
                if pending_chord:
                    add_nodes([pending_chord])
                pending_chord = chord_row
                continue

            if pending_chord:
                add_nodes([pending_chord, line.strip()])
                pending_chord = None
                continue

            chord_row = _render_chord_row(
                line, semitones=semitones, use_flats=use_flats
            )
            if chord_row:
                add_nodes([chord_row])
            else:
                add_nodes([line.strip()])

        if pending_chord:
            add_nodes([pending_chord])

    inside_tab = False
    tab_lines: list[str] = []

    for raw_line in text.split("\n"):
        marker = raw_line.strip()
        if marker == "__TAB_START__":
            inside_tab = True
            tab_lines = []
            continue
        if marker == "__TAB_END__":
            if inside_tab:
                process_tab_block(tab_lines)
            inside_tab = False
            tab_lines = []
            continue
        if inside_tab:
            tab_lines.append(raw_line)
            continue

        if not marker:
            continue

        section_match = _SECTION_RE.match(marker)
        if section_match:
            flush_section()
            has_started = True
            current_name = _clean_section_name(section_match.group(1))
            continue

        if not has_started and not _CH_TAG_RE.search(raw_line):
            if _is_leading_metadata(
                marker, song_name=song_name, artist=artist
            ) and not _render_chord_row(
                raw_line, semitones=semitones, use_flats=use_flats
            ):
                continue

        add_nodes(
            _line_to_nodes(raw_line, semitones=semitones, use_flats=use_flats)
        )

    flush_section()
    if not sections:
        return ""

    return "\n\n".join(
        f"{name}\n" + "\n".join(lines) for name, lines in sections if lines
    )


def _extract_tab_payload(html: str) -> tuple[dict[str, Any], dict[str, Any]]:
    data = _extract_store(html) or {}
    page_data = data.get("store", {}).get("page", {}).get("data", {})
    tab = page_data.get("tab") if isinstance(page_data, dict) else {}
    tab_view = page_data.get("tab_view") if isinstance(page_data, dict) else {}
    return (
        tab if isinstance(tab, dict) else {},
        tab_view if isinstance(tab_view, dict) else {},
    )


def _tab_key(tab: dict[str, Any], tab_view: dict[str, Any]) -> str | None:
    meta = tab_view.get("meta")
    if isinstance(meta, dict):
        key = str(meta.get("tonality") or "").strip()
        if key:
            return key
    key = str(tab.get("tonality_name") or "").strip()
    return key or None


def search_ultimate_guitar(
    song_name: str,
    artist: str = "",
    target_key: str | None = None,
) -> dict[str, Any] | None:
    """Search Ultimate Guitar public chord tabs for one exact song match."""
    try:
        artist_query = query_artist(artist)
        query = f"{query_title(song_name)} {artist_query}".strip()
        search_response = requests.get(
            SEARCH_URL,
            params={"search_type": "title", "value": query},
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
        )
        search_response.raise_for_status()
        results = _search_results(getattr(search_response, "text", ""))
        candidate = _pick_candidate(results, song_name, artist)
        if not candidate:
            return None

        tab_url = str(candidate.get("tab_url") or "").split("?")[0]
        tab_response = requests.get(
            tab_url,
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
        )
        tab_response.raise_for_status()
        tab, tab_view = _extract_tab_payload(getattr(tab_response, "text", ""))
        if not tab:
            return None
        if not title_matches(tab.get("song_name"), song_name):
            return None
        if not is_generic_artist(artist) and not artist_matches(
            artist, tab.get("artist_name")
        ):
            return None

        wiki_tab = tab_view.get("wiki_tab")
        wiki_content = (
            str(wiki_tab.get("content") or "")
            if isinstance(wiki_tab, dict)
            else ""
        )
        if not wiki_content.strip():
            return None

        original_key = _tab_key(tab, tab_view)
        content = convert_ug_wiki_to_content(
            wiki_content,
            original_key=original_key,
            target_key=target_key,
            song_name=song_name,
            artist=artist,
        )
        if not content.strip():
            return None
        original_key, content = infer_original_key_for_target(
            content, original_key, target_key
        )

        display_artist = artist.strip() or str(tab.get("artist_name") or "").strip()
        return {
            "title": str(tab.get("song_name") or song_name).strip(),
            "search_name": song_name,
            "artist": display_artist,
            "content": content,
            "source_url": tab_url,
            "original_key": original_key,
            "source_name": "Ultimate Guitar",
        }
    except requests.RequestException as exc:
        logger.info("Ultimate Guitar search failed for %r: %s", song_name, exc)
        return None
    except Exception as exc:  # noqa: BLE001 - keep source failures as None
        logger.error("Error parsing Ultimate Guitar song data: %s", exc)
        return None
