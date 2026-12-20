"""Search public traditional-song chord charts on Hymnal.net."""

from __future__ import annotations

import json
import logging
import re
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, NavigableString, Tag

from src.utils.chord_parser import (
    get_semitone_shift,
    is_valid_chord,
    normalize_chord_superscripts,
    transpose_chord_string,
)
from src.utils.song_matching import (
    artist_matches,
    is_generic_artist,
    normalize_title,
    query_title,
    title_matches,
    unique_section_name,
)
from src.utils.yaml_converter import infer_original_key_for_target


logger = logging.getLogger(__name__)

BASE_URL = "https://www.hymnal.net"
SEARCH_URL = f"{BASE_URL}/en/search"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
TIMEOUT_SECONDS = 15

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff]")


def _clean_key(value: Any) -> str | None:
    text = str(value or "").replace("♭", "b").replace("♯", "#").strip()
    match = re.match(r"^([A-G][#b]?)(?![A-Za-z])", text)
    if not match:
        return None
    return match.group(1)


def _extract_candidates(html: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html or "", "html.parser")
    candidates: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for anchor in soup.select("a.hn-sr__item[href]"):
        href = urljoin(BASE_URL, anchor["href"])
        if "/hymn/h/" not in href:
            continue
        title_element = anchor.select_one(".hn-sr__t")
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
        candidates.append({"title": title, "url": url})
    return candidates


def _pick_candidate(
    candidates: list[dict[str, str]],
    song_name: str,
) -> dict[str, str] | None:
    matches: list[tuple[int, int, dict[str, str]]] = []
    for order, candidate in enumerate(candidates):
        if not title_matches(candidate["title"], song_name):
            continue
        exact_rank = int(
            normalize_title(candidate["title"]) != normalize_title(song_name)
        )
        matches.append((exact_rank, order, candidate))
    if not matches:
        return None
    matches.sort(key=lambda item: (item[0], item[1]))
    return matches[0][2]


