# Web viewer — requirements

Status: draft, 2026-12-19. Branch: `web-viewer` (worktree `../GMOS-LIA-webviewer`).
Paths in this file are relative to this file, except paths that start with
`Results/` or `Plots/`, which are relative to a results root (see §4.1).

## 1. Purpose and scope

A small Python web server for reviewing experiment output in a browser. It lets a
user:

- browse the experiments and their result sessions,
- look at the plots of a session,
- download single raw files (`.csv`, `.png`, `.log`, …),
- download a folder, or a selection of files in a folder, as one `.zip`.

**Out of scope:** starting, stopping or configuring experiments; talking to any
instrument; changing, moving or deleting files. The viewer is **read-only**.
Experiment control belongs to the GUI ([../GUI/REQUIREMENTS.md](../GUI/REQUIREMENTS.md)).

## 2. Context: what exists today

| Item | Where | Facts that matter to the viewer |
|------|-------|---------------------------------|
| Result tree | `Results/<SetupClass>/...` at the repo root (git-ignored, about 3.5 GB) | One folder per setup class (`LIAMeasurementSetup`, `NoiseSpectrumSetup`, `OperatingPointSession`, …). Below it either session folders (`<name>` or `YYYYMMDD_HHMMSS`) or flat files (`IVSweep/*.csv`). Some folders hold old hand-made `.zip` files; these are hidden (§4.5). `OperatingPointSession` (the MCP server, and tests that construct it) creates its session folder when the session object is created, so empty folders keep appearing; empty folders are hidden too. |
| Plot tree | `Plots/<SetupClass>/...` (git-ignored, about 160 MB) | Mostly mirrors `Results/`: `plotting/lia_analysis.py` maps `Results/.../foo.csv` → `Plots/.../foo<suffix>` (`_results_to_plot_path`). Some setups write plots next to their CSVs instead. |
| CSV format | `setups/setup_base.py` → `SetupBase.save_results` | Optional **settings preamble** first (a device label row such as `LIA`, then `setting,value` rows from `SetupSnapshot.as_rows`), then the header row, then data. `noise_spectrum.csv` has its own preamble. A naive CSV reader will fail on these files. |
| Logs | e.g. `Results/NoiseSpectrumSetup/<session>/run.log` | Plain text. |
| Python env | root `pyproject.toml`, `.venv/` | Python ≥ 3.11; numpy, matplotlib already installed. |

## 3. Module hierarchy

```
ate_lia/webviewer/
├── REQUIREMENTS.md        this file
├── README.md              how to start it (written with the code)
├── .webviewignore         default hide rules, .gitignore syntax (§4.5, §5.7)
├── server.py              entry point: argument parsing, app factory, routes
├── auth.py                password prompt and session cookie (§5.8)
├── ignore.py              loads the .webviewignore files and answers "is this hidden?" (§5.7)
├── catalog.py             builds the tree of experiments / sessions / files (§5.1)
├── pairing.py             links a Results/ path to its Plots/ counterpart (§5.2)
├── csv_reader.py          splits a CSV into settings preamble + table (§5.4)
├── archive.py             streams zip downloads (§5.5)
├── paths.py               safe path resolution under the roots (§5.6)
├── templates/             HTML templates
├── static/                CSS / JS (no build step, no CDN at run time)
└── tests/                 pytest, using a temporary fake results tree
```

Tests live in `tests/` here, named `test_webviewer_*.py` (unique names, because
the test folders have no `__init__.py`). The root `pyproject.toml` lists this
folder in `testpaths`.

## 4. Basic functionality

### 4.0 Result hierarchy

```
Level 0   root        Results/ + Plots/, shown as one tree
Level 1   setup       Results/<SetupClass>, e.g. LIAMeasurementSetup
Level 2   session     the first folder below a setup, e.g. July2, 20260919_143515
Level 3+  sub-folder  e.g. gas/, stage1/2.5V/: folds open inside the session page
leaf      file group  files sharing a stem: 1510Hz.csv + 1510Hz_digest.csv + 1510Hz_timeseries.png
```

- A session joins `Results/<A>/<B>/` and `Plots/<A>/<B>/` into one view (§5.2).
- Files directly under a setup folder (e.g. `IVSweep/*.csv`) form a pseudo-session
  "(loose files)".
- File grouping: a file belongs to a group when its name is the stem followed by
  `_` or `.`, so `1510Hz_digest.csv` joins `1510Hz`, but `15Hz.csv` does not.

### 4.1 Configuration

- **W-CFG-1** The results root and the plots root are command-line options
  (`--results`, `--plots`), with the environment variables `GMOS_RESULTS` and
  `GMOS_PLOTS` as fallbacks. When neither is given, the defaults are `Results/` and
  `Plots/` in the current working directory.
