"""Puts the repo root on sys.path so tests can import ``ate_lia.GUI``.

Tests never touch the real ``Results/``, ``run_experiment.sh`` or the user's
state file: they use ``tmp_path`` for all of them.
"""

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


@pytest.fixture(autouse=True)
def _isolated_state(tmp_path, monkeypatch):
    """Point the GUI state file at tmp_path in every test."""
    monkeypatch.setenv("GMOS_LIA_GUI_STATE", str(tmp_path / "state.json"))
