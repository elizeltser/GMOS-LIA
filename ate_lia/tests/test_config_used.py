"""
Tests for config_used.toml: the TOML writer (config_toml.py), where SetupBase
puts the file, and that main.py writes it for every run. No instruments are
touched: the setups used here are small SetupBase subclasses.
"""

import dataclasses
import os
import sys
import tomllib
import types
import typing
from enum import Enum

import pytest

import main
from config import ATEConfig, HeaterConfig, IVSweepConfig, load_config
from config_toml import dump_config_toml, write_config_toml
from setups.setup_base import SetupBase

_CONFIG_CLASSES = sorted(
    {entry[1] for entry in main._EXPERIMENTS.values() if entry[1] is not None},
    key=lambda cls: cls.__name__,
)

_ATE_WITH_HEATERS = ATEConfig(
    esd_voltage=5.5,
    heater1=HeaterConfig(voltage=2.7, current=0.05),
    heater3=HeaterConfig(voltage=2.65, current=0.06),
    debug_device_io=True,
)


def _round_trip(tmp_path, ate_config, experiment_config):
    path = tmp_path / "config_used.toml"
    write_config_toml(str(path), ate_config, experiment_config, header="test\nrun")
    return load_config(path, type(experiment_config))


# -- a non-default value for every field, to check more than the defaults ----


def _non_none_type(tp):
    if isinstance(tp, types.UnionType) or typing.get_origin(tp) is typing.Union:
        args = [a for a in typing.get_args(tp) if a is not type(None)]
        return args[0] if args else tp
    return tp


def _changed_value(value, tp):
    tp = _non_none_type(tp)
    if value is None:
        if typing.get_origin(tp) is list:
            (item_tp,) = typing.get_args(tp)
            return [_changed_value(None, item_tp), _changed_value(None, item_tp)]
        if isinstance(tp, type) and issubclass(tp, Enum):
            return list(tp)[-1]
        return {bool: True, int: 7, float: 1.25, str: 'set "q" \\ ü'}[tp]
    if isinstance(value, Enum):
        members = list(type(value))
        return members[(members.index(value) + 1) % len(members)]
    if isinstance(value, bool):
        return not value
    if isinstance(value, int):
        return value + 1
    if isinstance(value, float):
        return value * 1.5 + 0.1
    if isinstance(value, str):
        return value + ' "q" \\ ü\tx'
    if isinstance(value, list):
        item_tp = typing.get_args(tp)[0] if typing.get_args(tp) else float
        extra = value[-1] if value else _changed_value(None, item_tp)
        return [*value, _changed_value(extra, item_tp)]
    raise AssertionError(f"no change rule for {value!r}")


def _changed_config(cfg):
    """``cfg`` with every field changed, skipping values a dataclass rejects
    in ``__post_init__`` (e.g. fields that only allow a few strings)."""
    hints = typing.get_type_hints(type(cfg))
    for f in dataclasses.fields(cfg):
        if dataclasses.is_dataclass(getattr(cfg, f.name)):
            continue
        try:
            cfg = dataclasses.replace(
                cfg, **{f.name: _changed_value(getattr(cfg, f.name), hints[f.name])}
            )
        except (ValueError, TypeError):
            pass
    return cfg


# -- the writer -----------------------------------------------------------


@pytest.mark.parametrize("config_cls", _CONFIG_CLASSES, ids=lambda c: c.__name__)
def test_defaults_round_trip_for_every_experiment_config(tmp_path, config_cls):
    cfg = config_cls()
    ate_config, loaded = _round_trip(tmp_path, ATEConfig(), cfg)
    assert ate_config == ATEConfig()
    assert loaded == cfg


@pytest.mark.parametrize("config_cls", _CONFIG_CLASSES, ids=lambda c: c.__name__)
def test_changed_values_round_trip_for_every_experiment_config(tmp_path, config_cls):
    cfg = _changed_config(config_cls())
    assert cfg != config_cls()
    ate_config, loaded = _round_trip(tmp_path, _ATE_WITH_HEATERS, cfg)
    assert ate_config == _ATE_WITH_HEATERS
    assert loaded == cfg


@pytest.mark.parametrize("name", sorted(main._EXPERIMENTS))
def test_experiment_overrides_round_trip(tmp_path, name):
    _setup_cls, config_cls, _kwargs, overrides = main._EXPERIMENTS[name]
    cfg = dataclasses.replace(config_cls(), **overrides)
    _ate, loaded = _round_trip(tmp_path, ATEConfig(), cfg)
    assert loaded == cfg


