"""HTTP tests of the web viewer (Flask test client on the fake tree)."""

from __future__ import annotations

import io
import os
import re
import time
import zipfile
from pathlib import Path

import pytest
from flask.testing import FlaskClient

from ate_lia.webviewer.server import ViewerConfig, create_app, parse_args


def make_client(tree: Path, login: bool = True, **kw) -> FlaskClient:
    cfg = ViewerConfig(results=str(tree / "Results"), plots=str(tree / "Plots"), **kw)
    app = create_app(cfg)
    app.config["TESTING"] = True
    client = app.test_client()
    if login:
        resp = client.post("/login", data={"password": cfg.password})
        assert resp.status_code == 302
    return client


@pytest.fixture
def client(tree: Path) -> FlaskClient:
    return make_client(tree)


def text(resp) -> str:
    return resp.get_data(as_text=True)


# -- login (W-CFG-4, §5.8) -------------------------------------------------------


def test_login_required(tree: Path) -> None:
    c = make_client(tree, login=False)
    for url in (
        "/",
        "/browse/IVSweep",
        "/raw/Results/IVSweep/iv_sweep_scu1.csv",
        "/zip/IVSweep",
    ):
        resp = c.get(url)
        assert resp.status_code == 302
        assert resp.location.startswith("/login")
    assert c.get("/api/stats?p=IVSweep").status_code == 401
    assert c.get("/login").status_code == 200
    assert c.get("/static/style.css").status_code == 200


def test_wrong_and_right_password(tree: Path) -> None:
    c = make_client(tree, login=False, password="secret")
    resp = c.post("/login", data={"password": "gmos"})
    assert resp.status_code == 200 and "Wrong password" in text(resp)
    resp = c.post("/login", data={"password": "secret", "next": "/browse/IVSweep"})
    assert resp.status_code == 302 and resp.location == "/browse/IVSweep"
    assert c.get("/browse/IVSweep").status_code == 200
    c.get("/logout")
    assert c.get("/").status_code == 302


def test_login_next_is_local_only(tree: Path) -> None:
    c = make_client(tree, login=False)
    resp = c.post("/login", data={"password": "gmos", "next": "//evil.example/x"})
    assert resp.location == "/"
    resp = c.post("/login", data={"password": "gmos", "next": "http://evil.example/"})
    assert resp.location == "/"


def test_cookie_is_signed_per_app(tree: Path) -> None:
    c1 = make_client(tree)
    cookie = c1.get_cookie("gmos_webview")
    assert cookie is not None
    c2 = make_client(tree, login=False)  # a "restarted" server: new secret key
    c2.set_cookie("gmos_webview", cookie.value)
    assert c2.get("/").status_code == 302


# -- browsing (W-BRW) ------------------------------------------------------------


def test_start_page(client: FlaskClient) -> None:
    html = text(client.get("/"))
    for name in (
        "LIAMeasurementSetup",
        "IVSweep",
        "NoiseSpectrumSetup",
        "OperatingPointSession",
    ):
        assert name in html
    assert "OperatingPointSweep_too_high" not in html
    assert "wide_vgs_idrain" not in html


def test_setup_page_sessions_and_loose(client: FlaskClient) -> None:
    html = text(client.get("/browse/LIAMeasurementSetup"))
    assert "July2" in html and "JUNE9" in html and "(loose files)" in html
    assert "op_point_matrix" not in html and "only_zip" not in html
    assert "all_results.zip" not in html
    html = text(client.get("/browse/OperatingPointSession"))
    assert "20260919_143515" in html and "20261219_004830" not in html
    html = text(client.get("/browse/NoiseSpectrumSetup"))
    assert "Plots only" in html and "comparison" in html


def test_loose_files_page(client: FlaskClient) -> None:
    html = text(client.get("/loose/IVSweep"))
    assert "iv_sweep_scu1.csv" in html and "iv_sweep_scu1_lin.csv" in html
    assert "iv_sweep_scu1_log.png" in html  # paired plot from Plots/IVSweep
    assert client.get("/loose/NoiseSpectrumSetup").status_code == 404


