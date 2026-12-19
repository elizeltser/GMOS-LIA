"""Result name and location (REQUIREMENTS §4.3, §5.4).

The name is prefilled with ``ConfigSession.proposed_result_name()``
(``session_folder`` of the open config, else ``<experiment>_<timestamp>``).
"Browse…" lists the names already used under ``Results/<Setup>/`` so one can
be reused or continued (G-OUT-2).
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from ..results import existing_sessions, valid_name
from ..session import ConfigSession


class OutputPanel(ttk.LabelFrame):
    def __init__(self, master: tk.Misc, on_change: Callable[[], None]) -> None:
        super().__init__(master, text="Save results as")
        self.on_change = on_change
        self.session: ConfigSession | None = None
        self.last_used: str | None = None
        self.name_var = tk.StringVar()

        ttk.Label(self, text="Result name").grid(row=0, column=0, sticky="w", padx=4)
        self.entry = ttk.Entry(self, textvariable=self.name_var, width=40)
        self.entry.grid(row=0, column=1, sticky="ew", padx=4, pady=2)
        ttk.Button(self, text="Browse…", command=self.browse).grid(row=0, column=2)
        ttk.Button(self, text="New name", command=self.new_name).grid(
            row=0, column=3, padx=4
        )
        ttk.Label(self, text="Location").grid(row=1, column=0, sticky="w", padx=4)
        self.location = ttk.Label(self, text="", foreground="#333333")
        self.location.grid(row=1, column=1, columnspan=3, sticky="w", padx=4)
        self.warning = ttk.Label(self, text="", foreground="#b35c00")
        self.warning.grid(row=2, column=1, columnspan=3, sticky="w", padx=4)
        self.columnconfigure(1, weight=1)
        self.name_var.trace_add("write", self._changed)

    def load(self, session: ConfigSession, last_used: str | None = None) -> None:
        self.session = session
        self.last_used = last_used
        self.name_var.set(session.proposed_result_name())

    def new_name(self) -> None:
        if self.session is not None:
            from ..results import propose_name

            self.name_var.set(propose_name(self.session.info.name))

    @property
    def name(self) -> str:
        return self.name_var.get()

    def _changed(self, *_args: object) -> None:
        self.update_location()
        self.on_change()

    def update_location(self) -> None:
        if self.session is None:
            return
        name = self.name_var.get()
        problem = valid_name(name)
        if problem:
            self.location.configure(text="")
            self.warning.configure(text=problem)
            return
        target = self.session.result_target(name)
        self.location.configure(text=target.describe(self.session.repo_root))
        if target.exists:
            self.warning.configure(
                text="This name already exists: the run may add to or overwrite it."
            )
        else:
            self.warning.configure(text="")

    def browse(self) -> None:
        if self.session is None:
            return
        names = existing_sessions(self.session.info, self.session.repo_root)
        if self.last_used and self.last_used not in names:
            names.insert(0, self.last_used)
        dialog = tk.Toplevel(self)
        dialog.title(f"Existing results of {self.session.info.setup_name}")
        dialog.transient(self.winfo_toplevel())
        ttk.Label(
            dialog,
            text=f"Results/{self.session.info.setup_name}/ (newest first)",
        ).pack(anchor="w", padx=6, pady=4)
        listbox = tk.Listbox(dialog, height=16, width=50)
        listbox.pack(fill="both", expand=True, padx=6)
        for n in names:
            label = f"{n}   (last used)" if n == self.last_used else n
            listbox.insert("end", label)
        if not names:
            listbox.insert("end", "(none yet)")

        def choose(_event: object = None) -> None:
            sel = listbox.curselection()
            if sel and names:
                self.name_var.set(names[sel[0]])
            dialog.destroy()

        listbox.bind("<Double-Button-1>", choose)
        buttons = ttk.Frame(dialog)
        buttons.pack(fill="x", pady=6)
        ttk.Button(buttons, text="Use this name", command=choose).pack(
            side="right", padx=6
        )
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="right")
        dialog.grab_set()
