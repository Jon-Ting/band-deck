from unittest.mock import patch

import requests

from src.utils.sovereign_grace_search import (
    parse_sgm_chordpro,
    parse_sgm_pdf_chart,
    search_sovereign_grace,
)


class FakeResponse:
    def __init__(self, text="", json_data=None, content=None, status_code=200):
        self.text = text
        self._json_data = json_data
        self.content = content
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")

    def json(self):
        return self._json_data


SEARCH_RESULTS = [
    {
        "title": "Holy, Holy, Holy",
        "url": "https://sovereigngracemusic.com/music/songs/holy-holy-holy/",
        "subtype": "song",
    },
    {
        "title": "Your Holiness Is Beautiful",
        "url": "https://sovereigngracemusic.com/music/songs/your-holiness-is-beautiful/",
        "subtype": "song",
    },
]

SONG_PAGE = """
<html>
<head><title>Holy, Holy, Holy | Sovereign Grace Music</title></head>
<body>
  <h1>Holy, Holy, Holy</h1>
  <a href="https://sovereigngracemusic.s3.amazonaws.com/holy_holy_holy-rec_d-guitar.pdf">
    Guitar Chart - (D)
  </a>
  <a href="https://sovereigngracemusic.s3.amazonaws.com/holy_holy_holy-lyrics.pdf">
    Download Lyrics
  </a>
  <p>CCLI: #1234567</p>
</body>
</html>
"""


def _synthetic_rows():
    return [
        (756.0, [("Recorded Key of D", 36.0, 150.0)]),
        (711.0, [("HOLY, HOLY, HOLY", 100.0, 300.0)]),
        (667.0, [("D", 100.0, 108.0), ("G", 200.0, 208.0)]),
        (
            652.0,
            [
                ("VERSE", 36.0, 80.0),
                ("1", 85.0, 90.0),
                ("Holy,", 100.0, 130.0),
                ("holy", 140.0, 170.0),
            ],
        ),
        (32.0, [("Sovereign Grace Music, a division of Sovereign Grace Churches.", 36.0, 400.0)]),
    ]


def test_search_uses_official_chart_pdf_and_transposes():
    with (
        patch(
            "requests.get",
            side_effect=[
                FakeResponse(json_data=SEARCH_RESULTS),
                FakeResponse(SONG_PAGE),
                FakeResponse(content=b"%PDF-1.4"),
            ],
        ) as mock_get,
        patch(
            "src.utils.sovereign_grace_search._extract_pdf_rows",
            return_value=_synthetic_rows(),
        ),
    ):
        result = search_sovereign_grace(
            "Holy, Holy, Holy",
            artist="Sovereign Grace",
            target_key="E",
        )

    assert result is not None
    assert result["source_name"] == "Sovereign Grace Music"
    assert result["title"] == "Holy, Holy, Holy"
    assert result["original_key"] == "D"
    assert result["license_number"] == "1234567"
    assert result["source_url"] == (
        "https://sovereigngracemusic.com/music/songs/holy-holy-holy/"
    )
    assert result["content"] == "Verse 1\nE     A\nHoly, holy"
    assert mock_get.call_args_list[0].kwargs["params"] == {
        "search": "Holy, Holy, Holy",
        "per_page": 10,
    }
    assert mock_get.call_args_list[2].args[0].endswith(
        "holy_holy_holy-rec_d-guitar.pdf"
    )


def test_search_rejects_wrong_artist_without_requests():
    with patch("requests.get") as mock_get:
        assert search_sovereign_grace("Holy, Holy, Holy", artist="Chris Tomlin") is None
    mock_get.assert_not_called()


def test_search_returns_none_when_no_exact_song_title_matches():
    with patch(
        "requests.get",
        return_value=FakeResponse(json_data=SEARCH_RESULTS),
    ):
        assert search_sovereign_grace("Missing Song", artist="Sovereign Grace") is None


def test_parse_pdf_chart_skips_title_and_credits_and_keeps_chord_only_sections():
    rows = [
        (700.0, [("INTRO", 36.0, 80.0), ("D", 100.0, 108.0), ("G", 150.0, 158.0)]),
        (600.0, [("D", 100.0, 108.0)]),
        (580.0, [("VERSE", 36.0, 80.0), ("1", 85.0, 90.0), ("Sing", 100.0, 130.0)]),
        (560.0, [("TURN", 36.0, 80.0), ("A", 100.0, 108.0)]),
        (40.0, [("CCLI #7654321", 36.0, 150.0)]),
    ]
    with patch(
        "src.utils.sovereign_grace_search._extract_pdf_rows",
        return_value=rows,
    ):
        result = parse_sgm_pdf_chart(
            b"%PDF-1.4",
            song_name="Sing",
            source_url="https://sovereigngracemusic.com/music/songs/sing/",
        )

    assert result is not None
    assert result["original_key"] is None
    assert result["license_number"] == "7654321"
    assert result["content"] == "Intro\nD G\n\nVerse 1\nD\nSing\n\nTurn\nA"


