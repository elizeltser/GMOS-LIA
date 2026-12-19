"""Run / stop buttons, status, elapsed time, mark buttons, result links and
shell export (REQUIREMENTS §4.5)."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from ..runner import RunState, Runner


def format_elapsed(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600:d}:{s % 3600 // 60:02d}:{s % 60:02d}"


class RunPanel(ttk.LabelFrame):
    def __init__(
        self,
        master: tk.Misc,
        *,
        on_run: Callable[[], None],
        on_stop: Callable[[], None],
        on_mark: Callable[[], None],
        on_stop_recording: Callable[[], None],
        on_export: Callable[[], None],
        on_open_results: Callable[[], None],
        on_open_plots: Callable[[], None],
    ) -> None:
        super().__init__(master, text="Run")
        row = ttk.Frame(self)
        row.pack(fill="x", padx=4, pady=2)
        self.run_button = ttk.Button(row, text="▶ Run", command=on_run)
        self.run_button.pack(side="left")
        self.stop_button = ttk.Button(row, text="■ Stop", command=on_stop)
        self.stop_button.pack(side="left", padx=4)
        self.mark_button = ttk.Button(row, text="Mark event", command=on_mark)
        self.stop_rec_button = ttk.Button(
            row, text="Stop recording", command=on_stop_recording
        )
        ttk.Button(row, text="Export shell command…", command=on_export).pack(
            side="right"
        )

        status = ttk.Frame(self)
        status.pack(fill="x", padx=4, pady=2)
        self.status_label = ttk.Label(status, text="idle", font="TkHeadingFont")
        self.status_label.pack(side="left")
        self.elapsed_label = ttk.Label(status, text="")
        self.elapsed_label.pack(side="left", padx=10)
        self.error_label = ttk.Label(
            self, text="", foreground="#c00000", wraplength=900, justify="left"
        )
        self.error_label.pack(fill="x", padx=4)

        links = ttk.Frame(self)
        links.pack(fill="x", padx=4, pady=2)
        self.results_button = ttk.Button(
            links, text="Open result folder", command=on_open_results
        )
        self.plots_button = ttk.Button(
            links, text="Open plots folder", command=on_open_plots
        )
        self._links = links
        self.set_interactive(False)
        self.update_state(None)

    def set_interactive(self, interactive: bool) -> None:
        """G-RUN-5: Mark / Stop recording only for interactive experiments."""
        if interactive:
            self.mark_button.pack(side="left", padx=(12, 2))
            self.stop_rec_button.pack(side="left")
        else:
            self.mark_button.pack_forget()
            self.stop_rec_button.pack_forget()

    def update_state(
        self, runner: Runner | None, experiment: str | None = None
    ) -> None:
        """G-RUN-3: status at all times."""
        running = runner is not None and runner.is_running
        self.run_button.state(["disabled"] if running else ["!disabled"])
        self.stop_button.state(["!disabled"] if running else ["disabled"])
        for b in (self.mark_button, self.stop_rec_button):
            b.state(["!disabled"] if running else ["disabled"])
        if runner is None:
            self.status_label.configure(text="idle", foreground="")
            self.elapsed_label.configure(text="")
            self.error_label.configure(text="")
            self._show_links(False)
            return
        name = experiment or runner.experiment
        started = runner.start_time.strftime("%H:%M:%S") if runner.start_time else ""
        elapsed = format_elapsed(runner.elapsed())
        state = runner.state
        if state is RunState.RUNNING:
            text, colour = f"running: {name} (started {started})", "#1f4e9e"
        elif state is RunState.STOPPING:
            since = runner.seconds_since_stop() or 0.0
            sent = "/".join(runner.signals_sent) or "SIGINT"
            text = f"stopping: {name} ({sent} sent {since:.0f} s ago)"
            colour = "#b35c00"
        elif state is RunState.FINISHED:
            text, colour = f"finished OK: {name}", "#207020"
        elif state is RunState.STOPPED:
            text, colour = (
                f"stopped by the user: {name} (exit {runner.returncode})",
                "#b35c00",
            )
        elif state is RunState.FAILED:
            text, colour = f"failed: {name} (exit code {runner.returncode})", "#c00000"
        else:
            text, colour = state.value, ""
        self.status_label.configure(text=text, foreground=colour)
        self.elapsed_label.configure(text=f"elapsed {elapsed}")
        if state is RunState.FAILED:
            lines = runner.error_lines()[-3:] or [runner.last_error()]
            self.error_label.configure(text="\n".join(lines))
        else:
            self.error_label.configure(text="")
        self._show_links(not running)

    def _show_links(self, show: bool) -> None:
        """G-RUN-7: links after a run."""
        if show:
            self.results_button.pack(side="left")
            self.plots_button.pack(side="left", padx=4)
        else:
            self.results_button.pack_forget()
            self.plots_button.pack_forget()
