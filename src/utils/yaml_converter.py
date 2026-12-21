"""Compatibility facade for ``band_deck_core.yaml_converter``."""

from band_deck_core import yaml_converter as _core
from band_deck_core.yaml_converter import *  # noqa: F401,F403


def __getattr__(name: str):
    return getattr(_core, name)
