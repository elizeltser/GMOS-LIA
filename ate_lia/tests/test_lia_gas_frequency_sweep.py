"""
Tests for LIAGasFrequencySweep with fake instruments: the full sequence, both
CSVs, operator abort, and the settled-window statistics.
"""

import csv
import os
import pty
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "sources"))

import main  # noqa: E402
import setups.lia_gas_frequency_sweep as mod  # noqa: E402
from config import (  # noqa: E402
    ATEConfig,
    HeaterConfig,
    LIAGasFrequencySweepConfig,
    load_config,
)

FREQS = [518.0, 228.0, 943.0]


class FakeClock:
    now = 1000.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class FakeKeys:
    """Presses a key once the recorder has waited for a while."""

    stop_after = None

    def __init__(self):
        self.polls = 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def poll(self):
        self.polls += 1
        if self.stop_after is not None and self.polls >= self.stop_after:
            return False, True
        return self.polls % 50 == 0, False


class FakeDevice:
    log: list = []

    def __init__(self, tag="LIA", rm=None):
        self.tag = tag
        self.frequency = 0.0
        self.resource = self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def snap(self, *_params):
        return [self.frequency * 1e-6, 0.0, self.frequency * 1e-6]

    def set_frequency(self, f):
        self.frequency = f
        self.log.append(("frequency", f))

    def measure_current(self, channel=1):
        return 9e-6

    def get_overload_status(self):
        return 0

    def opc(self):
        return "\n"

    def __getattr__(self, name):
        return lambda *a, **k: self.log.append((name, *a))