def test_parse_pdf_chart_keeps_ampersand_and_sovereign_grace_lyrics():
    rows = [
        (700.0, [("VERSE", 36.0, 80.0), ("1", 85.0, 90.0)]),
        (680.0, [("D", 100.0, 108.0)]),
        (660.0, [("You", 100.0, 120.0), ("&", 125.0, 132.0), ("I", 135.0, 142.0)]),
        (640.0, [("D", 100.0, 108.0)]),
        (620.0, [("Sovereign", 100.0, 160.0), ("grace", 165.0, 200.0)]),
    ]
    with patch(
        "src.utils.sovereign_grace_search._extract_pdf_rows",
        return_value=rows,
    ):
        result = parse_sgm_pdf_chart(
            b"%PDF-1.4",
            song_name="You and I",
            source_url="https://sovereigngracemusic.com/music/songs/you-and-i/",
        )

    assert result is not None
    assert "You & I" in result["content"]
    assert "Sovereign grace" in result["content"]


def test_pdf_pending_chords_do_not_leak_into_next_section():
    rows = [
        (700.0, [("VERSE", 36.0, 80.0), ("1", 85.0, 90.0)]),
        (680.0, [("D", 100.0, 108.0)]),
        (660.0, [("CHORUS", 36.0, 80.0)]),
        (640.0, [("G", 100.0, 108.0)]),
        (620.0, [("Sing", 100.0, 130.0)]),
    ]
    with patch(
        "src.utils.sovereign_grace_search._extract_pdf_rows",
        return_value=rows,
    ):
        result = parse_sgm_pdf_chart(
            b"%PDF-1.4",
            song_name="Sing",
            source_url="https://sovereigngracemusic.com/music/songs/sing/",
        )

    assert result is not None
    assert result["content"] == "Verse 1\nD\n\nChorus\nG\nSing"


def test_pdf_lead_sheet_splits_rows_at_mid_row_section_labels():
    rows = [
        (700.0, [("VERSE", 100.0, 140.0)]),
        (680.0, [("F#m9", 100.0, 130.0), ("D2", 200.0, 215.0)]),
        (
            660.0,
            [
                ("1.", 100.0, 110.0),
                ("Man", 115.0, 140.0),
                ("of", 145.0, 160.0),
                ("Sorrows", 165.0, 220.0),
            ],
        ),
        (640.0, [("CHORUS", 300.0, 350.0)]),
        (620.0, [("F#m9", 100.0, 130.0), ("Dmaj9", 300.0, 335.0)]),
        (
            600.0,
            [
                ("ru-ined", 100.0, 150.0),
                ("sinners", 160.0, 210.0),
                ("Hal-le-lu-jah", 300.0, 380.0),
                ("what", 390.0, 420.0),
            ],
        ),
        (580.0, [("VERSE", 250.0, 290.0)]),
        (560.0, [("Dmaj9", 100.0, 135.0), ("F#m7", 250.0, 280.0)]),
        (
            540.0,
            [
                ("Sav-ior.", 100.0, 150.0),
                ("2.", 250.0, 260.0),
                ("Bear-ing", 270.0, 320.0),
            ],
        ),
    ]
    with patch(
        "src.utils.sovereign_grace_search._extract_pdf_rows",
        return_value=rows,
    ):
        result = parse_sgm_pdf_chart(
            b"%PDF-1.4",
            song_name="Hallelujah, What a Savior",
            source_url="https://sovereigngracemusic.com/music/songs/hallelujah-what-a-savior/",
        )

    assert result is not None
    blocks = result["content"].split("\n\n")
    assert blocks[0].startswith("Verse 1\n")
    assert "ru-ined sinners" in blocks[0]
    assert "Hal-le-lu-jah" not in blocks[0]
    assert blocks[1].startswith("Chorus\n")
    assert "Hal-le-lu-jah what" in blocks[1]
    assert "Sav-ior." in blocks[1]
    assert blocks[2].startswith("Verse 2\n")
    assert "2. Bear-ing" in blocks[2]


