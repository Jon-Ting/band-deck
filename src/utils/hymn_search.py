"""Search public-domain traditional-song chord charts on WorshipChordBook."""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from src.utils.chord_parser import (
    get_semitone_shift,
    normalize_chord_superscripts,
    transpose_chord_string,
)
from src.utils.hymnal_search import search_hymnal
from src.utils.lyricshymn_search import search_lyricshymn
from src.utils.song_matching import (
    artist_matches,
    is_generic_artist,
    query_title,
    title_matches,
    unique_section_name,
)
from src.utils.yaml_converter import infer_original_key_for_target


logger = logging.getLogger(__name__)

BASE_URL = "https://worshipchordbook.com"
SEARCH_URL = f"{BASE_URL}/hymns"
USER_AGENT = "Band-Deck/1.0"
TIMEOUT_SECONDS = 15


def _render_chord_line(
    line_element: Any,
    *,
    semitones: int,
    use_flats: bool,
) -> tuple[str, str]:
    """Return the aligned chord row and lyric row for one song line."""
    lyric_parts: list[str] = []
    chords: list[tuple[int, str]] = []
    lyric_length = 0

    for span in line_element.find_all("span"):
        classes = span.get("class") or []
        if "chord-token" in classes:
            raw_chord = str(span.get("data-chord") or span.get_text(strip=True)).strip()
            chord = normalize_chord_superscripts(raw_chord)
            if semitones:
                chord = transpose_chord_string(chord, semitones, use_flats)
            if chord:
                chords.append((lyric_length, chord))
        elif "lyric-text" in classes:
            text = span.get_text()
            lyric_parts.append(text)
            lyric_length += len(text)

    lyric = "".join(lyric_parts).rstrip()
    if not lyric_parts:
        lyric = line_element.get_text().rstrip()

    chord_line = ""
    cursor = 0
    for position, chord in sorted(chords, key=lambda item: item[0]):
        target = max(position, cursor + 1) if chord_line else position
        chord_line += " " * (target - cursor)
        chord_line += chord
        cursor = target + len(chord)

    return chord_line.rstrip(), lyric.rstrip()


def _parse_key(soup: BeautifulSoup) -> str | None:
    for pill in soup.select(".meta-pill"):
        label = pill.select_one(".meta-pill-label")
        value = pill.select_one(".meta-pill-value")
        if label and value and label.get_text(strip=True).lower() == "key":
            key = value.get_text(" ", strip=True)
            if key:
                return key

    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        text = script.get_text()
        match = re.search(r'"musicalKey"\s*:\s*"([^"]+)"', text)
        if match:
            return match.group(1)
    return None


def _parse_authors(soup: BeautifulSoup) -> str:
    authors_element = soup.select_one(".song-show-authors")
    if not authors_element:
        return ""
    text = authors_element.get_text(" ", strip=True)
    text = re.sub(r"\((?:writer|composer|arranger|lyricist)\)", "", text, flags=re.I)
    text = re.sub(r"\s+,", ",", text)
    return " ".join(text.split()).strip(" ,")


