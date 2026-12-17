import html
import json
from unittest.mock import patch

import requests

from src.utils.ultimate_guitar_search import (
    convert_ug_wiki_to_content,
    search_ultimate_guitar,
)
from src.utils.yaml_api import generate_yaml_response


class FakeResponse:
    def __init__(self, text="", status_code=200):
        self.text = text
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")


def _store_html(payload):
    content = html.escape(json.dumps(payload), quote=True)
    return f'<html><body><div class="js-store" data-content="{content}"></div></body></html>'


def _search_html(results):
    return _store_html({"store": {"page": {"data": {"results": results}}}})


def _tab_html(content, *, artist="CityAlight", title="Yet Not I but Through Christ in Me", key="C"):
    return _store_html(
        {
            "store": {
                "page": {
                    "data": {
                        "tab": {
                            "song_name": title,
                            "artist_name": artist,
                            "tonality_name": key,
                        },
                        "tab_view": {
                            "wiki_tab": {"content": content},
                            "meta": {"tonality": key},
                        },
                    }
                }
            }
        }
    )


def _chords_result(**overrides):
    result = {
        "type": "Chords",
        "tab_access_type": "public",
        "tab_url": "https://tabs.ultimate-guitar.com/tab/cityalight/yet-not-i-chords-1",
        "song_name": "Yet Not I but Through Christ in Me",
        "artist_name": "CityAlight",
        "votes": 500,
        "rating": 4.8,
    }
    result.update(overrides)
    return result


def test_search_returns_matching_chart_and_transposes_once():
    wiki = (
        "[Intro]\r\n"
        "[tab][ch]C[/ch]  [ch]F[/ch]\r\n[ch]C[/ch]\r\n[/tab]\r\n\r\n"
        "[Verse 1]\r\n"
        "[tab][ch]C[/ch]Amazing [ch]G[/ch]grace\r\n[/tab]\r\n\r\n"
        "[Chorus 1]\r\n"
        "[tab][ch]F[/ch]Sing [ch]C[/ch]out\r\n[/tab]\r\n"
    )
    search_results = [
        _chords_result(votes=10, tab_url="https://tabs.ultimate-guitar.com/tab/cityalight/other-chords-0", song_name="Other Song"),
        _chords_result(tab_access_type="private", votes=999, tab_url="https://tabs.ultimate-guitar.com/tab/cityalight/private-chords-2"),
        _chords_result(marketing_type="Official", votes=1000, tab_url="https://tabs.ultimate-guitar.com/tab/cityalight/official-chords-3"),
        _chords_result(type="Ukulele Chords", votes=1000, tab_url="https://tabs.ultimate-guitar.com/tab/cityalight/uke-chords-4"),
        _chords_result(),
    ]

    def fake_get(url, **kwargs):
        if url.startswith("https://www.ultimate-guitar.com/search.php"):
            return FakeResponse(_search_html(search_results))
        return FakeResponse(_tab_html(wiki))

    with patch("requests.get", side_effect=fake_get) as mock_get:
        result = search_ultimate_guitar(
            "Yet Not I but Through Christ in Me",
            artist="City Alight",
            target_key="D",
        )

    assert result is not None
    assert result["source_name"] == "Ultimate Guitar"
    assert result["title"] == "Yet Not I but Through Christ in Me"
    assert result["original_key"] == "C"
    assert result["source_url"].endswith("/yet-not-i-chords-1")
    assert "Intro\nD  G\nD" in result["content"]
    assert "Verse 1\nD       A\nAmazing grace" in result["content"]
    assert "Chorus 1\nG    D\nSing out" in result["content"]
    assert mock_get.call_count == 2
    search_params = mock_get.call_args_list[0].kwargs["params"]
    assert search_params == {
        "search_type": "title",
        "value": "Yet Not I but Through Christ in Me CityAlight",
    }


def test_search_normalizes_ampersand_to_and_in_query():
    search_results = [
        _chords_result(
            song_name="The Battle And The Blessing",
            artist_name="CityAlight",
            tab_url="https://tabs.ultimate-guitar.com/tab/cityalight/the-battle-and-the-blessing-chords-1",
        )
    ]
    wiki = "[Verse]\n[tab][ch]G[/ch]Sing out\n[/tab]\n"

    def fake_get(url, **kwargs):
        if url.startswith("https://www.ultimate-guitar.com/search.php"):
            return FakeResponse(_search_html(search_results))
        return FakeResponse(
            _tab_html(
                wiki,
                title="The Battle And The Blessing",
                key="G",
            )
        )

    with patch("requests.get", side_effect=fake_get) as mock_get:
        result = search_ultimate_guitar(
            "The Battle & The Blessing",
            artist="CityAlight",
        )

    assert result is not None
    assert mock_get.call_args_list[0].kwargs["params"] == {
        "search_type": "title",
        "value": "The Battle and The Blessing CityAlight",
    }


