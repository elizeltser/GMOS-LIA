"""Result name and location (REQUIREMENTS G-OUT-1..4, §5.4).

Results always go to ``Results/<SetupClass>/`` relative to the repo root
(the CLI's working directory). The result name is either the sub-folder
(the config field named by ``ExperimentInfo.result_folder_field``, usually
``session_folder``) or, for experiments without one, the ``--output-name``
file stem.

No toolkit import.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .paths import GUI_RUNS_DIRNAME, PLOTS_DIRNAME, RESULTS_DIRNAME, REPO_ROOT
from .registry import ExperimentInfo


def propose_name(
    experiment: str,
    current_folder_value: str | None = None,
    now: datetime | None = None,
) -> str:
    """§5.4: the value already set in the config, else
    ``<experiment>_<YYYYMMDD_HHMMSS>``."""
    if current_folder_value:
        return current_folder_value
    now = now or datetime.now()
    return f"{experiment}_{now:%Y%m%d_%H%M%S}"


@dataclass(frozen=True)
class ResultTarget:
    """Where a run with this name writes."""

    name: str
    folder_field: str | None  # config field set to ``name``; None → --output-name
    results_dir: Path  # Results/<Setup>/<name>/ or Results/<Setup>/
    plots_dir: Path  # Plots/<Setup>/<name>/ or Plots/<Setup>/
    existing: list[Path]  # what already exists under this name (G-OUT-4)

    @property
    def uses_output_name(self) -> bool:
        return self.folder_field is None

    @property
    def exists(self) -> bool:
        return bool(self.existing)

    def describe(self, repo_root: Path = REPO_ROOT) -> str:
        try:
            rel = self.results_dir.relative_to(repo_root)
        except ValueError:
            rel = self.results_dir
        if self.uses_output_name:
            return f"{rel}/{self.name}.*  (--output-name {self.name})"
        return f"{rel}/  ({self.folder_field} = {self.name!r})"


def setup_results_dir(info: ExperimentInfo, repo_root: Path = REPO_ROOT) -> Path:
    return Path(repo_root) / RESULTS_DIRNAME / info.setup_name


def result_target(
    info: ExperimentInfo, name: str, repo_root: Path = REPO_ROOT
) -> ResultTarget:
    base = setup_results_dir(info, repo_root)
    plots = Path(repo_root) / PLOTS_DIRNAME / info.setup_name
    if info.result_folder_field is not None:
        folder = base / name
        existing = [folder] if name and folder.exists() else []
        return ResultTarget(
            name, info.result_folder_field, folder, plots / name, existing
        )
    existing = (
        sorted(base.glob(f"{_glob_escape(name)}.*")) if name and base.is_dir() else []
    )
    return ResultTarget(name, None, base, plots, existing)


def _glob_escape(text: str) -> str:
    return "".join(f"[{c}]" if c in "*?[" else c for c in text)


def existing_sessions(info: ExperimentInfo, repo_root: Path = REPO_ROOT) -> list[str]:
    """G-OUT-2: names already used under ``Results/<Setup>/``, newest first:
    sub-folders for folder experiments, file stems for ``--output-name`` ones."""
    base = setup_results_dir(info, repo_root)
    if not base.is_dir():
        return []
    if info.result_folder_field is not None:
        entries = [
            p for p in base.iterdir() if p.is_dir() and p.name != GUI_RUNS_DIRNAME
        ]
    else:
        entries = [p for p in base.iterdir() if p.is_file()]
    entries.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    names: list[str] = []
    for p in entries:
        name = p.name if p.is_dir() else p.stem
        if name not in names:
            names.append(name)
    return names


def valid_name(name: str) -> str | None:
    """An error message if ``name`` cannot be a result name, else ``None``."""
    if not name.strip():
        return "the result name is empty"
    if "/" in name or name in (".", ".."):
        return "the result name must be a single folder or file name (no '/')"
    if name != name.strip():
        return "the result name has leading or trailing spaces"
    return None
