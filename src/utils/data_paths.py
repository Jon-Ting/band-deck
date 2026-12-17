"""Resolve runtime data paths, including a mounted volume directory.

By default runtime files live in ``<project_root>/data``. Deployments can set
``BAND_DECK_DATA_DIR`` to store saved slides, agent runs, and exports on a
mounted volume (for example ``/app/data`` in Docker).
"""

from __future__ import annotations

import os
from pathlib import Path

DATA_DIR_ENV_VAR = "BAND_DECK_DATA_DIR"
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def get_data_dir() -> Path:
    """Return the runtime data directory from the environment or project root."""
    configured = os.environ.get(DATA_DIR_ENV_VAR, "").strip()
    if configured:
        return Path(configured).expanduser()
    return PROJECT_ROOT / "data"
