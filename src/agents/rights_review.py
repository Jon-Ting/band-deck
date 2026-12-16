"""Deterministic source and rights review summary, with JSON export."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.utils.song_validator import check_licensing
from src.utils.yaml_models import SongYAML

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
EXPORTS_DIR = ROOT_DIR / "data" / "exports"


def _clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def build_song_rights_entry(song: SongYAML) -> dict[str, Any]:
    """Return the source and rights review entry for one song."""
    urls = [
        str(url).strip()
        for url in (song.source_urls or [])
        if str(url).strip()
    ]
    sources = [
        {
            "url": url,
            "confidence": "uncertain",
            "note": "Internet source. Check the licence before use.",
        }
        for url in dict.fromkeys(urls)
    ]
    if not sources:
        sources = [
            {
                "url": None,
                "confidence": "unknown",
                "note": "No source URL is recorded.",
            }
        ]

    authors = [
        str(author).strip()
        for author in (song.authors or [])
        if str(author).strip()
    ]
    license_number = _clean_text(song.license_number)
    copyright_text = _clean_text(song.copyright)

    items: list[str] = []
    try:
        items.extend(check_licensing(song))
    except Exception as exc:  # noqa: BLE001 - licensing check must not crash review
        items.append(f"Licensing check could not run: {exc}")
    if not any(author.lower() != "unknown" for author in authors):
        items.append(
            "Song authors are missing or marked Unknown. "
            "Add the writer before you share this deck."
        )
    if sources[0]["url"] is None:
        items.append(
            "No source URL is recorded. Add the source so others can check it."
        )
    items = list(dict.fromkeys(str(item).strip() for item in items if str(item).strip()))

    return {
        "title": song.title or "Untitled",
        "authors": authors or ["Unknown"],
        "license_number": license_number,
        "copyright": copyright_text,
        "license_status": "recorded" if license_number else "missing",
        "copyright_status": "recorded" if copyright_text else "missing",
        "sources": sources,
        "items_needing_review": items,
    }


def build_rights_review(songs: list[SongYAML]) -> dict[str, Any]:
    """Build a source and rights review summary for a list of songs."""
    entries = [build_song_rights_entry(song) for song in songs]
    review_items: list[str] = []
    for entry in entries:
        for item in entry["items_needing_review"]:
            note = f"{entry['title']}: {item}"
            if note not in review_items:
                review_items.append(note)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "song_count": len(entries),
        "songs": entries,
        "review_items": review_items,
    }


def export_rights_review(review: dict[str, Any]) -> Path:
    """Write the review summary to a JSON file and return its path."""
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = EXPORTS_DIR / f"rights-review-{uuid.uuid4()}.json"
    payload = dict(review)
    payload["exported_at"] = datetime.now(timezone.utc).isoformat()
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    return path
