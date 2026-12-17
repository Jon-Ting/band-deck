from unittest.mock import patch

import requests

from src.utils.search import (
    _search_worship_together,
    format_worship_together_url,
    search_song,
)
from src.utils.yaml_api import generate_yaml_response


STUB = {"title": "Stub", "content": "Verse 1\nLine", "source_name": "Stub"}


def test_city_alight_alias_uses_chord_source_first():
    with (
        patch("src.utils.search.search_ultimate_guitar", return_value=STUB) as guitar,
        patch("src.utils.search.search_city_alight") as official,
        patch("src.utils.search._search_worship_together") as worship_together,
    ):
        result = search_song(
            "Yet Not I but Through Christ in Me",
            artist="City Alight",
            target_key="D",
        )

    assert result is STUB
    guitar.assert_called_once_with(
        "Yet Not I but Through Christ in Me",
        artist="City Alight",
        target_key="D",
    )
    official.assert_not_called()
    worship_together.assert_not_called()


def test_city_alight_falls_back_to_official_lyrics_before_generic_sources():
    official_stub = {"title": "Rise with the Sun", "source_name": "CityAlight"}
    with (
        patch("src.utils.search.search_ultimate_guitar", return_value=None) as guitar,
        patch("src.utils.search.search_city_alight", return_value=official_stub) as official,
        patch("src.utils.search._search_worship_together") as worship_together,
    ):
        result = search_song("Rise with the Sun", artist="CityAlight")

    assert result is official_stub
    guitar.assert_called_once()
    official.assert_called_once()
    worship_together.assert_not_called()


def test_sovereign_grace_alias_uses_chord_source_first():
    with (
        patch("src.utils.search.search_ultimate_guitar", return_value=STUB) as guitar,
        patch("src.utils.search._search_worship_together") as worship_together,
    ):
        result = search_song("Turn Your Eyes", artist="Sovereign Grace")

    assert result is STUB
    guitar.assert_called_once_with(
        "Turn Your Eyes", artist="Sovereign Grace", target_key=None
    )
    worship_together.assert_not_called()


def test_sovereign_grace_falls_back_to_official_chart_source():
    official_stub = {
        "title": "Holy, Holy, Holy",
        "source_name": "Sovereign Grace Music",
    }
    with (
        patch("src.utils.search.search_ultimate_guitar", return_value=None),
        patch("src.utils.search._search_worship_together", return_value=None),
        patch(
            "src.utils.worship_commons_search.search_worship_commons",
            return_value=None,
        ),
        patch(
            "src.utils.search.search_sovereign_grace",
            return_value=official_stub,
        ) as official,
    ):
        result = search_song("Holy, Holy, Holy", artist="Sovereign Grace")

    assert result is official_stub
    official.assert_called_once_with(
        "Holy, Holy, Holy", artist="Sovereign Grace", target_key=None
    )


def test_emu_alias_falls_back_to_official_lyrics():
    official_stub = {"title": "Consider Christ", "source_name": "Emu Music"}
    with (
        patch("src.utils.search.search_ultimate_guitar", return_value=None) as guitar,
        patch("src.utils.search.search_emu_music", return_value=official_stub) as official,
        patch("src.utils.search._search_worship_together") as worship_together,
    ):
        result = search_song("Consider Christ", artist="Emu")

    assert result is official_stub
    guitar.assert_called_once()
    official.assert_called_once_with(
        "Consider Christ", artist="Emu", target_key=None
    )
    worship_together.assert_not_called()


def test_hymnbook_label_routes_to_hymn_source_first():
    hymn_stub = {"title": "Amazing Grace", "source_name": "WorshipChordBook"}
    with (
        patch("src.utils.search.search_hymn", return_value=hymn_stub) as hymns,
        patch("src.utils.search._search_worship_together") as worship_together,
        patch("src.utils.search.search_ultimate_guitar") as guitar,
    ):
        result = search_song("Amazing Grace", artist="Mission Praise")

    assert result is hymn_stub
    hymns.assert_called_once_with(
        "Amazing Grace",
        artist="Mission Praise",
        target_key=None,
        include_lyrics=False,
    )
    worship_together.assert_not_called()
    guitar.assert_not_called()


