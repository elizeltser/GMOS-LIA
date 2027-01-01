"""
Lambda estimation: channel-length modulation of both transistors from their
output characteristic.
"""

import csv
import logging
import os
import time
from datetime import datetime

import numpy as np

import ATE
from config import (
    HEATER_CHANNEL_FOR_SCU,
    ATEConfig,
    LambdaEstimationConfig,
    config_rows,
)

from .lia_setup import LIAMeasurementSetup
from .setup_base import SetupBase

logger = logging.getLogger(__name__)


def fit_lambda(v_ds, i_d, vds_min: float, min_points: int = 5) -> dict | None:
    """Fit ``I_D = I_0 (1 + lambda V_DS)`` to the points with ``V_DS >= vds_min``.

    Returns ``n``, ``vds_from``, ``vds_to``, ``i0`` (A), ``slope`` (S),
    ``lam`` (1/V), ``lam_stderr`` and ``r_o`` (ohm, ``1 / slope``), or None
    if fewer than ``min_points`` points are in saturation.
    """
    v = np.asarray(v_ds, dtype=float)
    i = np.asarray(i_d, dtype=float)
    m = v >= vds_min
    if m.sum() < max(min_points, 3):
        return None
    v, i = v[m], i[m]
    (slope, i0), cov = np.polyfit(v, i, 1, cov=True)
    s_slope, s_i0 = np.sqrt(np.diag(cov))
    lam = slope / i0
    lam_err = abs(lam) * np.hypot(s_slope / slope, s_i0 / i0) if slope else float("nan")
    return {
        "n": int(m.sum()),
        "vds_from": float(v.min()),
        "vds_to": float(v.max()),
        "i0": float(i0),
        "slope": float(slope),
        "lam": float(lam),
        "lam_stderr": float(lam_err),
        "r_o": float(1 / slope) if slope > 0 else float("inf"),
    }


