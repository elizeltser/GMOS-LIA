"""Thesis figures: noise spectrum of the differential readout and the choice of
the modulation frequency (Section res_noise).

Data of 2026-12-19 (new die, pair 1-4; heaters 2.5 V, gate 0.95 V, SR560
G = 100, DC coupled, filters bypassed), all under
Results/NoiseSpectrumSetup/:

- noise_long_lf_H2V5_Vg095_G100_2026-12-19/   six 200 s records at 2 kS/s,
  transistors on, and two with the gate at 0 V (control), 0.025-20 Hz;
- noise_spectrum_H2V5_Vg095_D3V1_G100_2026-12-19/   120 s at 50 kS/s, 20 Hz-2 kHz;
- noise_wide_on_H2V5_Vg095_G100_2026-12-19/   16 s at 500 kS/s, 2-6 kHz;
- noise_wide_gate0_control_fs032_G100_2026-12-19/   control, 16 s at 500 kS/s;
- transfer_scope_H2V5_Vg095_G100_2026-12-19/transfer.csv   response of the
  differential output to a 1 mV gate excitation, 37 Hz-90 kHz.

Every spectrum is the Welch ASD of the preamplifier output divided by its
gain, with the bins near the 50 Hz harmonics and the mains-locked comb at
7-8.6 kHz and 13-15.5 kHz left out, reduced to log-spaced medians. The
spectra are divided by the measured drain-node response |H(f)| (flat below
37 Hz), which refers them to the drain current before the pole. The model of
eq. noise_model, sqrt(A_f/f + e_w^2), is fitted to the corrected device-on
spectrum between 0.03 Hz and 6 kHz.

Writes graphics/noise_spectrum.png (spectrum) and graphics/noise_fref.png
(|H| and signal-to-noise ratio against f_ref) and prints every number quoted
in the text. Run from the repository root:
    .venv/bin/python thesis/tools/plot_noise_spectrum.py
"""

import csv
import glob
import math
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import curve_fit
from scipy.signal import welch

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "Results" / "NoiseSpectrumSetup"
GRAPHICS = Path(__file__).resolve().parents[1] / "graphics"
GAIN = 100.0
R_S = 330e3
I_D = (7.4e-6, 7.8e-6)
# Output resistance r_o = 1/(lambda I_D) of the active and the blind transistor
# at the operating point, from the 2026-12-19 I-V sweep (heaters 2.5 V, gate
# 0.95 V; lambda from the V_DD = 3.1 and 3.8 V points; Section res_iv).
R_O = (11.4e6, 5.1e6)
K_B, Q_E, T = 1.380649e-23, 1.602176634e-19, 300.0
F_REF = (224.0, 518.0)
ON, OFF, MODEL, TEXT, MUTED = "#257de0", "#f47230", "#00b894", "#333333", "#8a8a8a"
SPURS = ((7.0e3, 8.6e3), (13.0e3, 15.5e3))


