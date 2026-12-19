"""Unit tests of the web viewer modules (no HTTP)."""

from __future__ import annotations

import io
import os
import zipfile
from pathlib import Path

import pytest

from ate_lia.webviewer.archive import ZipItem, archive_name, stream_zip
from ate_lia.webviewer.catalog import Catalog, Entry, kind_of
from ate_lia.webviewer.csv_reader import read_head
from ate_lia.webviewer.ignore import DEFAULT_IGNORE_FILE, IgnoreRules
from ate_lia.webviewer.pairing import group_files, plot_counterparts
from ate_lia.webviewer.paths import Roots, clean_rel, split_virtual


def make_catalog(tree: Path, enabled: bool = True) -> Catalog:
    roots = Roots.create(tree / "Results", tree / "Plots")
    rules = IgnoreRules(roots, DEFAULT_IGNORE_FILE, enabled=enabled)
    return Catalog(roots, rules)


# -- paths -----------------------------------------------------------------------


def test_clean_rel() -> None:
    assert clean_rel("") == ""
    assert clean_rel("/a//b/./c/") == "a/b/c"
    assert clean_rel("a/../b") is None
    assert clean_rel("..") is None
    assert clean_rel("a\\b") is None


def test_split_virtual() -> None:
    assert split_virtual("Results/a/b.csv") == ("Results", "a/b.csv")
    assert split_virtual("Plots") == ("Plots", "")
    assert split_virtual("Other/a") is None
    assert split_virtual("Results/../x") is None


def test_resolve_stays_inside(tree: Path) -> None:
    roots = Roots.create(tree / "Results", tree / "Plots")
    assert (
        roots.resolve("Results", "IVSweep") == (tree / "Results" / "IVSweep").resolve()
    )
    assert roots.resolve("Results", "../outside.txt") is None
    assert roots.resolve("Nope", "x") is None
    os.symlink(tree / "outside.txt", tree / "Results" / "link.txt")
    assert roots.resolve("Results", "link.txt") is None


def test_symlinked_roots(tree: Path) -> None:
    os.symlink(tree / "Results", tree / "ResultsLink")
    roots = Roots.create(tree / "ResultsLink", tree / "Plots")
    assert roots.resolve("Results", "IVSweep/iv_sweep_scu1.csv") is not None


# -- hide rules ------------------------------------------------------------------


def test_default_rules(tree: Path) -> None:
    rules = make_catalog(tree).rules
    assert rules.is_hidden("Results", "LIAMeasurementSetup/all_results.zip", False)
    assert rules.is_hidden("Results", "LIAMeasurementSetup/only_zip/old.zip", False)
    assert rules.is_hidden("Plots", "wide_vgs_idrain.png", False)
    assert not rules.is_hidden("Plots", "IVSweep/iv_sweep_scu1_log.png", False)
    assert rules.is_hidden("Results", "LIAMeasurementSetup/op_point_matrix", True)
    # below a hidden folder, everything is hidden
    assert rules.is_hidden(
        "Results", "LIAMeasurementSetup/op_point_matrix/matrix.csv", False
    )
    assert rules.is_hidden("Results", "OperatingPointSweep_too_high", True)
    assert rules.is_hidden("Results", "OperatingPointSweep_too_high/run/x.csv", False)
    assert not rules.is_hidden("Results", "LIAMeasurementSetup/July2/100Hz.csv", False)


def test_nested_file_unhides(tree: Path) -> None:
    rules = make_catalog(tree).rules
    assert rules.is_hidden("Results", "Nested/s1/drop.csv", False)
    assert not rules.is_hidden("Results", "Nested/s1/keep.csv", False)
    assert rules.is_hidden("Results", "Nested/.webviewignore", False)


def test_root_file_overrides_default(tree: Path) -> None:
    (tree / "Results" / ".webviewignore").write_text("!all_results.zip\n")
    rules = make_catalog(tree).rules
    assert not rules.is_hidden("Results", "LIAMeasurementSetup/all_results.zip", False)
    assert rules.is_hidden("Results", "LIAMeasurementSetup/only_zip/old.zip", False)


def test_rules_hot_reload(tree: Path) -> None:
    cat = make_catalog(tree)
    rules = cat.rules
    target = "IVSweep/iv_sweep_scu1_lin.csv"
    assert not rules.is_hidden("Results", target, False)
    assert cat.has_visible("Results", "IVSweep")
    ignore = tree / "Results" / ".webviewignore"
    ignore.write_text("IVSweep/*.csv\n")
    rules.refresh()
    assert rules.is_hidden("Results", target, False)
    version = rules.version
    ignore.write_text("")
    os.utime(ignore, (1e9, 1e9))  # make sure the mtime changes
    rules.refresh()
    assert rules.version > version
    assert not rules.is_hidden("Results", target, False)