def test_empty_artist_routes_to_hymn_source_first():
    hymn_stub = {"title": "Be Thou My Vision", "source_name": "WorshipChordBook"}
    with (
        patch("src.utils.search.search_hymn", return_value=hymn_stub) as hymns,
        patch("src.utils.search._search_worship_together") as worship_together,
    ):
        result = search_song("Be Thou My Vision")

    assert result is hymn_stub
    hymns.assert_called_once_with(
        "Be Thou My Vision",
        artist="",
        target_key=None,
        include_lyrics=False,
    )
    worship_together.assert_not_called()


def test_mission_praise_psalm_23_uses_worship_together_after_hymn_charts():
    worship_stub = {
        "title": "Psalm 23 (The Lord's My Shepherd)",
        "source_name": "Worship Together",
    }
    with (
        patch("src.utils.search.search_hymn", return_value=None) as hymns,
        patch(
            "src.utils.worship_commons_search.search_worship_commons",
            return_value=None,
        ) as commons,
        patch(
            "src.utils.search._search_worship_together",
            return_value=worship_stub,
        ) as worship_together,
        patch("src.utils.search.search_ultimate_guitar") as guitar,
        patch("src.utils.search.search_hymn_lyrics") as lyrics,
    ):
        result = search_song("Psalm 23", artist="Mission Praise")

    assert result is worship_stub
    hymns.assert_called_once_with(
        "Psalm 23",
        artist="Mission Praise",
        target_key=None,
        include_lyrics=False,
    )
    commons.assert_called_once_with(
        "Psalm 23", artist="Mission Praise", target_key=None
    )
    worship_together.assert_called_once_with(
        "Psalm 23",
        artist="Mission Praise",
        target_key=None,
        log_mode="preview",
    )
    guitar.assert_not_called()
    lyrics.assert_not_called()


def test_mission_praise_holy_holy_holy_uses_worship_commons_before_worship_together():
    commons_stub = {
        "title": "Holy, Holy, Holy",
        "source_name": "WorshipCommons",
    }
    with (
        patch("src.utils.search.search_hymn", return_value=None) as hymns,
        patch(
            "src.utils.worship_commons_search.search_worship_commons",
            return_value=commons_stub,
        ) as commons,
        patch("src.utils.search._search_worship_together") as worship_together,
        patch("src.utils.search.search_ultimate_guitar") as guitar,
        patch("src.utils.search.search_hymn_lyrics") as lyrics,
    ):
        result = search_song("Holy, Holy, Holy", artist="Mission Praise")

    assert result is commons_stub
    hymns.assert_called_once_with(
        "Holy, Holy, Holy",
        artist="Mission Praise",
        target_key=None,
        include_lyrics=False,
    )
    commons.assert_called_once_with(
        "Holy, Holy, Holy", artist="Mission Praise", target_key=None
    )
    worship_together.assert_not_called()
    guitar.assert_not_called()
    lyrics.assert_not_called()


def test_mainstream_artist_keeps_worship_together_first():
    worship_stub = {"title": "Goodness of God", "source_name": "Worship Together"}
    with (
        patch("src.utils.search._search_worship_together", return_value=worship_stub) as worship_together,
        patch("src.utils.search.search_ultimate_guitar") as guitar,
        patch("src.utils.search.search_hymn") as hymns,
    ):
        result = search_song("Goodness of God", artist="Bethel Music", target_key="G")

    assert result is worship_stub
    worship_together.assert_called_once_with(
        "Goodness of God",
        artist="Bethel Music",
        target_key="G",
        log_mode="preview",
    )
    guitar.assert_not_called()
    hymns.assert_not_called()


def test_mainstream_artist_falls_back_to_commons():
    commons_stub = {"title": "Goodness of God", "source_name": "WorshipCommons"}
    with (
        patch("src.utils.search._search_worship_together", return_value=None),
        patch(
            "src.utils.worship_commons_search.search_worship_commons",
            return_value=commons_stub,
        ) as commons,
        patch("src.utils.search.search_ultimate_guitar") as guitar,
        patch("src.utils.search.search_hymn") as hymns,
    ):
        result = search_song("Goodness of God", artist="Bethel Music")

    assert result is commons_stub
    commons.assert_called_once_with(
        "Goodness of God", artist="Bethel Music", target_key=None
    )
    guitar.assert_not_called()
    hymns.assert_not_called()