def test_written_file_has_every_field_enums_by_name_and_heater_subtables():
    from config import LIASnapConfig

    text = dump_config_toml(_ATE_WITH_HEATERS, LIASnapConfig(), header="hello")
    assert text.startswith("# hello\n")
    data = tomllib.loads(text)
    assert data["ate"]["heater1"] == {"voltage": 2.7, "current": 0.05}
    assert data["experiment"]["sensitivity"] == "MV500"
    # None fields are left out, every other field is written.
    expected = {
        f.name
        for f in dataclasses.fields(LIASnapConfig)
        if getattr(LIASnapConfig(), f.name) is not None
    }
    assert set(data["experiment"]) == expected
    assert "frequencies" not in data["experiment"]


def test_writer_rejects_unsupported_values():
    @dataclasses.dataclass
    class _Odd:
        mapping: dict = dataclasses.field(default_factory=lambda: {"a": 1})

    with pytest.raises(TypeError):
        dump_config_toml(ATEConfig(), _Odd())


def test_special_floats_and_numpy_scalars():
    import numpy as np

    @dataclasses.dataclass
    class _Nums:
        a: float = float("inf")
        b: float = float("-inf")
        c: float = 1e-5
        d: int = 3
        e: list = dataclasses.field(default_factory=list)

    cfg = _Nums(d=np.int64(4), e=[np.float64(0.1), np.float64(2.0)])  # type: ignore[arg-type]
    data = tomllib.loads(dump_config_toml(ATEConfig(), cfg))["experiment"]
    assert data == {"a": float("inf"), "b": float("-inf"), "c": 1e-5, "d": 4,
                    "e": [0.1, 2.0]}


# -- where SetupBase puts the file ----------------------------------------


class _TestSetup(SetupBase):
    """Accepts the ``config`` keyword that main.py passes to real setups."""

    def __init__(self, config=None, **kwargs):
        super().__init__(**kwargs)
        self.config = config


class _SessionSetup(_TestSetup):
    def run(self):
        out_dir = os.path.join(self.results_dir, "session_a")
        os.makedirs(out_dir, exist_ok=True)
        self.record_output_dir(out_dir)
        with open(os.path.join(out_dir, "data.csv"), "w") as f:
            f.write("x\n1\n")


class _UnrecordedSessionSetup(_TestSetup):
    def run(self):
        out_dir = os.path.join(self.results_dir, "session_b")
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "data.csv"), "w") as f:
            f.write("x\n1\n")


class _FlatSetup(_TestSetup):
    def run(self):
        self.save_results({"x": [1, 2]}, "flat")


class _NoOutputSetup(_TestSetup):
    def run(self):
        pass


class _FailingSetup(_TestSetup):
    def __init__(self, write_first=False, **kwargs):
        super().__init__(**kwargs)
        self.write_first = write_first

    def run(self):
        if self.write_first:
            self.save_results({"x": [1]}, "partial")
        raise RuntimeError("instrument fell over")


def _write(setup, completed=True):
    return setup.write_config_used(IVSweepConfig(), "IV-voltage-lin", completed)


def test_session_folder_gets_config_used():
    setup = _SessionSetup()
    setup.run()
    path = _write(setup)
    assert path == os.path.join("Results", "_SessionSetup", "session_a",
                                "config_used.toml")
    assert load_config(path, IVSweepConfig) == (ATEConfig(), IVSweepConfig())


def test_unrecorded_session_folder_is_detected():
    os.makedirs(os.path.join("Results", "_UnrecordedSessionSetup", "old_session"))
    setup = _UnrecordedSessionSetup()
    setup.run()
    assert _write(setup) == os.path.join(
        "Results", "_UnrecordedSessionSetup", "session_b", "config_used.toml"
    )


def test_ambiguous_detection_falls_back_to_flat_name():
    setup = _UnrecordedSessionSetup(output_name="myrun")
    setup.run()
    with open(os.path.join(setup.results_dir, "stray.csv"), "w") as f:
        f.write("x\n")
    assert _write(setup) == os.path.join(
        "Results", "_UnrecordedSessionSetup", "myrun_config_used.toml"
    )


