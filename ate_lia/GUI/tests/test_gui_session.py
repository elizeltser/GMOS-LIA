"""session: form state, save rules, result name mapping, run preparation.

Configs are copied to tmp_path; the repo root of every run is tmp_path and
the command is the fake CLI.
"""

import queue
import shutil
import sys
import tomllib
from pathlib import Path

import pytest

from ate_lia.GUI import registry
from ate_lia.GUI.runner import KeyMode, ProcessExit, RunState
from ate_lia.GUI.session import (
    ConfigSession,
    ExampleFileError,
    RunBlocked,
    is_example_file,
    prepare_run,
)

REPO = Path(__file__).resolve().parents[3]
CONFIGS = REPO / "ate_lia" / "configs"
FAKE = str(Path(__file__).with_name("fake_cli.py"))
EXPERIMENTS = registry.load_experiments()


@pytest.fixture
def configs(tmp_path):
    d = tmp_path / "configs"
    d.mkdir()
    for p in CONFIGS.glob("*.toml"):
        shutil.copyfile(p, d / p.name)
    return d


def _open(name, configs, tmp_path, path=None):
    return ConfigSession.open(
        EXPERIMENTS[name], path, configs_dir=configs, repo_root=tmp_path
    )


def test_open_default_file_and_field_states(configs, tmp_path):
    s = _open("lia_snap_sweep", configs, tmp_path)
    assert s.path == configs / "lia_snap_sweep.toml"  # working copy wins
    st = s.experiment_fields["settle"]
    assert st.overridden
    assert not s.experiment_fields["sync_filter"].overridden
    assert s.experiment_fields["sync_filter"].value is False
    assert s.experiment_fields["sensitivity"].value == "MV500"  # enum by name
    assert s.experiment_fields["frequencies"].value["scale"] == "log"  # sweep
    assert "seconds to wait" in st.spec.help
    assert s.ate_fields["heater1"].value == {"voltage": 2.75, "current": 0.101}
    assert s.ate_fields["esd_voltage"].value == 5.0
    assert s.unknown_keys() == {"experiment": [], "ate": []}
    assert not s.modified()


def test_edit_reset_and_save(configs, tmp_path):
    s = _open("lia_snap_sweep", configs, tmp_path)
    s.experiment_fields["first_settle"].set(5.0)
    s.experiment_fields["settle"].reset()
    s.ate_fields["heater1"].set({"voltage": 2.5, "current": 0.5})
    s.ate_fields["heater3"].reset()
    assert s.modified()
    path = s.save()
    data = tomllib.loads(path.read_text())
    assert data["experiment"]["first_settle"] == 5.0
    assert "settle" not in data["experiment"]
    assert data["ate"]["heater1"] == {"voltage": 2.5, "current": 0.5}
    assert "heater3" not in data["ate"]
    assert s.validate().ok


def test_example_files_are_not_written(configs, tmp_path):
    s = _open("noise_spectrum", configs, tmp_path)
    assert s.path is not None and is_example_file(s.path)
    before = s.path.read_bytes()
    with pytest.raises(ExampleFileError, match="noise_spectrum.toml"):
        s.save()
    assert s.path.read_bytes() == before
    new = s.save(s.proposed_save_path())
    assert new == configs / "noise_spectrum.toml"
    assert s.path == new


def test_forced_fields_are_never_written(configs, tmp_path):
    s = _open("IV-voltage-log", configs, tmp_path)
    assert s.path is None
    assert s.experiment_fields["scale"].spec.is_forced
    s.experiment_fields["scale"].set("linear")
    s.experiment_fields["start"].set(0.5)
    path = s.save(tmp_path / "iv.toml")
    assert "scale" not in tomllib.loads(path.read_text())["experiment"]
    assert s.validate().experiment_config.scale == "log"


def test_result_name_folder_field(configs, tmp_path):
    s = _open("noise_spectrum", configs, tmp_path)
    assert s.proposed_result_name().startswith("noise_spectrum_")
    s.set_result_name("run_a")
    assert s.experiment_fields["session_folder"].value == "run_a"
    assert s.command_output_name() is None
    assert "--output-name" not in s.command()
    assert s.proposed_result_name() == "run_a"