def test_mainstream_artist_falls_back_to_ultimate_guitar_then_hymns():
    guitar_stub = {"title": "Goodness of God", "source_name": "Ultimate Guitar"}
    with (
        patch("src.utils.search._search_worship_together", return_value=None),
        patch(
            "src.utils.worship_commons_search.search_worship_commons",
            return_value=None,
        ),
        patch("src.utils.search.search_ultimate_guitar", return_value=guitar_stub) as guitar,
        patch("src.utils.search.search_hymn") as hymns,
    ):
        result = search_song("Goodness of God", artist="Bethel Music")

    assert result is guitar_stub
    guitar.assert_called_once_with(
        "Goodness of God", artist="Bethel Music", target_key=None
    )
    hymns.assert_not_called()

    hymn_stub = {"title": "Goodness of God", "source_name": "WorshipChordBook"}
    with (
        patch("src.utils.search._search_worship_together", return_value=None),
        patch(
            "src.utils.worship_commons_search.search_worship_commons",
            return_value=None,
        ),
        patch("src.utils.search.search_ultimate_guitar", return_value=None),
        patch("src.utils.search.search_hymn", return_value=hymn_stub) as hymns,
    ):
        result = search_song("Goodness of God", artist="Bethel Music")

    assert result is hymn_stub
    hymns.assert_called_once_with(
        "Goodness of God", artist="Bethel Music", target_key=None
    )


def test_worship_together_url_treats_ampersand_as_and():
    assert format_worship_together_url(
        "The Battle & The Blessing", "CityAlight"
    ) == "https://www.worshiptogether.com/songs/the-battle-and-the-blessing-cityalight/"


def test_worship_together_uses_search_fallback_for_generic_hymnbook_label():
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

    page_html = """
    <html><body>
      <h1>Psalm 23 (The Lord's My Shepherd)</h1>
      <meta property="cludo:writer" content="Stuart Townend" />
      <meta property="cludo:originalKey" content="D" />
      <div class="chord-pro-line">
        <div class="chord-pro-segment">
          <div class="chord-pro-note">D</div>
          <div class="chord-pro-lyric">The Lord's my Shepherd</div>
        </div>
      </div>
    </body></html>
    """
    search_payload = {
        "TypedDocuments": [
            {
                "Fields": {
                    "Title": {"Value": "Still Waters (Psalm 23)"},
                    "Url": {
                        "Value": "https://www.worshiptogether.com/songs/still-waters-psalm-23-leanna-crawford/"
                    },
                    "Category": {"Value": "Songs"},
                }
            },
            {
                "Fields": {
                    "Title": {"Value": "Psalm 23 (The Lord's My Shepherd)"},
                    "Url": {
                        "Value": "https://www.worshiptogether.com/songs/psalm-23-the-lords-my-shepherd-stuart-townend/"
                    },
                    "Category": {"Value": "Songs"},
                }
            },
        ]
    }
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        if url.endswith("psalm-23-mission-praise/") or url.endswith("songs/psalm-23/"):
            return FakeResponse(status_code=404)
        return FakeResponse(page_html)

    with (
        patch("src.utils.search.requests.get", side_effect=fake_get),
        patch(
            "src.utils.search.requests.post",
            return_value=FakeResponse(json_data=search_payload),
        ) as mock_post,
    ):
        result = _search_worship_together("Psalm 23", artist="Mission Praise")

    assert result is not None
    assert result["source_name"] == "Worship Together"
    assert result["title"] == "Psalm 23 (The Lord's My Shepherd)"
    assert result["source_url"] == (
        "https://www.worshiptogether.com/songs/"
        "psalm-23-the-lords-my-shepherd-stuart-townend/"
    )
    assert mock_post.call_args.kwargs["json"]["query"] == "Psalm 23"
    assert len(calls) == 3