def _page_metadata(soup: BeautifulSoup) -> tuple[str, str | None, list[str]]:
    title = ""
    json_key: str | None = None
    authors: list[str] = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            data = json.loads(script.get_text())
        except (TypeError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        if data.get("name") and not title:
            title = " ".join(str(data["name"]).split())
        if data.get("musicalKey") and not json_key:
            json_key = _clean_key(data["musicalKey"])
        for field in ("lyricist", "composer"):
            value = data.get(field)
            items = value if isinstance(value, list) else [value]
            for item in items:
                if isinstance(item, dict) and item.get("name"):
                    authors.append(str(item["name"]).strip())
                elif isinstance(item, str) and item.strip():
                    authors.append(item.strip())

    if not title:
        heading = soup.find("h1")
        if heading:
            title = " ".join(heading.get_text(" ", strip=True).split())

    original_key: str | None = None
    for selector in ("#fromkeysig", "#keysig"):
        key_element = soup.select_one(selector)
        if key_element:
            original_key = _clean_key(key_element.get_text(" ", strip=True))
            if original_key:
                break
    if not original_key:
        original_key = json_key
    return title, original_key, list(dict.fromkeys(authors))


def _chord_parts(raw_chord: str) -> list[str]:
    parts = [part.strip() for part in re.split(r"\s*-\s*", raw_chord) if part.strip()]
    chords: list[str] = []
    for part in parts:
        chord = normalize_chord_superscripts(part)
        if is_valid_chord(chord):
            chords.append(chord)
    return chords


def _parse_line(line: Any) -> tuple[str, list[tuple[int, str]]]:
    raw_parts: list[str] = []
    chords_raw: list[tuple[int, str]] = []
    position = 0

    def walk(node: Any, in_word: bool = False) -> None:
        nonlocal position
        if isinstance(node, NavigableString):
            text = str(node)
            if in_word:
                text = text.replace("\xa0", " ")
                text = re.sub(r"[\r\n\t]", "", text)
            else:
                text = text.replace("\xa0", " ")
            raw_parts.append(text)
            position += len(text)
            return
        if isinstance(node, Tag):
            classes = node.get("class") or []
            if "chord" in classes:
                for chord in _chord_parts(node.get_text("", strip=True)):
                    chords_raw.append((position, chord))
                return
            child_in_word = in_word or "hn-word" in classes
            for child in node.children:
                walk(child, child_in_word)

    walk(line)
    raw = "".join(raw_parts)
    output: list[str] = []
    mapping = [0] * (len(raw) + 1)
    index = 0
    output_length = 0
    while index < len(raw):
        char = raw[index]
        if char.isspace():
            end = index
            while end < len(raw) and raw[end].isspace():
                end += 1
            if output and end < len(raw):
                output.append(" ")
                output_length += 1
            for raw_index in range(index, min(end + 1, len(raw) + 1)):
                mapping[raw_index] = output_length
            index = end
        else:
            mapping[index] = output_length
            output.append(char)
            output_length += 1
            index += 1
    mapping[len(raw)] = output_length
    while output and output[-1] == " ":
        output.pop()
        output_length -= 1
    lyric = _ZERO_WIDTH_RE.sub("", "".join(output))
    chords = [
        (min(mapping[min(raw_position, len(raw))], len(lyric)), chord)
        for raw_position, chord in chords_raw
    ]
    return lyric, chords


def _render_chord_line(
    chords: list[tuple[int, str]],
    semitones: int,
    use_flats: bool,
) -> str:
    chord_line = ""
    cursor = 0
    for position, raw_chord in chords:
        chord = (
            transpose_chord_string(raw_chord, semitones, use_flats)
            if semitones
            else raw_chord
        )
        target = max(position, cursor + 1) if chord_line else position
        chord_line += " " * (target - cursor)
        chord_line += chord
        cursor = target + len(chord)
    return chord_line.rstrip()


def _text_container_lines(element: Any) -> list[str]:
    fragment = BeautifulSoup(str(element), "html.parser")
    for br in fragment.find_all("br"):
        br.replace_with("\n")
    text = _ZERO_WIDTH_RE.sub("", fragment.get_text())
    lines: list[str] = []
    for raw_line in text.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if line:
            lines.append(line)
    return lines


def _parse_verse(
    verse: Any,
    semitones: int,
    use_flats: bool,
) -> tuple[str, list[str]]:
    number_element = verse.select_one(".verse-num")
    number = (
        " ".join(number_element.get_text(" ", strip=True).split())
        if number_element
        else ""
    )
    name = f"Verse {number}" if number else "Verse"
    container = next(
        (
            candidate
            for candidate in verse.select(".chord-container")
            if candidate.select(".chord")
        ),
        None,
    )
    lines: list[str] = []
    if container:
        for line in container.select(".line"):
            lyric, chords = _parse_line(line)
            if not lyric.strip():
                continue
            if chords:
                lines.append(_render_chord_line(chords, semitones, use_flats))
            lines.append(lyric)
    else:
        text_container = verse.select_one(".text-container")
        if text_container:
            lines.extend(_text_container_lines(text_container))
    return name, lines


def parse_hymnal_page(
    html: str,
    *,
    song_name: str,
    artist: str = "",
    target_key: str | None = None,
    source_url: str,
) -> dict[str, Any] | None:
    """Parse one Hymnal.net song page into the shared result shape."""
    soup = BeautifulSoup(html or "", "html.parser")
    title, original_key, authors = _page_metadata(soup)
    if not title or not title_matches(title, song_name):
        return None
    if artist and not is_generic_artist(artist):
        if not any(artist_matches(artist, author) for author in authors):
            return None

    clean_target = _clean_key(target_key) if target_key else None
    semitones = 0
    use_flats = False
    if original_key and clean_target and original_key != clean_target:
        semitones = get_semitone_shift(original_key, clean_target)
        use_flats = "b" in clean_target

    sections: list[tuple[str, list[str]]] = []
    used_names: set[str] = set()
    for verse in soup.select(".verse"):
        name, lines = _parse_verse(verse, semitones, use_flats)
        if lines:
            sections.append((unique_section_name(name, used_names), lines))
    content = "\n\n".join(
        f"{name}\n" + "\n".join(lines) for name, lines in sections if lines
    )
    if not content.strip():
        return None
    original_key, content = infer_original_key_for_target(
        content, original_key, target_key
    )

    display_artist = artist.strip() or ", ".join(authors) or "Traditional"
    return {
        "title": title,
        "search_name": song_name,
        "artist": display_artist,
        "content": content,
        "source_url": source_url,
        "original_key": original_key,
        "source_name": "Hymnal.net",
    }


def search_hymnal(
    song_name: str,
    artist: str = "",
    target_key: str | None = None,
) -> dict[str, Any] | None:
    """Search Hymnal.net for one exact song title with chords."""
    try:
        response = requests.get(
            SEARCH_URL,
            params={"s": query_title(song_name)},
            headers=HEADERS,
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        candidates = _extract_candidates(getattr(response, "text", ""))
        candidate = _pick_candidate(candidates, song_name)
        if not candidate:
            return None

        page_response = requests.get(
            candidate["url"],
            headers=HEADERS,
            timeout=TIMEOUT_SECONDS,
        )
        page_response.raise_for_status()
        return parse_hymnal_page(
            getattr(page_response, "text", ""),
            song_name=song_name,
            artist=artist,
            target_key=target_key,
            source_url=candidate["url"],
        )
    except requests.RequestException as exc:
        logger.info("Hymnal.net search failed for %r: %s", song_name, exc)
        return None
    except Exception as exc:  # noqa: BLE001 - keep source failures as None
        logger.error("Error parsing Hymnal.net song data: %s", exc)
        return None
