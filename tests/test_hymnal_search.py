from unittest.mock import patch

import requests

from src.utils.hymnal_search import parse_hymnal_page, search_hymnal


class FakeResponse:
    def __init__(self, text="", status_code=200):
        self.text = text
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")


SEARCH_HTML = """
<html><body>
  <a class="hn-sr__item" href="/en/hymn/h/43">
    <span class="hn-sr__t"><mark>Abba</mark>, Father, we approach Thee</span>
  </a>
  <a class="hn-sr__item" href="/en/hymn/h/44">
    <span class="hn-sr__t">Other Hymn</span>
  </a>
</body></html>
"""

HYMN_HTML = """
<html>
<head>
  <script type="application/ld+json">
    {"name": "Abba, Father, we approach Thee", "musicalKey": "Eb Major",
     "lyricist": [{"name": "James George Deck"}],
     "composer": [{"name": "Franz Joseph Haydn"}]}
  </script>
</head>
<body>
  <h1>Abba, Father, we approach Thee</h1>
  <span id="keysig">E♭ Major</span>
  <span id="fromkeysig">D Major</span>
  <div class="verse" data-type="verse">
    <div class="verse-num"><span>1</span></div>
    <div class="chord-container">
      <div class="line">
        <div class="chord-text"><span class="chord">D</span>“Abba,</div>
        <div class="hn-word">Fa<div class="chord-text"><span class="chord">A</span>ther,”&nbsp;</div></div>
        <div class="chord-text"><span class="chord">A/C♯</span>we</div>
        <div class="hn-word">ap<div class="chord-text"><span class="chord">D</span>proach</div></div>
        Thee
      </div>
      <div class="line">
        <div class="chord-text"><span class="chord">G/B-C</span>this</div>
        <div class="chord-text"><span class="chord">D</span>line</div>
      </div>
    </div>
  </div>
</body>
</html>
"""


def test_search_hymnal_returns_transposed_chords_and_display_key():
    with patch(
        "requests.get",
        side_effect=[FakeResponse(SEARCH_HTML), FakeResponse(HYMN_HTML)],
    ) as mock_get:
        result = search_hymnal(
            "Abba, Father! We Approach Thee",
            artist="Believer's Hymnbook",
            target_key="E",
        )

    assert result is not None
    assert result["source_name"] == "Hymnal.net"
    assert result["title"] == "Abba, Father, we approach Thee"
    assert result["artist"] == "Believer's Hymnbook"
    assert result["original_key"] == "D"
    assert result["source_url"] == "https://www.hymnal.net/en/hymn/h/43"
    assert "Verse 1" in result["content"]
    assert "“Abba, Father,” we approach Thee" in result["content"]
    assert "E        B      B/D# E" in result["content"]
    assert "A/C# D E" in result["content"]
    assert mock_get.call_args_list[0].kwargs["params"] == {
        "s": "Abba, Father! We Approach Thee"
    }


def test_search_hymnal_rejects_wrong_artist_and_missing_title():
    with patch(
        "requests.get",
        side_effect=[FakeResponse(SEARCH_HTML), FakeResponse(HYMN_HTML)],
    ):
        assert (
            search_hymnal(
                "Abba, Father! We Approach Thee",
                artist="Chris Tomlin",
            )
            is None
        )

    with patch("requests.get", return_value=FakeResponse(SEARCH_HTML)):
        assert search_hymnal("Missing Hymn") is None


def test_parse_hymnal_page_rejects_wrong_title():
    assert (
        parse_hymnal_page(
            HYMN_HTML,
            song_name="Different Song",
            source_url="https://www.hymnal.net/en/hymn/h/43",
        )
        is None
    )
