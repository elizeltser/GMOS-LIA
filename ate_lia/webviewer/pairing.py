"""Results <-> Plots pairing and file grouping (§4.0, §5.2).

Rule 1 (folder): ``Results/<A>/<B>/...`` pairs with ``Plots/<A>/<B>/...``; the
catalog joins them by using the same relative path in both roots.

Rule 2 (file): ``Results/<A>/.../foo.csv`` pairs with ``Plots/<A>/.../foo*``.
This is the rule of ``plotting/lia_analysis.py::_results_to_plot_path``
(``Plots/<same folder>/<stem><suffix>``), re-implemented here so that the viewer
does not import the plotting package. In practice it is the file grouping
below, applied to the merged file list of a folder.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from ate_lia.webviewer.catalog import Entry
from ate_lia.webviewer.paths import PLOTS, RESULTS

_DIGITS = re.compile(r"(\d+)")


def natural_key(text: str) -> list[tuple[int, int | str]]:
    """Sort key that orders ``2Hz`` before ``10Hz``."""
    return [
        (0, int(part)) if part.isdigit() else (1, part.lower())
        for part in _DIGITS.split(text)
        if part
    ]


def plot_counterparts(results_rel: str, plot_names: list[str]) -> list[str]:
    """Names among ``plot_names`` (files of the paired Plots folder) that belong
    to the Results file ``results_rel`` (rule 2)."""
    stem = os.path.splitext(os.path.basename(results_rel))[0]
    return [
        n for n in plot_names if n.startswith(stem + "_") or n.startswith(stem + ".")
    ]


@dataclass
class FileGroup:
    stem: str
    files: list[Entry] = field(default_factory=list)


def group_files(files: list[Entry]) -> list[FileGroup]:
    """Group files by stem (§4.0 leaf).

    A file joins the group of the shortest stem (of any file in the list) that
    its name starts with, followed by ``_`` or ``.``. So ``1510Hz_digest.csv``
    and ``1510Hz_timeseries.png`` join ``1510Hz``, but ``15Hz.csv`` does not.
    Groups are sorted naturally; inside a group, Results files come before Plots
    files.
    """
    stems = {os.path.splitext(f.name)[0] for f in files}
    groups: dict[str, FileGroup] = {}
    for f in files:
        key = os.path.splitext(f.name)[0]
        for i, ch in enumerate(f.name):
            if ch in "_." and i > 0 and f.name[:i] in stems:
                key = f.name[:i]
                break
        groups.setdefault(key, FileGroup(key)).files.append(f)
    order = {RESULTS: 0, PLOTS: 1}
    for g in groups.values():
        g.files.sort(key=lambda e: (order.get(e.root, 2), natural_key(e.name)))
    return sorted(groups.values(), key=lambda g: natural_key(g.stem))
