"""Compatibility facade for ``band_deck_core.canonical``."""

from band_deck_core import canonical as _core
from band_deck_core.canonical import *  # noqa: F401,F403


def __getattr__(name: str):
    return getattr(_core, name)
