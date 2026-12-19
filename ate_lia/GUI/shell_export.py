"""The shell command equivalent to a GUI run, and ``run_experiment.sh`` blocks
(REQUIREMENTS G-RUN-8, §5.7).

``build_command`` is the single place that builds the CLI argument list: the
runner starts exactly this list, so "Run" and "Export" can never differ.

No toolkit import.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
from datetime import datetime
from pathlib import Path
from typing import Sequence

from .paths import CLI_REL, PYTHON_REL, REPO_ROOT


def repo_relative(path: str | Path, repo_root: Path = REPO_ROOT) -> str:
    """``path`` relative to the repo root if it is inside it, else absolute."""
    p = Path(path)
    if not p.is_absolute():
        return p.as_posix()
    try:
        return p.resolve().relative_to(Path(repo_root).resolve()).as_posix()
    except ValueError:
        # Outside the repo (e.g. through a symlink): keep the path as given.
        try:
            return p.relative_to(Path(repo_root)).as_posix()
        except ValueError:
            return str(p)


def cli_args(
    experiment: str,
    config_path: str | Path | None,
    output_name: str | None = None,
    *,
    repo_root: Path = REPO_ROOT,
) -> list[str]:
    """The arguments after ``python main.py``."""
    args = ["--experiment", experiment]
    if config_path is not None:
        args += ["--config", repo_relative(config_path, repo_root)]
    if output_name:
        args += ["--output-name", output_name]
    return args


def build_command(
    experiment: str,
    config_path: str | Path | None,
    output_name: str | None = None,
    *,
    repo_root: Path = REPO_ROOT,
    python: str = PYTHON_REL,
    cli: str = CLI_REL,
) -> list[str]:
    """The argument list "Run" starts, with ``cwd`` = repo root (G-RUN-1)."""
    return [python, cli] + cli_args(
        experiment, config_path, output_name, repo_root=repo_root
    )


def command_string(command: list[str]) -> str:
    """One shell line, quoted with ``shlex.join``, for copying to a terminal
    at the repo root (``PYVISA_LIBRARY=@py`` prefixed as the runner sets it)."""
    return "PYVISA_LIBRARY=@py " + shlex.join(command)


def build_block(
    experiment: str,
    config_path: str | Path | None,
    output_name: str | None = None,
    *,
    description: str = "",
    repo_root: Path = REPO_ROOT,
    now: datetime | None = None,
) -> str:
    """A block in the style of ``run_experiment.sh``."""
    now = now or datetime.now()
    title = f"# --- {experiment}: "
    title += description.strip() if description.strip() else "added by the GUI"
    title += f" (exported by the experiment GUI, {now:%Y-%m-%d %H:%M}) ---"
    args = cli_args(experiment, config_path, output_name, repo_root=repo_root)
    return (
        f"{title}\n"
        f'echo "Running {experiment} ..."\n'
        f'"$PYTHON" "$CLI" {shlex.join(args)}\n'
    )


_ACTIVE_PYTHON = re.compile(r'^(\s*)"\$PYTHON"')
_ACTIVE_ECHO = re.compile(r"^(\s*)echo\b")


def _is_python(line: str) -> bool:
    return bool(_ACTIVE_PYTHON.match(line))


def _is_echo(line: str) -> bool:
    return bool(_ACTIVE_ECHO.match(line))


def _comment(line: str) -> str:
    m = re.match(r"^(\s*)", line)
    indent = m.group(1) if m else ""
    return f"{indent}# {line[len(indent) :]}"


def comment_out_active(lines: Sequence[str]) -> tuple[list[str], int]:
    """Comment out every active ``"$PYTHON"`` line and every active ``echo`` line
    before the last ``"$PYTHON"`` line (the script's convention: one active
    experiment). Active ``echo`` lines after the last ``"$PYTHON"`` line (the
    closing ``echo "Done."``) are kept. Returns the new lines and the index
    where a new block goes: before those trailing lines.

    A ``"$PYTHON"`` line continued with ``\\`` has its continuation lines
    commented out too.
    """
    python_idx = [i for i, line in enumerate(lines) if _is_python(line)]
    last_python = python_idx[-1] if python_idx else -1
    out = list(lines)
    i = 0
    while i < len(out):
        line = out[i]
        if _is_python(line):
            out[i] = _comment(line)
            while out[i].rstrip("\n").endswith("\\") and i + 1 < len(out):
                i += 1
                if not out[i].lstrip().startswith("#"):
                    out[i] = _comment(out[i])
        elif _is_echo(line) and i < last_python:
            out[i] = _comment(line)
        i += 1

    # A closing active echo after the last experiment (``echo "Done."``) stays
    # at the end, below the new block, with the blank lines above it.
    insert_at = len(out)
    for j in range(last_python + 1, len(out)):
        if _is_echo(out[j]):
            insert_at = j
            break
    while 0 < insert_at < len(out) and not out[insert_at - 1].strip():
        insert_at -= 1
    return out, insert_at


def append_block(script: Path, block: str) -> Path:
    """G-RUN-8: add ``block`` to ``script`` as the one active experiment.

    Writes ``<script>.bak`` first, then comments out earlier active
    ``"$PYTHON"``/``echo`` lines and inserts the block at the end (above a
    closing ``echo "Done."``, if there is one). Returns the backup path.
    """
    script = Path(script)
    text = script.read_text(encoding="utf-8")
    backup = script.with_name(script.name + ".bak")
    shutil.copy2(script, backup)

    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    out, insert_at = comment_out_active(lines)
    new_block = ["\n"] + block.splitlines(keepends=True)
    if insert_at < len(out) and out[insert_at].strip():
        new_block.append("\n")
    out[insert_at:insert_at] = new_block

    mode = os.stat(script).st_mode
    tmp = script.with_name(f".{script.name}.tmp")
    tmp.write_text("".join(out), encoding="utf-8")
    os.chmod(tmp, mode)
    os.replace(tmp, script)
    return backup
