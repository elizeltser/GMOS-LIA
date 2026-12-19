"""GMOS-LIA experiment GUI: main window and wiring of the panels.

Start from the repo root (REQUIREMENTS G-NF-3)::

    .venv/bin/python ate_lia/GUI/app.py [--configs-dir DIR]

The GUI is a front end to ``ate_lia/sources/main.py``: it edits the TOML
config, then runs the CLI in a separate process (``runner.py``). It never talks
to an instrument itself (G-NF-1).
"""

from __future__ import annotations

import sys
from pathlib import Path

TK_MISSING_MESSAGE = (
    "Tkinter is not installed for this Python.\n"
    "Install the system package, then start the GUI again:\n"
    "    sudo apt install python3.14-tk\n"
    "(or python3-tk when Python 3.14 is the system default)."
)

if __name__ == "__main__":
    try:
        import tkinter  # noqa: F401
    except ImportError:
        print(TK_MISSING_MESSAGE, file=sys.stderr)
        raise SystemExit(2)
    if not __package__:
        # Run as a script: import this file as ate_lia.GUI.app instead, so the
        # package's relative imports work.
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        from ate_lia.GUI.app import main as _main

        raise SystemExit(_main())

import argparse  # noqa: E402
import time  # noqa: E402
import tkinter as tk  # noqa: E402
from tkinter import filedialog, messagebox, ttk  # noqa: E402

from . import registry  # noqa: E402
from .config_io import ValidationResult  # noqa: E402
from .paths import DEFAULT_CONFIGS_DIR, REPO_ROOT  # noqa: E402
from .results import ResultTarget, valid_name  # noqa: E402
from .runner import (  # noqa: E402
    DEFAULT_INTERRUPT_TIMEOUT_S,
    DEFAULT_TERMINATE_TIMEOUT_S,
    LockError,
    OutputLine,
    ProcessExit,
    RunState,
    Runner,
)
from .session import (  # noqa: E402
    ConfigSession,
    ExampleFileError,
    RunBlocked,
    is_example_file,
    prepare_run,
)
from .shell_export import append_block  # noqa: E402
from .state import GuiState  # noqa: E402
from .widgets.common import copy_to_clipboard, open_in_file_manager  # noqa: E402
from .widgets.config_form import ConfigForm  # noqa: E402
from .widgets.experiment_panel import ExperimentPanel  # noqa: E402
from .widgets.log_view import LogView  # noqa: E402
from .widgets.output_panel import OutputPanel  # noqa: E402
from .widgets.run_panel import RunPanel  # noqa: E402

POLL_MS = 100
MAX_ITEMS_PER_POLL = 2000