def welch_asd(v, fs, nperseg):
    f, p = welch(v - v.mean(), fs=fs, window="hann", nperseg=nperseg,
                 noverlap=nperseg // 2, detrend="linear")
    return f, np.sqrt(p) / GAIN


def record_csv(path):
    """time_s, voltage_v of a CSV that starts with a settings preamble."""
    with open(path) as fh:
        n = next(i for i, line in enumerate(fh) if line.startswith("time_s,"))
    return np.loadtxt(path, delimiter=",", skiprows=n + 1).T


def long_records(tag):
    ps = []
    folder = RES / "noise_long_lf_H2V5_Vg095_G100_2026-12-19"
    for p in sorted(glob.glob(str(folder / f"{tag}_*.csv"))):
        t, v = record_csv(p)
        fs = 1 / np.median(np.diff(t))
        f, a = welch_asd(v, fs, int(100 * fs))
        ps.append(a**2)
    return f, np.sqrt(np.mean(ps, axis=0)), len(ps)


def scope_csv(session, fs, nperseg):
    v = np.loadtxt(RES / session / "timeseries.csv", delimiter=",", skiprows=1,
                   usecols=1)
    return welch_asd(v, fs, nperseg)


def clean(f, a):
    k = np.round(f / 50.0)
    m = (np.abs(f - 50.0 * k) > 4.0) | (k == 0)
    for lo, hi in SPURS:
        m &= ~((f > lo) & (f < hi))
    return f[m & (f > 0)], a[m & (f > 0)]


def binned(f, a, lo, hi, nb):
    f, a = clean(f, a)
    e = np.logspace(math.log10(lo), math.log10(hi), nb + 1)
    c, v = [], []
    for x0, x1 in zip(e[:-1], e[1:]):
        m = (f >= x0) & (f < x1)
        if m.sum() >= 2:
            c.append(math.sqrt(x0 * x1))
            v.append(np.median(a[m]))
    return np.array(c), np.array(v)


def local(f, a, fc, w=1.06):
    f, a = clean(f, a)
    m = (f >= fc / w) & (f < fc * w)
    return float(np.median(a[m]))


def main():
    # drain-node response
    path = RES / "transfer_scope_H2V5_Vg095_G100_2026-12-19" / "transfer.csv"
    rows = [r for r in csv.reader(open(path)) if r and not r[0].startswith("#")]
    d = np.array([[float(x) for x in r] for r in rows[1:]])
    f_t, h_t = d[:, 0], d[:, 1] / d[:4, 1].mean()

    def h(f):
        return np.interp(np.log(np.clip(f, f_t[0], f_t[-1])), np.log(f_t), h_t)

    sel = (f_t >= 4e3) & (f_t <= 32e3)
    (f_p,), _ = curve_fit(lambda f, fp: 1 / np.sqrt(1 + (f / fp) ** 2),
                          f_t[sel], h_t[sel], p0=[5e3])
    c_d = 1 / (2 * math.pi * R_S * f_p)
    hi = f_t > 2e3
    f_3db = float(np.interp(-0.70710678, -h_t[hi], f_t[hi]))
    print(f"|H|: max {h_t.max():.3f} at {f_t[h_t.argmax()]:.0f} Hz; -3 dB at "
          f"{f_3db:.0f} Hz; single-pole fit (4-32 kHz) f_p = {f_p:.0f} Hz -> "
          f"C = {c_d * 1e12:.0f} pF with R_s = 330 kOhm")
    for f, v in zip(f_t, h_t):
        print(f"  |H({f:.0f} Hz)| = {v:.3f}")

    # spectra
    f_l, a_l, n_on = long_records("on")
    f_lo, a_lo, n_off = long_records("off")
    f_m, a_m = scope_csv("noise_spectrum_H2V5_Vg095_D3V1_G100_2026-12-19", 5e4, 2**16)
    f_w, a_w = scope_csv("noise_wide_on_H2V5_Vg095_G100_2026-12-19", 5e5, 2**17)
    f_wo, a_wo = scope_csv("noise_wide_gate0_control_fs032_G100_2026-12-19", 5e5, 2**17)
    print(f"long records: {n_on} on, {n_off} control; resolution {f_l[1]:.3f} Hz")

    segs = [binned(f_l, a_l, 0.025, 20, 24), binned(f_m, a_m, 20, 2e3, 14),
            binned(f_w, a_w, 2e3, 6e3, 4)]
    c_on = np.concatenate([s[0] for s in segs])
    v_on = np.concatenate([s[1] for s in segs]) / h(c_on)
    c1, v1 = binned(f_lo, a_lo, 0.025, 20, 24)
    c2, v2 = binned(f_wo, a_wo, 20, 6e3, 18)
    keep = (c2 < 35) | (c2 > 70)  # 3.8 Hz bins next to the 50 Hz line
    c_off = np.concatenate([c1, c2[keep]])
    v_off = np.concatenate([v1, v2[keep]]) / h(c_off)

    def log_model(f, la, ew):
        return 0.5 * np.log(10**la / f + ew**2)

    m = (c_on >= 0.03) & (c_on <= 6e3)
    (la, e_w), _ = curve_fit(log_model, c_on[m], np.log(v_on[m]), p0=[-9.5, 8e-7])
    a_f = 10**la
    f_c = a_f / e_w**2
    res = np.log(v_on[m]) - log_model(c_on[m], la, e_w)
    print(f"fit eq. noise_model (0.03 Hz-6 kHz): A_f = {a_f:.3g} V^2, "
          f"sqrt(A_f) = {math.sqrt(a_f) * 1e6:.1f} uV, e_w = {e_w * 1e9:.0f} nV/rtHz, "
          f"f_c = {f_c:.0f} Hz, rms log residual {res.std():.3f}")
    for lo, hi_ in ((0.03, 0.3), (0.3, 3), (3, 30), (30, 300), (300, 3e3)):
        mm = (c_on >= lo) & (c_on < hi_)
        k = np.polyfit(np.log10(c_on[mm]), np.log10(v_on[mm]), 1)[0]
        print(f"PSD exponent {lo:g}-{hi_:g} Hz: {2 * k:.2f}")
    # eq. white_floor: noise currents 2qI_D (channel) and 4kT/R_s (load) into
    # R_s || r_o at each drain; the two drains add in power.
    z = [R_S * r / (R_S + r) for r in R_O]
    shot = [2 * Q_E * i * zz**2 for i, zz in zip(I_D, z)]
    johnson = [4 * K_B * T / R_S * zz**2 for zz in z]
    floor = math.sqrt(sum(shot) + sum(johnson))
    floor_inf = math.sqrt(sum(2 * Q_E * i * R_S**2 + 4 * K_B * T * R_S for i in I_D))
    print(f"R_s || r_o = {z[0] / 1e3:.0f} / {z[1] / 1e3:.0f} kOhm")
    print(f"expected white floor (eq. white_floor, both drains): {floor * 1e9:.0f} "
          f"nV/rtHz (r_o -> inf: {floor_inf * 1e9:.0f}); channel noise "
          f"{sum(shot) / floor**2:.1%} of it; Johnson of R_s alone "
          f"{math.sqrt(sum(johnson)) * 1e9:.0f} nV/rtHz")
    print(f"I_D R_s / (2 V_T) = {I_D[0] * R_S / (2 * K_B * T / Q_E):.0f} / "
          f"{I_D[1] * R_S / (2 * K_B * T / Q_E):.0f}")
    print(f"e_w / floor = {e_w / floor:.2f}; excess in quadrature "
          f"{math.sqrt(e_w**2 - floor**2) * 1e9:.0f} nV/rtHz = "
          f"{1 - floor**2 / e_w**2:.0%} of the white noise power")
    for fc in (0.03, 0.1, 1.0, 10.0):
        print(f"device on at {fc:g} Hz: {local(f_l, a_l, fc, 1.3) * 1e6:.1f} uV/rtHz; "
              f"control {local(f_lo, a_lo, fc, 1.3) * 1e6:.1f}")
    for fc in (0.1, 1.0, 10.0, 300.0, 1e3, 3e3, 5e3):
        on = np.interp(np.log(fc), np.log(c_on), v_on)
        off = np.interp(np.log(fc), np.log(c_off), v_off)
        print(f"control/on at {fc:g} Hz: {off / on:.2f}  (on {on * 1e9:.0f}, "
              f"control {off * 1e9:.0f} nV/rtHz, corrected)")

    # signal-to-noise ratio against f_ref: |H| / measured noise (both at the output)
    f_snr = np.array([224, 518, 1033, 1500, 2117, 3000, 4133, 5000, 6117, 11117,
                      16117, 23117, 32117], float)
    noise = np.array([local(f_m, a_m, f) if f < 2e3 else local(f_w, a_w, f)
                      for f in f_snr])
    snr = h(f_snr) / noise
    snr /= snr[0]
    for f, n_, s in zip(f_snr, noise, snr):
        print(f"f_ref {f:7.0f} Hz: |H| {h(f):.2f}, measured noise {n_ * 1e9:5.0f} "
              f"nV/rtHz, SNR / SNR(224 Hz) {s:.2f}")

    plt.rcParams.update({"font.size": 9, "axes.edgecolor": MUTED,
                         "axes.labelcolor": TEXT, "xtick.color": TEXT,
                         "ytick.color": TEXT})

    # figure 1: spectrum
    fig, ax = plt.subplots(figsize=(6.3, 3.9), dpi=200)
    raw = (f_l > 0.02) & (f_l < 20)
    ax.loglog(f_l[raw], a_l[raw] * 1e6, color=ON, alpha=0.15, lw=0.5)
    raw = (f_m >= 20) & (f_m < 2e3)
    ax.loglog(f_m[raw], a_m[raw] / h(f_m[raw]) * 1e6, color=ON, alpha=0.15, lw=0.5)
    ax.loglog(c_on, v_on * 1e6, "o-", color=ON, lw=1.8, ms=3, label="Transistors on")
    ax.loglog(c_off, v_off * 1e6, "o-", color=OFF, lw=1.4, ms=2.5,
              label="Gate at 0 V (control)")
    ff = np.logspace(-2, math.log10(6e3), 200)
    ax.loglog(ff, np.sqrt(a_f / ff + e_w**2) * 1e6, "--", color=MODEL, lw=1.4,
              label=rf"Flicker + white fit, $f_c$ = {f_c / 1e3:.1f} kHz")
    ax.axhline(floor * 1e6, color=MUTED, ls=":", lw=1)
    ax.text(0.012, floor * 1e6 * 1.12, "expected white floor", color=TEXT, fontsize=7.5)
    for fr in F_REF:
        ax.axvline(fr, color=MUTED, ls=":", lw=0.8)
    ax.text(F_REF[0] / 1.1, 0.25, "224 Hz", rotation=90, ha="right", va="bottom",
            fontsize=7, color=TEXT)
    ax.text(F_REF[1] * 1.1, 0.25, "518 Hz", rotation=90, ha="left", va="bottom",
            fontsize=7, color=TEXT)
    ax.set_xlim(0.01, 6e3)
    ax.set_ylim(0.2, 1000)
    ax.set_xlabel("Frequency (Hz)")
    ax.set_ylabel(r"Input-referred ASD ($\mu$V/$\sqrt{\mathrm{Hz}}$)")
    ax.grid(True, which="major", color="#e3e3e3", lw=0.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(frameon=False, fontsize=7.5, loc="upper right", bbox_to_anchor=(1.0, 1.0))
    fig.tight_layout()
    fig.savefig(GRAPHICS / "noise_spectrum.png")

    # figure 2: response and SNR
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.3, 2.9), dpi=200)
    a1.semilogx(f_t, h_t, "o-", color=ON, lw=1.6, ms=3.5, label="Measured")
    ff = np.logspace(1, 5, 200)
    a1.semilogx(ff, 1 / np.sqrt(1 + (ff / f_p) ** 2), "--", color=MUTED, lw=1,
                label=f"Single pole, {f_p / 1e3:.1f} kHz")
    a1.set_xlabel("Frequency (Hz)")
    a1.set_ylabel("$|H(f)|$")
    a1.set_ylim(0, 1.15)
    a1.set_title("(a)", fontsize=9, loc="left")
    a1.legend(frameon=False, fontsize=7, loc="lower left")
    a2.semilogx(f_snr, snr, "o-", color=MODEL, lw=1.6, ms=3.5)
    lo, hi_ = SPURS[0]
    a2.axvspan(lo, hi_, color=OFF, alpha=0.15, lw=0)
    a2.set_xlabel(r"$f_{\mathrm{ref}}$ (Hz)")
    a2.set_ylabel("SNR relative to 224 Hz")
    a2.set_ylim(0, 3)
    a2.set_title("(b)", fontsize=9, loc="left")
    for ax in (a1, a2):
        ax.grid(True, which="major", color="#e3e3e3", lw=0.6)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(GRAPHICS / "noise_fref.png")
    print("wrote", GRAPHICS / "noise_spectrum.png", "and", GRAPHICS / "noise_fref.png")


if __name__ == "__main__":
    main()
