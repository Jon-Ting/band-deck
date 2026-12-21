"""Compatibility facade for ``band_deck_core.yaml_models``."""

from band_deck_core import yaml_models as _core
from band_deck_core.yaml_models import *  # noqa: F401,F403


def __getattr__(name: str):
    return getattr(_core, name)
