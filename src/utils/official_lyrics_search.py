"""Lyrics-only fallbacks from official CityAlight and Emu Music pages."""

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
    title_base,
    title_matches,
    unique_section_name,
)


logger = logging.getLogger(__name__)

CITYALIGHT_BASE_URL = "https://cityalight.com"
CITYALIGHT_RESOURCES_URL = f"{CITYALIGHT_BASE_URL}/resources/"
EMU_BASE_URL = "https://emumusic.com"
EMU_SUGGEST_URL = f"{EMU_BASE_URL}/search/suggest.json"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
TIMEOUT_SECONDS = 15

_SECTION_HEADER_RE = re.compile(
    r"^(intro|verse|chorus|pre[\s-]?chorus|bridge|refrain|interlude|instrumental|"
    r"outro|tag|turnaround|ending|vamp|post[\s-]?chorus|solo|break)\s*(\d+)?$",
    re.IGNORECASE,
)
_NON_LYRIC_PREFIXES = (
    "ccli",
    "produced by",
    "words by",
    "music by",
    "words and music by",
    "mixed by",
    "vocals:",
)
_NON_LYRIC_PATTERNS = (
    re.compile(r"^listen on (?:spotify|apple|youtube|amazon)\b", re.IGNORECASE),
    re.compile(r"^\(?c\)\s*\d{4}", re.IGNORECASE),
)
_END_MARKER_PATTERNS = (
    re.compile(r"^scripture references\b", re.IGNORECASE),
    re.compile(r"^visit the (?:album|song) page\b", re.IGNORECASE),
    re.compile(r"^return to (?:album|song|index|top|home)\b", re.IGNORECASE),
    re.compile(r"^further options\b", re.IGNORECASE),
    re.compile(r"^sheet music\b", re.IGNORECASE),
    re.compile(r"^album credits\b", re.IGNORECASE),
)
_REPEAT_INSTRUCTION_RE = re.compile(
    r"^(?:repeat|sing)\s+(?:the\s+)?(?:chorus|verse|bridge|refrain|tag|v\d+)\b",
    re.IGNORECASE,
)
_CCLI_RE = re.compile(
    r"CCLI(?:\s*Song)?\s*:?\s*(?:#|No\.?)?\s*(\d{4,})",
    re.IGNORECASE,
)


def _normalise_section_heading(line: str) -> str | None:
    text = line.strip().rstrip(":").strip()
    text = re.sub(r"^(?:final|last)\s+", "", text, flags=re.IGNORECASE)
    if not _SECTION_HEADER_RE.match(text):
        return None
    text = re.sub(r"([A-Za-z])(\d)", r"\1 \2", text)
    text = re.sub(r"\s+", " ", text)
    return text.title()


def _is_non_lyric_line(line: str) -> bool:
    if _REPEAT_INSTRUCTION_RE.match(line.strip()):
        return True
    stripped = line.strip().strip("|").strip()
    lowered = stripped.lower()
    if lowered.startswith(_NON_LYRIC_PREFIXES):
        return True
    if any(pattern.match(stripped) for pattern in _NON_LYRIC_PATTERNS):
        return True
    if "©" in line:
        return True
    if lowered.startswith(("http://", "https://")):
        return True
    return False


def _is_end_marker(line: str) -> bool:
    stripped = line.strip().strip("|").strip()
    return any(pattern.match(stripped) for pattern in _END_MARKER_PATTERNS)


def _element_lines(element: Any) -> list[str]:
    fragment = BeautifulSoup(str(element), "html.parser")
    for br in fragment.find_all("br"):
        br.replace_with("\n")
    for tag in fragment.find_all(["script", "style", "meta", "noscript"]):
        tag.decompose()
    text = fragment.get_text()
    return [line.strip() for line in text.splitlines() if line.strip()]


def _blocks_to_sections(blocks: list[list[str]]) -> list[tuple[str, list[str]]]:
    sections: list[tuple[str, list[str]]] = []
    used_names: set[str] = set()
    current_name = ""
    current_lines: list[str] = []
    current_is_auto = False
    auto_counter = 0

    def flush_section() -> None:
        nonlocal current_name, current_lines, current_is_auto
        if current_lines:
            name = current_name or "Verse"
            sections.append((unique_section_name(name, used_names), current_lines))
        current_name = ""
        current_lines = []
        current_is_auto = False

    stop_all = False
    for raw_lines in blocks:
        if stop_all:
            break
        lines: list[str] = []
        for line in raw_lines:
            if not line:
                continue
            if _is_end_marker(line):
                stop_all = True
                break
            if _is_non_lyric_line(line):
                continue
            lines.append(line)
        if not lines:
            continue

        has_heading = any(_normalise_section_heading(line) for line in lines)
        if not has_heading and current_is_auto:
            flush_section()

        for line in lines:
            heading = _normalise_section_heading(line)
            if heading:
                flush_section()
                current_name = heading
                current_is_auto = False
                continue
            if not current_name:
                auto_counter += 1
                current_name = f"Verse {auto_counter}"
                current_is_auto = True
            current_lines.append(line)

    flush_section()
    return sections


