"""Start, watch and stop the CLI process (REQUIREMENTS §5.5, G-RUN-2..6, G-NF-2).

* ``Runner`` starts a command (normally ``shell_export.build_command(...)``;
  tests pass a fake CLI) in its own process group, with ``cwd`` = repo root,
  ``PYTHONUNBUFFERED=1`` and ``PYVISA_LIBRARY=@py``. A worker thread reads the
  merged stdout/stderr line by line into ``Runner.queue``; the UI thread only
  reads that queue.
* PTY mode (interactive experiments) runs the process on a pseudo-terminal, so
  the experiment's ``termios`` cbreak key reading works. ``mark()`` writes
  Enter, ``stop_recording()`` writes Esc.
* Stop sequence (G-RUN-4): ``interrupt()`` (SIGINT, so ``KeyboardInterrupt``
  runs the experiment's cleanup), then ``terminate()`` (SIGTERM), then
  ``kill()`` (SIGKILL, may leave instruments energized). Every signal goes to
  the whole process group. ``stop()`` runs the full sequence, blocking.
* ``RunLock`` is the lock file ``<repo>/.gui_run.lock`` (G-RUN-2).
* ``RunRecord`` is ``Results/_gui_runs/<YYYYMMDD_HHMMSS>_<experiment>/`` with the
  command line, the config copy, ``output.log`` and the exit status (G-RUN-6).

No toolkit import.
"""

from __future__ import annotations

import collections
import enum
import json
import os
import pty
import queue
import re
import shlex
import shutil
import signal
import subprocess
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import IO, Sequence

from .paths import GUI_RUNS_DIRNAME, LOCK_FILENAME, RESULTS_DIRNAME

DEFAULT_INTERRUPT_TIMEOUT_S = 30.0
DEFAULT_TERMINATE_TIMEOUT_S = 10.0


class KeyMode(enum.Enum):
    """How marks and stops reach an interactive experiment.

    ``PTY``: the process runs on a pseudo-terminal; mark = Enter, stop = Esc
    (works with the CLI on master today, which reads keys in cbreak mode).
    ``LINES``: stdin is a pipe; mark = ``mark\\n``, stop = ``stop\\n`` (the
    line mode of ``lia_gas_response_interactive`` on branch ``cli-support``).
    ``NONE``: stdin is ``/dev/null``; no keys can be sent.
    """

    NONE = "none"
    PTY = "pty"
    LINES = "lines"


# Bytes written per action. Mark and stop are always separate writes: a stop
# that arrives in the same sample cycle as a mark makes the CLI drop that mark.
KEY_BYTES: dict[KeyMode, dict[str, bytes]] = {
    KeyMode.PTY: {"mark": b"\n", "stop": b"\x1b"},
    KeyMode.LINES: {"mark": b"mark\n", "stop": b"stop\n"},
}
MARK = KEY_BYTES[KeyMode.PTY]["mark"]
STOP_RECORDING = KEY_BYTES[KeyMode.PTY]["stop"]

LOG_LINE_RE = re.compile(r"^\d\d:\d\d:\d\d \[(DEBUG|INFO|WARNING|ERROR|CRITICAL)\] ")
LEVELS: tuple[str, ...] = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


def line_level(text: str) -> str | None:
    """The logging level of a CLI log line (``HH:MM:SS [LEVEL] name: msg``)."""
    m = LOG_LINE_RE.match(text)
    return m.group(1) if m else None


class RunState(enum.Enum):
    IDLE = "idle"
    RUNNING = "running"
    STOPPING = "stopping"
    FINISHED = "finished OK"
    FAILED = "failed"
    STOPPED = "stopped by the user"


@dataclass(frozen=True)
class OutputLine:
    text: str


@dataclass(frozen=True)
class ProcessExit:
    returncode: int
    state: RunState


# --- lock file ---------------------------------------------------------------