@pytest.fixture
def bench(monkeypatch):
    clock = FakeClock()
    FakeDevice.log = []
    monkeypatch.setattr(mod.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(mod.time, "sleep", clock.sleep)
    monkeypatch.setattr(FakeKeys, "stop_after", None)
    monkeypatch.setattr(mod, "_OperatorKeys", FakeKeys)
    for name in ("LIA", "SCU", "PSU"):
        monkeypatch.setattr(mod.ATE, name, FakeDevice)
    monkeypatch.setattr(
        mod.LIAGasFrequencySweep, "open_no_reset", lambda self, device: device
    )
    monkeypatch.setattr(mod.LIAGasFrequencySweep, "_snapshot", lambda *a: None)
    shutdowns = []
    monkeypatch.setattr(
        mod.LIAMeasurementSetup,
        "_shutdown_all_devices",
        staticmethod(lambda rm: shutdowns.append(rm)),
    )
    return shutdowns


def _setup(**overrides):
    heater = HeaterConfig(2.9, 0.5)
    cfg = LIAGasFrequencySweepConfig(frequencies=FREQS, **overrides)
    return mod.LIAGasFrequencySweep(
        output_name="H2_100ppm",
        ate_config=ATEConfig(heater1=heater, heater3=heater),
        config=cfg,
    )


def _read(path, first_column):
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    start = next(i for i, row in enumerate(rows) if row[0] == first_column)
    return [dict(zip(rows[start], row)) for row in rows[start + 1 :]]


def test_full_run(bench):
    setup = _setup()
    setup.run()
    assert len(bench) == 1

    folder = os.path.join("Results", "LIAGasFrequencySweep", "H2_100ppm")
    table = _read(os.path.join(folder, "H2_100ppm_table.csv"), "stage")
    up = sorted(FREQS)
    expected = [
        (stage, direction, f)
        for stage in ("baseline", "post_gas_1", "post_gas_2")
        for direction, sweep in (("up", up), ("down", up[::-1]))
        for f in sweep
    ]
    got = [(r["stage"], r["direction"], float(r["frequency_Hz"])) for r in table]
    assert got == expected
    for row in table:
        assert float(row["R_mean_V"]) == pytest.approx(
            float(row["frequency_Hz"]) * 1e-6
        )
        assert float(row["t_end_s"]) - float(row["t_start_s"]) > 19
        assert row["settled"] == "True"

    series = _read(os.path.join(folder, "H2_100ppm_timeseries.csv"), "index")
    assert [int(r["index"]) for r in series] == list(range(len(series)))
    assert np.max(np.diff([float(r["time"]) for r in series])) < 0.3
    events = [e for r in series for e in r["event"].split(";") if e]
    assert events.count("operator_start") == 1
    assert events.count("operator_gas_1_inserted") == 1
    assert events.count("operator_gas_2_inserted") == 1
    assert sum(e.startswith("frequency_") for e in events) == 18
    order = ["bias_on", "phase_zero", "operator_start", "baseline_up"]
    order += ["baseline_down", "operator_gas_1_inserted", "post_gas_1_up"]
    order += ["post_gas_1_down", "operator_gas_2_inserted", "post_gas_2_up"]
    positions = [events.index(e) for e in order]
    assert positions == sorted(positions)
    assert "SCU1_current=9.000000e-06A" in events


def test_existing_result_is_not_overwritten(bench):
    _setup().run()
    second = _setup()
    second.run()
    assert second._output_dir is not None
    assert os.path.basename(second._output_dir).startswith("H2_100ppm_")


def test_operator_stop_shuts_down_and_keeps_data(bench, monkeypatch):
    monkeypatch.setattr(FakeKeys, "stop_after", 400)
    with pytest.raises(mod.MeasurementAborted):
        _setup().run()
    assert len(bench) == 1
    path = "Results/LIAGasFrequencySweep/H2_100ppm/H2_100ppm_timeseries.csv"
    assert _read(path, "index")[-1]["event"] == "operator_stop"


def test_config_is_checked_before_any_output_is_on(bench):
    with pytest.raises(ValueError, match="frequency_settle"):
        _setup(frequency_settle=0.5).run()
    setup = _setup()
    setup.ate_config = ATEConfig()
    with pytest.raises(ValueError, match="heater1"):
        setup.run()
    assert FakeDevice.log == []


def test_settled_stats():
    rng = np.random.default_rng(0)
    t = np.arange(0, 100, 0.25)
    noise = rng.normal(0, 1e-5, t.size)
    zero = np.zeros_like(t)
    r = 0.1 + noise
    stats = mod.settled_stats(t, r, zero, r, 0.25, 0.01)
    assert stats["R_mean_V"] == pytest.approx(0.1, rel=1e-4)
    assert stats["R_noise_V"] == pytest.approx(1e-5, rel=0.15)
    assert stats["R_asd_V_per_rtHz"] == pytest.approx(2 * stats["R_noise_V"])
    assert stats["settled"]

    drifting = r + 1e-4 * t
    stats = mod.settled_stats(t, drifting, zero, drifting, 0.25, 0.01)
    assert not stats["settled"]
    assert stats["R_noise_V"] == pytest.approx(1e-5, rel=0.15)
    assert stats["R_std_V"] > 100 * 1e-5


def test_terminal_keys(monkeypatch):
    master, slave = pty.openpty()
    with os.fdopen(slave, "r") as stream:
        monkeypatch.setattr(mod.sys, "stdin", stream)
        before = mod.termios.tcgetattr(slave)
        with mod._OperatorKeys() as keys:
            assert keys.poll() == (False, False)
            for key, expected in (
                (b"\n", (True, False)),
                (b"g", (True, False)),
                (b"\x1b[A", (True, False)),  # arrow key, not Esc
                (b"\x1b", (False, True)),
            ):
                os.write(master, key)
                mod.select.select([slave], [], [], 1)
                assert keys.poll() == expected
        assert mod.termios.tcgetattr(slave) == before
    os.close(master)


def test_example_config_matches_defaults():
    path = os.path.join(
        os.path.dirname(__file__),
        "..",
        "configs",
        "lia_gas_frequency_sweep.example.toml",
    )
    ate, cfg = load_config(path, LIAGasFrequencySweepConfig)
    assert ate.heater1 is not None and ate.heater3 is not None
    assert cfg is not None
    assert cfg.frequencies == LIAGasFrequencySweepConfig().frequencies
    setup_cls, config_cls, _, _ = main._EXPERIMENTS["lia_gas_frequency_sweep"]
    assert setup_cls is mod.LIAGasFrequencySweep
    assert config_cls is LIAGasFrequencySweepConfig
