"""Thesis figure: input-referred noise spectrum of the differential readout.

Reads a noise_spectrum.csv written by NoiseSpectrumSetup, divides the ASD by
the SR560 gain from its header, and leaves out the bins near the mains
harmonics and other narrow spurs. It then fits

- a power law, PSD ~ f^-alpha, over --pl-lo..--pl-hi (drawn in the figure);
- the model of eq. noise_model, sqrt(A_f / f + e_w^2), over the whole band
  (printed only, to check whether a white floor is resolved).

Writes graphics/noise_spectrum.png and prints the fits, the noise at the
modulation frequencies and the white floor expected from the theory section
(Johnson noise of R_s and shot noise of both drains).

Run from the repository root:
    .venv/bin/python thesis/tools/plot_noise_spectrum.py <noise_spectrum.csv>
"""

import argparse
import csv
import math
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import curve_fit

K_B = 1.380649e-23
Q_E = 1.602176634e-19
MAINS_HZ = 50.0
TEXT = "#333333"
MUTED = "#8a8a8a"
DATA = "#84b9f3"
FIT = "#1757ac"
FLOOR = "#f47230"
DEFAULT_OUT = Path(__file__).resolve().parents[1] / "graphics" / "noise_spectrum.png"


def load(path: Path) -> tuple[dict[str, str], np.ndarray, np.ndarray]:
    """Header values (first occurrence of each key) and the frequency / ASD
    columns of a noise_spectrum.csv."""
    meta: dict[str, str] = {}
    freq, asd = [], []
    in_data = False
    with open(path) as f:
        for row in csv.reader(f):
            if not row:
                continue
            if in_data:
                freq.append(float(row[0]))
                asd.append(float(row[2]))
            elif row[0] == "frequency_hz":
                in_data = True
            elif len(row) > 1 and row[1] != "":
                meta.setdefault(row[0], row[1])
    return meta, np.array(freq), np.array(asd)


def model(f, a_f, e_w):
    return np.sqrt(a_f / f + e_w**2)


def mains_mask(freq: np.ndarray, half_width: float) -> np.ndarray:
    """True for bins farther than half_width from every mains harmonic."""
    dist = np.abs(freq - MAINS_HZ * np.round(freq / MAINS_HZ))
    return dist > half_width


