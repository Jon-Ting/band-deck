from unittest.mock import patch

from src.utils.hymn_search import parse_hymn_page, search_hymn
from src.utils.search import search_song


class FakeResponse:
    def __init__(self, text="", status_code=200):
        self.text = text
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests

            raise requests.HTTPError(f"{self.status_code}")


SEARCH_HTML = """
<html><body>
  <a href="/hymns/amazing-grace">
    <span class="song-card-title">Amazing Grace</span>
    <span class="song-card-author">John Newton</span>
  </a>
  <a href="/hymns/be-thou-my-vision">
    <span class="song-card-title">Be Thou My Vision</span>
    <span class="song-card-author">Dallan Forgaill</span>
  </a>
</body></html>
"""

HYMN_HTML = """
<html><body>
  <h1 class="song-show-title">Amazing Grace</h1>
  <div class="song-show-authors">John Newton (Writer), William Walker (Composer)</div>
  <div class="meta-pill">
    <span class="meta-pill-label">Key</span>
    <span class="meta-pill-value">G</span>
  </div>
  <div class="chord-chart">
    <p class="section-label">Verse 1</p>
    <p class="chord-blank">&nbsp;</p>
    <p class="chord-line">
      <span class="chord-token" data-chord="G"></span>
      <span class="lyric-text">Amazing </span>
      <span class="chord-token" data-chord="D7"></span>
      <span class="lyric-text">grace</span>
    </p>
    <p class="chord-line">
      <span class="chord-token" data-chord="G"></span>
      <span class="lyric-text">How sweet the sound</span>
    </p>
    <p class="section-label">Chorus</p>
    <p class="chord-line">
      <span class="chord-token" data-chord="C"></span>
      <span class="lyric-text">Praise God</span>
    </p>
  </div>
</body></html>
"""


def test_search_hymn_returns_transposed_chart_for_generic_artist():
    with patch(
        "requests.get",
        side_effect=[FakeResponse(SEARCH_HTML), FakeResponse(HYMN_HTML)],
    ) as mock_get:
        result = search_hymn("Amazing Grace", artist="Mission Praise", target_key="C")

    assert result is not None
    assert result["source_name"] == "WorshipChordBook"
    assert result["artist"] == "Mission Praise"
    assert result["title"] == "Amazing Grace"
    assert result["original_key"] == "G"
    assert result["source_url"] == "https://worshipchordbook.com/hymns/amazing-grace"
    assert "Verse 1\nC       G7\nAmazing grace" in result["content"]
    assert "Chorus\nF\nPraise God" in result["content"]
    assert mock_get.call_args_list[0].kwargs["params"] == {"q": "Amazing Grace"}
    assert mock_get.call_count == 2


def test_search_hymn_keeps_original_key_when_no_target_key():
    with patch(
        "requests.get",
        side_effect=[FakeResponse(SEARCH_HTML), FakeResponse(HYMN_HTML)],
    ):
        result = search_hymn("Amazing Grace", artist="Traditional")

    assert result is not None
    assert result["content"].splitlines()[1] == "G       D7"


def test_search_hymn_rejects_artist_mismatch_without_fetching_page():
    with patch(
        "requests.get",
        return_value=FakeResponse(SEARCH_HTML),
    ) as mock_get:
        result = search_hymn("Amazing Grace", artist="Chris Tomlin")

    assert result is None
    assert mock_get.call_count == 1


def test_search_hymn_returns_none_for_no_exact_match_or_bad_html():
    with (
        patch("requests.get", return_value=FakeResponse(SEARCH_HTML)),
        patch("src.utils.hymn_search.search_hymnal", return_value=None),
        patch("src.utils.hymn_search.search_lyricshymn", return_value=None),
    ):
        assert search_hymn("Amazing Grace My Chains Are Gone") is None
    with (
        patch("requests.get", return_value=FakeResponse("<html>no links</html>")),
        patch("src.utils.hymn_search.search_hymnal", return_value=None),
        patch("src.utils.hymn_search.search_lyricshymn", return_value=None),
    ):
        assert search_hymn("Amazing Grace") is None
    with (
        patch(
            "requests.get",
            side_effect=[
                FakeResponse(SEARCH_HTML),
                FakeResponse("<html>missing chart</html>"),
            ],
        ),
        patch("src.utils.hymn_search.search_hymnal", return_value=None),
        patch("src.utils.hymn_search.search_lyricshymn", return_value=None),
    ):
        assert search_hymn("Amazing Grace") is None


def test_search_hymn_falls_back_to_hymnal_then_lyricshymn():
    hymnal_stub = {"title": "Abba, Father, we approach Thee", "source_name": "Hymnal.net"}
    lyrics_stub = {"title": "A ROCK THAT STANDS FOR EVER", "source_name": "Lyrics Hymn"}
    with (
        patch(
            "src.utils.hymn_search._search_worship_chord_book",
            return_value=(None, False),
        ),
        patch(
            "src.utils.hymn_search.search_hymnal",
            side_effect=[hymnal_stub, None],
        ) as hymnal,
        patch(
            "src.utils.hymn_search.search_lyricshymn",
            return_value=lyrics_stub,
        ) as lyric,
    ):
        assert search_hymn("Abba, Father! We Approach Thee") is hymnal_stub
        assert search_hymn("A Rock That Stands For Ever") is lyrics_stub

    assert hymnal.call_count == 2
    lyric.assert_called_once_with(
        "A Rock That Stands For Ever", artist="", target_key=None
    )


def test_search_hymn_can_skip_lyrics_only_fallback():
    with (
        patch(
            "src.utils.hymn_search._search_worship_chord_book",
            return_value=(None, False),
        ),
        patch("src.utils.hymn_search.search_hymnal", return_value=None),
        patch("src.utils.hymn_search.search_lyricshymn") as lyrics,
    ):
        assert (
            search_hymn("Psalm 23", artist="Mission Praise", include_lyrics=False)
            is None
        )

    lyrics.assert_not_called()


def test_search_song_covers_believers_hymnbook_titles():
    hymnal_stub = {"title": "Abba, Father, we approach Thee", "source_name": "Hymnal.net"}
    lyrics_stub = {"title": "A ROCK THAT STANDS FOR EVER", "source_name": "Lyrics Hymn"}
    with (
        patch(
            "src.utils.hymn_search._search_worship_chord_book",
            return_value=(None, False),
        ),
        patch(
            "src.utils.hymn_search.search_hymnal",
            side_effect=[hymnal_stub, hymnal_stub, None],
        ),
        patch(
            "src.utils.worship_commons_search.search_worship_commons",
            return_value=None,
        ),
        patch("src.utils.search._search_worship_together", return_value=None),
        patch("src.utils.search.search_ultimate_guitar", return_value=None),
        patch(
            "src.utils.hymn_search.search_lyricshymn",
            return_value=lyrics_stub,
        ),
    ):
        assert (
            search_song("Abba, Father! We Approach Thee", artist="Believer's Hymnbook")
            is hymnal_stub
        )
        assert (
            search_song("A Mind at Perfect Peace with God", artist="Believer's Hymnbook")
            is hymnal_stub
        )
        assert (
            search_song("A Rock That Stands For Ever", artist="Believer's Hymnbook")
            is lyrics_stub
        )


def test_parse_hymn_page_rejects_wrong_title():
    assert (
        parse_hymn_page(
            HYMN_HTML,
            song_name="Different Song",
            source_url="https://worshipchordbook.com/hymns/amazing-grace",
        )
        is None
    )
