from src.utils.song_matching import (
    artist_matches,
    canonical_artist_key,
    display_artist,
    is_generic_artist,
    normalize_title,
    query_artist,
    query_title,
    title_matches,
)


def test_normalize_title_ignores_punctuation_and_digit_separators():
    assert normalize_title("10,000 Reasons (Bless the Lord)") == normalize_title(
        "10000 Reasons Bless the Lord"
    )
    assert title_matches("Amazing Grace!", "Amazing Grace")
    assert not title_matches("Amazing Grace", "Amazing Grace My Chains Are Gone")


def test_ampersand_and_and_are_the_same_in_titles_and_queries():
    assert query_title("The Battle & The Blessing") == "The Battle and The Blessing"
    assert title_matches("The Battle & The Blessing", "The Battle and the Blessing")
    assert title_matches("Psalm 23", "Psalm 23 (The Lord's My Shepherd)")
    assert not title_matches("Amazing Grace", "Amazing Grace (My Chains Are Gone)")
    assert not title_matches("Psalm 23 (The Lord's My Shepherd)", "Psalm 23 (Surely Goodness)")


def test_known_artist_aliases_and_display_names():
    assert canonical_artist_key("City Alight") == "cityalight"
    assert canonical_artist_key("CityAlight") == "cityalight"
    assert canonical_artist_key("Sovereign Grace") == "sovereign grace music"
    assert canonical_artist_key("Sovereign Grace Music") == "sovereign grace music"
    assert canonical_artist_key("Emu") == "emu music"
    assert display_artist("City Alight") == "CityAlight"
    assert display_artist("Emu") == "Emu Music"
    assert query_artist("Sovereign Grace") == "Sovereign Grace Music"


def test_generic_artists_and_hymnbook_labels():
    for label in (
        "",
        "Traditional",
        "traditional hymn",
        "Mission Praise",
        "Complete Mission Praise",
        "Believer's Hymnbook",
        "Believers Hymn Book",
    ):
        assert is_generic_artist(label), label
    assert not is_generic_artist("Chris Tomlin")
    assert query_artist("Mission Praise") == ""


def test_artist_matching_accepts_aliases_and_rejects_other_artists():
    assert artist_matches("City Alight", "CityAlight")
    assert artist_matches("Sovereign Grace", "Sovereign Grace Music")
    assert artist_matches("Emu", "Emu Music")
    assert artist_matches("Chris Tomlin", "Chris Tomlin")
    assert artist_matches("Traditional", "John Newton")
    assert artist_matches("Hillsong", "Hillsong Worship")
    assert not artist_matches("CityAlight", "Hillsong Worship")
    assert not artist_matches("Sovereign Grace", "Chris Tomlin")
    assert not artist_matches("Grace", "Sovereign Grace Music")