def test_session_page_groups_and_gallery(client: FlaskClient) -> None:
    html = text(client.get("/browse/LIAMeasurementSetup/July2"))
    assert 'class="gallery"' in html
    assert "/raw/Plots/LIAMeasurementSetup/July2/1510Hz_timeseries.png" in html
    assert re.search(r"1510Hz\s*<span class=\"muted\">\(3 files\)", html)
    assert 'value="Results/LIAMeasurementSetup/July2/15Hz.csv"' in html


def test_sub_folders_fold_open(client: FlaskClient) -> None:
    html = text(client.get("/browse/LIAMeasurementSetup/JUNE9"))
    assert 'data-src="/fragment/LIAMeasurementSetup/JUNE9/gas"' in html
    frag = text(client.get("/fragment/LIAMeasurementSetup/JUNE9/gas"))
    assert "1Hz.csv" in frag and "<html" not in frag
    deep = text(client.get("/browse/LIAMeasurementSetup/deep/a/b/c"))
    assert "data.csv" in deep


def test_config_used_shown(client: FlaskClient) -> None:
    html = text(client.get("/browse/NoiseSpectrumSetup/noise_spectrum_run"))
    assert "Configuration used" in html and "f_max = 10000" in html


def test_plots_root_pages(client: FlaskClient) -> None:
    html = text(client.get("/plots/"))
    assert "LIAMeasurementSetup" in html and "wide_vgs_idrain" not in html
    html = text(client.get("/plots/NoiseSpectrumSetup/comparison"))
    assert "cmp.png" in html


def test_hidden_folders_404(client: FlaskClient) -> None:
    assert client.get("/browse/OperatingPointSweep_too_high").status_code == 404
    assert client.get("/browse/LIAMeasurementSetup/op_point_matrix").status_code == 404
    assert (
        client.get("/browse/OperatingPointSession/20261219_004830").status_code == 404
    )
    assert client.get("/zip/OperatingPointSweep_too_high").status_code == 404


def test_no_ignore_option(tree: Path) -> None:
    c = make_client(tree, no_ignore=True)
    html = text(c.get("/browse/LIAMeasurementSetup"))
    assert "op_point_matrix" in html and "only_zip" in html
    assert c.get("/raw/Results/LIAMeasurementSetup/all_results.zip").status_code == 200
    assert "20261219_004830" in text(c.get("/browse/OperatingPointSession"))


def test_ignore_file_option(tree: Path) -> None:
    custom = tree / "custom.webviewignore"
    custom.write_text("Results/IVSweep/\n")
    c = make_client(tree, ignore_file=str(custom))
    assert c.get("/raw/Results/IVSweep/iv_sweep_scu1.csv").status_code == 404
    # Plots/IVSweep is still there, so the setup is listed as "plots only"
    html = text(c.get("/"))
    assert "Plots only" in html and "IVSweep" in html
    # the default rules are replaced, not added to
    assert c.get("/raw/Results/LIAMeasurementSetup/all_results.zip").status_code == 200


def test_hot_reload_of_rules(client: FlaskClient, tree: Path) -> None:
    assert "DwellAnalysis" not in text(client.get("/"))
    url = "/raw/Results/IVSweep/iv_sweep_scu1.csv"
    assert client.get(url).status_code == 200
    (tree / "Results" / ".webviewignore").write_text("IVSweep/iv_sweep_scu1.csv\n")
    assert client.get(url).status_code == 404


# -- viewing (W-VIEW) ------------------------------------------------------------


def test_csv_preview_head_only(client: FlaskClient) -> None:
    html = text(
        client.get("/view/Results/NoiseSpectrumSetup/noise_spectrum_run/timeseries.csv")
    )
    assert html.count("<tr>") == 1 + 10  # header + 10 rows (default --preview-rows)
    assert "download the file for the rest" in html
    html = text(client.get("/view/Results/LIAMeasurementSetup/July2/100Hz.csv"))
    assert "frequency_Hz" in html and "PSU[ch1]" in html


