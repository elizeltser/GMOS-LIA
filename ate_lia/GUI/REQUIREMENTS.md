# Experiment GUI — requirements

Status: approved for coding, 2026-12-19. Branch: `experiment-gui` (worktree
`../GMOS-LIA-gui`). Paths in this file are relative to this file.

## 1. Purpose and scope

A desktop GUI that replaces the current workflow of editing `.toml` files by hand
and switching blocks in `run_experiment.sh`. The user can:

1. choose an experiment,
2. edit its configuration fields in a form,
3. choose the name (and sub-folder) under which the results are saved,
4. save the configuration and run the experiment,
5. watch the run's status and, when wanted, its full log output (debug view),
6. stop a run safely,
7. export the current choice as a shell command (a `run_experiment.sh` block).

**Out of scope:** new measurement logic; direct instrument control outside an
experiment (the MCP server and the REPL already do that); reviewing old results
(that is the web viewer, [../webviewer/REQUIREMENTS.md](../webviewer/REQUIREMENTS.md)).

**Main rule:** the GUI is a front end to the existing CLI
(`../sources/main.py`). It runs experiments the same way `run_experiment.sh`
does, in a separate process, so a GUI bug cannot change how a measurement
behaves, and a measurement run from the GUI gives the same result as one run
from the shell.

## 2. Context: what exists today

| Item | Where | Facts that matter to the GUI |
|------|-------|------------------------------|
| CLI | `../sources/main.py` | `--experiment <name> --config <toml> [--output-name <stem>]`. The experiment list is `_EXPERIMENTS`: name → (setup class, config dataclass, constructor kwargs, forced field overrides). |
| Config classes | `../sources/config.py` | One dataclass per experiment, plus `ATEConfig` (table `[ate]`). Defaults are the dataclass defaults; a TOML only needs the fields it overrides. |
| TOML loading | `config.py::load_config`, `_dataclass_from_table` | Tables `[ate]` and `[experiment]`. Unknown keys raise `TypeError`. Enums are given by member name (`sensitivity = "MV500"`). Fields in `_SWEEP_FIELDS` accept a list or a `Sweep` sub-table (`start/stop/num/scale`). Fields in `_NESTED_DATACLASS_FIELDS` (`heater1`, `heater3`) accept a sub-table. |
| Example configs | `../configs/*.example.toml`, plus working copies (`lia_snap_sweep.toml`, …) | Contain long explanatory comments for each field. These are the best help text available. |
| Run script | `run_experiment.sh` at the repo root (git-ignored, one per machine) | Sets `PYVISA_LIBRARY=@py`, uses `.venv/bin/python`, runs from the repo root. Some blocks run scripts outside the registry (`../sources/transistor_characterization.py` with its own argparse options) and chain several experiments (`lia_snap_sweep` → `lia_digest_sweep` → `lia_drift_evolution`). |
| Output location | `setups/setup_base.py` | `results_dir = Results/<SetupClass>` relative to the **working directory**. The name comes from `--output-name` (file stem) and, in most configs, from the field `session_folder` (sub-folder). Plots go to `Plots/...`. There is **no option today to save results to an arbitrary folder.** |
| Logging | `main.py` | `logging` at INFO to stderr (`HH:MM:SS [LEVEL] name: msg`). `ATEConfig.debug_device_io = true` logs every SCPI write and query. |
| Interactive run | `setups/lia_setup.py` (`lia_gas_response_interactive`) | Reads single keys from **stdin in terminal cbreak mode** (`termios`/`tty`): Enter = mark, Esc = stop. Needs a real terminal (TTY) on stdin; a plain pipe fails in `termios.tcgetattr`. |
| Safe shutdown | `SetupBase.setup_ate` (`try/finally`), `ATEBase.__exit__` | Cleanup runs when the process gets `KeyboardInterrupt` (SIGINT). A SIGKILL skips it and can leave instruments energized. |
| Safety bounds | `../sources/mcp_server/bounds.py` | Hard limits for the MCP server. The CLI experiments do not apply them today. |

