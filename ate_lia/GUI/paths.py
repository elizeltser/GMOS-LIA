"""Fixed locations of the repository, relative to this file.

No toolkit import: used by the toolkit-free modules and by the UI.
"""

from pathlib import Path

GUI_DIR = Path(__file__).resolve().parent
REPO_ROOT = GUI_DIR.parents[1]
SOURCES_DIR = REPO_ROOT / "ate_lia" / "sources"
CLI_PATH = SOURCES_DIR / "main.py"
DEFAULT_CONFIGS_DIR = REPO_ROOT / "ate_lia" / "configs"

# Relative to the repo root, as run_experiment.sh writes them.
PYTHON_REL = ".venv/bin/python"
CLI_REL = "ate_lia/sources/main.py"

RESULTS_DIRNAME = "Results"
PLOTS_DIRNAME = "Plots"
GUI_RUNS_DIRNAME = "_gui_runs"
LOCK_FILENAME = ".gui_run.lock"