def despike(freq: np.ndarray, asd: np.ndarray, factor: float = 2.0):
    """Drop bins more than ``factor`` above the running median of 51 bins."""
    med = np.array(
        [np.median(asd[max(0, i - 25) : i + 26]) for i in range(asd.size)]
    )
    keep = asd < factor * med
    return freq[keep], asd[keep]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", type=Path)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--f-lo", type=float, default=1.0, help="plot band start")
    parser.add_argument("--f-hi", type=float, default=10e3, help="plot band end")
    parser.add_argument("--pl-lo", type=float, default=2.0, help="power-law start")
    parser.add_argument("--pl-hi", type=float, default=3000.0, help="power-law end")
    parser.add_argument(
        "--line-width",
        type=float,
        default=3.0,
        help="half width (Hz) left out around each mains harmonic",
    )
    parser.add_argument("--rs", type=float, default=330e3, help="R_s (ohm)")
    parser.add_argument("--temp", type=float, default=300.0, help="R_s temp (K)")
    parser.add_argument("--fref", type=float, nargs="*", default=[224.0, 518.0])
    args = parser.parse_args()

    meta, freq, asd_out = load(args.csv)
    gain = float(meta.get("amplifier_gain", 1))
    asd = asd_out / gain
    band = (freq >= args.f_lo) & (freq <= args.f_hi)
    clean = band & mains_mask(freq, args.line_width)
    f_fit, a_fit = despike(freq[clean], asd[clean])

    pl = (f_fit >= args.pl_lo) & (f_fit <= args.pl_hi)
    slope, icpt = np.polyfit(np.log10(f_fit[pl]), np.log10(a_fit[pl]), 1)
    alpha = -2 * slope

    p1, _ = curve_fit(
        lambda f, a_f, e_w: np.log(model(f, a_f, e_w)),
        f_fit,
        np.log(a_fit),
        p0=[a_fit[0] ** 2 * f_fit[0], a_fit[-1]],
        bounds=(0, np.inf),
    )
    a_f, e_w = p1

    i1 = float(meta.get("SCU1_measured_current_A", "nan"))
    i2 = float(meta.get("SCU2_measured_current_A", "nan"))
    per_drain = [
        math.sqrt(4 * K_B * args.temp * args.rs + 2 * Q_E * i * args.rs**2)
        for i in (i1, i2)
    ]
    floor = math.sqrt(sum(v**2 for v in per_drain))

    print(
        f"device {meta.get('gmos_id')}, pair {meta.get('selected_transistors')}, "
        f"gain {gain:g}, I_D {i1 * 1e6:.2f} / {i2 * 1e6:.2f} uA"
    )
    print(f"bins used: {f_fit.size} of {band.sum()}")
    print(
        f"power law {args.pl_lo:g}-{args.pl_hi:g} Hz: PSD ~ f^-{alpha:.2f}, "
        f"ASD at 1 Hz {10**icpt * 1e6:.1f} uV/rtHz"
    )
    print(
        f"eq. noise_model over {args.f_lo:g}-{args.f_hi:g} Hz: A_f = {a_f:.2e} V^2, "
        f"e_w = {e_w * 1e9:.0f} nV/rtHz, f_c = {a_f / e_w**2:.0f} Hz"
    )
    print(f"theory white floor (R_s + shot, both drains): {floor * 1e9:.0f} nV/rtHz")
    for lo, hi in [(9, 11), (95, 105), (950, 1050), (2900, 3100), (9000, 10000)]:
        s = (f_fit >= lo) & (f_fit <= hi)
        if s.any():
            print(f"  {lo}-{hi} Hz: median {np.median(a_fit[s]) * 1e9:.0f} nV/rtHz")
    for fr in args.fref:
        win = clean & (np.abs(freq - fr) <= 5)
        near = np.argmin(np.abs(freq - fr))
        dist = abs(fr - MAINS_HZ * round(fr / MAINS_HZ))
        print(
            f"f_ref {fr:g} Hz: median +-5 Hz {np.median(asd[win]) * 1e9:.0f} nV/rtHz, "
            f"bin {freq[near]:g} Hz = {asd[near] * 1e9:.0f}, "
            f"{dist:g} Hz from the nearest mains harmonic"
        )

    plt.rcParams.update(
        {
            "font.size": 9,
            "axes.edgecolor": MUTED,
            "axes.labelcolor": TEXT,
            "xtick.color": TEXT,
            "ytick.color": TEXT,
        }
    )
    fig, ax = plt.subplots(figsize=(7.2, 3.8), constrained_layout=True)
    ax.loglog(freq[band], asd[band] * 1e6, color=DATA, lw=0.6, label="measured")
    fp = np.logspace(np.log10(args.pl_lo), np.log10(args.pl_hi), 50)
    ax.loglog(
        fp,
        10 ** np.polyval([slope, icpt], np.log10(fp)) * 1e6,
        color=FIT,
        lw=2,
        label=f"power-law fit, PSD $\\propto f^{{-{alpha:.2f}}}$",
    )
    floor_label = (
        f"$R_s$ and shot noise, {floor * 1e6:.2f} $\\mu$V/$\\sqrt{{\\mathrm{{Hz}}}}$"
    )
    ax.axhline(floor * 1e6, color=FLOOR, lw=1.5, ls="--", label=floor_label)
    for fr in args.fref:
        ax.axvline(fr, color=MUTED, lw=1, ls=":")
        ax.annotate(
            f"{fr:g} Hz",
            (fr, 0.03),
            xycoords=("data", "axes fraction"),
            rotation=90,
            va="bottom",
            ha="right",
            fontsize=7,
            color=TEXT,
        )
    ax.set_xlim(args.f_lo, args.f_hi)
    ax.set_xlabel("Frequency (Hz)")
    ax.set_ylabel("Input-referred ASD ($\\mu$V/$\\sqrt{\\mathrm{Hz}}$)")
    ax.grid(color="#e6e6e6", lw=0.6, which="major")
    ax.legend(fontsize=7, frameon=False, loc="upper right")
    fig.savefig(args.out, dpi=300)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
