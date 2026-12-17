"""Tests for resolving the runtime data directory."""

from src.utils.data_paths import DATA_DIR_ENV_VAR, PROJECT_ROOT, get_data_dir


def test_data_dir_defaults_to_project_data_folder(monkeypatch):
    monkeypatch.delenv(DATA_DIR_ENV_VAR, raising=False)

    assert get_data_dir() == PROJECT_ROOT / "data"


def test_data_dir_can_be_overridden_for_a_volume(monkeypatch, tmp_path):
    monkeypatch.setenv(DATA_DIR_ENV_VAR, str(tmp_path))

    assert get_data_dir() == tmp_path