def test_search_rejects_wrong_artist_without_fetching_tab():
    with patch(
        "requests.get",
        return_value=FakeResponse(_search_html([_chords_result()])),
    ) as mock_get:
        result = search_ultimate_guitar(
            "Yet Not I but Through Christ in Me",
            artist="Hillsong Worship",
        )

    assert result is None
    assert mock_get.call_count == 1


def test_search_returns_none_for_malformed_or_empty_pages():
    with patch("requests.get", return_value=FakeResponse("<html>no store</html>")):
        assert search_ultimate_guitar("Missing Song", "CityAlight") is None

    with patch(
        "requests.get",
        return_value=FakeResponse(
            _store_html({"store": {"page": {"data": {"results": []}}}})
        ),
    ):
        assert search_ultimate_guitar("Missing Song", "CityAlight") is None

    search_results = [_chords_result()]
    with patch(
        "requests.get",
        side_effect=[
            FakeResponse(_search_html(search_results)),
            FakeResponse(_tab_html("   ")),
        ],
    ):
        assert search_ultimate_guitar("Yet Not I but Through Christ in Me", "CityAlight") is None


def test_search_transposes_good_and_gracious_king_when_source_key_missing():
    search_results = [
        _chords_result(
            song_name="Good and Gracious King",
            artist_name="CityAlight",
            tab_url="https://tabs.ultimate-guitar.com/tab/cityalight/good-and-gracious-king-chords-1",
        )
    ]
    wiki = (
        "[Intro]\r\n"
        "[tab][ch]D[/ch] [ch]A[/ch]  [ch]Bm[/ch]  [ch]G[/ch]\r\n[/tab]\r\n\r\n"
        "[Verse 1]\r\n"
        "[tab][ch]D[/ch]I approach the throne\r\n[/tab]\r\n"
    )

    def fake_get(url, **kwargs):
        if url.startswith("https://www.ultimate-guitar.com/search.php"):
            return FakeResponse(_search_html(search_results))
        return FakeResponse(
            _tab_html(
                wiki,
                title="Good and Gracious King",
                key="",
            )
        )

    with patch("requests.get", side_effect=fake_get):
        result = search_ultimate_guitar(
            "Good and Gracious King",
            artist="CityAlight",
            target_key="A",
        )

    assert result is not None
    assert result["original_key"] == "D"
    converted = generate_yaml_response({**result, "key": "A"})["yaml"]
    assert converted["display_key"] == "A"
    assert converted["capo"] is None
    lines = result["content"].splitlines()
    assert lines[0] == "Intro"
    assert lines[1].split() == ["A", "E", "F#m", "D"]
    assert lines[3] == "Verse 1"
    assert lines[4].strip() == "A"


def test_converter_handles_repeat_markers_metadata_and_aligned_tabs():
    content = convert_ug_wiki_to_content(
        "Artist - Song Title\r\n"
        "[Intro 2X]\r\n"
        "[tab]| [ch]C[/ch] | [ch]G[/ch] | x2\r\n[/tab]\r\n"
        "[Verse 1]\r\n"
        "[tab][ch]C[/ch]First line\r\n"
        "  [ch]G[/ch]Second line\r\n[/tab]\r\n"
        "[Chorus]\r\n"
        "[tab][ch]F[/ch]Sing [ch]C[/ch]out\r\n[/tab]\r\n",
        original_key="C",
        target_key="D",
    )

    assert "Artist - Song Title" not in content
    assert content.startswith("Intro\n")
    assert "  D   A" in content
    assert "Verse 1\nD" in content
    assert "Chorus\nG    D" in content
    assert "Sing out" in content
    assert "Chorus 2" not in content

    duplicated = convert_ug_wiki_to_content(
        "[Chorus]\nC\nSing\n\n[Chorus]\nC\nSing again\n"
    )
    assert "Chorus\n" in duplicated
    assert "Chorus 2\n" in duplicated


def test_converter_preserves_lyric_with_dash_and_skips_song_header_with_context():
    lyric_content = convert_ug_wiki_to_content(
        "Amazing grace - how sweet the sound\nG\nAmazing grace\n"
    )
    assert lyric_content.startswith("Verse\nAmazing grace - how sweet the sound")

    header_content = convert_ug_wiki_to_content(
        "Chris Tomlin - Amazing Grace (My Chains Are Gone)\n"
        "[Intro]\n[tab][ch]C[/ch]\n[/tab]\n",
        song_name="Amazing Grace (My Chains Are Gone)",
        artist="Chris Tomlin",
    )
    assert header_content.startswith("Intro\n")
    assert "Chris Tomlin -" not in header_content
