"""Experiment chooser and config file chooser (REQUIREMENTS §4.1, §4.4)."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import ttk
from typing import Callable

from ..registry import ExperimentInfo, grouped


class ExperimentPanel(ttk.Frame):
    """Left side: the experiment list (G-EXP-1), its description (G-EXP-2)
    and the open config file with Open / Save / Save as (G-FILE-1..3)."""

    def __init__(
        self,
        master: tk.Misc,
        experiments: dict[str, ExperimentInfo],
        *,
        on_select: Callable[[str], None],
        on_open: Callable[[], None],
        on_save: Callable[[], object],
        on_save_as: Callable[[], object],
        on_reload: Callable[[], None],
    ) -> None:
        super().__init__(master)
        self.experiments = experiments
        self.on_select = on_select
        self._suppress = False

        ttk.Label(self, text="Experiment", font="TkHeadingFont").pack(anchor="w")
        tree_frame = ttk.Frame(self)
        tree_frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(
            tree_frame, show="tree", selectmode="browse", height=18
        )
        scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        for group, infos in grouped(experiments).items():
            parent = self.tree.insert("", "end", text=group, open=True)
            for info in infos:
                self.tree.insert(parent, "end", iid=info.name, text=info.name)
        self.tree.bind("<<TreeviewSelect>>", self._selected)

        self.description = ttk.Label(self, text="", wraplength=280, justify="left")
        self.description.pack(fill="x", pady=(6, 6))

        ttk.Separator(self).pack(fill="x", pady=4)
        ttk.Label(self, text="Config file", font="TkHeadingFont").pack(anchor="w")
        self.path_label = ttk.Label(self, text="", wraplength=280, justify="left")
        self.path_label.pack(fill="x")
        self.modified_label = ttk.Label(self, text="", foreground="#b35c00")
        self.modified_label.pack(anchor="w")
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", pady=4)
        ttk.Button(buttons, text="Open…", command=on_open).pack(side="left")
        ttk.Button(buttons, text="Save", command=on_save).pack(side="left", padx=2)
        ttk.Button(buttons, text="Save as…", command=on_save_as).pack(side="left")
        ttk.Button(buttons, text="Reload", command=on_reload).pack(side="left", padx=2)

    def _selected(self, _event: object = None) -> None:
        if self._suppress:
            return
        sel = self.tree.selection()
        if sel and sel[0] in self.experiments:
            self.on_select(sel[0])

    def select(self, name: str) -> None:
        """Select ``name`` without calling ``on_select``."""
        self._suppress = True
        try:
            self.tree.selection_set(name)
            self.tree.see(name)
        finally:
            self.after_idle(self._end_suppress)

    def _end_suppress(self) -> None:
        self._suppress = False

    def show(self, info: ExperimentInfo, path: Path | None, repo_root: Path) -> None:
        text = info.description or "(no description)"
        if info.interactive:
            text += "\n\nInteractive: Mark / Stop recording buttons during the run."
        if not info.touches_instruments:
            text += "\n\nAnalysis only: touches no instruments."
        self.description.configure(text=text)
        if path is None:
            self.path_label.configure(text="(no config file: dataclass defaults)")
        else:
            try:
                shown = str(Path(path).relative_to(repo_root))
            except ValueError:
                shown = str(path)
            if shown.endswith(".example.toml"):
                shown += "\n(example file: read-only, use Save as)"
            self.path_label.configure(text=shown)

    def set_modified(self, modified: bool) -> None:
        self.modified_label.configure(text="unsaved changes" if modified else "")