def test_flat_result_gets_stem_config_used():
    setup = _FlatSetup(output_name="iv_run1")
    setup.run()
    assert _write(setup) == os.path.join("Results", "_FlatSetup",
                                         "iv_run1_config_used.toml")
    assert os.path.exists(os.path.join("Results", "_FlatSetup", "iv_run1.csv"))


def test_run_without_results_writes_flat_file_named_after_the_experiment():
    setup = _NoOutputSetup()
    setup.run()
    path = _write(setup)
    assert path is not None
    assert os.path.dirname(path) == os.path.join("Results", "_NoOutputSetup")
    name = os.path.basename(path)
    assert name.startswith("IV-voltage-lin_") and name.endswith("_config_used.toml")


def test_failed_run_without_results_writes_nothing():
    setup = _FailingSetup()
    with pytest.raises(RuntimeError):
        setup.run()
    assert _write(setup, completed=False) is None
    assert os.listdir(os.path.join("Results", "_FailingSetup")) == []


def test_write_errors_are_logged_not_raised(monkeypatch, caplog):
    setup = _SessionSetup()
    setup.run()

    def _boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr("setups.setup_base.write_config_toml", _boom)
    assert _write(setup) is None
    assert "Could not write config_used.toml" in caplog.text


# -- main.py writes it for every run --------------------------------------


def _run_main(monkeypatch, setup_cls, *argv, overrides=None):
    monkeypatch.setitem(
        main._EXPERIMENTS,
        "fake_iv",
        (setup_cls, IVSweepConfig, {}, overrides or {"scale": "log"}),
    )
    monkeypatch.setattr(sys, "argv", ["main.py", "--experiment", "fake_iv", *argv])
    main.main()


def test_main_writes_merged_config_with_overrides(tmp_path, monkeypatch):
    toml = tmp_path / "in.toml"
    toml.write_text(
        "[ate]\nfan_voltage = 6.5\n[ate.heater1]\nvoltage = 2.7\ncurrent = 0.05\n"
        "[experiment]\nstop = 2.0\nscale = \"linear\"\n"
    )
    _run_main(monkeypatch, _FlatSetup, "--config", str(toml), "--output-name", "r1")

    path = os.path.join("Results", "_FlatSetup", "r1_config_used.toml")
    ate_config, cfg = load_config(path, IVSweepConfig)
    assert ate_config == ATEConfig(
        fan_voltage=6.5, heater1=HeaterConfig(voltage=2.7, current=0.05)
    )
    # The experiment name forces scale = "log" over the file's "linear".
    assert cfg == IVSweepConfig(stop=2.0, scale="log")
    with open(path) as f:
        header = f.readline()
    assert header.startswith("# Configuration used by: main.py --experiment fake_iv")


def test_main_writes_config_when_run_fails_after_writing(monkeypatch):
    monkeypatch.setitem(
        main._EXPERIMENTS,
        "fake_fail",
        (_FailingSetup, IVSweepConfig, {"write_first": True}, {}),
    )
    monkeypatch.setattr(
        sys, "argv", ["main.py", "--experiment", "fake_fail", "--output-name", "p"]
    )
    with pytest.raises(RuntimeError):
        main.main()
    path = os.path.join("Results", "_FailingSetup", "p_config_used.toml")
    with open(path) as f:
        text = f.read()
    assert "(the run did not complete)" in text
    assert load_config(path, IVSweepConfig)[1] == IVSweepConfig()


class _FailsAfterRecordingSetup(_TestSetup):
    def run(self):
        out_dir = os.path.join(self.results_dir, "session_c")
        os.makedirs(out_dir, exist_ok=True)
        self.record_output_dir(out_dir)
        raise RuntimeError("failed before the first data row")


def test_failed_run_with_empty_recorded_folder_writes_nothing():
    setup = _FailsAfterRecordingSetup()
    with pytest.raises(RuntimeError):
        setup.run()
    assert _write(setup, completed=False) is None
    assert os.listdir(os.path.join(setup.results_dir, "session_c")) == []


def test_completed_run_with_empty_recorded_folder_still_writes():
    setup = _SessionSetup()
    out_dir = os.path.join(setup.results_dir, "empty")
    os.makedirs(out_dir)
    setup.record_output_dir(out_dir)
    assert _write(setup) == os.path.join(out_dir, "config_used.toml")
