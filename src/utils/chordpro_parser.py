"""Compatibility facade for ``band_deck_core.chordpro_parser``."""

from band_deck_core import chordpro_parser as _core
from band_deck_core.chordpro_parser import *  # noqa: F401,F403


def __getattr__(name: str):
    return getattr(_core, name)
