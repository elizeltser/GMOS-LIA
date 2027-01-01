"""
LIA gas frequency sweep: R and its noise at a list of reference frequencies,
swept up and then down, before and after every gas insertion by the operator.
"""

import csv
import logging
import math
import os
import queue
import select
import sys
import termios
import threading
import time
import tty
from datetime import datetime

import ATE
import numpy as np
from config import (
    HEATER_CHANNEL_FOR_SCU,
    ATEConfig,
    LIAGasFrequencySweepConfig,
    config_rows,
)
from plotting import plot_channels_timeseries_marks

from .lia_setup import (
    _TIME_CONSTANTS_S,
    LIAMeasurementSetup,
    _stdin_is_terminal,
    _watch_for_marks_or_esc,
)
from .setup_base import SetupBase

logger = logging.getLogger(__name__)

# SR860 low-pass filter, per slope: equivalent noise bandwidth times the time
# constant, and settling to 99 % in time constants.
_ENBW_TIMES_TAU = {
    ATE.FilterSlope.DB6: 1 / 4,
    ATE.FilterSlope.DB12: 1 / 8,
    ATE.FilterSlope.DB18: 3 / 32,
    ATE.FilterSlope.DB24: 5 / 64,
}
_SETTLE_IN_TAU = {
    ATE.FilterSlope.DB6: 5,
    ATE.FilterSlope.DB12: 7,
    ATE.FilterSlope.DB18: 9,
    ATE.FilterSlope.DB24: 10,
}
_COMPLIANCE_WARN_FRACTION = 0.9


class MeasurementAborted(RuntimeError):
    """The operator stopped the run (Esc, or 'stop' / end of input on a pipe)."""


def settled_stats(t, x, y, r, enbw_hz: float, settle_tolerance: float) -> dict:
    """Mean and noise of one settled window.

    ``R_std_V`` is the plain standard deviation of R; ``R_noise_V`` is the
    standard deviation about a linear fit, so slow drift is not counted as
    noise, and ``R_asd_V_per_rtHz`` is that divided by sqrt(ENBW). ``settled``
    is False if the fitted drift across the window exceeds both
    ``settle_tolerance`` times the mean R and three times the noise.
    """
    t, x, y, r = (np.asarray(a, dtype=float) for a in (t, x, y, r))
    slope, intercept = np.polyfit(t - t[0], r, 1)
    residual = r - (slope * (t - t[0]) + intercept)
    noise = math.sqrt(float(np.sum(residual**2)) / (r.size - 2))
    mean = float(np.mean(r))
    drift = abs(float(slope) * float(t[-1] - t[0]))
    return {
        "n_samples": int(r.size),
        "R_mean_V": mean,
        "R_std_V": float(np.std(r, ddof=1)),
        "R_noise_V": noise,
        "R_asd_V_per_rtHz": noise / math.sqrt(enbw_hz),
        "R_drift_V_per_s": float(slope),
        "X_mean_V": float(np.mean(x)),
        "Y_mean_V": float(np.mean(y)),
        "theta_deg": math.degrees(math.atan2(float(np.mean(y)), float(np.mean(x)))),
        "settled": drift <= max(settle_tolerance * abs(mean), 3 * noise),
    }


class _OperatorKeys:
    """Non-blocking operator input: any key continues, Esc stops.

    On a terminal the keys are polled in cbreak mode and the terminal is
    restored on exit. Otherwise (e.g. a pipe from the GUI) the line mode of
    ``_watch_for_marks_or_esc`` is used: an empty line or ``mark`` counts as a
    key; ``stop``, Esc or end of input stops.
    """

    def __enter__(self) -> "_OperatorKeys":
        self._presses: "queue.Queue[None]" = queue.Queue()
        self._stop = threading.Event()
        self._fd: int | None = None
        if _stdin_is_terminal(sys.stdin):
            fd = sys.stdin.fileno()
            self._old_settings = termios.tcgetattr(fd)
            tty.setcbreak(fd)
            self._fd = fd
        else:
            _watch_for_marks_or_esc(self._presses, self._stop)
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        if self._fd is not None:
            termios.tcsetattr(self._fd, termios.TCSADRAIN, self._old_settings)

    def poll(self) -> tuple[bool, bool]:
        """``(pressed, stop)`` since the last call."""
        if self._fd is not None:
            if not select.select([self._fd], [], [], 0)[0]:
                return False, False
            data = os.read(self._fd, 64)
            # A lone Esc ends the data; arrow/function keys only start with it.
            stop = not data or data.endswith(b"\x1b")
            return not stop, stop
        pressed = False
        while True:
            try:
                self._presses.get_nowait()
                pressed = True
            except queue.Empty:
                return pressed, self._stop.is_set()


