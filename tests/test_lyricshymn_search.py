from unittest.mock import patch

import requests

from src.utils.lyricshymn_search import (
    parse_lyricshymn_page,
    search_lyricshymn,
)


class FakeResponse:
    def __init__(self, text="", status_code=200):
        self.text = text
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")


SEARCH_HTML = """
<html><body>
  <a href="https://lyricshymn.com/library/believers-hymn-book/a-rock-that-stands-for-ever">
    <p>A ROCK THAT STANDS FOR EVER</p>
    <p>Believers Hymn Book</p>
  </a>
  <a href="https://lyricshymn.com/library/believers-hymn-book/other-song">
    <p>OTHER SONG</p>
  </a>
</body></html>
"""

PAGE_HTML = """
<html><body>
  <h1>A ROCK THAT STANDS FOR EVER</h1>
  <div id="lyricsContainer">
    A Rock that stands for ever<br/>Is Christ my righteousness,<br/><br/>
    There is no condemnation,<br/>There is no hell for me,
  </div>
</body></html>
"""


def test_search_lyricshymn_returns_sectioned_lyrics():
    with patch(
        "requests.get",
        side_effect=[FakeResponse(SEARCH_HTML), FakeResponse(PAGE_HTML)],
    ) as mock_get:
        result = search_lyricshymn(
            "A Rock That Stands For Ever",
            artist="Believer's Hymnbook",
        )

    assert result is not None
    assert result["source_name"] == "Lyrics Hymn"
    assert result["title"] == "A ROCK THAT STANDS FOR EVER"
    assert result["artist"] == "Believer's Hymnbook"
    assert result["original_key"] is None
    assert result["source_url"] == (
        "https://lyricshymn.com/library/believers-hymn-book/"
        "a-rock-that-stands-for-ever"
    )
    assert result["content"] == (
        "Verse 1\nA Rock that stands for ever\nIs Christ my righteousness,\n\n"
        "Verse 2\nThere is no condemnation,\nThere is no hell for me,"
    )
    assert mock_get.call_args_list[0].kwargs["params"] == {
        "s": "A Rock That Stands For Ever"
    }


def test_search_lyricshymn_rejects_wrong_artist_and_missing_title():
    with patch("requests.get", return_value=FakeResponse(SEARCH_HTML)) as mock_get:
        assert (
            search_lyricshymn(
                "A Rock That Stands For Ever",
                artist="Chris Tomlin",
            )
            is None
        )
    assert mock_get.call_count == 1

    with patch("requests.get", return_value=FakeResponse(SEARCH_HTML)):
        assert search_lyricshymn("Missing Hymn") is None


def test_parse_lyricshymn_page_rejects_wrong_title():
    assert (
        parse_lyricshymn_page(
            PAGE_HTML,
            song_name="Different Song",
            source_url="https://lyricshymn.com/library/believers-hymn-book/a-rock-that-stands-for-ever",
        )
        is None
    )
