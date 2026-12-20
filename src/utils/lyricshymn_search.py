"""Search public traditional-song lyrics on Lyrics Hymn."""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from src.utils.song_matching import (
    artist_matches,
    is_generic_artist,
    query_title,
    title_matches,
)


logger = logging.getLogger(__name__)

BASE_URL = "https://lyricshymn.com"
SEARCH_URL = f"{BASE_URL}/library/search"
USER_AGENT = "Mozilla/5.0"
HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
TIMEOUT_SECONDS = 15

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff]")


def _book_name(slug: str) -> str:
    return " ".join(part.capitalize() for part in slug.replace("_", "-").split("-"))


def _extract_candidates(html: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html or "", "html.parser")
    candidates: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for anchor in soup.find_all("a", href=True):
        href = urljoin(BASE_URL, anchor["href"])
        parsed = urlparse(href)
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) < 3 or parts[0] != "library" or parts[1] == "search":
            continue
        title_element = anchor.find("p")
        title = (
            " ".join(title_element.get_text(" ", strip=True).split())
            if title_element
            else ""
        )
        if not title:
            continue
        url = href.split("?")[0].rstrip("/")
        if url in seen_urls:
            continue
        seen_urls.add(url)
        candidates.append(
            {
                "title": title,
                "url": url,
                "book": _book_name(parts[1]),
            }
        )
    return candidates


def _pick_candidate(
    candidates: list[dict[str, str]],
    song_name: str,
    artist: str,
) -> dict[str, str] | None:
    matches = [
        candidate
        for candidate in candidates
        if title_matches(candidate["title"], song_name)
    ]
    if not matches:
        return None
    if artist and not is_generic_artist(artist):
        matches = [
            candidate
            for candidate in matches
            if artist_matches(artist, candidate.get("book", ""))
        ]
        if not matches:
            return None
    return matches[0]


def parse_lyricshymn_page(
    html: str,
    *,
    song_name: str,
    artist: str = "",
    source_url: str,
) -> dict[str, Any] | None:
    """Parse one Lyrics Hymn page into a lyrics-only result."""
    soup = BeautifulSoup(html or "", "html.parser")
    heading = soup.find("h1")
    title = " ".join(heading.get_text(" ", strip=True).split()) if heading else ""
    if not title or not title_matches(title, song_name):
        return None

    container = soup.select_one("#lyricsContainer")
    if not container:
        return None
    for br in container.find_all("br"):
        br.replace_with("\n")
    text = _ZERO_WIDTH_RE.sub("", container.get_text())

    stanzas: list[list[str]] = []
    current: list[str] = []
    for raw_line in text.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if line:
            current.append(line)
        elif current:
            stanzas.append(current)
            current = []
    if current:
        stanzas.append(current)
    if not stanzas:
        return None

    content = "\n\n".join(
        f"Verse {number}\n" + "\n".join(lines)
        for number, lines in enumerate(stanzas, start=1)
    )
    return {
        "title": title,
        "search_name": song_name,
        "artist": artist.strip() or "Traditional",
        "content": content,
        "source_url": source_url,
        "original_key": None,
        "source_name": "Lyrics Hymn",
    }


def search_lyricshymn(
    song_name: str,
    artist: str = "",
    target_key: str | None = None,
) -> dict[str, Any] | None:
    """Search Lyrics Hymn for one exact song title as a lyrics fallback."""
    del target_key
    try:
        response = requests.get(
            SEARCH_URL,
            params={"s": query_title(song_name)},
            headers=HEADERS,
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        candidates = _extract_candidates(getattr(response, "text", ""))
        candidate = _pick_candidate(candidates, song_name, artist)
        if not candidate:
            return None

        page_response = requests.get(
            candidate["url"],
            headers=HEADERS,
            timeout=TIMEOUT_SECONDS,
        )
        page_response.raise_for_status()
        return parse_lyricshymn_page(
            getattr(page_response, "text", ""),
            song_name=song_name,
            artist=artist,
            source_url=candidate["url"],
        )
    except requests.RequestException as exc:
        logger.info("Lyrics Hymn search failed for %r: %s", song_name, exc)
        return None
    except Exception as exc:  # noqa: BLE001 - keep source failures as None
        logger.error("Error parsing Lyrics Hymn song data: %s", exc)
        return None
