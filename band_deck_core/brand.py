"""Band-Deck brand asset loading and slide markup helpers.

The stamp is bundled inside this package so Marp rendering does not depend on
external static files or on the skill package.
"""

import base64
from functools import lru_cache
from pathlib import Path

__all__ = [
    "BRAND_ASSETS_DIR",
    "BRAND_DIR",
    "BRAND_STAMP_FILENAME",
    "brand_data_uri",
    "brand_lockup_html",
]

BRAND_ASSETS_DIR = Path(__file__).resolve().parent / "assets"
BRAND_DIR = BRAND_ASSETS_DIR
BRAND_STAMP_FILENAME = "band-deck-stamp.svg"


@lru_cache(maxsize=4)
def brand_data_uri(filename: str = BRAND_STAMP_FILENAME) -> str:
    """Return a brand SVG as a data URI so rendered decks stay standalone."""
    encoded = base64.b64encode(
        (BRAND_ASSETS_DIR / filename).read_bytes()
    ).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


def brand_lockup_html() -> str:
    """Return the horizontal Band-Deck lockup used on title and index slides."""
    return '<div class="brand-lockup" role="img" aria-label="Band-Deck"></div>'