def test_disabled_rules(tree: Path) -> None:
    rules = make_catalog(tree, enabled=False).rules
    assert not rules.is_hidden("Results", "LIAMeasurementSetup/all_results.zip", False)


# -- catalog ---------------------------------------------------------------------


def test_kind_of() -> None:
    assert kind_of("a.CSV") == "csv"
    assert kind_of("a.png") == "image"
    assert kind_of("run.log") == "text"
    assert kind_of("x.zip") == "archive"
    assert kind_of("x.bin") == "other"


def test_empty_and_only_hidden_folders(tree: Path) -> None:
    cat = make_catalog(tree)
    names = {e.name for e in cat.list_dir("Results", "OperatingPointSession")}
    assert names == {"20260919_143515"}
    lia = {e.name for e in cat.list_dir("Results", "LIAMeasurementSetup")}
    assert "only_zip" not in lia
    assert "op_point_matrix" not in lia
    assert "all_results.zip" not in lia
    assert {"July2", "JUNE9", "deep", "gas_snap.csv"} <= lia
    top = {e.name for e in cat.list_dir("Results", "")}
    assert "OperatingPointSweep_too_high" not in top
    assert not cat.folder_visible("Results", "OperatingPointSession/20261219_004830")


def test_no_ignore_shows_everything(tree: Path) -> None:
    cat = make_catalog(tree, enabled=False)
    names = {e.name for e in cat.list_dir("Results", "OperatingPointSession")}
    assert "20261219_004830" in names
    lia = {e.name for e in cat.list_dir("Results", "LIAMeasurementSetup")}
    assert {"only_zip", "op_point_matrix", "all_results.zip"} <= lia


def test_merged_listing(tree: Path) -> None:
    cat = make_catalog(tree)
    listing = cat.listing("LIAMeasurementSetup/July2")
    assert listing is not None
    assert listing.sides == ["Results", "Plots"]
    names = sorted(f.vpath for f in listing.files)
    assert "Plots/LIAMeasurementSetup/July2/1510Hz_timeseries.png" in names
    assert "Results/LIAMeasurementSetup/July2/1510Hz.csv" in names
    plots_only = cat.listing("NoiseSpectrumSetup")
    assert plots_only is not None
    sides = {d.name: d.sides for d in plots_only.dirs}
    assert sides["comparison"] == ["Plots"]
    assert sides["noise_spectrum_run"] == ["Results"]
    assert cat.listing("OperatingPointSweep_too_high") is None
    assert cat.listing("does/not/exist") is None


def test_stats(tree: Path) -> None:
    cat = make_catalog(tree)
    stats = cat.stats("Results", "LIAMeasurementSetup", wait=True)
    assert stats is not None
    # hidden zips and op_point_matrix are not counted
    assert stats.files == 8
    merged = cat.merged_stats(
        "LIAMeasurementSetup/July2", ["Results", "Plots"], wait=True
    )
    assert merged is not None and merged.files == 5


def test_walk_files_skips_hidden(tree: Path) -> None:
    cat = make_catalog(tree)
    rels = {e.rel_path for e in cat.walk_files("Results", "Nested")}
    assert rels == {"Nested/s1/keep.csv"}


# -- pairing -----------------------------------------------------------------------


def _entry(name: str, root: str = "Results") -> Entry:
    return Entry(name, name, root, False, 1, 0.0, kind_of(name))


def test_group_files() -> None:
    files = [
        _entry("1510Hz.csv"),
        _entry("15Hz.csv"),
        _entry("1510Hz_digest.csv", "Plots"),
        _entry("1510Hz_timeseries.png", "Plots"),
        _entry("100Hz.csv"),
    ]
    groups = {g.stem: [f.name for f in g.files] for g in group_files(files)}
    assert groups["1510Hz"] == [
        "1510Hz.csv",
        "1510Hz_digest.csv",
        "1510Hz_timeseries.png",
    ]
    assert groups["15Hz"] == ["15Hz.csv"]
    assert [g.stem for g in group_files(files)] == ["15Hz", "100Hz", "1510Hz"]


def test_plot_counterparts() -> None:
    names = ["foo_timeseries.png", "foo.png", "foobar.png", "bar_x.png"]
    assert plot_counterparts("A/b/foo.csv", names) == ["foo_timeseries.png", "foo.png"]