class App:
    def __init__(
        self,
        root: tk.Tk,
        *,
        configs_dir: Path = DEFAULT_CONFIGS_DIR,
        repo_root: Path = REPO_ROOT,
        state: GuiState | None = None,
    ) -> None:
        self.root = root
        self.configs_dir = Path(configs_dir)
        self.repo_root = Path(repo_root)
        self.state = state or GuiState.load()
        self.experiments = registry.load_experiments(self.configs_dir)
        self.session: ConfigSession | None = None
        self.dirty = False
        self.runner: Runner | None = None
        self.run_experiment_name: str | None = None
        self.run_target: ResultTarget | None = None
        self.closing = False
        self._destroyed = False
        self._dialog_open = False
        self._term_offered = False
        self._kill_offered = False
        self._term_sent_at: float | None = None

        root.title("GMOS-LIA experiment GUI")
        root.geometry("1400x900")
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        main = ttk.PanedWindow(root, orient="horizontal")
        main.pack(fill="both", expand=True, padx=4, pady=4)
        self.experiment_panel = ExperimentPanel(
            main,
            self.experiments,
            on_select=self.select_experiment,
            on_open=self.on_open,
            on_save=self.on_save,
            on_save_as=self.on_save_as,
            on_reload=self.on_reload,
        )
        main.add(self.experiment_panel, weight=1)

        right = ttk.PanedWindow(main, orient="vertical")
        main.add(right, weight=4)
        self.form = ConfigForm(right, on_change=self.mark_dirty)
        right.add(self.form, weight=3)

        middle = ttk.Frame(right)
        self.output_panel = OutputPanel(middle, on_change=lambda: None)
        self.output_panel.pack(fill="x")
        self.run_panel = RunPanel(
            middle,
            on_run=self.on_run,
            on_stop=self.on_stop,
            on_mark=self.on_mark,
            on_stop_recording=self.on_stop_recording,
            on_export=self.on_export,
            on_open_results=self.on_open_results,
            on_open_plots=self.on_open_plots,
        )
        self.run_panel.pack(fill="x", pady=(4, 0))
        right.add(middle, weight=0)

        self.log_view = LogView(right)
        right.add(self.log_view, weight=2)

        first = self.state.last_experiment
        if first not in self.experiments:
            first = next(iter(self.experiments))
        self.experiment_panel.select(first)
        self.select_experiment(first, ask=False)
        self.root.after(POLL_MS, self._poll)

    # -- helpers ------------------------------------------------------------------

    def _rel(self, path: Path | None) -> str:
        if path is None:
            return "(none)"
        try:
            return str(Path(path).relative_to(self.repo_root))
        except ValueError:
            return str(path)

    def mark_dirty(self) -> None:
        self.dirty = True
        self.experiment_panel.set_modified(True)

    def _clear_dirty(self) -> None:
        self.dirty = False
        self.experiment_panel.set_modified(False)

    def _error(self, title: str, message: str) -> None:
        messagebox.showerror(title, message, parent=self.root)

    def _ask_save_changes(self) -> bool:
        """True to go on (saved or discarded), False to cancel."""
        if not self.dirty or self.session is None:
            return True
        answer = messagebox.askyesnocancel(
            "Unsaved changes",
            f"Save the changes to {self._rel(self.session.path)}?",
            parent=self.root,
        )
        if answer is None:
            return False
        if answer:
            return self.on_save()
        return True

    # -- experiment and config file -------------------------------------------------

    def select_experiment(self, name: str, ask: bool = True) -> None:
        if self.session is not None and self.session.info.name == name:
            return
        if ask and not self._ask_save_changes():
            if self.session is not None:
                self.experiment_panel.select(self.session.info.name)
            return
        info = self.experiments[name]
        path = self.state.config_file_for(name)  # G-FILE-4
        self._open_session(info, path)

    def _open_session(self, info: registry.ExperimentInfo, path: Path | None) -> None:
        try:
            session = ConfigSession.open(
                info, path, configs_dir=self.configs_dir, repo_root=self.repo_root
            )
        except Exception as exc:  # noqa: BLE001 - shown to the user
            self._error("Open config", f"{self._rel(path)}:\n{exc}")
            if path is None:
                return
            session = ConfigSession.open(
                info, None, configs_dir=self.configs_dir, repo_root=self.repo_root
            )
        self.session = session
        self.form.load(session, locked=info.result_folder_field)
        self.experiment_panel.show(info, session.path, self.repo_root)
        self.output_panel.load(session, self.state.result_names.get(info.name))
        if not (self.runner and self.runner.is_running):
            self.run_panel.set_interactive(info.interactive)
        self._clear_dirty()
        self.state.remember(info.name, session.path)
        self._save_state()
        result = session.validate()
        if not result.ok:  # G-FILE-3: does the file fit this experiment?
            self.form.show_errors(result.message, result.fields)

    def on_open(self) -> None:
        if self.session is None or not self._ask_save_changes():
            return
        initial = self.session.path.parent if self.session.path else self.configs_dir
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Open config",
            initialdir=str(initial),
            filetypes=[("TOML", "*.toml"), ("All", "*")],
        )
        if path:
            self._open_session(self.session.info, Path(path))

    def on_reload(self) -> None:
        if self.session is None or not self._ask_save_changes():
            return
        self._open_session(self.session.info, self.session.path)

    def _collect_and_validate(self) -> ValidationResult | None:
        """Form → session; None if a field cannot be parsed."""
        assert self.session is not None
        errors = self.form.collect()
        if errors:
            return None
        result = self.session.validate()
        if not result.ok:
            self.form.show_errors(result.message, result.fields)
        return result

    def on_save(self) -> bool:
        """G-FILE-2: save to the open file; example files go to Save as."""
        if self.session is None:
            return False
        if self.session.path is None or is_example_file(self.session.path):
            return self.on_save_as()
        return self._save_to(self.session.path)

    def on_save_as(self) -> bool:
        if self.session is None:
            return False
        proposed = self.session.proposed_save_path()
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Save config as",
            initialdir=str(proposed.parent),
            initialfile=proposed.name,
            defaultextension=".toml",
            filetypes=[("TOML", "*.toml")],
        )
        if not path:
            return False
        return self._save_to(Path(path))

    def _save_to(self, path: Path) -> bool:
        assert self.session is not None
        result = self._collect_and_validate()
        if result is None:
            self._error("Save", "Some fields cannot be read; see the red messages.")
            return False
        if not result.ok:
            self._error(
                "Save",
                f"The configuration is not valid, not saved:\n{result.message}",
            )
            return False
        try:
            saved = self.session.save(path)
        except (ExampleFileError, OSError) as exc:
            self._error("Save", str(exc))
            return False
        self._clear_dirty()
        self.experiment_panel.show(self.session.info, saved, self.repo_root)
        self.state.remember(self.session.info.name, saved)
        self._save_state()
        self.log_view.add_gui_message(f"saved {self._rel(saved)}")
        return True

    def _save_state(self) -> None:
        try:
            self.state.save()
        except OSError as exc:
            self.log_view.add_gui_message(f"cannot write {self.state.path}: {exc}")

    # -- running --------------------------------------------------------------------

    def on_run(self) -> None:
        if self.session is None or (self.runner and self.runner.is_running):
            return
        session = self.session
        name = self.output_panel.name
        problem = valid_name(name)
        if problem:
            self._error("Run", problem)
            return
        if self.form.collect():
            self._error("Run", "Some fields cannot be read; see the red messages.")
            return
        session.set_result_name(name)
        self.form.refresh_row("experiment", session.info.result_folder_field or "")
        result = session.validate()
        if not result.ok:  # G-CFG-6: running is blocked
            self.form.show_errors(result.message, result.fields)
            self._error("Run", f"The configuration is not valid:\n{result.message}")
            return
        if session.path is None or is_example_file(session.path):
            messagebox.showinfo(
                "Run",
                "The configuration must be saved to its own file first "
                f"(proposed: {self._rel(session.proposed_save_path())}).",
                parent=self.root,
            )
            if not self.on_save_as():
                return
        target = session.result_target(name)
        if target.exists and not messagebox.askyesno(  # G-OUT-4
            "Result exists",
            f"{target.describe(self.repo_root)} already exists.\n"
            "The run may add to or overwrite these results. Run anyway?",
            parent=self.root,
        ):
            return
        if session.info.touches_instruments and not messagebox.askokcancel(  # G-RUN-2
            "Instruments",
            "This experiment drives the instruments.\n\n"
            "Make sure nothing else is using them: no MCP gmos-operating-point "
            "session, no run from run_experiment.sh or a terminal, no REPL.\n\n"
            "Start the run?",
            parent=self.root,
        ):
            return
        try:
            prepared = prepare_run(session, name, debug=self.log_view.debug_var.get())
        except RunBlocked as exc:
            self._error("Run", str(exc))
            return
        except OSError as exc:
            self._error("Run", f"cannot prepare the run: {exc}")
            return
        self._clear_dirty()
        self.experiment_panel.show(session.info, session.path, self.repo_root)
        self.log_view.clear()
        self.log_view.add_gui_message("$ " + " ".join(prepared.command))
        self.log_view.add_gui_message(f"run record: {self._rel(prepared.record.dir)}")
        try:
            prepared.runner.start()
        except LockError as exc:
            self._error("Run", str(exc))
            return
        except OSError as exc:
            self._error("Run", f"cannot start the process: {exc}")
            return
        self.runner = prepared.runner
        self.run_experiment_name = session.info.name
        self.run_target = prepared.target
        self._term_offered = self._kill_offered = False
        self._term_sent_at = None
        self.run_panel.set_interactive(session.info.interactive)
        self.state.remember(session.info.name, session.path, name)
        self._save_state()
        self.run_panel.update_state(self.runner, self.run_experiment_name)

    def on_stop(self) -> None:
        """G-RUN-4 step 1: SIGINT, so the experiment's cleanup runs."""
        if self.runner is None or not self.runner.is_running:
            return
        self.runner.interrupt()
        self.log_view.add_gui_message("stop: SIGINT sent (cleanup runs in the CLI)")

    def on_mark(self) -> None:
        self._send_key("mark")

    def on_stop_recording(self) -> None:
        self._send_key("stop")

    def _send_key(self, action: str) -> None:
        if self.runner is None or not self.runner.is_running:
            return
        try:
            if action == "mark":
                self.runner.mark()
            else:
                self.runner.stop_recording()
        except (RuntimeError, OSError) as exc:
            self._error("Interactive run", str(exc))
            return
        label = "mark" if action == "mark" else "stop recording"
        self.log_view.add_gui_message(f"sent {label}")

    def _destroy(self) -> None:
        self._destroyed = True
        self.root.destroy()

    def _poll(self) -> None:
        if self._destroyed:
            return
        try:
            self._drain_queue()
            self._check_stop_escalation()
            if self.runner is not None:
                self.run_panel.update_state(self.runner, self.run_experiment_name)
        finally:
            if not self._destroyed:
                self.root.after(POLL_MS, self._poll)

    def _drain_queue(self) -> None:
        runner = self.runner
        if runner is None:
            return
        batch: list[str] = []
        exit_event: ProcessExit | None = None
        for _ in range(MAX_ITEMS_PER_POLL):
            try:
                item = runner.queue.get_nowait()
            except Exception:  # queue.Empty
                break
            if isinstance(item, OutputLine):
                batch.append(item.text)
            else:
                exit_event = item
                break
        if batch:
            self.log_view.add_lines(batch)
        if exit_event is not None:
            self._on_exit(exit_event)

    def _on_exit(self, event: ProcessExit) -> None:
        self.log_view.add_gui_message(
            f"process ended: {event.state.value} (exit code {event.returncode})"
        )
        if event.state is RunState.FAILED and self.runner is not None:
            self.log_view.add_gui_message(f"last error: {self.runner.last_error()}")
        if self.runner is not None:
            self.run_panel.update_state(self.runner, self.run_experiment_name)
        if self.session is not None:
            self.run_panel.set_interactive(self.session.info.interactive)
        if self.closing:
            self._destroy()

    def _check_stop_escalation(self) -> None:
        """G-RUN-4: offer SIGTERM after the timeout, then SIGKILL."""
        runner = self.runner
        if runner is None or not runner.is_running or self._dialog_open:
            return
        since = runner.seconds_since_stop()
        if since is None:
            return
        if not self._term_offered and since >= DEFAULT_INTERRUPT_TIMEOUT_S:
            self._term_offered = True
            self._dialog_open = True
            try:
                if messagebox.askyesno(
                    "Process still running",
                    f"The run is still alive {since:.0f} s after SIGINT.\n"
                    "Send SIGTERM?",
                    parent=self.root,
                ):
                    runner.terminate()
                    self._term_sent_at = time.monotonic()
                    self.log_view.add_gui_message("SIGTERM sent")
                else:
                    # Wait another timeout; no second SIGINT, which could
                    # interrupt the cleanup itself.
                    self._term_offered = False
                    runner.restart_stop_timer()
            finally:
                self._dialog_open = False
            return
        if self._term_sent_at is not None and not self._kill_offered:
            if time.monotonic() - self._term_sent_at >= DEFAULT_TERMINATE_TIMEOUT_S:
                self._kill_offered = True
                self._dialog_open = True
                try:
                    if messagebox.askyesno(
                        "Process still running",
                        "The run did not end after SIGTERM.\n\n"
                        "Send SIGKILL? WARNING: no cleanup runs, the instruments "
                        "may be left energized (heaters, SCU outputs). Check them "
                        "by hand afterwards.",
                        icon="warning",
                        parent=self.root,
                    ):
                        runner.kill()
                        self.log_view.add_gui_message(
                            "SIGKILL sent: check the instruments by hand"
                        )
                    else:
                        self._kill_offered = False
                        self._term_sent_at = time.monotonic()
                finally:
                    self._dialog_open = False

    # -- results and export ----------------------------------------------------

    def _target(self) -> ResultTarget | None:
        if self.run_target is not None:
            return self.run_target
        if self.session is not None and not valid_name(self.output_panel.name):
            return self.session.result_target(self.output_panel.name)
        return None

    def on_open_results(self) -> None:
        target = self._target()
        if target is not None:
            err = open_in_file_manager(target.results_dir)
            if err:
                self._error("Open folder", err)

    def on_open_plots(self) -> None:
        target = self._target()
        if target is not None:
            err = open_in_file_manager(target.plots_dir)
            if err:
                self._error("Open folder", err)

    def on_export(self) -> None:
        """G-RUN-8: show/copy the command; append a run_experiment.sh block."""
        if self.session is None:
            return
        session = self.session
        name = self.output_panel.name
        if not valid_name(name) and not self.form.collect():
            session.set_result_name(name)
        command = session.command_line()
        block = session.shell_block()
        copy_to_clipboard(self.root, command)
        notes = []
        if self.dirty:
            notes.append(
                "The form has unsaved changes: save before running the command."
            )
        if session.path is None or is_example_file(session.path):
            notes.append(
                "The config is an example file (or none): the command uses it as it is."
            )

        dialog = tk.Toplevel(self.root)
        dialog.title("Export shell command")
        dialog.transient(self.root)
        ttk.Label(
            dialog, text="Command (copied to the clipboard), run from the repo root:"
        ).pack(anchor="w", padx=6, pady=(6, 0))
        cmd_text = tk.Text(dialog, height=3, width=110, font="TkFixedFont", wrap="word")
        cmd_text.insert("1.0", command)
        cmd_text.pack(fill="x", padx=6)
        ttk.Label(dialog, text="run_experiment.sh block:").pack(
            anchor="w", padx=6, pady=(6, 0)
        )
        block_text = tk.Text(
            dialog, height=5, width=110, font="TkFixedFont", wrap="none"
        )
        block_text.insert("1.0", block)
        block_text.pack(fill="x", padx=6)
        for note in notes:
            ttk.Label(dialog, text=note, foreground="#b35c00").pack(anchor="w", padx=6)
        buttons = ttk.Frame(dialog)
        buttons.pack(fill="x", pady=6)
        script = self.repo_root / "run_experiment.sh"

        def append() -> None:
            if not script.is_file():
                self._error("Append", f"{script} does not exist.")
                return
            if not messagebox.askyesno(
                "Append to run_experiment.sh",
                f"Append this block to {script.name} as the one active experiment?\n"
                'Earlier active "$PYTHON"/echo lines are commented out; a backup '
                f"{script.name}.bak is written first.",
                parent=dialog,
            ):
                return
            try:
                backup = append_block(script, block)
            except OSError as exc:
                self._error("Append", str(exc))
                return
            self.log_view.add_gui_message(
                f"appended block to {script.name} (backup {backup.name})"
            )
            dialog.destroy()

        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(
            side="right", padx=6
        )
        ttk.Button(buttons, text="Append to run_experiment.sh", command=append).pack(
            side="right"
        )
        ttk.Button(
            buttons, text="Copy block", command=lambda: copy_to_clipboard(dialog, block)
        ).pack(side="right", padx=6)
        ttk.Button(
            buttons,
            text="Copy command",
            command=lambda: copy_to_clipboard(dialog, command),
        ).pack(side="right")

    # -- closing ---------------------------------------------------------------------

    def on_close(self) -> None:
        """G-NF-2: never leave an orphan process holding the instruments."""
        if self.runner is not None and self.runner.is_running:
            if not messagebox.askyesno(
                "Run in progress",
                "A run is in progress. Stop it (SIGINT, cleanup runs) and close "
                "when it has ended?",
                parent=self.root,
            ):
                return
            self.closing = True
            self.on_stop()
            self.log_view.add_gui_message("closing after the run has stopped")
            return
        if not self._ask_save_changes():
            return
        self._save_state()
        self._destroy()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="GMOS-LIA experiment GUI")
    parser.add_argument(
        "--configs-dir",
        type=Path,
        default=DEFAULT_CONFIGS_DIR,
        help="folder of the experiment TOML files (default: ate_lia/configs); G-FILE-0",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    configs_dir: Path = args.configs_dir.absolute()
    if not configs_dir.is_dir():
        print(f"configs folder not found: {configs_dir}", file=sys.stderr)
        return 2
    root = tk.Tk()
    App(root, configs_dir=configs_dir)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
