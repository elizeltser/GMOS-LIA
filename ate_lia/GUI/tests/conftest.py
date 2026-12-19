"""Puts the repo root on sys.path so tests can import ``ate_lia.GUI``.

Tests never touch the real ``Results/``, ``run_experiment.sh`` or the user's
state file: they use ``tmp_path`` for all of them.
"""

import sys
from pathlib import Path

import importlib.util

import pytest

# Skip this folder (instead of failing collection) in a venv without the
# optional extra, e.g. master's .venv: pip install -e ".[gui]" to run it.
_MISSING = [m for m in ('tomlkit',) if importlib.util.find_spec(m) is None]
collect_ignore_glob = ["test_*.py"] if _MISSING else []

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


@pytest.fixture(autouse=True)
def _isolated_state(tmp_path, monkeypatch):
    """Point the GUI state file at tmp_path in every test."""
    monkeypatch.setenv("GMOS_LIA_GUI_STATE", str(tmp_path / "state.json"))
