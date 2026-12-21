"""Compatibility facade for ``band_deck_core.brand``."""

from band_deck_core import brand as _core
from band_deck_core.brand import *  # noqa: F401,F403


def __getattr__(name: str):
    return getattr(_core, name)
