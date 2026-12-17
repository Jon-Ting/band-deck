"""Donation appeal settings read from environment variables."""

import logging
import os
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

DEFAULT_BUTTON_LABEL = "Support Band-Deck"
DEFAULT_DONATE_URL = "https://ko-fi.com/jonting"
MAX_URL_LENGTH = 2048
MAX_LABEL_LENGTH = 60
MAX_COST_NOTE_LENGTH = 160


def _safe_donation_url(value: str) -> str:
    """Return ``value`` when it is a valid http(s) URL, otherwise ``""``."""
    url = value.strip()
    if not url or len(url) > MAX_URL_LENGTH or any(char.isspace() for char in url):
        return ""
    try:
        parsed = urlparse(url)
        port = parsed.port
    except ValueError:
        return ""
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return ""
    if port is not None and not 1 <= port <= 65535:
        return ""
    return url


def get_support_status() -> dict:
    """Return the donation appeal configuration for the web UI.

    The appeal uses ``DEFAULT_DONATE_URL`` unless ``BAND_DECK_DONATE_URL`` is set.
    Set ``BAND_DECK_DONATE_URL`` to another valid http(s) URL to use a different
    page, or to an empty or invalid value to hide the appeal.
    ``BAND_DECK_DONATE_LABEL`` overrides the button text. ``BAND_DECK_COST_NOTE``
    adds a short running-cost line, for example ``"about $5 per month"``.
    """
    raw_url = os.environ.get("BAND_DECK_DONATE_URL")
    if raw_url is None:
        raw_url = DEFAULT_DONATE_URL
    url = _safe_donation_url(raw_url)
    if raw_url.strip() and not url:
        logger.warning(
            "BAND_DECK_DONATE_URL is not a valid http(s) URL; the donation appeal is off."
        )

    label = os.environ.get("BAND_DECK_DONATE_LABEL", "").strip() or DEFAULT_BUTTON_LABEL
    cost_note = os.environ.get("BAND_DECK_COST_NOTE", "").strip()

    return {
        "enabled": bool(url),
        "url": url,
        "button_label": label[:MAX_LABEL_LENGTH],
        "cost_note": cost_note[:MAX_COST_NOTE_LENGTH],
    }