class _Recorder:
    """Samples X/Y/R into one continuous CSV for the whole run.

    Every wait of the measurement goes through ``run`` or ``wait_for_key``, so
    the time series keeps running (reading back the instrument settings, once
    before the baseline, pauses it briefly). ``event`` labels the next sample. A key
    pressed while no input is awaited is recorded as ``mark_N``.
    """

    COLUMNS = [
        "index",
        "time",
        "frequency_Hz",
        "stage",
        "direction",
        "X",
        "Y",
        "R",
        "event",
    ]

    def __init__(self, lia, keys, file, interval: float) -> None:
        self._lia = lia
        self._keys = keys
        self._file = file
        self._writer = csv.writer(file)
        self._interval = interval
        self._start = time.monotonic()
        self._next = self._start
        self._pending: list[str] = []
        self._n_marks = 0
        self.frequency = float("nan")
        self.stage = ""
        self.direction = ""
        self.samples: list[tuple[float, float, float, float]] = []
        self.marks: list[tuple[int, str]] = []

    def event(self, label: str) -> None:
        self._pending.append(label)
        self.marks.append((len(self.samples), label))
        logger.info(f"[{time.monotonic() - self._start:8.1f}s] {label}")

    def _sample(self) -> None:
        delay = self._next - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        x, y, r = self._lia.snap(0, 1, 2)  # 0=X, 1=Y, 2=R
        now = time.monotonic()
        # Keep the grid, but do not catch up in a burst after a slow query.
        self._next = max(self._next + self._interval, now)
        t = now - self._start
        self._writer.writerow(
            [
                len(self.samples),
                f"{t:.4f}",
                self.frequency,
                self.stage,
                self.direction,
                x,
                y,
                r,
                ";".join(self._pending),
            ]
        )
        self._file.flush()
        self._pending.clear()
        self.samples.append((t, x, y, r))

    def _poll_key(self) -> bool:
        pressed, stop = self._keys.poll()
        if stop:
            self.event("operator_stop")
            self._sample()
            raise MeasurementAborted("run stopped by the operator")
        return pressed

    def _mark_stray_key(self) -> None:
        if self._poll_key():
            self._n_marks += 1
            self.event(f"mark_{self._n_marks}")

    def run(self, duration: float) -> list[tuple[float, float, float, float]]:
        """Record for ``duration`` seconds; returns the samples taken."""
        first = len(self.samples)
        end = time.monotonic() + duration
        while time.monotonic() < end:
            self._mark_stray_key()
            self._sample()
        return self.samples[first:]

    def wait_for_key(self, prompt: str, label: str) -> None:
        """Keep recording until the operator presses a key, then log ``label``."""
        self._mark_stray_key()  # a key pressed earlier is not an approval
        print(f"\n>>> {prompt}")
        print(">>> Press Enter (or any key) to continue, Esc to abort.", flush=True)
        while not self._poll_key():
            self._sample()
        self.event(label)


