"""Shared, app-independent core for song models, parsing, and Marp rendering.

This package has no imports from the Flask app (``src``) or from the
``band-deck-slide-generator`` skill package. Both sides use it as a neutral
dependency, so the skill can be extracted later by copying this package with
it.
"""