def test_pdf_lead_sheet_moves_trailing_syllable_to_new_system_section():
    rows = [
        (700.0, [("VERSE", 100.0, 140.0)]),
        (680.0, [("D", 100.0, 108.0)]),
        (660.0, [("Sing", 100.0, 130.0)]),
        (640.0, [("D", 100.0, 108.0)]),
        (
            620.0,
            [
                ("blood.", 100.0, 130.0),
                ("Hal-le-", 140.0, 180.0),
            ],
        ),
        (600.0, [("CHORUS", 95.0, 140.0)]),
        (580.0, [("G", 100.0, 108.0)]),
        (
            560.0,
            [
                ("lu-jah,", 100.0, 140.0),
                ("what", 150.0, 180.0),
                ("a", 185.0, 190.0),
                ("Sav-ior.", 195.0, 240.0),
            ],
        ),
    ]
    with patch(
        "src.utils.sovereign_grace_search._extract_pdf_rows",
        return_value=rows,
    ):
        result = parse_sgm_pdf_chart(
            b"%PDF-1.4",
            song_name="Hallelujah, What a Savior",
            source_url="https://sovereigngracemusic.com/music/songs/hallelujah-what-a-savior/",
        )

    assert result is not None
    blocks = result["content"].split("\n\n")
    assert blocks[0] == "Verse 1\nD\nSing\nD\nblood."
    assert blocks[1].splitlines() == [
        "Chorus",
        "       G",
        "Hal-le-lu-jah, what a Sav-ior.",
    ]


def test_pdf_lead_sheet_keeps_trailing_syllable_when_next_word_starts_section():
    rows = [
        (700.0, [("VERSE", 100.0, 140.0)]),
        (680.0, [("D", 100.0, 108.0)]),
        (660.0, [("Sing", 100.0, 130.0), ("well-", 140.0, 180.0)]),
        (640.0, [("CHORUS", 95.0, 140.0)]),
        (620.0, [("G", 100.0, 108.0)]),
        (600.0, [("Sing", 100.0, 130.0), ("loud", 140.0, 180.0)]),
    ]
    with patch(
        "src.utils.sovereign_grace_search._extract_pdf_rows",
        return_value=rows,
    ):
        result = parse_sgm_pdf_chart(
            b"%PDF-1.4",
            song_name="Sing",
            source_url="https://sovereigngracemusic.com/music/songs/sing/",
        )

    assert result is not None
    assert result["content"].split("\n\n") == [
        "Verse 1\nD\nSing well-",
        "Chorus\nG\nSing loud",
    ]


def test_pdf_lead_sheet_moves_syllable_to_inline_new_section():
    rows = [
        (700.0, [("VERSE", 100.0, 140.0)]),
        (680.0, [("D", 100.0, 108.0)]),
        (660.0, [("Sing", 100.0, 130.0), ("well-", 140.0, 180.0)]),
        (640.0, [("CHORUS", 95.0, 140.0), ("come", 150.0, 190.0)]),
    ]
    with patch(
        "src.utils.sovereign_grace_search._extract_pdf_rows",
        return_value=rows,
    ):
        result = parse_sgm_pdf_chart(
            b"%PDF-1.4",
            song_name="Sing",
            source_url="https://sovereigngracemusic.com/music/songs/sing/",
        )

    assert result is not None
    assert result["content"].split("\n\n") == [
        "Verse 1\nD\nSing",
        "Chorus\nwell-come",
    ]


def test_parse_chordpro_skips_directives_and_keeps_section_word_lyrics():
    chordpro = (
        "{title: Turn Your Eyes}\n"
        "{key: G}\n"
        "{ccli: 1234567}\n"
        "{comment: Verse 1}\n"
        "[G]Turn your eyes upon Jesus\n"
        "Verse of hope and grace\n"
        "End of the story\n"
        "{start_of_chorus}\n"
        "[C]Chorus line\n"
        "{end_of_chorus}\n"
    )
    result = parse_sgm_chordpro(
        chordpro,
        song_name="Turn Your Eyes",
        source_url="https://sovereigngracemusic.com/music/songs/turn-your-eyes/",
    )

    assert result is not None
    assert "{title" not in result["content"]
    assert "Turn your eyes upon Jesus" in result["content"]
    assert "Verse of hope and grace" in result["content"]
    assert "End of the story" in result["content"]
    assert "Chorus\nC\nChorus line" in result["content"]
    assert result["original_key"] == "G"
    assert result["license_number"] == "1234567"


def test_parse_chordpro_transposes_and_skips_metadata():
    chordpro = (
        "Amazing Grace\n"
        "Sovereign Grace Music\n"
        "Key: G\n"
        "CCLI: 1234567\n"
        "Copyright: Words and music by Someone. © 2020 Sovereign Grace Music.\n"
        "\n"
        "VERSE 1\n"
        "[G]Amazing [C]grace\n"
    )
    result = parse_sgm_chordpro(
        chordpro,
        song_name="Amazing Grace",
        target_key="A",
        source_url="https://sovereigngracemusic.com/music/songs/amazing-grace/",
    )

    assert result is not None
    assert result["original_key"] == "G"
    assert result["license_number"] == "1234567"
    assert result["content"] == "Verse 1\nA       D\nAmazing grace"
