"""results (name and location) and state (remembered choices); tmp_path only."""

import os
import time
from datetime import datetime

from ate_lia.GUI import registry
from ate_lia.GUI.results import (
    existing_sessions,
    propose_name,
    result_target,
    valid_name,
)
from ate_lia.GUI.state import GuiState, default_state_path

EXPERIMENTS = registry.load_experiments()


def test_propose_name():
    now = datetime(2026, 12, 19, 8, 9, 10)
    assert propose_name("noise_spectrum", None, now) == "noise_spectrum_20261219_080910"
    assert propose_name("noise_spectrum", "my_run", now) == "my_run"


def test_result_target_folder_experiment(tmp_path):
    info = EXPERIMENTS["noise_spectrum"]
    t = result_target(info, "run1", tmp_path)
    assert t.folder_field == "session_folder" and not t.uses_output_name
    assert t.results_dir == tmp_path / "Results" / "NoiseSpectrumSetup" / "run1"
    assert t.plots_dir == tmp_path / "Plots" / "NoiseSpectrumSetup" / "run1"
    assert not t.exists
    t.results_dir.mkdir(parents=True)
    assert result_target(info, "run1", tmp_path).exists
    assert "session_folder = 'run1'" in t.describe(tmp_path)


def test_result_target_output_name_experiment(tmp_path):
    info = EXPERIMENTS["IV-voltage-lin"]
    t = result_target(info, "iv[1]", tmp_path)
    assert t.uses_output_name
    assert t.results_dir == tmp_path / "Results" / "IVSweep"
    assert not t.exists
    t.results_dir.mkdir(parents=True)
    (t.results_dir / "iv[1].csv").write_text("")
    assert result_target(info, "iv[1]", tmp_path).existing == [
        t.results_dir / "iv[1].csv"
    ]
    assert "--output-name iv[1]" in t.describe(tmp_path)


def test_existing_sessions_newest_first(tmp_path):
    info = EXPERIMENTS["noise_spectrum"]
    assert existing_sessions(info, tmp_path) == []
    base = tmp_path / "Results" / "NoiseSpectrumSetup"
    for i, name in enumerate(["old", "new"]):
        (base / name).mkdir(parents=True)
        t = time.time() - 100 + i * 50
        os.utime(base / name, (t, t))
    (base / "stray.csv").write_text("")
    assert existing_sessions(info, tmp_path) == ["new", "old"]
    iv = EXPERIMENTS["IV-voltage-lin"]
    (tmp_path / "Results" / "IVSweep").mkdir(parents=True)
    (tmp_path / "Results" / "IVSweep" / "a.csv").write_text("")
    assert existing_sessions(iv, tmp_path) == ["a"]


def test_valid_name():
    assert valid_name("ok_name") is None
    assert (
        valid_name("") and valid_name("a/b") and valid_name(" a") and valid_name("..")
    )


def test_state_round_trip(tmp_path):
    assert default_state_path() == tmp_path / "state.json"  # conftest redirect
    cfg = tmp_path / "x.toml"
    cfg.write_text("")
    s = GuiState.load()
    assert s.last_experiment is None
    s.remember("noise_spectrum", cfg, "run1")
    s.save()
    s2 = GuiState.load()
    assert s2.last_experiment == "noise_spectrum"
    assert s2.config_file_for("noise_spectrum") == cfg
    assert s2.result_names == {"noise_spectrum": "run1"}
    cfg.unlink()
    assert s2.config_file_for("noise_spectrum") is None


def test_state_broken_file(tmp_path):
    p = tmp_path / "state.json"
    p.write_text("{not json")
    assert GuiState.load(p).config_files == {}
    p.write_text('{"config_files": {"a": 1, "b": "x"}, "last_experiment": 3}')
    s = GuiState.load(p)
    assert s.config_files == {"b": "x"} and s.last_experiment is None
