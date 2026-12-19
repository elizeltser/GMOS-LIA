"""Smoke test of the Tkinter window. Skipped without tkinter (python3.14-tk)
or without a display. Uses tmp_path for configs, repo root and state."""

import shutil
import tomllib
from pathlib import Path

import pytest

tk = pytest.importorskip("tkinter")

REPO = Path(__file__).resolve().parents[3]


@pytest.fixture
def root():
    try:
        r = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no display: {exc}")
    r.withdraw()
    yield r
    try:
        r.destroy()
    except tk.TclError:
        pass


def test_window_builds_and_saves(root, tmp_path):
    from ate_lia.GUI.app import App
    from ate_lia.GUI.state import GuiState

    configs = tmp_path / "configs"
    configs.mkdir()
    for p in (REPO / "ate_lia" / "configs").glob("*.toml"):
        shutil.copyfile(p, configs / p.name)
    app = App(
        root,
        configs_dir=configs,
        repo_root=tmp_path,
        state=GuiState(path=tmp_path / "state.json"),
    )
    root.update()
    app.select_experiment("noise_spectrum", ask=False)
    root.update()
    assert app.session is not None and app.session.info.name == "noise_spectrum"
    assert ("experiment", "f_min") in app.form.rows
    assert ("ate", "heater1") in app.form.rows
    assert app.output_panel.name.startswith("noise_spectrum_")

    row = app.form.rows[("experiment", "f_min")]
    row.var.set("20.0")  # type: ignore[attr-defined]
    assert row.state.overridden and app.dirty
    assert app._save_to(configs / "noise_spectrum.toml")
    data = tomllib.loads((configs / "noise_spectrum.toml").read_text())
    assert data["experiment"]["f_min"] == 20.0

    row.var.set("abc")  # type: ignore[attr-defined]
    assert app.form.collect()  # parse error shown, nothing saved

    for name in app.experiments:
        app.dirty = False
        app.select_experiment(name, ask=False)
        root.update()
