# Web viewer

A small, read-only web server for reviewing experiment output in a browser:
browse setups and sessions, look at the plots, preview CSV heads and logs,
download single files or whole folders as `.zip`. It never starts experiments,
talks to instruments, or changes files. The specification is
[REQUIREMENTS.md](REQUIREMENTS.md).

## Install

From the repository root, once per virtualenv:

```bash
.venv/bin/pip install -e ".[web]"     # adds flask and pathspec
```

## Start

From the repository root:

```bash
.venv/bin/python ate_lia/webviewer/server.py --results Results --plots Plots
```

Then open `http://<this machine>:8050/` and enter the password (default `gmos`).
Stop it with Ctrl+C.

| Option | Default | Meaning |
|--------|---------|---------|
| `--results PATH` | `$GMOS_RESULTS`, else `./Results` | results root |
| `--plots PATH` | `$GMOS_PLOTS`, else `./Plots` | plots root |
| `--host ADDR` | `0.0.0.0` | listen address (all interfaces, so VPN peers can connect); `127.0.0.1` for this machine only |
| `--port N` | `8050` | port |
| `--password PW` | `$GMOS_WEBVIEW_PASSWORD`, else `gmos` | shared login password |
| `--preview-rows N` | `10` | CSV data rows shown in a preview |
| `--ignore-file PATH` | `.webviewignore` in this folder | replaces the default hide rules |
| `--no-ignore` | off | show everything (no hide rules, no empty-folder rule) |

The login cookie lasts 7 days; restarting the server logs everyone out. The
connection is plain HTTP.

## What you see

```
/                                   setups (session count, size, newest file)
/browse/<Setup>                     sessions, newest first, with a filter box;
                                    "(loose files)" for files directly under the setup
/browse/<Setup>/<session>[/...]     files grouped by stem, plot gallery,
                                    sub-folders that fold open, config_used.toml
/view/Results/... /view/Plots/...   CSV head (settings, header, first rows), text, image
/raw/...                            the file itself (?download=1 to save it)
/zip/<folder>                       zip of a folder (shows size and count first)
/plots/...                          the plots root on its own
```

A session page joins `Results/<Setup>/<session>/` and `Plots/<Setup>/<session>/`;
plots are tagged "Plots" and go into a `Plots/` sub-folder of a zip. Folders
that exist only under `Plots/` are listed under "Plots only".

Sizes are computed in the background; "…" is replaced when they are ready.

## Hiding files

`.webviewignore` files use `.gitignore` syntax. The default file in this
folder is matched against `Results/...` and `Plots/...`. More files can be put
in either root or in any sub-folder; their patterns are relative to their own
folder and are applied after the default (`!pattern` un-hides). Changes are
picked up without a restart. Folders with no visible file are always hidden,
unless `--no-ignore` is given. Hidden files are left out of listings and zips,
and `/raw` answers 404 for them.

## Tests and checks

```bash
.venv/bin/pytest ate_lia/webviewer/tests
.venv/bin/ruff check ate_lia/webviewer
.venv/bin/pyright ate_lia/webviewer
```

The tests build a temporary fake tree and never touch the real `Results/`.
