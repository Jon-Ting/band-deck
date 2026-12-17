from unittest.mock import patch

import requests

from src.utils.official_lyrics_search import (
    parse_city_alight_page,
    search_city_alight,
    search_emu_music,
)


class FakeResponse:
    def __init__(self, text="", json_data=None, status_code=200):
        self.text = text
        self._json_data = json_data
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")

    def json(self):
        return self._json_data


CITYALIGHT_RESOURCES = """
<html><body>
  <a href="/song/rise-with-the-sun/">Rise with the Sun</a>
  <a href="/song/the-god-we-love-nicene-creed/">The God We Love (Nicene Creed)</a>
</body></html>
"""

CITYALIGHT_PAGE = """
<html>
<head><title>Rise with the Sun | CityAlight</title></head>
<body>
<article>
  <div class="et_pb_text"><div class="et_pb_text_inner">Rise with the Sun<br>Lyrics &amp; Charts</div></div>
  <div class="et_pb_text"><div class="et_pb_text_inner">Piano, Vocal, Guitar</div></div>
  <div class="et_pb_text"><div class="et_pb_text_inner">Lyrics</div></div>
  <div class="et_pb_text"><div class="et_pb_text_inner">
    <p><strong>Verse 1</strong><br>There is a song<br>Of joyful thanks</p>
    <p><strong>Chorus</strong><br>Rise with the sun</p>
    <p><strong>Final Chorus</strong><br>Rise with the sun again</p>
    <p>REPEAT CHORUS</p>
  </div></div>
  <p>CCLI: 7267972</p>
</article>
</body>
</html>
"""


def test_city_alight_search_returns_clean_lyrics_without_repeat_instructions():
    with patch(
        "requests.get",
        side_effect=[
            FakeResponse(CITYALIGHT_RESOURCES),
            FakeResponse(CITYALIGHT_PAGE),
        ],
    ) as mock_get:
        result = search_city_alight("Rise with the Sun", artist="City Alight")

    assert result is not None
    assert result["source_name"] == "CityAlight"
    assert result["title"] == "Rise with the Sun"
    assert result["artist"] == "City Alight"
    assert result["original_key"] is None
    assert result["license_number"] == "7267972"
    assert "Verse 1\nThere is a song\nOf joyful thanks" in result["content"]
    assert "Chorus\nRise with the sun" in result["content"]
    assert "Chorus 2\nRise with the sun again" in result["content"]
    assert "REPEAT CHORUS" not in result["content"]
    assert mock_get.call_args_list[1].args[0].endswith("/song/rise-with-the-sun/")


def test_city_alight_search_matches_title_without_parenthetical_subtitle():
    html = CITYALIGHT_PAGE.replace("Rise with the Sun", "The God We Love")
    with patch(
        "requests.get",
        side_effect=[FakeResponse(CITYALIGHT_RESOURCES), FakeResponse(html)],
    ):
        result = search_city_alight("The God We Love", artist="CityAlight")

    assert result is not None
    assert result["content"]


def test_city_alight_search_rejects_wrong_artist_and_missing_song():
    with patch("requests.get") as mock_get:
        assert search_city_alight("Rise with the Sun", artist="Hillsong") is None
    mock_get.assert_not_called()

    with patch("requests.get", return_value=FakeResponse(CITYALIGHT_RESOURCES)):
        assert search_city_alight("Missing Song", artist="CityAlight") is None


def test_parse_city_alight_page_rejects_page_without_lyrics():
    assert (
        parse_city_alight_page(
            "<html><body><p>No lyrics here</p></body></html>",
            song_name="Rise with the Sun",
            source_url="https://cityalight.com/song/rise-with-the-sun/",
        )
        is None
    )


def test_city_alight_keeps_lyrics_that_begin_with_end_marker_words():
    html = """
    <html><body><article>
      <div class="et_pb_text"><div class="et_pb_text_inner">Lyrics</div></div>
      <div class="et_pb_text"><div class="et_pb_text_inner">
        <p><strong>Verse 1</strong><br>I return to You<br>I return to Your love</p>
      </div></div>
    </article></body></html>
    """
    result = parse_city_alight_page(
        html,
        song_name="Return",
        source_url="https://cityalight.com/song/return/",
    )

    assert result is not None
    assert result["content"] == "Verse 1\nI return to You\nI return to Your love"