def test_worship_together_transposes_when_original_key_metadata_is_missing():
    class FakeResponse:
        def __init__(self, text="", status_code=200):
            self.text = text
            self.status_code = status_code

        def raise_for_status(self):
            if self.status_code >= 400:
                raise requests.HTTPError(f"{self.status_code}")

    page_html = """
    <html><body>
      <h1>There Is A Higher Throne</h1>
      <div class="chord-pro-line">
        <div class="chord-pro-segment">
          <div class="chord-pro-lyric">Verse 1</div>
        </div>
      </div>
      <div class="chord-pro-line">
        <div class="chord-pro-segment">
          <div class="chord-pro-note">E</div>
          <div class="chord-pro-lyric">There is a higher</div>
        </div>
        <div class="chord-pro-segment">
          <div class="chord-pro-note">A/E</div>
          <div class="chord-pro-lyric">throne</div>
        </div>
      </div>
    </body></html>
    """

    with patch(
        "src.utils.search.requests.get",
        return_value=FakeResponse(page_html),
    ):
        result = _search_worship_together(
            "There Is A Higher Throne",
            artist="",
            target_key="A",
        )

    assert result is not None
    assert result["source_name"] == "Worship Together"
    assert result["original_key"] == "E"
    converted = generate_yaml_response({**result, "key": "A"})["yaml"]
    assert converted["display_key"] == "A"
    assert converted["capo"] is None
    lines = result["content"].splitlines()
    assert lines[0] == "Verse 1"
    assert lines[1].startswith("A")
    assert "D/A" in lines[1]
    assert lines[2] == "There is a higher throne"


def test_worship_together_retries_title_only_slug_when_artist_slug_is_404():
    calls = []

    class FakeResponse:
        def __init__(self, text="", status_code=200):
            self.text = text
            self.status_code = status_code

        def raise_for_status(self):
            if self.status_code >= 400:
                raise requests.HTTPError(f"{self.status_code}")

    page_html = """
    <html><body>
      <h1>Amazing Grace (My Chains Are Gone)</h1>
      <meta property="cludo:writer" content="Chris Tomlin" />
      <meta property="cludo:originalKey" content="G" />
      <div class="chord-pro-line">
        <div class="chord-pro-segment">
          <div class="chord-pro-note">G</div>
          <div class="chord-pro-lyric">Amazing grace</div>
        </div>
      </div>
    </body></html>
    """

    def fake_get(url, **kwargs):
        calls.append(url)
        if url.endswith("amazing-grace-my-chains-are-gone-chris-tomlin/"):
            return FakeResponse(status_code=404)
        return FakeResponse(page_html)

    with patch("src.utils.search.requests.get", side_effect=fake_get):
        result = _search_worship_together(
            "Amazing Grace (My Chains Are Gone)",
            artist="Chris Tomlin",
        )

    assert result is not None
    assert result["source_name"] == "Worship Together"
    assert result["source_url"].endswith("/songs/amazing-grace-my-chains-are-gone/")
    assert len(calls) == 2
    assert calls[0].endswith("amazing-grace-my-chains-are-gone-chris-tomlin/")


def test_worship_together_rejects_title_only_page_for_wrong_artist():
    calls = []

    class FakeResponse:
        def __init__(self, text="", status_code=200):
            self.text = text
            self.status_code = status_code

        def raise_for_status(self):
            if self.status_code >= 400:
                raise requests.HTTPError(f"{self.status_code}")

    page_html = """
    <html><body>
      <h1>In Christ Alone</h1>
      <meta property="cludo:writer" content="Keith Getty" />
      <meta property="cludo:writer" content="Stuart Townend" />
      <meta property="cludo:worshipLeader" content="Passion" />
    </body></html>
    """

    def fake_get(url, **kwargs):
        calls.append(url)
        if url.endswith("in-christ-alone-cityalight/"):
            return FakeResponse(status_code=404)
        return FakeResponse(page_html)

    with (
        patch("src.utils.search.requests.get", side_effect=fake_get),
        patch("src.utils.search.requests.post") as mock_post,
    ):
        result = _search_worship_together("In Christ Alone", artist="CityAlight")

    assert result is None
    assert len(calls) == 2
    assert calls[1].endswith("/songs/in-christ-alone/")
    mock_post.assert_not_called()