class LockError(RuntimeError):
    """Another run (this or another GUI instance) holds the lock."""


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class RunLock:
    """``<repo>/.gui_run.lock``: GUI PID, child PID and experiment, one
    ``key=value`` per line. A lock whose PIDs are all dead is stale and is
    replaced."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._held = False

    @classmethod
    def for_repo(cls, repo_root: Path) -> RunLock:
        return cls(Path(repo_root) / LOCK_FILENAME)

    def read(self) -> dict[str, str] | None:
        try:
            text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        info: dict[str, str] = {}
        for line in text.splitlines():
            key, sep, value = line.partition("=")
            if sep:
                info[key.strip()] = value.strip()
        return info

    def holder_alive(self, info: dict[str, str] | None = None) -> bool:
        info = self.read() if info is None else info
        if not info:
            return False
        for key in ("pid", "child_pid"):
            try:
                if pid_alive(int(info.get(key, "0"))):
                    return True
            except ValueError:
                continue
        return False

    def acquire(self, experiment: str) -> None:
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                info = self.read()
                if self.holder_alive(info):
                    raise LockError(
                        f"another run is active: experiment "
                        f"{(info or {}).get('experiment', '?')}, "
                        f"PID {(info or {}).get('pid', '?')} ({self.path})"
                    ) from None
                try:
                    self.path.unlink()  # stale
                except FileNotFoundError:
                    pass
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(self._content(experiment, None))
            self._held = True
            return
        raise LockError(f"could not create {self.path}")

    def _content(self, experiment: str, child_pid: int | None) -> str:
        lines = [
            f"pid={os.getpid()}",
            f"experiment={experiment}",
            f"started={datetime.now().isoformat(timespec='seconds')}",
        ]
        if child_pid is not None:
            lines.insert(1, f"child_pid={child_pid}")
        return "\n".join(lines) + "\n"

    def set_child(self, experiment: str, child_pid: int) -> None:
        if self._held:
            self.path.write_text(self._content(experiment, child_pid), encoding="utf-8")

    def release(self) -> None:
        if not self._held:
            return
        self._held = False
        info = self.read()
        if info is not None and info.get("pid") == str(os.getpid()):
            try:
                self.path.unlink()
            except FileNotFoundError:
                pass

    @property
    def held(self) -> bool:
        return self._held


# --- run record ----------------------------------------------------------------


class RunRecord:
    """``Results/_gui_runs/<YYYYMMDD_HHMMSS>_<experiment>/``."""

    def __init__(self, directory: Path) -> None:
        self.dir = Path(directory)

    @classmethod
    def create(
        cls,
        repo_root: Path,
        experiment: str,
        command: Sequence[str],
        config_path: Path | None,
        *,
        now: datetime | None = None,
        extra_env: dict[str, str] | None = None,
    ) -> RunRecord:
        now = now or datetime.now()
        base = Path(repo_root) / RESULTS_DIRNAME / GUI_RUNS_DIRNAME
        name = f"{now:%Y%m%d_%H%M%S}_{experiment}"
        directory = base / name
        n = 2
        while directory.exists():
            directory = base / f"{name}_{n}"
            n += 1
        directory.mkdir(parents=True)
        record = cls(directory)
        env_text = " ".join(f"{k}={v}" for k, v in (extra_env or {}).items())
        (directory / "command.txt").write_text(
            f"# cwd: {Path(repo_root)}\n"
            f"# started: {now.isoformat(timespec='seconds')}\n"
            f"{env_text + ' ' if env_text else ''}{shlex.join(list(command))}\n",
            encoding="utf-8",
        )
        if config_path is not None and Path(config_path).is_file():
            # Until main.py writes config_used.toml itself (G-RUN-6).
            shutil.copyfile(config_path, directory / "config.toml")
        return record

    @property
    def log_path(self) -> Path:
        return self.dir / "output.log"

    def write_exit(
        self,
        state: RunState,
        returncode: int | None,
        started: datetime | None,
        ended: datetime | None,
        last_error: str = "",
    ) -> None:
        data = {
            "state": state.name,
            "returncode": returncode,
            "started": started.isoformat(timespec="seconds") if started else None,
            "ended": ended.isoformat(timespec="seconds") if ended else None,
            "last_error": last_error,
        }
        (self.dir / "exit_status.json").write_text(
            json.dumps(data, indent=2) + "\n", encoding="utf-8"
        )


# --- runner --------------------------------------------------------------------


def run_environment(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    env["PYVISA_LIBRARY"] = "@py"
    if extra:
        env.update(extra)
    return env


class Runner:
    """One run of one command. Create a new ``Runner`` for each run."""

    def __init__(
        self,
        command: Sequence[str],
        *,
        cwd: Path,
        experiment: str = "",
        pty_mode: bool = False,
        key_mode: KeyMode | None = None,
        env: dict[str, str] | None = None,
        record: RunRecord | None = None,
        lock: RunLock | None = None,
        log_path: Path | None = None,
    ) -> None:
        self.command = list(command)
        self.cwd = Path(cwd)
        self.experiment = experiment
        if key_mode is None:
            key_mode = KeyMode.PTY if pty_mode else KeyMode.NONE
        self.key_mode = key_mode
        self.pty_mode = key_mode is KeyMode.PTY
        self.env = run_environment(env)
        self.record = record
        self.lock = lock
        self.log_path = log_path or (record.log_path if record else None)
        self.queue: queue.Queue[OutputLine | ProcessExit] = queue.Queue()
        self.state = RunState.IDLE
        self.returncode: int | None = None
        self.start_time: datetime | None = None
        self.end_time: datetime | None = None
        self.stop_requested_at: float | None = None  # time.monotonic()
        self.signals_sent: list[str] = []
        self._start_mono: float | None = None
        self._end_mono: float | None = None
        self._proc: subprocess.Popen[bytes] | None = None
        self._pty_master: int | None = None
        self._pty_lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._errors: collections.deque[str] = collections.deque(maxlen=30)
        self._tail: collections.deque[str] = collections.deque(maxlen=30)
        self._done = threading.Event()
        self._in_traceback = False

    # -- start ------------------------------------------------------------------

    def start(self) -> None:
        if self.state is not RunState.IDLE:
            raise RuntimeError("a Runner runs once; create a new one")
        if self.lock is not None and not self.lock.held:
            self.lock.acquire(self.experiment)
        try:
            self._spawn()
        except BaseException:
            if self.lock is not None:
                self.lock.release()
            raise
        if self.lock is not None and self._proc is not None:
            self.lock.set_child(self.experiment, self._proc.pid)
        self.state = RunState.RUNNING
        self.start_time = datetime.now()
        self._start_mono = time.monotonic()
        self._thread = threading.Thread(
            target=self._read_output, name="gui-runner-reader", daemon=True
        )
        self._thread.start()

    def _spawn(self) -> None:
        if self.pty_mode:
            master, slave = pty.openpty()
            try:
                self._proc = subprocess.Popen(
                    self.command,
                    cwd=self.cwd,
                    env=self.env,
                    stdin=slave,
                    stdout=slave,
                    stderr=slave,
                    start_new_session=True,
                    close_fds=True,
                )
            except BaseException:
                os.close(master)
                raise
            finally:
                os.close(slave)
            self._pty_master = master
        else:
            self._proc = subprocess.Popen(
                self.command,
                cwd=self.cwd,
                env=self.env,
                stdin=(
                    subprocess.PIPE
                    if self.key_mode is KeyMode.LINES
                    else subprocess.DEVNULL
                ),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                close_fds=True,
            )

    # -- output -----------------------------------------------------------------

    def _read_output(self) -> None:
        log: IO[str] | None = None
        try:
            if self.log_path is not None:
                self.log_path.parent.mkdir(parents=True, exist_ok=True)
                log = open(self.log_path, "w", encoding="utf-8", buffering=1)
            for text in self._lines():
                if log is not None:
                    log.write(text + "\n")
                self._note_line(text)
                self.queue.put(OutputLine(text))
        finally:
            assert self._proc is not None
            returncode = self._proc.wait()
            self._finish(returncode)
            if log is not None:
                log.close()

    def _lines(self):
        assert self._proc is not None
        if self._pty_master is None:
            assert self._proc.stdout is not None
            for raw in iter(self._proc.stdout.readline, b""):
                yield _decode(raw)
            self._proc.stdout.close()
            return
        buffer = b""
        master = self._pty_master
        while True:
            try:
                chunk = os.read(master, 4096)
            except OSError:  # EIO: every slave fd is closed (process gone)
                break
            if not chunk:
                break
            buffer += chunk
            *complete, buffer = buffer.split(b"\n")
            for raw in complete:
                yield _decode(raw)
        if buffer:
            yield _decode(buffer)
        with self._pty_lock:
            os.close(master)
            self._pty_master = None

    def _note_line(self, text: str) -> None:
        self._tail.append(text)
        level = line_level(text)
        if level in ("ERROR", "CRITICAL"):
            self._errors.append(text)
        elif text.startswith("Traceback (most recent call last)"):
            self._in_traceback = True
            self._errors.append(text)
        elif self._in_traceback and text and not text[0].isspace():
            # First unindented line after a traceback: "SomeError: message".
            self._in_traceback = False
            self._errors.append(text)

    def _finish(self, returncode: int) -> None:
        if self._proc is not None and self._proc.stdin is not None:
            with self._pty_lock:
                try:
                    self._proc.stdin.close()
                except OSError:
                    pass
        self.returncode = returncode
        self.end_time = datetime.now()
        self._end_mono = time.monotonic()
        if self.stop_requested_at is not None:
            self.state = RunState.STOPPED
        elif returncode == 0:
            self.state = RunState.FINISHED
        else:
            self.state = RunState.FAILED
        if self.record is not None:
            try:
                self.record.write_exit(
                    self.state,
                    returncode,
                    self.start_time,
                    self.end_time,
                    self.last_error(),
                )
            except OSError:
                pass
        if self.lock is not None:
            self.lock.release()
        self._done.set()
        self.queue.put(ProcessExit(returncode, self.state))

    # -- status -----------------------------------------------------------------

    @property
    def pid(self) -> int | None:
        return self._proc.pid if self._proc else None

    @property
    def is_running(self) -> bool:
        return self.state in (RunState.RUNNING, RunState.STOPPING)

    def elapsed(self) -> float:
        if self._start_mono is None:
            return 0.0
        end = self._end_mono if self._end_mono is not None else time.monotonic()
        return end - self._start_mono

    def seconds_since_stop(self) -> float | None:
        if self.stop_requested_at is None:
            return None
        return time.monotonic() - self.stop_requested_at

    def restart_stop_timer(self) -> None:
        """Count the stop timeout again from now, without sending a signal."""
        if self.stop_requested_at is not None:
            self.stop_requested_at = time.monotonic()

    def last_error(self) -> str:
        """The last ERROR/traceback line, else the last output line."""
        if self._errors:
            return self._errors[-1]
        return self._tail[-1] if self._tail else ""

    def error_lines(self) -> list[str]:
        return list(self._errors)

    def wait(self, timeout: float | None = None) -> int | None:
        """Wait until the process has exited and its output is read."""
        if not self._done.wait(timeout):
            return None
        return self.returncode

    # -- signals ----------------------------------------------------------------

    def _signal(self, sig: signal.Signals) -> bool:
        if self._proc is None or self._done.is_set():
            return False
        self.signals_sent.append(sig.name)
        try:
            os.killpg(self._proc.pid, sig)
        except ProcessLookupError:
            return False
        return True

    def interrupt(self) -> bool:
        """SIGINT to the process group: the experiment's cleanup runs."""
        if self.stop_requested_at is None:
            self.stop_requested_at = time.monotonic()
        if self.state is RunState.RUNNING:
            self.state = RunState.STOPPING
        return self._signal(signal.SIGINT)

    def terminate(self) -> bool:
        if self.stop_requested_at is None:
            self.stop_requested_at = time.monotonic()
        return self._signal(signal.SIGTERM)

    def kill(self) -> bool:
        """SIGKILL: no cleanup runs, instruments may stay energized."""
        if self.stop_requested_at is None:
            self.stop_requested_at = time.monotonic()
        return self._signal(signal.SIGKILL)

    def stop(
        self,
        interrupt_timeout: float = DEFAULT_INTERRUPT_TIMEOUT_S,
        terminate_timeout: float = DEFAULT_TERMINATE_TIMEOUT_S,
        allow_kill: bool = True,
    ) -> int | None:
        """The whole G-RUN-4 sequence, blocking (used when the GUI closes)."""
        if not self.is_running:
            return self.returncode
        self.interrupt()
        if self.wait(interrupt_timeout) is not None:
            return self.returncode
        self.terminate()
        if self.wait(terminate_timeout) is not None:
            return self.returncode
        if allow_kill:
            self.kill()
            return self.wait(5.0)
        return None

    # -- interactive keys -------------------------------------------------------

    def _write_key(self, action: str) -> None:
        if self.key_mode is KeyMode.NONE:
            raise RuntimeError("this run accepts no keys (not an interactive run)")
        data = KEY_BYTES[self.key_mode][action]
        with self._pty_lock:
            if self.key_mode is KeyMode.PTY:
                if self._pty_master is None:
                    raise RuntimeError("the process has ended")
                os.write(self._pty_master, data)
                return
            assert self._proc is not None
            stdin = self._proc.stdin
            if stdin is None or stdin.closed or self._done.is_set():
                raise RuntimeError("the process has ended")
            try:
                stdin.write(data)
                stdin.flush()
            except (BrokenPipeError, ValueError):
                raise RuntimeError("the process has ended") from None

    def mark(self) -> None:
        """Mark an event (``lia_gas_response_interactive``): one write."""
        self._write_key("mark")

    def stop_recording(self) -> None:
        """Stop recording and start the analysis: one write, never merged
        with a mark."""
        self._write_key("stop")


def _decode(raw: bytes) -> str:
    return raw.decode("utf-8", errors="replace").rstrip("\r\n").replace("\r", "")