def test_preview_rows_option(tree: Path) -> None:
    c = make_client(tree, preview_rows=3)
    html = text(
        c.get("/view/Results/NoiseSpectrumSetup/noise_spectrum_run/timeseries.csv")
    )
    assert html.count("<tr>") == 1 + 3


def test_text_and_image_views(client: FlaskClient) -> None:
    html = text(
        client.get("/view/Results/NoiseSpectrumSetup/noise_spectrum_run/run.log")
    )
    assert "line 99" in html
    html = text(client.get("/view/Plots/IVSweep/iv_sweep_scu1_log.png"))
    assert '<img class="full"' in html


def test_large_text_shows_tail(client: FlaskClient, tree: Path) -> None:
    big = tree / "Results/NoiseSpectrumSetup/noise_spectrum_run/big.log"
    big.write_text("".join(f"row {i:07d}\n" for i in range(40000)))
    html = text(
        client.get("/view/Results/NoiseSpectrumSetup/noise_spectrum_run/big.log")
    )
    assert "row 0039999" in html and "row 0000000" not in html
    assert "Large file" in html


# -- downloads (W-DL) and path safety (§5.6) ---------------------------------------


def test_raw_download(client: FlaskClient, tree: Path) -> None:
    resp = client.get("/raw/Results/IVSweep/iv_sweep_scu1.csv?download=1")
    assert resp.status_code == 200
    assert resp.data == (tree / "Results/IVSweep/iv_sweep_scu1.csv").read_bytes()
    assert "attachment" in resp.headers["Content-Disposition"]
    inline = client.get("/raw/Plots/IVSweep/iv_sweep_scu1_log.png")
    assert "attachment" not in inline.headers.get("Content-Disposition", "")


@pytest.mark.parametrize(
    "url",
    [
        "/raw/Results/LIAMeasurementSetup/all_results.zip",
        "/raw/Results/LIAMeasurementSetup/op_point_matrix/matrix.csv",
        "/raw/Results/OperatingPointSweep_too_high/run/x.csv",
        "/raw/Plots/wide_vgs_idrain.png",
        "/raw/Results/Nested/s1/drop.csv",
        "/raw/Results/Nested/.webviewignore",
        "/view/Results/LIAMeasurementSetup/all_results.zip",
    ],
)
def test_hidden_files_404(client: FlaskClient, url: str) -> None:
    assert client.get(url).status_code == 404


def test_nested_unhidden_file_served(client: FlaskClient) -> None:
    assert client.get("/raw/Results/Nested/s1/keep.csv").status_code == 200


@pytest.mark.parametrize(
    "url",
    [
        "/raw/Results/../outside.txt",
        "/raw/Results/%2e%2e/outside.txt",
        "/raw/Results/..%2Foutside.txt",
        "/raw/Other/outside.txt",
        "/view/Results/../outside.txt",
        "/browse/../",
        "/browse/..%2F..",
        "/zip/..%2F..",
        "/raw/Results/IVSweep",  # a folder is not a file
    ],
)
def test_path_traversal_404(client: FlaskClient, url: str) -> None:
    assert client.get(url).status_code == 404


def test_symlink_out_of_root_404(client: FlaskClient, tree: Path) -> None:
    os.symlink(tree / "outside.txt", tree / "Results/IVSweep/escape.csv")
    assert client.get("/raw/Results/IVSweep/escape.csv").status_code == 404
    assert "escape.csv" not in text(client.get("/loose/IVSweep"))


def _zip_names(data: bytes) -> list[str]:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        assert zf.testzip() is None
        return sorted(zf.namelist())


