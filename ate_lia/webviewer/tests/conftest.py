"""Fixtures for the web viewer tests: a small fake Results/ + Plots/ tree that
reproduces the cases of the real data (cut-down copies of real CSV files)."""

from __future__ import annotations

import sys
from pathlib import Path

import importlib.util

import pytest

# Skip this folder (instead of failing collection) in a venv without the
# optional extra, e.g. master's .venv: pip install -e ".[web]" to run it.
_MISSING = [m for m in ('flask', 'pathspec') if importlib.util.find_spec(m) is None]
collect_ignore_glob = ["test_*.py"] if _MISSING else []

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Cut-down copies of real files (first lines only).
LIA_SNAP_CSV = """\
LIA,,,
frequency_Hz,100.0,,
phase_deg,-125.06710888,,
sensitivity,MV500,,
PSU[ch1],,,
voltage_V,2.729,,
current_compliance_A,0.101,,
SCU1[ch1],,,
voltage_V,2.01,,
time,X,Y,R
0.03213977813720703,0.00060030224267,-0.0018155651633,0.0019122342346
1.0622286796569824,0.0011694313725,-0.0018592310371,0.0021964313928
2.0374393463134766,0.0016335014952,-0.0018214281881,0.0024466156028
"""

NOISE_SPECTRUM_CSV = """\
config,,
gmos_id,unknown,
gas_bottle,,
v_scu1,3.1,
nperseg,,
window,hann,
amplifier_gain,100.0,
LIA,,
gate_voltage_V,0.95,
Scope,,
channel,3,
coupling,DC,
Clipping,,
clipped_fraction,3.3333333333333335e-07,
frequency_hz,psd_v2_per_hz,asd_v_per_sqrt_hz
0.0,9.162132135340017e-07,0.0009571902702879933
0.5000000000000001,6.230956773608073e-06,0.0024961884491376193
"""

MONITOR_CSV = """\
LIA,,,,
frequency_Hz,518.0,,,
reference_dc_V,0.88499999046,,,
PSU[ch3],,,,
voltage_V,2.8,,,
index,time_s,R_v,theta_deg,event
0,0.02196049690246582,0.20515060425,-0.007946203343699006,
1,1.0436749458312988,0.2051192373,-0.00760141527801261,gas on
"""

GAS_RESPONSE_CSV = """\
LIA,,,,,
frequency_Hz,518.0,,,,
time_constant,S1,,,,
PSU[ch1],,,,,
voltage_V,2.8,,,,
index,time,X,Y,R,event
0,0.024634122848510742,-0.12362929434,0.0051174839027,0.12373516709,
1,1.0289747714996338,-0.12364502996,0.0051167099737,0.12375086546,
"""

IV_CSV = """\
set_voltage,measured_voltage,measured_current
0.001,0.001,0.0
0.0010100116488466779,0.00101001165,0.0
"""

DIGEST_CSV = """\
freq,avg_X,avg_Y,avg_R
1510.0,0.31878248726316666,0.031753010908120834,0.32036022742554165
"""

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
TIMESERIES_ROWS = 5000


def _write(path: Path, data: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, bytes):
        path.write_bytes(data)
    else:
        path.write_text(data)


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    """Build the fake tree; returns the folder that holds Results/ and Plots/."""
    r = tmp_path / "Results"
    p = tmp_path / "Plots"
    lia = r / "LIAMeasurementSetup"
    _write(lia / "July2" / "100Hz.csv", LIA_SNAP_CSV)
    _write(lia / "July2" / "1510Hz.csv", LIA_SNAP_CSV)
    _write(lia / "July2" / "15Hz.csv", LIA_SNAP_CSV)
    _write(lia / "JUNE9" / "gas" / "1Hz.csv", LIA_SNAP_CSV)
    _write(lia / "JUNE9" / "nogas" / "3Hz.csv", LIA_SNAP_CSV)
    _write(lia / "gas_response_marked_run" / "gas_response.csv", GAS_RESPONSE_CSV)
    _write(lia / "deep" / "a" / "b" / "c" / "data.csv", IV_CSV)
    _write(lia / "op_point_matrix" / "matrix.csv", IV_CSV)  # hidden (W-FLT-4)
    _write(lia / "all_results.zip", b"PK\x05\x06" + b"\x00" * 18)  # hidden
    _write(lia / "only_zip" / "old.zip", b"PK\x05\x06" + b"\x00" * 18)
    _write(lia / "gas_snap.csv", LIA_SNAP_CSV)  # loose file under a setup
    _write(r / "IVSweep" / "iv_sweep_scu1.csv", IV_CSV)
    _write(r / "IVSweep" / "iv_sweep_scu1_lin.csv", IV_CSV)
    noise = r / "NoiseSpectrumSetup" / "noise_spectrum_run"
    _write(noise / "noise_spectrum.csv", NOISE_SPECTRUM_CSV)
    rows = "".join(f"{i * 1e-4},{i * 1e-6}\n" for i in range(TIMESERIES_ROWS))
    _write(noise / "timeseries.csv", "time_s,voltage_v\n" + rows)
    _write(noise / "run.log", "".join(f"line {i}\n" for i in range(100)))
    _write(noise / "config_used.toml", 'experiment = "noise_spectrum"\nf_max = 10000\n')
    ops = r / "OperatingPointSession"
    _write(ops / "20260919_143515" / "monitor_vgs_0.885_matched.csv", MONITOR_CSV)
    (ops / "20261219_004830").mkdir(parents=True)  # empty: hidden (W-FLT-5)
    _write(r / "OperatingPointSweep_too_high" / "run" / "x.csv", IV_CSV)  # hidden
    nested = r / "Nested" / "s1"
    _write(r / "Nested" / ".webviewignore", "*.csv\n!keep.csv\n")
    _write(nested / "keep.csv", IV_CSV)
    _write(nested / "drop.csv", IV_CSV)

    _write(p / "LIAMeasurementSetup" / "July2" / "1510Hz_timeseries.png", PNG)
    _write(p / "LIAMeasurementSetup" / "July2" / "1510Hz_digest.csv", DIGEST_CSV)
    _write(p / "NoiseSpectrumSetup" / "comparison" / "cmp.png", PNG)  # plots only
    _write(p / "IVSweep" / "iv_sweep_scu1_log.png", PNG)
    _write(p / "wide_vgs_idrain.png", PNG)  # loose top-level png: hidden
    (tmp_path / "outside.txt").write_text("secret")
    return tmp_path