def test_result_name_output_name(configs, tmp_path):
    s = _open("lia_snap_only", configs, tmp_path)
    s.set_result_name("snap1")
    assert s.command()[-2:] == ["--output-name", "snap1"]
    assert "--output-name snap1" in s.shell_block()


def test_unknown_key_reported_and_removable(configs, tmp_path):
    p = tmp_path / "x.toml"
    p.write_text("[experiment]\nsettel = 1.0\n")
    s = _open("lia_snap_sweep", configs, tmp_path, p)
    assert s.unknown_keys()["experiment"] == ["settel"]
    assert not s.validate().ok
    s.remove_unknown_key("experiment", "settel")
    assert s.validate().ok


def test_key_mode():
    assert ConfigSession.open(EXPERIMENTS["lia_gas_response_interactive"]).key_mode is (
        KeyMode(registry.INTERACTIVE_KEY_MODE)
    )
    assert ConfigSession.open(EXPERIMENTS["noise_spectrum"]).key_mode is KeyMode.NONE


def _run_to_end(prepared):
    prepared.runner.start()
    lines = []
    while True:
        item = prepared.runner.queue.get(timeout=15)
        if isinstance(item, ProcessExit):
            return lines, item
        lines.append(item.text)


def test_prepare_run_blocks(configs, tmp_path):
    s = _open("noise_spectrum", configs, tmp_path)
    with pytest.raises(RunBlocked, match="empty"):
        prepare_run(s, "")
    with pytest.raises(RunBlocked, match="example"):
        prepare_run(s, "ok")
    s.save(s.proposed_save_path())
    s.experiment_fields["window"].set("hann")
    s.doc.doc["experiment"]["bogus"] = 1
    with pytest.raises(RunBlocked, match="not valid"):
        prepare_run(s, "ok")
    assert not (tmp_path / "Results").exists()


def test_prepare_run_and_execute_with_fake(configs, tmp_path):
    s = _open("noise_spectrum", configs, tmp_path)
    s.save(s.proposed_save_path())
    real_cmd = s.command()
    fake = [sys.executable, FAKE] + real_cmd[2:] + ["--lines", "2"]
    prepared = prepare_run(s, "run_b", command_override=fake)
    saved = tomllib.loads((configs / "noise_spectrum.toml").read_text())
    assert saved["experiment"]["session_folder"] == "run_b"
    assert prepared.target.results_dir == (
        tmp_path / "Results" / "NoiseSpectrumSetup" / "run_b"
    )
    assert prepared.record.dir.parent == tmp_path / "Results" / "_gui_runs"
    lines, exit_ = _run_to_end(prepared)
    assert exit_.state is RunState.FINISHED
    assert any("config=configs/noise_spectrum.toml" in ln for ln in lines)
    assert (prepared.record.dir / "config.toml").read_text() == (
        configs / "noise_spectrum.toml"
    ).read_text()
    assert (prepared.record.dir / "output.log").exists()
    assert not (tmp_path / ".gui_run.lock").exists()


def test_debug_mode_uses_copy(configs, tmp_path):
    s = _open("noise_spectrum", configs, tmp_path)
    s.save(s.proposed_save_path())
    prepared = prepare_run(s, "dbg", debug=True)
    assert prepared.config_path.name == "config_debug.toml"
    data = tomllib.loads(prepared.config_path.read_text())
    assert data["ate"]["debug_device_io"] is True
    saved = tomllib.loads((configs / "noise_spectrum.toml").read_text())
    assert saved.get("ate", {}).get("debug_device_io") is not True
    assert (
        "config_debug.toml" in prepared.command[prepared.command.index("--config") + 1]
    )
    assert prepared.command[0] == ".venv/bin/python"  # not started here
    assert prepared.runner.state is RunState.IDLE


def test_queue_is_empty_before_start(configs, tmp_path):
    s = _open("dwell_analysis", configs, tmp_path)
    s.save(tmp_path / "d.toml")
    prepared = prepare_run(s, "x")
    assert prepared.command[-2:] == ["--output-name", "x"]
    with pytest.raises(queue.Empty):
        prepared.runner.queue.get_nowait()