## 3. Module hierarchy

```
ate_lia/GUI/
├── REQUIREMENTS.md       this file
├── README.md             how to start it (written with the code)
├── app.py                entry point: main window, wiring of the panels
├── registry.py           experiment list and config metadata, from main.py/config.py (§5.1)
├── schema.py             dataclass field → widget description (§5.2)
├── config_io.py          read / merge / write TOML, keeps comments (§5.3)
├── runner.py             starts, watches and stops the CLI process (§5.5)
├── shell_export.py       builds the equivalent shell command / run_experiment.sh block (§5.7)
├── widgets/
│   ├── experiment_panel.py   experiment chooser + config file chooser
│   ├── config_form.py        generated form for [ate] and [experiment]
│   ├── output_panel.py       save location and name (§5.4)
│   ├── run_panel.py          run/stop buttons, status, elapsed time, mark buttons
│   └── log_view.py           live output, level filter, debug toggle
└── tests/                    pytest for registry, schema, config_io, runner (no display needed)
```

`registry.py`, `schema.py`, `config_io.py` and `runner.py` do not import the GUI
toolkit, so they can be tested without a display and reused later (for example by
a web control page).

## 4. Basic functionality

### 4.1 Experiment selection

- **G-EXP-1** A list of every experiment in `_EXPERIMENTS`, grouped as
  "drives instruments" and "analysis only (no instruments)". The analysis-only
  group is `lia_digest_sweep`, `lia_drift_evolution`, `heater_slope_table` and
  `dwell_analysis`; keep that list in `registry.py`.
- **G-EXP-2** Each entry shows the first paragraph of the setup class docstring
  as a description.
- **G-EXP-3** Choosing an experiment loads its default config file (§4.4) into
  the form.

### 4.2 Configuration editing

- **G-CFG-1** The form is generated from the config dataclass. Adding a field to
  `config.py` must make it appear in the GUI with no GUI change (§5.2).