class LambdaEstimation(SetupBase):
    """Measure lambda of both transistors at paired (heater, gate) points.

    Like ``OperatingPointSweep``, but each SCU is stepped linearly and every
    sweep stops early at ``current_max`` or ``vds_max`` (see
    ``LambdaEstimationConfig``). Writes, under
    ``Results/LambdaEstimation/<session>/``, ``lambda_estimation.csv`` (every
    point, with ``v_ds``) and ``lambda_fit.csv`` (lambda, I_0, r_o per point
    and transistor), both starting with the config and an instrument
    snapshot, and plots I_D against V_DS with the fits to ``Plots/``.
    """

    DATA_COLUMNS = [
        "heater_voltage",
        "lia_offset",
        "channel",
        "set_voltage",
        "measured_voltage",
        "measured_current",
        "v_ds",
    ]
    FIT_COLUMNS = [
        "heater_voltage",
        "lia_offset",
        "channel",
        "saturated",
        "n_points",
        "vds_from_V",
        "vds_to_V",
        "i0_A",
        "slope_S",
        "lambda_per_V",
        "lambda_stderr_per_V",
        "r_o_ohm",
        "stop_reason",
    ]

    def __init__(
        self,
        output_name: str = None,  # type: ignore
        ate_config: ATEConfig = None,  # type: ignore
        config: LambdaEstimationConfig = None,  # type: ignore
    ) -> None:
        super().__init__(output_name=output_name, ate_config=ate_config)
        self.config: LambdaEstimationConfig = config or LambdaEstimationConfig()

    def config_rows(self) -> list[list]:
        return config_rows(self.config)

    def _check_config(self) -> None:
        cfg = self.config
        cfg.require_device_info("LambdaEstimation")
        if not cfg.heater_voltages or len(cfg.heater_voltages) != len(cfg.lia_offsets):
            raise ValueError(
                "LambdaEstimation: heater_voltages and lia_offsets must be "
                "non-empty lists of the same length (paired points)"
            )
        if cfg.current_max >= cfg.scu_compliance:
            raise ValueError(
                "LambdaEstimation: current_max must be below scu_compliance"
            )
        if cfg.scu_step <= 0 or cfg.scu_stop <= cfg.scu_start:
            raise ValueError(
                "LambdaEstimation: need scu_step > 0 and scu_stop > scu_start"
            )

    def scu_voltages(self) -> list[float]:
        cfg = self.config
        n = int(round((cfg.scu_stop - cfg.scu_start) / cfg.scu_step)) + 1
        return [round(cfg.scu_start + k * cfg.scu_step, 6) for k in range(n)]

    def _sweep_scu(self, scu: "ATE.SCU") -> tuple[list[dict], str]:
        """Step ``scu`` up until ``scu_stop``, ``current_max`` or ``vds_max``."""
        cfg = self.config
        points: list[dict] = []
        reason = "scu_stop"
        for v in self.scu_voltages():
            scu.set_voltage(v, channel=1)
            if cfg.point_settle > 0:
                time.sleep(cfg.point_settle)
            measured_v = scu.get_voltage(channel=1)
            measured_i = scu.measure_current(channel=1)
            v_ds = measured_v - measured_i * cfg.series_resistance
            points.append(
                {
                    "set_voltage": v,
                    "measured_voltage": measured_v,
                    "measured_current": measured_i,
                    "v_ds": v_ds,
                }
            )
            if measured_i >= cfg.current_max:
                reason = f"current_max at {v:g} V"
                break
            if v_ds >= cfg.vds_max:
                reason = f"vds_max at {v:g} V"
                break
        logger.info(
            f"  {len(points)} points, stopped: {reason}; last I = "
            f"{points[-1]['measured_current'] * 1e6:.2f} uA, "
            f"V_DS = {points[-1]['v_ds']:.3f} V"
        )
        return points, reason

    def _header(self, width: int) -> list[list]:
        rows = self.config_rows() + self.snapshot.as_rows()
        return [row + [""] * (width - len(row)) for row in rows]

    @SetupBase.setup_ate
    def run(self) -> None:
        cfg = self.config
        self._check_config()

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        stem = cfg.session_folder or f"lambda_estimation_{timestamp}"
        out_dir = os.path.join(self.results_dir, stem)
        os.makedirs(out_dir, exist_ok=True)
        self.record_output_dir(out_dir)
        logger.info(f"Starting LambdaEstimation -> {out_dir}")

        data_csv = os.path.join(out_dir, "lambda_estimation.csv")
        fit_csv = os.path.join(out_dir, "lambda_fit.csv")
        curves: list[dict] = []
        try:
            with (
                ATE.LIA(rm=self.rm) as lia,
                ATE.SCU("SCU1", rm=self.rm) as scu1,
                ATE.SCU("SCU2", rm=self.rm) as scu2,
            ):
                lia.reset()
                scu1.reset()
                scu2.reset()
                LIAMeasurementSetup._configure_lia_scu(lia, scu1, scu2, cfg)

                self.snapshot.devices.clear()
                self.snapshot_lia(lia)
                self.snapshot_scu(scu1, label="SCU1")
                self.snapshot_scu(scu2, label="SCU2")
                psu = self.open_no_reset(ATE.PSU(rm=self.rm))
                try:
                    for heater_ch in sorted(HEATER_CHANNEL_FOR_SCU.values()):
                        self.snapshot_psu(psu, channel=heater_ch)
                finally:
                    psu.resource.close()

                with open(data_csv, "w", newline="") as data_file:
                    writer = csv.writer(data_file)
                    writer.writerows(self._header(len(self.DATA_COLUMNS)))
                    writer.writerow(self.DATA_COLUMNS)
                    data_file.flush()

                    heater_now = None
                    for heater_voltage, offset in zip(
                        cfg.heater_voltages, cfg.lia_offsets
                    ):
                        if heater_voltage != heater_now:
                            logger.info(f"--- Heater ch1/ch3 = {heater_voltage:g}V ---")
                            psu = self.open_no_reset(ATE.PSU(rm=self.rm))
                            try:
                                for heater_ch in HEATER_CHANNEL_FOR_SCU.values():
                                    psu.set_voltage(heater_ch, heater_voltage)
                            finally:
                                psu.resource.close()
                            heater_now = heater_voltage
                            logger.info(f"Settling for {cfg.heater_settle:g}s")
                            time.sleep(cfg.heater_settle)
                        logger.info(f"--- gate offset = {offset:g}V ---")
                        scu1.set_voltage(cfg.v_scu1, channel=1)
                        scu2.set_voltage(cfg.v_scu2, channel=1)
                        lia.set_offset(offset)
                        time.sleep(cfg.offset_settle)

                        for name, scu, other, v_other in (
                            ("SCU1", scu1, scu2, cfg.v_scu2),
                            ("SCU2", scu2, scu1, cfg.v_scu1),
                        ):
                            i_other = other.measure_current(channel=1)
                            if i_other >= cfg.current_max:
                                raise RuntimeError(
                                    f"held channel draws {i_other:.3g} A at its "
                                    f"baseline {v_other:g} V, above current_max"
                                )
                            logger.info(
                                f"Sweeping {name} (other held at {v_other:g} V)"
                            )
                            points, reason = self._sweep_scu(scu)
                            base = cfg.v_scu1 if name == "SCU1" else cfg.v_scu2
                            scu.set_voltage(base, channel=1)
                            for p in points:
                                writer.writerow(
                                    [
                                        heater_voltage,
                                        offset,
                                        name,
                                        p["set_voltage"],
                                        p["measured_voltage"],
                                        p["measured_current"],
                                        p["v_ds"],
                                    ]
                                )
                            data_file.flush()
                            curves.append(
                                {
                                    "heater_voltage": heater_voltage,
                                    "lia_offset": offset,
                                    "channel": name,
                                    "points": points,
                                    "stop_reason": reason,
                                }
                            )

            self._write_fits(curves, fit_csv)
            self._plot(curves, stem)
        finally:
            LIAMeasurementSetup._shutdown_all_devices(self.rm)
        logger.info("LambdaEstimation complete.")

    def _write_fits(self, curves: list[dict], fit_csv: str) -> None:
        cfg = self.config
        with open(fit_csv, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerows(self._header(len(self.FIT_COLUMNS)))
            writer.writerow(self.FIT_COLUMNS)
            for c in curves:
                v = [p["v_ds"] for p in c["points"]]
                i = [p["measured_current"] for p in c["points"]]
                fit = fit_lambda(v, i, cfg.fit_vds_min, cfg.fit_min_points)
                c["fit"] = fit
                head = [c["heater_voltage"], c["lia_offset"], c["channel"]]
                if fit is None:
                    writer.writerow(
                        head + [False, 0, "", "", "", "", "", "", "", c["stop_reason"]]
                    )
                    logger.info(f"{head}: not saturated ({c['stop_reason']})")
                    continue
                writer.writerow(
                    head
                    + [
                        True,
                        fit["n"],
                        fit["vds_from"],
                        fit["vds_to"],
                        fit["i0"],
                        fit["slope"],
                        fit["lam"],
                        fit["lam_stderr"],
                        fit["r_o"],
                        c["stop_reason"],
                    ]
                )
                logger.info(
                    f"{head}: lambda = {fit['lam']:.4f} +- {fit['lam_stderr']:.4f} "
                    f"1/V, I_0 = {fit['i0'] * 1e6:.2f} uA, r_o = "
                    f"{fit['r_o'] / 1e6:.2f} MOhm ({fit['n']} points, V_DS "
                    f"{fit['vds_from']:.2f}-{fit['vds_to']:.2f} V)"
                )
        logger.info(f"Fits saved to {fit_csv}")

    def _plot(self, curves: list[dict], stem: str) -> None:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        cfg = self.config
        plot_dir = os.path.join("Plots", self.__class__.__name__, stem)
        os.makedirs(plot_dir, exist_ok=True)
        fig, axes = plt.subplots(1, 2, figsize=(12, 5), sharey=True)
        colors = plt.rcParams["axes.prop_cycle"].by_key()["color"]
        keys = sorted({(c["heater_voltage"], c["lia_offset"]) for c in curves})
        for c in curves:
            ax = axes[0 if c["channel"] == "SCU1" else 1]
            col = colors[
                keys.index((c["heater_voltage"], c["lia_offset"])) % len(colors)
            ]
            v = np.array([p["v_ds"] for p in c["points"]])
            i = np.array([p["measured_current"] for p in c["points"]])
            fit = c.get("fit")
            lab = f"heater {c['heater_voltage']:g} V, gate {c['lia_offset']:g} V"
            lab += (
                f": λ = {fit['lam']:.3f} 1/V, r_o = {fit['r_o'] / 1e6:.1f} MΩ"
                if fit
                else ": not saturated"
            )
            ax.plot(v, i * 1e6, "o", ms=3, color=col, label=lab)
            if fit:
                vv = np.linspace(0, fit["vds_to"], 50)
                ax.plot(
                    vv, (fit["i0"] + fit["slope"] * vv) * 1e6, "--", lw=1, color=col
                )
        for ax, name in zip(axes, ("SCU1 (active)", "SCU2 (blind)")):
            ax.axvline(cfg.fit_vds_min, color="0.6", lw=0.8, ls=":")
            ax.set(xlabel="$V_{DS}$ (V)", title=name, xlim=(0, None))
            ax.grid(alpha=0.3)
            ax.legend(fontsize=8, loc="lower right")
        axes[0].set_ylabel("$I_D$ (µA)")
        fig.suptitle(
            f"Output characteristic and λ fit (V_DS ≥ {cfg.fit_vds_min:g} V), "
            f"R_s = {cfg.series_resistance / 1e3:g} kΩ"
        )
        fig.tight_layout()
        path = os.path.join(plot_dir, "lambda_iv.png")
        fig.savefig(path, dpi=130)
        plt.close(fig)
        logger.info(f"Plot saved to: {path}")
