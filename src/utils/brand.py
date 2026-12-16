"""Band-Deck brand asset loading and slide markup helpers."""

import base64
from functools import lru_cache
from pathlib import Path

BRAND_DIR = Path(__file__).resolve().parent.parent / "static" / "brand"
BRAND_STAMP_FILENAME = "band-deck-stamp.svg"


@lru_cache(maxsize=4)
def brand_data_uri(filename: str = BRAND_STAMP_FILENAME) -> str:
    """Return a brand SVG as a data URI so rendered decks stay standalone."""
    encoded = base64.b64encode((BRAND_DIR / filename).read_bytes()).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


def brand_lockup_html() -> str:
    """Return the horizontal Band-Deck lockup used on title and index slides."""
    return '<div class="brand-lockup" role="img" aria-label="Band-Deck"></div>'


def brand_stamp_html() -> str:
    """Return the small corner stamp used on section slides."""
    return '<div class="brand-stamp" aria-hidden="true"></div>'