def test_zip_folder(client: FlaskClient) -> None:
    confirm = text(client.get("/zip/LIAMeasurementSetup/July2"))
    assert "5 files" in confirm and "go=1" in confirm
    resp = client.get("/zip/LIAMeasurementSetup/July2?go=1")
    assert resp.status_code == 200 and resp.mimetype == "application/zip"
    assert re.search(
        r'filename="July2_\d{8}_\d{6}\.zip"', resp.headers["Content-Disposition"]
    )
    assert _zip_names(resp.data) == [
        "100Hz.csv",
        "1510Hz.csv",
        "15Hz.csv",
        "Plots/1510Hz_digest.csv",
        "Plots/1510Hz_timeseries.png",
    ]


def test_zip_setup_excludes_hidden(client: FlaskClient) -> None:
    names = _zip_names(client.get("/zip/LIAMeasurementSetup?go=1").data)
    assert "JUNE9/gas/1Hz.csv" in names and "deep/a/b/c/data.csv" in names
    assert not any("zip" in n or "op_point_matrix" in n for n in names)
    assert "Plots/July2/1510Hz_timeseries.png" in names


def test_zip_loose_and_plots_root(client: FlaskClient) -> None:
    names = _zip_names(client.get("/zip/IVSweep?loose=1&go=1").data)
    assert names == [
        "Plots/iv_sweep_scu1_log.png",
        "iv_sweep_scu1.csv",
        "iv_sweep_scu1_lin.csv",
    ]
    names = _zip_names(client.get("/zip/NoiseSpectrumSetup?root=plots&go=1").data)
    assert names == ["comparison/cmp.png"]


def test_zip_selection(client: FlaskClient) -> None:
    resp = client.post(
        "/zip",
        data={
            "base": "LIAMeasurementSetup",
            "path": [
                "Results/LIAMeasurementSetup/July2/100Hz.csv",
                "Plots/LIAMeasurementSetup/July2/1510Hz_timeseries.png",
                "Results/LIAMeasurementSetup/all_results.zip",  # hidden: skipped
                "Results/../outside.txt",  # unsafe: skipped
                "Results/LIAMeasurementSetup/July2/100Hz.csv",  # duplicate
            ],
        },
    )
    assert resp.status_code == 200
    assert _zip_names(resp.data) == [
        "July2/100Hz.csv",
        "Plots/July2/1510Hz_timeseries.png",
    ]
    assert "LIAMeasurementSetup_selection_" in resp.headers["Content-Disposition"]
    empty = client.post(
        "/zip",
        data={"base": "", "path": ["Results/LIAMeasurementSetup/all_results.zip"]},
    )
    assert empty.status_code == 400


def test_api_stats(client: FlaskClient) -> None:
    data: dict = {}
    for _ in range(50):
        data = (
            client.get(
                "/api/stats?p=LIAMeasurementSetup/July2&p=OperatingPointSweep_too_high"
            ).json
            or {}
        )
        if data.get("LIAMeasurementSetup/July2"):
            break
        time.sleep(0.05)
    assert data["LIAMeasurementSetup/July2"]["files"] == 5
    assert data["OperatingPointSweep_too_high"] is None


# -- command line (W-CFG-1/3/4) --------------------------------------------------


def test_parse_args_defaults_and_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("GMOS_RESULTS", "GMOS_PLOTS", "GMOS_WEBVIEW_PASSWORD"):
        monkeypatch.delenv(var, raising=False)
    a = parse_args([])
    assert (a.results, a.plots, a.host, a.port, a.password, a.preview_rows) == (
        "Results",
        "Plots",
        "0.0.0.0",
        8050,
        "gmos",
        10,
    )
    monkeypatch.setenv("GMOS_RESULTS", "/data/R")
    monkeypatch.setenv("GMOS_PLOTS", "/data/P")
    monkeypatch.setenv("GMOS_WEBVIEW_PASSWORD", "pw")
    a = parse_args([])
    assert (a.results, a.plots, a.password) == ("/data/R", "/data/P", "pw")
    a = parse_args(
        ["--results", "X", "--password", "cli", "--no-ignore", "--port", "9000"]
    )
    assert (a.results, a.password, a.no_ignore, a.port) == ("X", "cli", True, 9000)