def _html_to_sections(html: str) -> list[tuple[str, list[str]]]:
    soup = BeautifulSoup(html or "", "html.parser")
    blocks: list[list[str]] = []
    for element in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "p", "li"]):
        lines = _element_lines(element)
        if lines:
            blocks.append(lines)
    if not blocks:
        lines = _element_lines(soup)
        if lines:
            blocks.append(lines)
    return _blocks_to_sections(blocks)


def _sections_to_content(sections: list[tuple[str, list[str]]]) -> str:
    return "\n\n".join(
        f"{name}\n" + "\n".join(lines) for name, lines in sections if lines
    )


def _extract_ccli(text: str) -> str | None:
    match = _CCLI_RE.search(text or "")
    return match.group(1) if match else None


def _city_alight_candidates(html: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    candidates: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for anchor in soup.find_all("a", href=True):
        href = urljoin(CITYALIGHT_BASE_URL, anchor["href"])
        parsed = urlparse(href)
        if "/song/" not in parsed.path:
            continue
        title = " ".join(anchor.get_text(" ", strip=True).split())
        if not title:
            continue
        url = href.split("?")[0].rstrip("/") + "/"
        if url in seen_urls:
            continue
        seen_urls.add(url)
        candidates.append({"title": title, "url": url})
    return candidates


def _pick_city_alight_candidate(
    candidates: list[dict[str, str]],
    song_name: str,
) -> dict[str, str] | None:
    exact = [c for c in candidates if title_matches(c["title"], song_name)]
    if exact:
        return exact[0]
    base_matches = [
        c
        for c in candidates
        if title_matches(title_base(c["title"]), song_name)
    ]
    return base_matches[0] if base_matches else None


def _city_alight_lyrics_sections(
    soup: BeautifulSoup,
) -> list[tuple[str, list[str]]]:
    modules = soup.select(".et_pb_text")
    for index, module in enumerate(modules):
        if module.get_text(" ", strip=True).lower() != "lyrics":
            continue
        for next_module in modules[index + 1 : index + 4]:
            inner = next_module.select_one(".et_pb_text_inner") or next_module
            text = next_module.get_text(" ", strip=True)
            if not text or text.lower() == "lyrics":
                continue
            sections = _html_to_sections(str(inner))
            if sections:
                return sections

    best_sections: list[tuple[str, list[str]]] = []
    best_line_count = 0
    for module in modules:
        text = module.get_text(" ", strip=True)
        if not text or text.lower() in {"lyrics", "song credits"}:
            continue
        if "Lyrics & Charts" in text or "Song Credits" in text:
            continue
        if "Piano, Vocal" in text or "Lead Sheet" in text:
            continue
        inner = module.select_one(".et_pb_text_inner") or module
        sections = _html_to_sections(str(inner))
        line_count = sum(len(lines) for _, lines in sections)
        if line_count > best_line_count:
            best_sections = sections
            best_line_count = line_count
    return best_sections


def parse_city_alight_page(
    html: str,
    *,
    song_name: str,
    artist: str = "",
    candidate_title: str = "",
    source_url: str,
) -> dict[str, Any] | None:
    """Parse a CityAlight song page into a lyrics-only result."""
    soup = BeautifulSoup(html, "html.parser")
    sections = _city_alight_lyrics_sections(soup)
    content = _sections_to_content(sections)
    if not content.strip():
        return None

    title = ""
    title_tag = soup.find("title")
    if title_tag:
        title = re.split(r"\s*[|–—]\s*", title_tag.get_text(" ", strip=True))[0].strip()
    title = title or candidate_title or song_name
    full_text = soup.get_text(" ", strip=True)
    return {
        "title": title,
        "search_name": song_name,
        "artist": artist.strip() or "CityAlight",
        "content": content,
        "source_url": source_url,
        "original_key": None,
        "source_name": "CityAlight",
        "license_number": _extract_ccli(full_text),
    }


def search_city_alight(
    song_name: str,
    artist: str = "",
    target_key: str | None = None,
) -> dict[str, Any] | None:
    """Search official CityAlight song pages for lyrics when no chart exists."""
    del target_key
    try:
        if artist and not is_generic_artist(artist) and not artist_matches(
            artist, "CityAlight"
        ):
            return None
        resources_response = requests.get(
            CITYALIGHT_RESOURCES_URL,
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
        )
        resources_response.raise_for_status()
        candidates = _city_alight_candidates(
            getattr(resources_response, "text", "")
        )
        candidate = _pick_city_alight_candidate(candidates, song_name)
        if not candidate:
            return None

        page_response = requests.get(
            candidate["url"],
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
        )
        page_response.raise_for_status()
        return parse_city_alight_page(
            getattr(page_response, "text", ""),
            song_name=song_name,
            artist=artist,
            candidate_title=candidate["title"],
            source_url=candidate["url"],
        )
    except requests.RequestException as exc:
        logger.info("CityAlight search failed for %r: %s", song_name, exc)
        return None
    except Exception as exc:  # noqa: BLE001 - keep source failures as None
        logger.error("Error parsing CityAlight song data: %s", exc)
        return None


def _emu_candidates(payload: dict[str, Any]) -> list[dict[str, str]]:
    resources = payload.get("resources") if isinstance(payload, dict) else {}
    results = resources.get("results") if isinstance(resources, dict) else {}
    candidates: list[dict[str, str]] = []
    if not isinstance(results, dict):
        return candidates

    for kind, path in (("pages", "pages"), ("products", "products")):
        items = results.get(kind)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            title = " ".join(str(item.get("title") or "").split())
            handle = str(item.get("handle") or "").strip()
            if not title or not handle:
                continue
            candidates.append(
                {
                    "title": title,
                    "url": f"{EMU_BASE_URL}/{path}/{handle}",
                    "body": str(item.get("body") or ""),
                    "kind": kind,
                }
            )
    return candidates


def _pick_emu_candidate(
    candidates: list[dict[str, str]],
    song_name: str,
) -> dict[str, str] | None:
    matches = [c for c in candidates if title_matches(c["title"], song_name)]
    if not matches:
        return None
    return max(
        matches,
        key=lambda c: (
            len(_html_to_sections(c.get("body", ""))),
            len(c.get("body", "")),
            c.get("kind") == "products",
        ),
    )


def _emu_page_sections(html: str) -> tuple[list[tuple[str, list[str]]], str]:
    soup = BeautifulSoup(html or "", "html.parser")
    best_sections: list[tuple[str, list[str]]] = []
    best_line_count = 0
    for element in soup.select(".rte"):
        sections = _html_to_sections(str(element))
        line_count = sum(len(lines) for _, lines in sections)
        if line_count > best_line_count:
            best_sections = sections
            best_line_count = line_count
    full_text = soup.get_text(" ", strip=True)
    return best_sections, full_text


def parse_emu_song(
    *,
    title: str,
    body_html: str,
    page_html: str,
    song_name: str,
    artist: str = "",
    source_url: str,
) -> dict[str, Any] | None:
    """Parse an Emu Music suggestion body or page into a lyrics-only result."""
    sections = _html_to_sections(body_html)
    full_text = BeautifulSoup(body_html or "", "html.parser").get_text(" ", strip=True)
    if not sections and page_html:
        sections, page_text = _emu_page_sections(page_html)
        full_text = f"{full_text} {page_text}".strip()
    content = _sections_to_content(sections)
    if not content.strip():
        return None

    return {
        "title": title or song_name,
        "search_name": song_name,
        "artist": artist.strip() or "Emu Music",
        "content": content,
        "source_url": source_url,
        "original_key": None,
        "source_name": "Emu Music",
        "license_number": _extract_ccli(full_text),
    }


def search_emu_music(
    song_name: str,
    artist: str = "",
    target_key: str | None = None,
) -> dict[str, Any] | None:
    """Search Emu Music lyrics when no public chord chart exists."""
    del target_key
    try:
        if artist and not is_generic_artist(artist) and not artist_matches(
            artist, "Emu Music"
        ):
            return None
        response = requests.get(
            EMU_SUGGEST_URL,
            params={
                "q": query_title(song_name),
                "resources[type]": "page,product",
                "resources[limit]": "10",
            },
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        payload = response.json()
        candidates = _emu_candidates(payload)
        candidate = _pick_emu_candidate(candidates, song_name)
        if not candidate:
            return None

        body_html = candidate.get("body", "")
        page_html = ""
        if not _html_to_sections(body_html):
            page_response = requests.get(
                candidate["url"],
                headers={"User-Agent": USER_AGENT},
                timeout=TIMEOUT_SECONDS,
            )
            page_response.raise_for_status()
            page_html = getattr(page_response, "text", "")

        return parse_emu_song(
            title=candidate["title"],
            body_html=body_html,
            page_html=page_html,
            song_name=song_name,
            artist=artist,
            source_url=candidate["url"],
        )
    except requests.RequestException as exc:
        logger.info("Emu Music search failed for %r: %s", song_name, exc)
        return None
    except Exception as exc:  # noqa: BLE001 - keep source failures as None
        logger.error("Error parsing Emu Music song data: %s", exc)
        return None