- **W-CFG-2** In the worktree, `Results` and `Plots` can be symlinks to the main
  checkout (`ln -s ../GMOS-LIA/Results Results`). Note: `.gitignore` lists
  `Results/` and `Plots/` with a trailing slash, which matches directories only.
  Git therefore shows the symlinks as untracked. Add `/Results` and `/Plots` to
  `.git/info/exclude`, or use the `--results`/`--plots` options instead of symlinks.
- **W-CFG-3** Host and port are options (`--host`, default `0.0.0.0`, so any
  machine on the Technion VPN can connect; `--port`, default `8050`).
- **W-CFG-4** Access is protected by one shared password, entered on a login page
  when a browser first connects (§5.8). The default password is `gmos`. It can be
  changed with `--password` or the environment variable `GMOS_WEBVIEW_PASSWORD`.
- **W-CFG-5** Extra hide rules come from `.webviewignore` files (§4.5). The option
  `--ignore-file <path>` replaces the default file; `--no-ignore` shows everything
  (for checking what the rules hide).

### 4.2 Browsing

- **W-BRW-1** The start page lists the setup classes (the first level of the
  results root), each with its session count, total size and newest modification
  time.
- **W-BRW-2** A setup page lists its sessions, sorted newest first. A filter box
  matches on the session name.
- **W-BRW-3** A session page lists its files (name, type, size, modified time) and
  shows the plot gallery (§4.3).
- **W-BRW-4** Folders of any depth can be browsed. Setups that write flat files
  directly under `Results/<SetupClass>/` are shown as one pseudo-session.

### 4.3 Viewing

- **W-VIEW-1** Images (`.png`, `.svg`, `.jpg`) are shown in a gallery: thumbnails,
  and a full-size view on click.
- **W-VIEW-2** The gallery of a session shows images from the session folder
  **and** from its paired `Plots/` folder (§5.2), each labelled with where it
  comes from.
- **W-VIEW-3** CSV preview shows the **head of the file only**: the settings
  preamble (config rows) as a key/value table, the column header, and the first N
  data rows (default 10, set with `--preview-rows`). It never displays a whole
  file, whatever its size or its place in the tree (session folder or a deep
  sub-folder). The whole file is available only by downloading it.
- **W-VIEW-6** When a session holds `config_used.toml` (written by `main.py` once
  that is implemented, see `../FSD.md`, "Experiment Configuration Files"), the
  session page shows it at the top as "Configuration used".
- **W-VIEW-4** Text files (`.log`, `.txt`, `.md`, `.toml`) are shown as plain text.
  Large files show their tail, with a link to download the whole file.
- **W-VIEW-5** *(not in the first version)* Interactive plot of a CSV: choose the
  X and Y columns and draw them in the browser.

### 4.4 Downloading

- **W-DL-1** Every file has a download link that serves its original bytes.
- **W-DL-2** Every folder has a "download as zip" action that zips the whole
  folder.
- **W-DL-3** A session page has checkboxes on its files and "zip selected".
  Selection by type is offered as shortcuts: "all CSV", "all images".
- **W-DL-4** The zip keeps the paths relative to the chosen folder, so unpacking it
  reproduces the folder layout. Paired plots go in a `Plots/` sub-folder of the zip.
- **W-DL-5** Hidden files (§4.5) are never put in a zip and are never served by
  `/raw`, even when their exact URL is typed in (404).

### 4.5 Hiding files and folders

- **W-FLT-1** A `.webviewignore` file lists what the viewer hides, in the same
  syntax as `.gitignore`: `*` and `**` wildcards, a trailing `/` for folders only,
  a leading `/` to anchor at the file's own folder, `!` to un-hide, `#` comments.
- **W-FLT-2** Where the files are, and how their patterns are matched:

  | File | Patterns are matched against |
  |------|------------------------------|
  | `ate_lia/webviewer/.webviewignore` (committed default) | the merged tree, with the two roots as top-level folders: `Results/...` and `Plots/...` |
  | `<results root>/.webviewignore`, `<plots root>/.webviewignore` (optional, local) | paths inside that root |
  | `.webviewignore` in any sub-folder (optional) | paths inside that sub-folder, as git does with nested `.gitignore` |

  Rules are applied in that order. A later file can override an earlier one,
  e.g. un-hide with `!`.
- **W-FLT-3** Hidden entries are left out everywhere: listings, galleries, file
  counts, sizes, zips and downloads.
- **W-FLT-4** The default file holds the current rules:
  - every `.zip` file (old hand-made archives; the viewer makes its own zips);
  - `.png` files that are not in a folder, i.e. directly under the plots root
    (`Plots/wide_vgs_*.png`);
  - the superseded runs `op_point_matrix` (in `LIAMeasurementSetup`) and the
    setup folder `OperatingPointSweep_too_high`.