def test_city_alight_does_not_use_the_lyrics_label_as_content():
    html = """
    <html><body><article>
      <div class="et_pb_text"><div class="et_pb_text_inner">Lyrics</div></div>
    </article></body></html>
    """
    assert (
        parse_city_alight_page(
            html,
            song_name="Return",
            source_url="https://cityalight.com/song/return/",
        )
        is None
    )


EMU_SUGGEST = {
    "resources": {
        "results": {
            "pages": [],
            "products": [
                {
                    "title": "Other Song",
                    "handle": "other-song",
                    "body": "<p><strong>Verse 1</strong><br>Other lyric</p>",
                },
                {
                    "title": "Consider Christ",
                    "handle": "consider-christ",
                    "body": (
                        "<p><strong>Verse 1</strong><br>Consider Christ<br>"
                        "That he should take the penalty for me<br>"
                        "<strong>Chorus</strong><br>My Lord and God</p>"
                        "<p>CCLI Song # 1980516<br>Words by Bryson Smith<br>"
                        "© 1996 Emu Music Ltd</p>"
                    ),
                },
            ],
        }
    }
}


def test_emu_search_uses_suggest_body_and_extracts_lyrics_and_ccli():
    with patch(
        "requests.get",
        return_value=FakeResponse(json_data=EMU_SUGGEST),
    ) as mock_get:
        result = search_emu_music("Consider Christ", artist="Emu")

    assert result is not None
    assert result["source_name"] == "Emu Music"
    assert result["title"] == "Consider Christ"
    assert result["artist"] == "Emu"
    assert result["original_key"] is None
    assert result["license_number"] == "1980516"
    assert result["source_url"] == "https://emumusic.com/products/consider-christ"
    assert "Verse 1\nConsider Christ\nThat he should take the penalty for me" in result["content"]
    assert "Chorus\nMy Lord and God" in result["content"]
    assert "CCLI" not in result["content"]
    assert "Words by" not in result["content"]
    assert mock_get.call_count == 1


def test_emu_search_stops_at_metadata_sections_and_fetches_page_if_body_empty():
    payload = {
        "resources": {
            "results": {
                "pages": [
                    {
                        "title": "Lord Jesus, You Are Risen",
                        "handle": "lord-jesus-you-are-risen",
                        "body": "",
                    }
                ],
                "products": [],
            }
        }
    }
    page_html = """
    <html><body>
      <div class="rte">
        <p>Lord Jesus You are risen<br>And death has been undone</p>
        <p>CCLI # 4641450</p>
        <p>Scripture References<br>Matthew 28</p>
        <p>Visit the album page</p>
      </div>
    </body></html>
    """
    with patch(
        "requests.get",
        side_effect=[
            FakeResponse(json_data=payload),
            FakeResponse(page_html),
        ],
    ) as mock_get:
        result = search_emu_music("Lord Jesus, You Are Risen", artist="Emu Music")

    assert result is not None
    assert result["source_url"] == "https://emumusic.com/pages/lord-jesus-you-are-risen"
    assert result["content"] == "Verse 1\nLord Jesus You are risen\nAnd death has been undone"
    assert result["license_number"] == "4641450"
    assert mock_get.call_count == 2


def test_emu_search_rejects_wrong_artist_and_malformed_payload():
    with patch("requests.get") as mock_get:
        assert search_emu_music("Consider Christ", artist="Chris Tomlin") is None
    mock_get.assert_not_called()

    with patch("requests.get", return_value=FakeResponse(json_data={})):
        assert search_emu_music("Consider Christ", artist="Emu Music") is None

    with patch("requests.get", return_value=FakeResponse(json_data={"resources": {"results": {"products": [{"title": "Other", "handle": "other", "body": "<p>Lyrics</p>"}]}}})):
        assert search_emu_music("Consider Christ", artist="Emu Music") is None
