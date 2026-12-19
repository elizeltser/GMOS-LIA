"""Live process output: level filter, colours, auto-scroll, copy / save
(REQUIREMENTS G-LOG-1..4, §5.6). Only the UI thread calls these methods; the
lines come from the runner queue through ``App._poll``."""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ..logbuffer import FILTER_LEVELS, MAX_VIEW_LINES, LogBuffer, LogLine
from .common import copy_to_clipboard


class LogView(ttk.Frame):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master)
        self.buffer = LogBuffer(MAX_VIEW_LINES)
        self.level_var = tk.StringVar(value="INFO")
        self.debug_var = tk.BooleanVar(value=False)  # G-LOG-3, off by default
        self.autoscroll_var = tk.BooleanVar(value=True)

        bar = ttk.Frame(self)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 2))
        ttk.Label(bar, text="Show level ≥").pack(side="left")
        level = ttk.Combobox(
            bar,
            textvariable=self.level_var,
            values=list(FILTER_LEVELS),
            state="readonly",
            width=9,
        )
        level.pack(side="left", padx=(2, 10))
        level.bind("<<ComboboxSelected>>", lambda _e: self.refilter())
        ttk.Checkbutton(
            bar,
            text="Debug mode (log every SCPI command: debug_device_io = true)",
            variable=self.debug_var,
        ).pack(side="left")
        ttk.Button(bar, text="Save log as…", command=self.save_as).pack(side="right")
        ttk.Button(bar, text="Copy all", command=self.copy_all).pack(
            side="right", padx=4
        )
        ttk.Checkbutton(bar, text="Auto-scroll", variable=self.autoscroll_var).pack(
            side="right", padx=4
        )

        self.text = tk.Text(
            self, wrap="none", height=14, font="TkFixedFont", state="disabled"
        )
        yscroll = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        xscroll = ttk.Scrollbar(self, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.text.grid(row=1, column=0, sticky="nsew")
        yscroll.grid(row=1, column=1, sticky="ns")
        xscroll.grid(row=2, column=0, sticky="ew")
        self.rowconfigure(1, weight=1)
        self.columnconfigure(0, weight=1)
        self.text.tag_configure("DEBUG", foreground="#777777")
        self.text.tag_configure("WARNING", foreground="#b35c00")
        self.text.tag_configure("ERROR", foreground="#c00000")
        self.text.tag_configure("CRITICAL", foreground="#c00000", underline=True)
        self.text.tag_configure("GUI", foreground="#1f4e9e")

        # G-LOG-4: auto-scroll pauses while the user scrolls up.
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>", "<Prior>"):
            self.text.bind(seq, self._user_scrolled, add="+")
        yscroll.bind("<ButtonPress-1>", self._user_scrolled, add="+")
        self._shown = 0  # lines in the Text widget

    # -- adding lines -------------------------------------------------------------

    def _at_bottom(self) -> bool:
        return self.text.yview()[1] >= 0.999

    def _user_scrolled(self, _event: object = None) -> None:
        self.after(50, self._update_autoscroll)

    def _update_autoscroll(self) -> None:
        self.autoscroll_var.set(self._at_bottom())

    def clear(self) -> None:
        self.buffer.clear()
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")
        self._shown = 0

    def add_lines(self, texts: list[str]) -> None:
        """Add a batch of process output lines (one widget update per batch)."""
        min_level = self.level_var.get()
        visible = [
            ln
            for ln in (self.buffer.add(t) for t in texts)
            if self.buffer.visible(ln, min_level)
        ]
        self._insert(visible)

    def add_gui_message(self, text: str) -> None:
        """A message from the GUI itself (not from the process)."""
        self._insert([LogLine(f"[GUI] {text}", "GUI", False)], force=True)

    def _insert(self, lines: list[LogLine], force: bool = False) -> None:
        if not lines:
            return
        follow = self.autoscroll_var.get()
        self.text.configure(state="normal")
        for ln in lines:
            tag = (
                ln.level
                if ln.level in ("DEBUG", "WARNING", "ERROR", "CRITICAL", "GUI")
                else ()
            )
            self.text.insert("end", ln.text + "\n", tag)
        self._shown += len(lines)
        excess = self._shown - MAX_VIEW_LINES
        if excess > 0:
            self.text.delete("1.0", f"{excess + 1}.0")
            self._shown -= excess
        self.text.configure(state="disabled")
        if follow or force:
            self.text.see("end")

    def refilter(self) -> None:
        min_level = self.level_var.get()
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")
        self._shown = 0
        self._insert(self.buffer.filtered(min_level), force=True)

    # -- copy / save ----------------------------------------------------------------

    def copy_all(self) -> None:
        copy_to_clipboard(self, self.buffer.text())

    def save_as(self) -> None:
        path = filedialog.asksaveasfilename(
            parent=self,
            title="Save log as",
            defaultextension=".log",
            filetypes=[("Log files", "*.log"), ("Text files", "*.txt"), ("All", "*")],
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.buffer.text())
        except OSError as exc:
            messagebox.showerror("Save log", str(exc), parent=self)
