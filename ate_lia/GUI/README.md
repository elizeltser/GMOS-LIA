# Experiment GUI

A Tkinter front end to the experiment CLI (`../sources/main.py`): choose an
experiment, edit its TOML config in a form, choose the result name, run it,
watch the log and stop it safely. The requirements are in
[REQUIREMENTS.md](REQUIREMENTS.md).

The GUI never talks to an instrument. It runs the same command that
`run_experiment.sh` runs, in a separate process, from the repo root.

## Start

Prerequisite, once per machine: Tkinter for the Python of `.venv`
(Python 3.14):

```bash
sudo apt install python3.14-tk      # or python3-tk when 3.14 is the system default
pip install -e ".[gui]"             # tomlkit, from the repo root, in .venv
```

Then, from the repo root:

```bash
.venv/bin/python ate_lia/GUI/app.py
.venv/bin/python ate_lia/GUI/app.py --configs-dir configs_master   # another configs folder
```

`--configs-dir` (default `ate_lia/configs`) is the folder of the experiment TOML
files. In the GUI worktree, `configs_master` is a symlink to the master
checkout's configs: use it to read the real configs; save copies elsewhere.

## Use

1. **Experiment**: pick one in the list (instrument experiments first, then
   the analysis-only ones). Its default config opens: `<experiment>.toml` if it
   exists, else `<experiment>.example.toml`; the last file used for an
   experiment is remembered.
2. **Form**: one row per config field. `●` = the field is set in the file;
   `↺` removes it again (the dataclass default applies). Hover over a field
   name for its help text (the comment in the example file). Fields forced by
   the experiment name are read-only. Lists are comma-separated; sweep fields
   can be a list or a start/stop/num/scale sweep with a preview. Fields marked
   `*` are required.
3. **Config file**: *Save* writes only the changed fields and keeps the
   comments. Example files are never written: *Save as* proposes
   `ate_lia/configs/<experiment>.toml`.
4. **Save results as**: the result name. It sets `session_folder` (or
   `sweep_folder` for `lia_snap_sweep`) when the experiment has that field,
   otherwise it is passed as `--output-name`. That form row is read-only and
   is filled when the run starts. *Browse…* lists the names already used
   under `Results/<Setup>/`.
5. **Run**: validates the config with the CLI's own loader, saves it, asks you
   to confirm that nothing else uses the instruments, and starts the CLI.
   *Debug mode* in the log bar runs with `debug_device_io = true` (a copy of
   the config in the run record; the saved file is not changed).
6. **Stop** sends SIGINT, so the experiment's cleanup runs. After 30 s the GUI
   offers SIGTERM, after another 10 s SIGKILL (no cleanup: check the
   instruments by hand afterwards). Closing the window during a run stops the
   run first.
7. **Interactive runs** (`lia_gas_response_interactive`): *Mark event* and
   *Stop recording* send Enter and Esc to the process, which runs on a
   pseudo-terminal. In `lia_gas_frequency_sweep`, *Mark event* is the "continue"
   key at every prompt and *Stop recording* aborts the run.
8. **Export shell command…** shows and copies the command; *Append to
   run_experiment.sh* adds it as the one active block (backup
   `run_experiment.sh.bak` first).

Each run writes a record to `Results/_gui_runs/<YYYYMMDD_HHMMSS>_<experiment>/`:
`command.txt`, `config.toml` (copy of the config used), `output.log` and
`exit_status.json`. While a run is active, `.gui_run.lock` at the repo root
blocks a second run, also from another GUI window.

## Code

| Module | Toolkit | Contents |
|--------|---------|----------|
| `registry.py` | no | experiments from `main._EXPERIMENTS`; analysis-only and interactive lists; result folder field |
| `schema.py` | no | dataclass field → widget spec; text ↔ value conversion |
| `config_io.py` | no | tomlkit document editing, help texts, validation via `load_config` |
| `session.py` | no | form state, save rules, result name mapping, `prepare_run` |
| `runner.py` | no | process start/output/stop, PTY and line key modes, lock file, run record |
| `shell_export.py` | no | the command shared with the runner, `run_experiment.sh` blocks |
| `results.py`, `state.py`, `logbuffer.py` | no | result names and paths, remembered choices, log levels |
| `app.py`, `widgets/` | Tkinter | main window and panels |

Tests (no display, no instruments; the runner tests use the fake CLI
`tests/fake_cli.py`):

```bash
.venv/bin/pytest ate_lia/GUI/tests
.venv/bin/ruff check ate_lia/GUI
.venv/bin/pyright ate_lia/GUI
```

`tests/test_gui_app_tk.py` needs Tkinter and a display; it is skipped
otherwise.