def _extract_candidates(html: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    candidates: list[dict[str, str]] = []
    seen_urls: set[str] = set()

    for anchor in soup.find_all("a", href=True):
        href = urljoin(BASE_URL, anchor["href"])
        if "/hymns/" not in href or href.rstrip("/") == SEARCH_URL:
            continue
        key = href.split("?")[0].rstrip("/")
        if key in seen_urls:
            continue
        title_element = anchor.select_one(".song-card-title") or anchor
        author_element = anchor.select_one(".song-card-author")
        title = " ".join(title_element.get_text(" ", strip=True).split())
        if not title:
            continue
        seen_urls.add(key)
        candidates.append(
            {
                "title": title,
                "author": (
                    " ".join(author_element.get_text(" ", strip=True).split())
                    if author_element
                    else ""
                ),
                "url": key,
            }
        )
    return candidates


def _pick_candidate(
    candidates: list[dict[str, str]],
    song_name: str,
    artist: str,
) -> tuple[dict[str, str] | None, bool]:
    matches = [
        candidate
        for candidate in candidates
        if title_matches(candidate["title"], song_name)
    ]
    if not matches:
        return None, False

    if not is_generic_artist(artist):
        matches = [
            candidate
            for candidate in matches
            if artist_matches(artist, candidate.get("author", ""))
        ]
        if not matches:
            return None, True
    return matches[0], False


def parse_hymn_page(
    html: str,
    *,
    song_name: str,
    artist: str = "",
    target_key: str | None = None,
    source_url: str,
) -> dict[str, Any] | None:
    """Parse one WorshipChordBook song page into the shared result shape."""
    soup = BeautifulSoup(html, "html.parser")
    title_element = soup.select_one(".song-show-title")
    title = title_element.get_text(" ", strip=True) if title_element else ""
    if not title or not title_matches(title, song_name):
        return None

    chart = soup.select_one(".chord-chart")
    if not chart:
        return None

    original_key = _parse_key(soup)
    semitones = 0
    use_flats = False
    if original_key and target_key and original_key != target_key:
        semitones = get_semitone_shift(original_key, target_key)
        use_flats = "b" in target_key

    sections: list[tuple[str, list[str]]] = []
    used_names: set[str] = set()
    current_name = ""
    current_lines: list[str] = []

    def flush_section() -> None:
        nonlocal current_name, current_lines
        if current_lines:
            name = current_name or "Verse"
            sections.append((unique_section_name(name, used_names), current_lines))
        current_name = ""
        current_lines = []

    for element in chart.find_all(
        ["p", "div"], class_=["section-label", "chord-line", "chord-blank"]
    ):
        classes = element.get("class") or []
        if "section-label" in classes:
            flush_section()
            current_name = element.get_text(" ", strip=True) or "Verse"
            continue
        if "chord-blank" in classes:
            continue
        if "chord-line" not in classes:
            continue

        if not current_name:
            current_name = "Verse"
        chord_line, lyric_line = _render_chord_line(
            element,
            semitones=semitones,
            use_flats=use_flats,
        )
        if chord_line.strip():
            current_lines.append(chord_line)
        if lyric_line.strip():
            current_lines.append(lyric_line)

    flush_section()
    content = "\n\n".join(
        f"{name}\n" + "\n".join(lines) for name, lines in sections if lines
    )
    if not content.strip():
        return None
    original_key, content = infer_original_key_for_target(
        content, original_key, target_key
    )

    authors = _parse_authors(soup)
    display_artist = artist.strip() or authors or "Traditional"
    return {
        "title": title,
        "search_name": song_name,
        "artist": display_artist,
        "content": content,
        "source_url": source_url,
        "original_key": original_key,
        "source_name": "WorshipChordBook",
    }


def _search_worship_chord_book(
    song_name: str,
    artist: str = "",
    target_key: str | None = None,
) -> tuple[dict[str, Any] | None, bool]:
    try:
        response = requests.get(
            SEARCH_URL,
            params={"q": query_title(song_name)},
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        candidates = _extract_candidates(getattr(response, "text", ""))
        candidate, artist_mismatch = _pick_candidate(
            candidates, song_name, artist
        )
        if not candidate:
            return None, artist_mismatch

        page_response = requests.get(
            candidate["url"],
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
        )
        page_response.raise_for_status()
        return (
            parse_hymn_page(
                getattr(page_response, "text", ""),
                song_name=song_name,
                artist=artist,
                target_key=target_key,
                source_url=candidate["url"],
            ),
            False,
        )
    except requests.RequestException as exc:
        logger.info("Traditional-song search failed for %r: %s", song_name, exc)
        return None, False
    except Exception as exc:  # noqa: BLE001 - keep source failures as None
        logger.error("Error parsing traditional-song search data: %s", exc)
        return None, False


def search_hymn_lyrics(
    song_name: str,
    artist: str = "",
    target_key: str | None = None,
) -> dict[str, Any] | None:
    """Search the lyrics-only traditional-song fallback."""
    return search_lyricshymn(
        song_name, artist=artist, target_key=target_key
    )


def search_hymn(
    song_name: str,
    artist: str = "",
    target_key: str | None = None,
    *,
    include_lyrics: bool = True,
) -> dict[str, Any] | None:
    """Search public traditional-song sources and return one exact title match."""
    result, stop_fallback = _search_worship_chord_book(
        song_name, artist=artist, target_key=target_key
    )
    if result or stop_fallback:
        return result

    result = search_hymnal(
        song_name, artist=artist, target_key=target_key
    )
    if result:
        return result
    if not include_lyrics:
        return None
    return search_hymn_lyrics(
        song_name, artist=artist, target_key=target_key
    )