# -- CSV head --------------------------------------------------------------------


def test_csv_lia_snap(tree: Path) -> None:
    head = read_head(tree / "Results/LIAMeasurementSetup/July2/100Hz.csv", 2)
    assert head.header_found
    assert head.header == ["time", "X", "Y", "R"]
    assert head.preamble["LIA"]["frequency_Hz"] == "100.0"
    assert head.preamble["LIA"]["sensitivity"] == "MV500"
    assert head.preamble["PSU[ch1]"] == {
        "voltage_V": "2.729",
        "current_compliance_A": "0.101",
    }
    assert len(head.rows) == 2 and head.more


def test_csv_noise_spectrum(tree: Path) -> None:
    path = tree / "Results/NoiseSpectrumSetup/noise_spectrum_run/noise_spectrum.csv"
    head = read_head(path, 10)
    assert head.header == ["frequency_hz", "psd_v2_per_hz", "asd_v_per_sqrt_hz"]
    cfg = head.preamble["config"]
    assert cfg["gas_bottle"] == "" and cfg["nperseg"] == "" and cfg["window"] == "hann"
    assert head.preamble["Clipping"]["clipped_fraction"].startswith("3.33")
    assert set(head.preamble) == {"config", "LIA", "Scope", "Clipping"}
    assert len(head.rows) == 2 and not head.more


def test_csv_monitor_and_gas_response(tree: Path) -> None:
    mon = read_head(
        tree
        / "Results/OperatingPointSession/20260919_143515/monitor_vgs_0.885_matched.csv"
    )
    assert mon.header == ["index", "time_s", "R_v", "theta_deg", "event"]
    assert mon.rows[1][-1] == "gas on"
    assert mon.rows[0][-1] == ""
    gas = read_head(
        tree / "Results/LIAMeasurementSetup/gas_response_marked_run/gas_response.csv"
    )
    assert gas.header[-1] == "event" and gas.preamble["LIA"]["time_constant"] == "S1"


def test_csv_iv_without_preamble(tree: Path) -> None:
    head = read_head(tree / "Results/IVSweep/iv_sweep_scu1.csv")
    assert head.preamble == {}
    assert head.header == ["set_voltage", "measured_voltage", "measured_current"]


def test_csv_large_file_head_only(tree: Path) -> None:
    head = read_head(
        tree / "Results/NoiseSpectrumSetup/noise_spectrum_run/timeseries.csv", 10
    )
    assert len(head.rows) == 10 and head.more


def test_csv_without_table(tmp_path: Path) -> None:
    f = tmp_path / "kv.csv"
    f.write_text("a,b\nc,d\n")
    head = read_head(f)
    assert not head.header_found
    assert head.preamble_raw == [["a", "b"], ["c", "d"]]


# -- zip -------------------------------------------------------------------------


def test_stream_zip_roundtrip(tree: Path) -> None:
    base = tree / "Results/NoiseSpectrumSetup/noise_spectrum_run"
    png = tree / "Plots/IVSweep/iv_sweep_scu1_log.png"
    items = [
        ZipItem(base / "timeseries.csv", "timeseries.csv"),
        ZipItem(base / "run.log", "sub/run.log"),
        ZipItem(png, "Plots/x.png"),
        ZipItem(base / "missing.csv", "missing.csv"),  # skipped
    ]
    chunks = list(stream_zip(items, chunk=4096))
    assert len(chunks) > 3  # streamed in pieces
    data = b"".join(chunks)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        assert zf.testzip() is None
        assert zf.namelist() == ["timeseries.csv", "sub/run.log", "Plots/x.png"]
        assert zf.read("sub/run.log") == (base / "run.log").read_bytes()
        info = {i.filename: i for i in zf.infolist()}
        assert info["timeseries.csv"].compress_type == zipfile.ZIP_DEFLATED
        assert info["Plots/x.png"].compress_type == zipfile.ZIP_STORED


def test_archive_name() -> None:
    from datetime import datetime

    assert (
        archive_name("July2", datetime(2026, 12, 19, 1, 2, 3))
        == "July2_20261219_010203.zip"
    )
    assert archive_name("a b", datetime(2026, 1, 1)).startswith("a_b_")


@pytest.mark.parametrize("rel", ["", "LIAMeasurementSetup"])
def test_has_visible_root_and_setup(tree: Path, rel: str) -> None:
    assert make_catalog(tree).has_visible("Results", rel)