class LIAGasFrequencySweep(SetupBase):
    """Measure R and its noise at a list of LIA frequencies, up and then down,
    before the gas and after each of ``gas_insertions`` insertions.

    Writes to ``Results/LIAGasFrequencySweep/<name>/``, where ``<name>`` is
    ``--output-name`` (the place to note the gas) or a time stamp:
    ``<name>_timeseries.csv``, the whole run on one time axis, with every
    frequency change and operator input in the ``event`` column, and
    ``<name>_table.csv``, one row per settled point. All outputs are shut down
    at the end, also after an error or an operator stop.
    """

    TABLE_COLUMNS = [
        "stage",
        "direction",
        "frequency_Hz",
        "t_start_s",
        "t_end_s",
        "n_samples",
        "R_mean_V",
        "R_std_V",
        "R_noise_V",
        "R_asd_V_per_rtHz",
        "R_drift_V_per_s",
        "X_mean_V",
        "Y_mean_V",
        "theta_deg",
        "settled",
        "lia_overload",
    ]

    def __init__(
        self,
        output_name: str = None,  # type: ignore
        ate_config: ATEConfig = None,  # type: ignore
        config: LIAGasFrequencySweepConfig = None,  # type: ignore
    ) -> None:
        super().__init__(output_name=output_name, ate_config=ate_config)
        self.config: LIAGasFrequencySweepConfig = config or LIAGasFrequencySweepConfig()

    def _check_config(self) -> None:
        cfg = self.config
        if self.ate_config.heater1 is None or self.ate_config.heater3 is None:
            raise ValueError(
                "LIAGasFrequencySweep: set [ate.heater1] and [ate.heater3]"
            )
        if not cfg.frequencies or min(cfg.frequencies) <= 0:
            raise ValueError("LIAGasFrequencySweep: frequencies must be positive")
        if cfg.gas_insertions < 1:
            raise ValueError("LIAGasFrequencySweep: gas_insertions must be >= 1")
        if cfg.sample_interval <= 0 or cfg.measure_time < 5 * cfg.sample_interval:
            raise ValueError(
                "LIAGasFrequencySweep: measure_time must hold at least 5 samples"
            )
        needed = _SETTLE_IN_TAU[cfg.filter_slope] * self._tau()
        if min(cfg.frequency_settle, cfg.phase_settle) < needed:
            raise ValueError(
                f"LIAGasFrequencySweep: frequency_settle and phase_settle must be "
                f"at least {needed:g} s for {cfg.time_constant.name} / "
                f"{cfg.filter_slope.name}"
            )

    def _tau(self) -> float:
        return next(s for s, tc in _TIME_CONSTANTS_S if tc == self.config.time_constant)

    def _make_output_paths(self) -> tuple[str, str]:
        """Create the session folder; an existing one is never written into."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        name = self.output_name or f"lia_gas_frequency_sweep_{stamp}"
        if os.path.exists(os.path.join(self.results_dir, name)):
            name = f"{name}_{stamp}"
            logger.warning(f"Result name already used; writing to {name}")
        out_dir = os.path.join(self.results_dir, name)
        os.makedirs(out_dir)
        self.record_output_dir(out_dir)
        stem = os.path.join(out_dir, os.path.basename(name))
        return f"{stem}_timeseries.csv", f"{stem}_table.csv"

    def run(self) -> None:
        # Checked before setup_ate turns any output on.
        self._check_config()
        series_csv, table_csv = self._make_output_paths()
        logger.info(f"Starting LIAGasFrequencySweep -> {os.path.dirname(series_csv)}")
        try:
            recorder = self._measure(series_csv, table_csv)
        finally:
            LIAMeasurementSetup._shutdown_all_devices(self.rm)

        t, x, y, r = np.array(recorder.samples).T
        # The many frequency changes would hide the traces; they are in the CSV.
        hidden = ("frequency_", "SCU")
        marks = [m for m in recorder.marks if not m[1].startswith(hidden)]
        plot = plot_channels_timeseries_marks(
            series_csv, t, x, y, r, marks, out_suffix=".png"
        )
        logger.info(f"Plot saved to: {plot}")
        logger.info("LIAGasFrequencySweep complete.")

    @SetupBase.setup_ate
    def _measure(self, series_csv: str, table_csv: str) -> _Recorder:
        cfg = self.config
        frequencies = sorted(cfg.frequencies)
        with (
            ATE.LIA(rm=self.rm) as lia,
            ATE.SCU("SCU1", rm=self.rm) as scu1,
            ATE.SCU("SCU2", rm=self.rm) as scu2,
            open(series_csv, "w", newline="") as series_file,
            _OperatorKeys() as keys,
        ):
            lia.reset()
            scu1.reset()
            scu2.reset()
            LIAMeasurementSetup._configure_lia_scu(lia, scu1, scu2, cfg)
            lia.set_phase(0)
            lia.set_frequency(frequencies[0])

            width = len(_Recorder.COLUMNS)
            writer = csv.writer(series_file)
            header = [["started", datetime.now().isoformat(timespec="seconds")]]
            for heater in ("heater1", "heater3"):
                voltage = getattr(self.ate_config, heater).voltage
                header.append([f"{heater}_voltage_V", voltage])
            header += config_rows(cfg)
            writer.writerows(row + [""] * (width - len(row)) for row in header)
            writer.writerow(_Recorder.COLUMNS)

            rec = _Recorder(lia, keys, series_file, cfg.sample_interval)
            rec.frequency = frequencies[0]
            rec.stage = "bias_settle"
            rec.event("bias_on")
            logger.info(f"Settling for {cfg.bias_settle:g}s")
            rec.run(cfg.bias_settle)

            self._measure_scu_currents(rec, scu1, scu2)

            rec.stage = "phase_zero"
            lia.auto_phase()
            rec.event("phase_zero")
            _t, x, y, _r = rec.run(cfg.phase_settle)[-1]
            logger.info(
                f"Phase after auto-zero: {math.degrees(math.atan2(y, x)):.3f} deg"
            )

            self._snapshot(lia, scu1, scu2)
            with open(table_csv, "w", newline="") as table_file:
                table = csv.writer(table_file)
                rows = header + self.snapshot.as_rows()
                width = len(self.TABLE_COLUMNS)
                table.writerows(row + [""] * (width - len(row)) for row in rows)
                table.writerow(self.TABLE_COLUMNS)
                table_file.flush()

                rec.stage = "wait_baseline"
                rec.wait_for_key("Ready for the baseline sweeps.", "operator_start")
                self._sweep_up_down(lia, rec, "baseline", frequencies, table)
                table_file.flush()

                for k in range(1, cfg.gas_insertions + 1):
                    rec.stage = f"wait_gas_{k}"
                    rec.wait_for_key(
                        f"Sweeps done. Make gas insertion {k} of "
                        f"{cfg.gas_insertions}, then continue.",
                        f"operator_gas_{k}_inserted",
                    )
                    self._sweep_up_down(lia, rec, f"post_gas_{k}", frequencies, table)
                    table_file.flush()
        return rec

    def _measure_scu_currents(self, rec: _Recorder, scu1, scu2) -> None:
        limit = self.config.scu_compliance
        for name, scu in (("SCU1", scu1), ("SCU2", scu2)):
            current = scu.measure_current(channel=1)
            rec.event(f"{name}_current={current:.6e}A")
            self.snapshot.add(
                f"{name}_after_bias_settle", {"measured_current_A": current}
            )
            if abs(current) >= _COMPLIANCE_WARN_FRACTION * limit:
                logger.warning(
                    f"{name} current {current:.3e} A is at the {limit:g} A "
                    f"compliance limit; press Esc at the prompt to abort"
                )

    def _snapshot(self, lia, scu1, scu2) -> None:
        """Add the instrument settings for the table header."""
        self.snapshot_lia(lia)
        self.snapshot_scu(scu1, label="SCU1")
        self.snapshot_scu(scu2, label="SCU2")
        psu = self.open_no_reset(ATE.PSU(rm=self.rm))
        try:
            for channel in sorted(HEATER_CHANNEL_FOR_SCU.values()):
                self.snapshot_psu(psu, channel=channel)
        finally:
            psu.resource.close()

    def _sweep_up_down(
        self, lia, rec: _Recorder, stage: str, frequencies: list[float], table
    ) -> None:
        cfg = self.config
        enbw = _ENBW_TIMES_TAU[cfg.filter_slope] / self._tau()
        minutes = (
            2 * len(frequencies) * (cfg.frequency_settle + cfg.measure_time) / 60
        )
        logger.info(f"Sweeping {stage} up and down, about {minutes:.0f} min")
        rec.stage = stage
        for direction, sweep in (("up", frequencies), ("down", frequencies[::-1])):
            rec.direction = direction
            rec.event(f"{stage}_{direction}")
            for frequency in sweep:
                lia.set_frequency(frequency)
                rec.frequency = frequency
                rec.event(f"frequency_{frequency:g}Hz")
                rec.run(cfg.frequency_settle)
                window = rec.run(cfg.measure_time)
                overload = lia.get_overload_status()

                t, x, y, r = zip(*window)
                stats = settled_stats(t, x, y, r, enbw, cfg.settle_tolerance)
                row = {
                    "stage": stage,
                    "direction": direction,
                    "frequency_Hz": frequency,
                    "t_start_s": t[0],
                    "t_end_s": t[-1],
                    "lia_overload": overload,
                    **stats,
                }
                table.writerow([row[c] for c in self.TABLE_COLUMNS])
                logger.info(
                    f"  {frequency:g} Hz: R = {stats['R_mean_V']:.6g} V, "
                    f"noise = {stats['R_noise_V']:.3g} V"
                )
                if not stats["settled"]:
                    logger.warning(
                        f"  {frequency:g} Hz not settled: R drifts "
                        f"{stats['R_drift_V_per_s']:.3g} V/s"
                    )
                if overload:
                    logger.warning(
                        f"  LIA overload at {frequency:g} Hz (CUROVLDSTAT={overload})"
                    )
        rec.direction = ""
