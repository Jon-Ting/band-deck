"""Compatibility facade for ``band_deck_core.marp_generator``."""

from band_deck_core import marp_generator as _core
from band_deck_core.marp_generator import *  # noqa: F401,F403


def __getattr__(name: str):
    return getattr(_core, name)