- **W-FLT-5** Built-in rule, which cannot be expressed in `.gitignore` syntax: a
  folder that holds no visible file after the rules are applied (empty, or holding
  only hidden files) is hidden. `--no-ignore` turns this off as well.
- **W-FLT-6** The rules are re-read when a `.webviewignore` file changes (checked
  by its modification time on each request), so no restart is needed.

## 5. Feature deep dive

### 5.1 Catalog (`catalog.py`)

- Walks the roots lazily, one folder level per request, with `os.scandir`, and
  never the whole 3.5 GB tree at start-up.
- Folder sizes are computed in the background and cached by path and
  `st_mtime`. Until a size is ready the page shows "…".
- Returns plain dataclasses (`Entry(name, rel_path, is_dir, size, mtime, kind)`)
  that both the HTML templates and an optional JSON API (`/api/...`) can render.
- `kind` comes from the file extension: `csv`, `image`, `text`, `archive`, `other`.

### 5.2 Results ↔ Plots pairing (`pairing.py`)

- Rule 1 (folder): `Results/<A>/<B>/...` pairs with `Plots/<A>/<B>/...` when that
  folder exists.
- Rule 2 (file): `Results/<A>/.../foo.csv` pairs with every
  `Plots/<A>/.../foo*.png`. This is the same mapping as
  `plotting/lia_analysis.py::_results_to_plot_path`. Re-implement it here in a few
  lines instead of importing it: importing `plotting` pulls in matplotlib and the
  ATE package.
- Plot folders that have no Results counterpart are listed in a "Plots only"
  table on the start page and the setup pages, so they stay reachable.
  `/plots/<path>` browses the plots root on its own. Loose `.png` files at the top of the
  plots root are hidden by the default `.webviewignore` (W-FLT-4).

### 5.3 Pages and routes (`server.py`)

| Route | Purpose |
|-------|---------|
| `GET /` | setup list (W-BRW-1) |
| `GET /browse/<path>` | folder page: sessions or files, plus gallery |
| `GET /view/<path>` | preview of one file (W-VIEW-3/4) |
| `GET /raw/<path>` | the file's bytes, `Content-Disposition: attachment` when `?download=1` |
| `GET /zip/<path>` | zip of a folder (W-DL-2) |
| `POST /zip` | zip of a list of paths given in the form body (W-DL-3) |
| `GET /plots/<path>` | the same pages for the plots root |

Framework: **Flask** is the recommendation, because it is small, has Jinja
templates and serves streamed responses. If no new dependency is wanted, the
stdlib `http.server` is enough, at the cost of hand-written routing and escaping.
Add the dependency as an optional extra in the root `pyproject.toml`
(`[project.optional-dependencies] web = ["flask"]`), so that the experiment
environment on master is not affected.

### 5.4 CSV reading (`csv_reader.py`)

- Find the header row: the first row whose cells are all non-empty and that is
  followed by a row where most cells parse as numbers. The preamble is every row
  before it.
- The preamble is returned as `{device_label: {setting: value}}`, which reverses
  `SetupSnapshot.as_rows`. Rows that do not fit that pattern are kept as raw lines.
- Read the file line by line and stop after the preamble, the header and N data
  rows (W-VIEW-3). Never load a whole file. Some files are large: for example
  `NoiseSpectrumSetup/noise_spectrum_run/timeseries.csv` is 25 MB.
- Test it against real examples: an LIA snap CSV, `noise_spectrum.csv`,
  `gas_response.csv`, an `OperatingPointSession` monitor CSV and an `IVSweep` CSV.
  Copy small cut-down versions of them into the tests as fixtures.

### 5.5 Zip downloads (`archive.py`)

- Stream the zip as it is written: `zipfile.ZipFile` over a non-seekable writer
  that yields chunks to the HTTP response. Never build the archive in memory or in
  a temporary file, because a whole setup folder can be several GB.
- Compression: `ZIP_DEFLATED` for text (`.csv`, `.log`, `.txt`, `.toml`) and
  `ZIP_STORED` for files that are already compressed (`.png`, `.jpg`).
- The file list of a zip comes from the catalog after the hide rules, so hidden
  files are never included (W-DL-5).
- Enable ZIP64 (`allowZip64=True`, `force_zip64=True` per entry), since entries
  and archives can pass 4 GB.
- The archive name is `<folder>_<YYYYMMDD_HHMMSS>.zip`.
- Before a large zip starts, show the total size and file count (from the catalog)
  so the user knows what they asked for.

### 5.6 Path safety (`paths.py`)

- Every `<path>` in a URL is resolved with `Path.resolve()` and must lie inside
  the resolved results root or plots root. Anything else returns 404.
- The roots themselves may be symlinks (W-CFG-2): resolve them once at start-up,
  then compare resolved paths.
