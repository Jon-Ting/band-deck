"""Tests for the fallback WorshipCommons song source."""

from __future__ import annotations

import requests

from src.utils.search import search_song
from src.utils.worship_commons_search import (
    chordpro_to_content,
    search_worship_commons,
)
from src.utils.yaml_converter import parse_sections_from_content


SAMPLE_CHORDPRO = (
    "Verse 1\n"
    "[G]Amazing grace! how [C]sweet the [G]sound,\n"
    "that saved a wretch like [D]me!\n"
    "\n"
    "Chorus\n"
    "[C]Praise God [G]forever"
)

SEARCH_RESULT = {
    "id": "song-1",
    "title": "Amazing Grace",
    "writer": "John Newton",
    "songKey": "G",
    "license": "PD",
}
DETAIL_RESULT = {
    "id": "song-1",
    "title": "Amazing Grace",
    "writer": "John Newton",
    "songKey": "G",
    "chordPro": SAMPLE_CHORDPRO,
    "ccli": "22025",
}


class FakeResponse:
    def __init__(self, *, payload=None, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error")

    def json(self):
        return self._payload


def test_chordpro_to_content_builds_sections_and_transposes():
    content = chordpro_to_content(SAMPLE_CHORDPRO, original_key="G", target_key="A")
    sections = parse_sections_from_content(content)

    assert list(sections) == ["Verse 1", "Chorus"]
    verse = sections["Verse 1"]
    assert verse.lines[0].text == "Amazing grace! how sweet the sound,"
    assert [chord.chord for chord in verse.lines[0].chords] == ["A", "D", "A"]
    assert verse.lines[1].text == "that saved a wretch like me!"
    assert verse.lines[1].chords[0].chord == "E"
    assert [chord.chord for chord in sections["Chorus"].lines[0].chords] == ["D", "A"]


def test_search_worship_commons_matches_exact_title(monkeypatch):
    calls = []

    def fake_get(url, **kwargs):
        calls.append((url, kwargs))
        if url.endswith("/songs"):
            return FakeResponse(payload=[SEARCH_RESULT])
        return FakeResponse(payload=DETAIL_RESULT)

    monkeypatch.setattr(requests, "get", fake_get)

    result = search_worship_commons("Amazing Grace", "Traditional")

    assert result is not None
    assert result["title"] == "Amazing Grace"
    assert result["artist"] == "John Newton"
    assert result["original_key"] == "G"
    assert result["source_name"] == "WorshipCommons"
    assert result["source_url"] == "https://worshipcommons.org/songs/song-1/"
    assert result["license_number"] == "22025"
    assert "Verse 1" in result["content"]
    assert "Amazing grace! how sweet the sound," in result["content"]
    assert len(calls) == 2
    assert calls[0][1]["params"] == {"q": "Amazing Grace"}


def test_search_worship_commons_rejects_title_and_artist_mismatch(monkeypatch):
    def fake_get(url, **kwargs):
        return FakeResponse(payload=[{"id": "other", "title": "Amazing Grace (My Chains Are Gone)"}])

    monkeypatch.setattr(requests, "get", fake_get)
    assert search_worship_commons("Amazing Grace") is None

    def fake_exact(url, **kwargs):
        return FakeResponse(payload=[SEARCH_RESULT])

    monkeypatch.setattr(requests, "get", fake_exact)
    assert search_worship_commons("Amazing Grace", "Chris Tomlin") is None


def test_search_worship_commons_folds_ampersand_in_title_and_query(monkeypatch):
    calls = []
    search_result = {
        "id": "song-2",
        "title": "The Battle And The Blessing",
        "writer": "CityAlight",
        "songKey": "G",
    }
    detail_result = {
        "id": "song-2",
        "title": "The Battle And The Blessing",
        "writer": "CityAlight",
        "songKey": "G",
        "chordPro": "Verse 1\n[G]Sing out\n",
    }

    def fake_get(url, **kwargs):
        calls.append((url, kwargs))
        if url.endswith("/songs"):
            return FakeResponse(payload=[search_result])
        return FakeResponse(payload=detail_result)

    monkeypatch.setattr(requests, "get", fake_get)
    result = search_worship_commons("The Battle & The Blessing", "CityAlight")

    assert result is not None
    assert calls[0][1]["params"] == {"q": "The Battle and The Blessing"}


def test_search_worship_commons_accepts_generic_label_and_numbered_subtitle(monkeypatch):
    search_result = {
        "id": "song-3",
        "title": "Psalm 23 (The Lord's My Shepherd)",
        "writer": "Stuart Townend",
        "songKey": "D",
    }
    detail_result = {
        "id": "song-3",
        "title": "Psalm 23 (The Lord's My Shepherd)",
        "writer": "Stuart Townend",
        "songKey": "D",
        "chordPro": "Verse 1\n[D]The Lord's my Shepherd\n",
    }

    def fake_get(url, **kwargs):
        if url.endswith("/songs"):
            return FakeResponse(payload=[search_result])
        return FakeResponse(payload=detail_result)

    monkeypatch.setattr(requests, "get", fake_get)
    result = search_worship_commons("Psalm 23", "Mission Praise")

    assert result is not None
    assert result["title"] == "Psalm 23 (The Lord's My Shepherd)"


def test_search_song_falls_back_when_worship_together_has_no_page(monkeypatch):
    def fake_get(url, **kwargs):
        if "worshiptogether.com" in url:
            return FakeResponse(status_code=404)
        if url.endswith("/songs"):
            return FakeResponse(payload=[SEARCH_RESULT])
        return FakeResponse(payload=DETAIL_RESULT)

    monkeypatch.setattr(requests, "get", fake_get)
    result = search_song("Amazing Grace")

    assert result is not None
    assert result["source_name"] == "WorshipCommons"
    assert result["title"] == "Amazing Grace"
    assert "Verse 1" in result["content"]