- **G-CFG-2** Two sections: `[experiment]` (the experiment's dataclass) and
  `[ate]` (`ATEConfig`: ESD, fan, optional heater1/heater3, `debug_device_io`).
- **G-CFG-3** Each field shows its current value, its dataclass default, and
  whether it is **overridden** in the file. A "reset to default" action removes
  the override, so the field is left out of the TOML.
- **G-CFG-4** Fields forced by the experiment name (the 4th element of the
  `_EXPERIMENTS` entry, e.g. `scale` for `IV-voltage-lin`/`-log`) are shown
  read-only.
- **G-CFG-5** The help text of a field is the comment above that key in the
  matching `*.example.toml` (shown as a tooltip or side panel).
- **G-CFG-6** Validation before save and before run: build the dataclass with the
  same code path the CLI uses (`load_config` on the file to be written). Any
  exception is shown next to the field it names, and running is blocked.

### 4.3 Save location and name

- **G-OUT-1** Result name: a text field, prefilled with the proposed default
  (§5.4). It maps to `session_folder` when the experiment's config has that
  field, otherwise to `--output-name`.
- **G-OUT-2** Result location: shows the folder the run will write to
  (`Results/<SetupClass>/<name>/`), with a "Browse…" button that lists the
  existing sessions of that setup (to reuse or continue a name).
- **G-OUT-3** Results are always saved under `Results/<SetupClass>/`. Saving to
  any other folder is not needed (decision §8.1), so the CLI gets no
  `--results-root` option.
- **G-OUT-4** Warn before a run whose result folder or file already exists.

### 4.4 Config files

- **G-FILE-0** The configs folder is an option (`--configs-dir`, default
  `<repo>/ate_lia/configs`). In the GUI worktree, `configs_master` at the worktree
  root is a symlink to the master checkout's `ate_lia/configs`, so the GUI can be
  tried on the real, current config files. It is listed in `.git/info/exclude`,
  not committed. While developing, the GUI is only pointed at it to **read**
  files; tests write to temporary folders only.
- **G-FILE-1** The default config file of an experiment is
  `ate_lia/configs/<experiment>.toml` if it exists, otherwise
  `ate_lia/configs/<experiment>.example.toml`.
- **G-FILE-2** "Save" writes to the open file. Writing to a `*.example.toml` is
  refused; instead, "Save as" proposes `ate_lia/configs/<experiment>.toml`. A
  "Browse…" button can choose any other path.
- **G-FILE-3** "Open…" loads any TOML. The GUI checks that it fits the chosen
  experiment (G-CFG-6).
- **G-FILE-4** The GUI remembers the last config file used for each experiment and
  the last result name, in a small JSON file in the user's config folder
  (`~/.config/gmos-lia-gui/state.json`), not in the repository.

### 4.5 Running

- **G-RUN-1** "Run" saves the config (after validation), then starts
  `.venv/bin/python ate_lia/sources/main.py --experiment <name> --config <file>
  [--output-name <stem>]` with `cwd` = repo root and `PYVISA_LIBRARY=@py` in the
  environment.
- **G-RUN-2** Only one run at a time. A lock file (`<repo>/.gui_run.lock` holding
  PID and experiment) also blocks a second GUI instance. The GUI cannot detect
  the MCP server or a shell run using the instruments, so before a run that
  drives instruments it asks the user to confirm that nothing else is using them.
- **G-RUN-3** Status shown at all times: idle / running (experiment, start time,
  elapsed time) / finished OK / failed (exit code, last error line) / stopped by
  the user.
- **G-RUN-4** "Stop" sends SIGINT, so `KeyboardInterrupt` runs the `finally`
  cleanup. If the process is still alive after a timeout (default 30 s), the GUI
  offers SIGTERM. SIGKILL is offered last, with a warning that the instruments may
  be left energized.
- **G-RUN-5** For `lia_gas_response_interactive` the run panel shows **Mark**
  and **Stop recording** buttons, which send Enter and Esc to the process
  (needs a pseudo-terminal, §5.5).
- **G-RUN-6** Every run keeps the exact configuration it used in its result
  folder, as `config_used.toml`. This is requested from `main.py` itself
  (`../FSD.md`, "Experiment Configuration Files", "Requested, not implemented"),
  so shell runs get it too. The web viewer shows it on the session page. The GUI
  adds to it a run record:
  `Results/_gui_runs/<YYYYMMDD_HHMMSS>_<experiment>/` with the command line, the
  full log (`output.log`) and the exit status. Until `main.py` writes
  `config_used.toml`, the GUI also puts a copy of the config file in that run
  record.
- **G-RUN-8** "Export shell command" shows, and copies to the clipboard, the
  command that "Run" would start (§5.7). "Append to run_experiment.sh" adds it as
  a new block at the end of the repo-root `run_experiment.sh`, with all earlier
  active `"$PYTHON"` lines commented out (the script's own convention: one active
  experiment). A backup `run_experiment.sh.bak` is written first. Running from
  the GUI (G-RUN-1) stays available; exporting is an extra, not a replacement.
- **G-RUN-7** When a run finishes, show links that open the result folder and the
  plots folder in the file manager (`xdg-open`).

### 4.6 Log output

- **G-LOG-1** A log panel shows the process output live (stdout and stderr merged,
  in order).
- **G-LOG-2** Level filter (DEBUG / INFO / WARNING / ERROR, from the log line
  format). WARNING and ERROR lines are coloured.
- **G-LOG-3** "Debug mode" checkbox = `[ate] debug_device_io = true` for that run,
  so every SCPI command appears in the log. It is off by default.
- **G-LOG-4** Auto-scroll that pauses while the user scrolls up; "copy all" and
  "save log as…".

## 5. Feature deep dive

### 5.1 Registry (`registry.py`)

- Import `_EXPERIMENTS` from `main.py` with `ate_lia/sources` on `sys.path`,
  the same way `main.py` and `.mcp.json` do. Do not keep a second experiment list.
  Importing `main` does not run anything (`main()` is guarded by `__main__`), but
  it imports `setups` and `ATE` (pyvisa). Accept that, since the GUI runs on the
  bench PC, which has these installed.
- Return `ExperimentInfo(name, setup_cls, config_cls, ctor_kwargs, forced, touches_instruments, description, default_config_path)`.
- Scripts outside the registry (`transistor_characterization.py`) and chained runs
  (snap sweep → digest → drift evolution) are **phase 2** (§6).

### 5.2 Field → widget mapping (`schema.py`)

Resolve the field types with `typing.get_type_hints(config_cls)`. Do not use
`field.type`, which can be a string.

| Field type | Widget | TOML value |
|------------|--------|------------|
| `bool` | checkbox | `true`/`false` |
| `int`, `float` | number field (float accepts `1e-4` notation) | number |
| `str` | text field | string |
| `X \| None` | the widget for `X` plus a "not set" checkbox | key left out when not set |
| `Enum` (`ATE.Sensitivity`, `TimeConstant`, `FilterSlope`, `InputCoupling`, `InputSource`, `InputRange`) | dropdown of member names | member name as string |
| `list[float]` / `list[int]` / `list[str]` | text field, comma-separated | array |
| `list[float]` and name in `_SWEEP_FIELDS` | toggle "list / sweep"; sweep = start, stop, num, scale (`linear`, `log`, `reverse-linear`) with a preview of the expanded values (`Sweep.to_list()`) | array or `Sweep` sub-table |
| nested dataclass (`heater1`, `heater3`: `HeaterConfig \| None`) | group box with the sub-fields, plus an "enabled" checkbox | sub-table, or left out |

A field type not in this table is shown as a raw TOML text field, with a warning,
so a new field type never breaks the GUI. Physical units are only in comments and
field names (`_s`, `_hz`, `_v_per_s`, …). Show the name as it is; do not guess units.

### 5.3 TOML reading and writing (`config_io.py`)

- `tomllib` (stdlib) only reads. Use **tomlkit** to write, because it keeps the
  comments and key order of an existing file. Add it as an optional extra
  (`gui = [...]`) in the root `pyproject.toml`.
- Write only the overridden fields (G-CFG-3) into an existing document and leave
  everything else untouched. A file saved by the GUI must still be readable and
  usable from `run_experiment.sh`.
- Round-trip test: for every `*.example.toml`, load → save with no change →
  the file is byte-identical, and `load_config` gives the same dataclasses.

### 5.4 Default names (`output_panel.py`)

- Proposed result name: `<experiment>_<YYYYMMDD_HHMMSS>`, which matches the
  current automatic stems (`noise_spectrum_<timestamp>` in
  `setups/noise_spectrum.py`, `<filename>_<timestamp>` in
  `SetupBase.save_results`). The user can edit it.
- If the open config already sets `session_folder`, propose that value instead.
- Proposed config path: G-FILE-1/G-FILE-2.

### 5.5 Process runner (`runner.py`)

- Start the CLI with `subprocess.Popen` (or the toolkit's process class) in its
  own process group, and read the output line by line on a worker thread. The UI
  thread only receives lines through a queue or signal.
- Set `PYTHONUNBUFFERED=1` so the output arrives live.
- **Pseudo-terminal (PTY) mode** for experiments that read keys: start the process
  on a PTY (`pty.openpty()` as stdin/stdout/stderr) so `termios` works. Mark =
  write `"\n"`, stop = write `"\x1b"`. Use PTY mode only for experiments listed as
  interactive in `registry.py` (today: `lia_gas_response_interactive`).
- Stop sequence: G-RUN-4. Send the signal to the process group so child
  processes stop too.
- The exit code gives the final status. A non-zero exit shows the last
  `ERROR`/traceback lines in the status area.

### 5.6 Toolkit

**Tkinter** with `ttk` widgets (decision §8.2): part of the Python standard
library, no extra Python package.

- Tkinter needs the system Tk package for the Python the `.venv` uses
  (Python 3.14 today): `sudo apt install python3.14-tk` (or `python3-tk`, when
  3.14 is the system default). Without it, `import tkinter` fails.
- Forms: a scrollable `ttk.Frame` inside a `Canvas`, one row per field.
  Tooltips: a small `Toplevel` helper (Tkinter has none built in).
- Log view: a `Text` widget fed from the runner queue by `after()` polling every
  100 ms, in batches. Keep at most 20 000 lines in the widget (older lines are
  dropped from the view, not from `output.log`), so long debug runs stay fast.
- Tkinter is not thread-safe: only the UI thread touches widgets.

### 5.7 Shell export (`shell_export.py`)

- `build_command(experiment, config_path, output_name)` returns the same argument
  list that `runner.py` starts, so the two can never differ. Paths are made
  relative to the repo root, and arguments are quoted with `shlex.join`.
- `build_block(...)` returns a block in the style of `run_experiment.sh`: a
  `# --- <experiment>: ... ---` comment, an `echo "Running <experiment> ..."` line
  and the `"$PYTHON" "$CLI" --experiment ... --config ...` line.
- Appending (G-RUN-8) comments out earlier active lines that start with
  `"$PYTHON"` or `echo`, leaving everything else unchanged. Test it on a copy of a
  realistic script in a temporary folder.

## 6. Use of existing code, and changes needed on master

**Used as they are:** `main._EXPERIMENTS`, `config.load_config`,
`config._SWEEP_FIELDS`, `config._NESTED_DATACLASS_FIELDS`, `config.Sweep.to_list`,
the config dataclasses and the `ATE` enums, `configs/*.example.toml` (help text).
Two of these names begin with `_` (private by convention). Either make them public
in a small master commit, or import them as they are and note that here.

**Small CLI changes that would help.** Make each one on master as a separate,
tested commit, then merge master into the GUI branch:

1. ~~`--results-root <dir>`~~: not needed (decision §8.1).
2. A way to send marks to `lia_gas_response_interactive` other than a TTY (for
   example a line-based stdin mode when stdin is not a terminal). This would
   remove the need for PTY mode.
3. Optional machine-readable progress lines (e.g. `PROGRESS 12/40`) from the long
   sweeps, for a progress bar.
4. Store the config used by a run in its result folder as `config_used.toml`.
   This is decided and recorded in `../FSD.md` as requested; see G-RUN-6.

**Phase 2:** `transistor_characterization.py` (form from its argparse options),
chained runs (a saved sequence of experiment + config pairs, which replaces the
multi-step blocks of `run_experiment.sh`), and a queue of runs.

## 7. Non-functional requirements

- **G-NF-1** The GUI never talks to an instrument itself. All instrument access
  happens in the CLI process.
- **G-NF-2** Closing the GUI during a run asks for confirmation and then stops
  the run with the G-RUN-4 sequence. It never leaves an orphan process holding
  the instruments.
- **G-NF-3** Runs from the root `.venv`:
  `.venv/bin/python ate_lia/GUI/app.py`.
- **G-NF-4** Ruff and pyright pass with the root `pyproject.toml` settings.
  `registry`, `schema`, `config_io` and `runner` have tests that need no display
  and no instruments.
- **G-NF-5** Changes nothing outside `ate_lia/GUI/` except: the optional extra in
  `pyproject.toml`, and the master commits listed in §6.

## 8. Decisions

Answers from the owner, 2026-12-19:

1. **Save location:** saving outside `Results/` is not needed; the name and
   sub-folder are enough. → G-OUT-3; CLI change 1 dropped.
2. **Toolkit:** Tkinter. → §5.6.
3. **`bounds.py` warnings:** no. The GUI does not check values against
   `bounds.py`.
4. **`run_experiment.sh`:** the GUI can export a run as a shell command or a
   `run_experiment.sh` block, and can also run it itself. → G-RUN-8, §5.7.
5. **Config files in the worktree:** reached through a symlink to the master
   checkout's `ate_lia/configs`. → G-FILE-0.
6. **No experiments from the worktree.** Real runs happen only from the master
   checkout. During development, the runner is tested with a fake command that
   imitates the CLI (prints log lines, waits, reacts to SIGINT and to Enter/Esc).