- No route writes, renames or deletes.
- After path resolution, a hidden path (§4.5) is treated as not existing (404).

### 5.7 Hide rules (`ignore.py`)

- Use the **pathspec** library (`GitIgnoreSpec`), which implements `.gitignore`
  matching exactly, including `!`, `**` and folder-only patterns. It is small and
  pure Python. Add it to the `web` extra with Flask. Do not write a matcher by
  hand on top of `fnmatch`: the `.gitignore` rules have many edge cases.
- `is_hidden(root_name, rel_path, is_dir)` builds the list of specs that apply to
  that path (§4.5, W-FLT-2), from the outermost to the innermost, and the last
  matching pattern decides. Folder-only patterns (`foo/`) need `is_dir`, so the
  catalog passes it from `os.scandir`.
- If a folder is hidden, everything below it is hidden too, and the catalog does
  not descend into it. This is also what keeps the scan fast.
- Cache the parsed specs by file path and modification time (W-FLT-6).
- The built-in empty-folder rule (W-FLT-5) is part of the catalog, not of
  `ignore.py`. A folder is visible when a scan finds at least one visible file
  below it. The scan stops at the first one found, and the result is cached with
  the folder sizes.
- Tests: a fake tree with each W-FLT-4 case, a nested `.webviewignore` that
  un-hides a file with `!`, a folder that holds only hidden files, and a `/raw`
  request for a hidden file (404).

### 5.8 Password (`auth.py`)

- Any request without a valid session cookie is redirected to `/login`: a page
  with one password field.
- The password is compared with `hmac.compare_digest`. On success, set a signed
  session cookie (Flask's `session`, with a secret key generated at start-up), so
  that restarting the server logs everyone out.
- Cookie lifetime: 7 days. A "log out" link clears it.
- The connection is plain HTTP, so the password travels unencrypted inside the
  VPN. That is accepted for this use: the data is not secret, and the password
  only keeps casual visitors out.

## 6. Use of existing code

| Need | Existing code | How to use it |
|------|---------------|---------------|
| Results/Plots mapping | `../sources/plotting/lia_analysis.py::_results_to_plot_path` | Copy the rule (§5.2); do not import the module. |
| Preamble format | `../sources/setups/setup_base.py::SetupSnapshot.as_rows`, `SetupBase.save_results` | The reference for the parser (§5.4). |
| Result folder per setup | `SetupBase.results_dir = Results/<ClassName>` | Explains the first level of the tree. |
| Experiment name → setup class | `_EXPERIMENTS` in `../sources/main.py` | Optional: label setup folders with their CLI experiment names. Read the dict without running `main()`. |

The viewer must not import `ATE`, `pyvisa` or `setups`, so that it runs on any
machine that has a copy of `Results/`, including one without instruments.

## 7. Non-functional requirements

- **W-NF-1** Starts in under 2 s on the current 3.5 GB tree, and pages open in
  under 1 s, because the tree is scanned lazily.
- **W-NF-2** Runs from the root `.venv` (Python ≥ 3.11) with one command:
  `.venv/bin/python ate_lia/webviewer/server.py --results Results --plots Plots`.
- **W-NF-3** Works with no internet connection: no CDN assets.
- **W-NF-4** Ruff and pyright pass with the root `pyproject.toml` settings.
- **W-NF-5** Changes nothing outside `ate_lia/webviewer/` except the optional extra
  in `pyproject.toml` (and the pytest `testpaths`, if tests stay here).

## 8. Decisions

Answers from the owner, 2026-12-19:

1. **Network access:** the site is reachable from any IP on the Technion VPN,
   behind a simple password prompt (password `gmos`). → W-CFG-3, W-CFG-4, §5.8.
2. **Browser plots of CSVs:** not needed in the first version. → W-VIEW-5.
3. **Configuration used by a run:** yes. `main.py` should store it with the
   results; the request is recorded in `../FSD.md` ("Experiment Configuration
   Files") and in the GUI requirements (G-RUN-6). → W-VIEW-6.
4. **Hidden content:** `.zip` files, empty folders, loose `.png` files at the top
   of `Plots/`, `op_point_matrix` and `OperatingPointSweep_too_high`, all through
   `.webviewignore` plus the built-in empty-folder rule. → §4.5.
5. **CSV preview:** only the head of each file (config rows, header, first rows),
   for every CSV. → W-VIEW-3.

## 9. Open questions

1. Session level: is "the first folder below a setup" the right session level
   (§4.0)? The alternative is "any folder that directly holds files", which would
   make `JUNE9/gas` and `JUNE9/nogas` separate sessions.
2. Should `OperatingPointSession` create its result folder only when it first
   writes a file? That would stop the empty folders at the source. This is a
   change on master, in `../sources/mcp_server/operating_point_session.py`.
