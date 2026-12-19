"""Thesis figure: current-voltage characteristics of a GMOS transistor pair.

Reads the operating_point_sweep.csv of an OperatingPointSweep session and
writes graphics/iv_macro.png:

(a) output characteristic I_D(V_DS) of the active transistor (SCU1) at one
    heater voltage, one curve per gate voltage, with the load line of the
    drain supply V_DD through R_s;
(b) transfer characteristic I_D(V_GS) of both transistors at the highest
    supply voltage, saturated points only (V_DS >= vds_min), one colour per
    heater voltage, with the fitted subthreshold slope.

V_DS = V_SCU - I_D * R_s, where V_SCU is the measured SCU output voltage.

Run from the repository root:
    .venv/bin/python thesis/tools/plot_macro_iv.py \
        Results/OperatingPointSweep/macro_iv_2026-12-19/operating_point_sweep.csv
"""

import argparse
import csv
import math
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

DATA_HEADER = (
    "heater_voltage,lia_offset,channel,set_voltage,measured_voltage,measured_current"
)
# Ordinal blue ramp (gate voltage, low -> high) and categorical slots 1-3
# (heater voltages) of the dataviz reference palette.
BLUE_RAMP = [
    "#9dc8f7",
    "#6aabf1",
    "#338ced",
    "#257de0",
    "#2370cd",
    "#1757ac",
    "#0e3d7e",
]
CATEGORICAL = ["#257de0", "#f47230", "#00b894"]
TEXT = "#333333"
MUTED = "#8a8a8a"


