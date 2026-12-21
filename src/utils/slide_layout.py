"""Compatibility facade for ``band_deck_core.slide_layout``."""

from band_deck_core import slide_layout as _core
from band_deck_core.slide_layout import *  # noqa: F401,F403


def __getattr__(name: str):
    return getattr(_core, name)
