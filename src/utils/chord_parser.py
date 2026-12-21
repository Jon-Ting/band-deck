"""Compatibility facade for ``band_deck_core.chord_parser``."""

from band_deck_core import chord_parser as _core
from band_deck_core.chord_parser import *  # noqa: F401,F403


def __getattr__(name: str):
    return getattr(_core, name)