def load(path: Path) -> tuple[dict[str, str], list[dict[str, float | str]]]:
    lines = path.read_text().splitlines()
    k = lines.index(DATA_HEADER)
    meta = {}
    for row in csv.reader(lines[:k]):
        if len(row) > 1 and row[1] != "":
            meta.setdefault(row[0], row[1])
    rows = []
    for row in csv.DictReader(lines[k:]):
        rows.append(
            {key: (val if key == "channel" else float(val)) for key, val in row.items()}
        )
    return meta, rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", type=Path)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "graphics" / "iv_macro.png",
    )
    parser.add_argument(
        "--rs", type=float, default=330e3, help="drain resistor R_s (ohm)"
    )
    parser.add_argument(
        "--heater", type=float, default=2.5, help="heater voltage of panel (a)"
    )
    parser.add_argument(
        "--vdd", type=float, default=3.1, help="drain supply of the load line"
    )
    parser.add_argument(
        "--vds-min",
        type=float,
        default=0.3,
        help="minimum V_DS of the points used in panel (b)",
    )
    args = parser.parse_args()

    meta, rows = load(args.csv)
    for r in rows:
        r["vds"] = r["measured_voltage"] - r["measured_current"] * args.rs

    plt.rcParams.update(
        {
            "font.size": 9,
            "axes.edgecolor": MUTED,
            "axes.labelcolor": TEXT,
            "xtick.color": TEXT,
            "ytick.color": TEXT,
        }
    )
    fig, (ax_a, ax_b) = plt.subplots(1, 2, figsize=(7.2, 3.3), constrained_layout=True)

    # (a) output characteristic of SCU1
    gates = sorted({r["lia_offset"] for r in rows})
    for color, vg in zip(BLUE_RAMP, gates):
        pts = sorted(
            (r["vds"], r["measured_current"])
            for r in rows
            if r["channel"] == "SCU1"
            and r["heater_voltage"] == args.heater
            and r["lia_offset"] == vg
        )
        x, y = np.array(pts).T
        ax_a.plot(x, y * 1e6, "-o", color=color, lw=2, ms=3)
        if x[-1] > 0.5:  # saturated curve: label its end
            ax_a.annotate(
                f"{vg:.2f} V",
                (x[-1], y[-1] * 1e6),
                xytext=(4, 0),
                textcoords="offset points",
                va="center",
                fontsize=7,
                color=TEXT,
            )
    ax_a.annotate(
        "$V_{GS}$ = 1.00-1.10 V:\n$I_D$ set by $R_s$",
        (0.12, 10.6),
        fontsize=7,
        color=TEXT,
    )
    vds = np.linspace(0, args.vdd, 2)
    ax_a.plot(vds, (args.vdd - vds) / args.rs * 1e6, "--", color=MUTED, lw=1)
    ax_a.annotate(
        f"load line\n$V_{{DD}}$ = {args.vdd:g} V",
        (1.15, (args.vdd - 1.15) / args.rs * 1e6),
        xytext=(6, 4),
        textcoords="offset points",
        fontsize=7,
        color=MUTED,
    )
    ax_a.set_xlim(0, 4.0)
    ax_a.set_ylim(0, 12.5)
    ax_a.set_xlabel("$V_{DS}$ (V)")
    ax_a.set_ylabel("$I_D$ ($\\mu$A)")
    ax_a.set_title(
        f"(a) Output characteristic, heater {args.heater:g} V", fontsize=9, color=TEXT
    )
    ax_a.grid(color="#e6e6e6", lw=0.6)

    # (b) transfer characteristic at the highest supply, saturated points
    vmax = max(r["set_voltage"] for r in rows)
    heaters = sorted({r["heater_voltage"] for r in rows})
    slopes = []
    for color, vh in zip(CATEGORICAL, heaters):
        heater_slopes = []
        for ch, fill in (("SCU1", color), ("SCU2", "white")):
            pts = sorted(
                (r["lia_offset"], r["measured_current"])
                for r in rows
                if r["channel"] == ch
                and r["heater_voltage"] == vh
                and r["set_voltage"] == vmax
                and r["vds"] >= args.vds_min
            )
            if len(pts) < 2:
                continue
            x, y = np.array(pts).T
            fit = np.polyfit(x, np.log10(y), 1)
            slopes.append(1e3 / fit[0])
            heater_slopes.append(1e3 / fit[0])
            xf = np.linspace(x[0], x[-1], 10)
            ax_b.plot(xf, 10 ** np.polyval(fit, xf) * 1e6, "-", color=color, lw=1)
            ax_b.plot(x, y * 1e6, "o", mfc=fill, mec=color, mew=1.5, ms=5)
            print(
                f"heater {vh:g} V {ch}: {1e3 / fit[0]:.0f} mV/dec from {len(x)} points"
            )
        if heater_slopes:
            ax_b.plot(
                [],
                [],
                "o",
                color=color,
                ms=5,
                label=f"heater {vh:g} V, {np.mean(heater_slopes):.0f} mV/dec",
            )
    ax_b.set_yscale("log")
    ticks = [1, 2, 3, 4, 6, 8, 10]
    ax_b.set_yticks(ticks, [str(t) for t in ticks])
    ax_b.minorticks_off()
    ax_b.set_ylim(1, 12)
    ax_b.set_xlabel("$V_{GS}$ (V)")
    ax_b.set_ylabel("$I_D$ ($\\mu$A)")
    ax_b.set_title(
        f"(b) Transfer characteristic, $V_{{DS}}\\geq${args.vds_min:g} V",
        fontsize=9,
        color=TEXT,
    )
    ax_b.grid(color="#e6e6e6", lw=0.6)
    ax_b.plot([], [], "o", color=MUTED, ms=5, label="filled: active (SCU1)")
    ax_b.plot(
        [], [], "o", mfc="white", mec=MUTED, mew=1.5, ms=5, label="open: blind (SCU2)"
    )
    ax_b.legend(fontsize=7, frameon=False, loc="lower right")
    s = np.array(slopes)

    fig.savefig(args.out, dpi=300)
    print(f"wrote {args.out}")
    print(f"device {meta.get('gmos_id')}, pair {meta.get('selected_transistors')}")
    print(
        "slopes (mV/dec):",
        " ".join(f"{v:.0f}" for v in slopes),
        f"mean {s.mean():.0f}, sd {s.std(ddof=1):.0f}, n={len(s)};",
        f"nV_T: {s.min() / math.log(10):.0f}-{s.max() / math.log(10):.0f} mV",
    )


if __name__ == "__main__":
    main()
