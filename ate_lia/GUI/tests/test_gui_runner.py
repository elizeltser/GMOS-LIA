"""runner: process start / output / stop / PTY keys, with a fake CLI.

Never starts the real CLI: every command is ``fake_cli.py``; the repo root of
every run (cwd, lock file, Results/_gui_runs) is tmp_path.
"""

import json
import os
import queue
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest

from ate_lia.GUI.runner import (
    KeyMode,
    LockError,
    OutputLine,
    ProcessExit,
    RunLock,
    RunRecord,
    RunState,
    Runner,
    line_level,
    pid_alive,
)

FAKE = str(Path(__file__).with_name("fake_cli.py"))


def _cmd(*extra):
    return [sys.executable, FAKE, "--experiment", "fake_exp", *extra]


def _drain(runner, timeout=15.0):
    """Collect output lines until the exit event."""
    lines = []
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            item = runner.queue.get(timeout=0.1)
        except queue.Empty:
            continue
        if isinstance(item, ProcessExit):
            return lines, item
        assert isinstance(item, OutputLine)
        lines.append(item.text)
    raise AssertionError(f"no exit within {timeout}s; got {lines}")


def _wait_for(runner, needle, timeout=10.0):
    lines = []
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            item = runner.queue.get(timeout=0.1)
        except queue.Empty:
            continue
        if isinstance(item, OutputLine):
            lines.append(item.text)
            if needle in item.text:
                return lines
        else:
            raise AssertionError(f"exited before {needle!r}: {lines}")
    raise AssertionError(f"{needle!r} not seen: {lines}")


def test_line_level():
    assert line_level("12:01:02 [INFO] main: hello") == "INFO"
    assert line_level("12:01:02 [WARNING] x: y") == "WARNING"
    assert line_level("Traceback (most recent call last):") is None


def test_normal_run_output_env_cwd_and_record(tmp_path):
    record = RunRecord.create(tmp_path, "fake_exp", _cmd(), None)
    runner = Runner(
        _cmd("--lines", "3"),
        cwd=tmp_path,
        experiment="fake_exp",
        record=record,
        lock=RunLock.for_repo(tmp_path),
    )
    runner.start()
    assert runner.is_running
    assert (tmp_path / ".gui_run.lock").exists()
    lines, exit_ = _drain(runner)
    assert exit_.returncode == 0 and exit_.state is RunState.FINISHED
    assert runner.state is RunState.FINISHED
    text = "\n".join(lines)
    assert f"cwd={tmp_path}" in text
    assert "PYTHONUNBUFFERED=1 PYVISA_LIBRARY=@py" in text
    assert "stdout line isatty=False" in text  # stdout merged with stderr
    steps = [ln for ln in lines if "step " in ln]
    assert [s.split("step ")[1] for s in steps] == ["1/3", "2/3", "3/3"]
    assert lines[-1].endswith("Experiment complete.")
    assert not (tmp_path / ".gui_run.lock").exists()
    assert record.log_path.read_text().splitlines() == lines
    status = json.loads((record.dir / "exit_status.json").read_text())
    assert status["state"] == "FINISHED" and status["returncode"] == 0
    assert runner.elapsed() > 0


def test_failed_run_reports_last_error(tmp_path):
    runner = Runner(_cmd("--exit-code", "3"), cwd=tmp_path)
    runner.start()
    _, exit_ = _drain(runner)
    assert exit_.returncode == 3 and exit_.state is RunState.FAILED
    assert "measurement failed with code 3" in runner.last_error()


def test_interrupt_runs_cleanup(tmp_path):
    runner = Runner(_cmd("--duration", "60", "--lines", "2"), cwd=tmp_path)
    runner.start()
    _wait_for(runner, "step 1/2")
    assert runner.interrupt()
    assert runner.state is RunState.STOPPING
    lines, exit_ = _drain(runner)
    assert any("cleanup, instruments de-energized" in ln for ln in lines)
    assert exit_.state is RunState.STOPPED
    assert runner.signals_sent == ["SIGINT"]


def test_escalation_to_sigterm(tmp_path):
    runner = Runner(_cmd("--ignore-sigint"), cwd=tmp_path)
    runner.start()
    _wait_for(runner, "step 3/3")
    runner.interrupt()
    assert runner.wait(0.5) is None  # SIGINT ignored: still running
    assert runner.seconds_since_stop() is not None
    runner.terminate()
    assert runner.wait(5) == -15
    assert runner.state is RunState.STOPPED


def test_stop_sequence_ends_with_kill(tmp_path):
    runner = Runner(_cmd("--ignore-sigint", "--ignore-sigterm"), cwd=tmp_path)
    runner.start()
    _wait_for(runner, "step 3/3")
    rc = runner.stop(interrupt_timeout=0.3, terminate_timeout=0.3)
    assert rc == -9
    assert runner.signals_sent == ["SIGINT", "SIGTERM", "SIGKILL"]
    assert not runner.is_running


def test_stop_without_kill_leaves_process(tmp_path):
    runner = Runner(_cmd("--ignore-sigint", "--ignore-sigterm"), cwd=tmp_path)
    runner.start()
    _wait_for(runner, "step 3/3")
    assert runner.stop(0.2, 0.2, allow_kill=False) is None
    assert runner.is_running
    runner.kill()
    assert runner.wait(5) == -9


def test_signal_reaches_whole_process_group(tmp_path):
    pidfile = tmp_path / "child.pid"
    runner = Runner(
        _cmd("--duration", "60", "--spawn-child", str(pidfile)), cwd=tmp_path
    )
    runner.start()
    _wait_for(runner, "spawned child")
    child = int(pidfile.read_text())
    assert pid_alive(child)
    runner.interrupt()
    assert runner.wait(10) is not None
    deadline = time.monotonic() + 5
    while pid_alive(child) and time.monotonic() < deadline:
        time.sleep(0.05)
        try:
            os.waitpid(child, os.WNOHANG)
        except ChildProcessError:
            pass
    assert not pid_alive(child)


def test_pty_mode_marks_and_stop(tmp_path):
    runner = Runner(_cmd("--interactive"), cwd=tmp_path, pty_mode=True)
    runner.start()
    seen = _wait_for(runner, "Recording: Enter = mark")
    assert any("isatty=True" in ln for ln in seen)
    runner.mark()
    _wait_for(runner, "Marked mark_1")
    runner.mark()
    _wait_for(runner, "Marked mark_2")
    runner.stop_recording()
    lines, exit_ = _drain(runner)
    assert any("after 2 mark(s)" in ln for ln in lines)
    assert exit_.state is RunState.FINISHED
    with pytest.raises(RuntimeError):
        runner.mark()


def test_pty_mode_interrupt(tmp_path):
    runner = Runner(_cmd("--duration", "60"), cwd=tmp_path, pty_mode=True)
    runner.start()
    _wait_for(runner, "step 1/3")
    runner.interrupt()
    lines, exit_ = _drain(runner)
    assert any("cleanup" in ln for ln in lines)
    assert exit_.state is RunState.STOPPED


def test_interactive_without_pty_fails(tmp_path):
    runner = Runner(_cmd("--interactive"), cwd=tmp_path)
    runner.start()
    _, exit_ = _drain(runner)
    assert exit_.state is RunState.FAILED
    assert runner.last_error().startswith("termios.error")
    with pytest.raises(RuntimeError):
        runner.mark()


def test_runner_runs_once(tmp_path):
    runner = Runner(_cmd("--lines", "0"), cwd=tmp_path)
    runner.start()
    _drain(runner)
    with pytest.raises(RuntimeError):
        runner.start()


def _info(lock):
    info = lock.read()
    assert info is not None
    return info


def test_lock_blocks_second_run_and_clears_stale(tmp_path):
    lock = RunLock.for_repo(tmp_path)
    lock.acquire("a")
    assert _info(lock)["experiment"] == "a"
    with pytest.raises(LockError, match="experiment a"):
        RunLock.for_repo(tmp_path).acquire("b")
    second = Runner(_cmd(), cwd=tmp_path, lock=RunLock.for_repo(tmp_path))
    with pytest.raises(LockError):
        second.start()
    assert second.state is RunState.IDLE
    lock.release()
    assert not lock.path.exists()

    # Stale lock: holder PIDs dead.
    lock.path.write_text("pid=999999999\nchild_pid=999999998\nexperiment=old\n")
    fresh = RunLock.for_repo(tmp_path)
    fresh.acquire("new")
    assert _info(fresh)["experiment"] == "new"
    fresh.release()


def test_lock_records_child_pid(tmp_path):
    lock = RunLock.for_repo(tmp_path)
    runner = Runner(_cmd("--duration", "60"), cwd=tmp_path, experiment="x", lock=lock)
    runner.start()
    _wait_for(runner, "step 1/3")
    info = _info(lock)
    assert info["child_pid"] == str(runner.pid)
    assert info["pid"] == str(os.getpid())
    runner.interrupt()
    runner.wait(10)
    assert not lock.path.exists()


def test_run_record_layout(tmp_path):
    cfg = tmp_path / "c.toml"
    cfg.write_text("[experiment]\nsettle = 1.0\n")
    now = datetime(2026, 12, 19, 10, 11, 12)
    r1 = RunRecord.create(
        tmp_path,
        "noise_spectrum",
        ["a", "b c"],
        cfg,
        now=now,
        extra_env={"PYVISA_LIBRARY": "@py"},
    )
    r2 = RunRecord.create(tmp_path, "noise_spectrum", ["a"], None, now=now)
    assert (
        r1.dir == tmp_path / "Results" / "_gui_runs" / "20261219_101112_noise_spectrum"
    )
    assert r2.dir.name == "20261219_101112_noise_spectrum_2"
    assert (r1.dir / "config.toml").read_text() == cfg.read_text()
    assert "PYVISA_LIBRARY=@py a 'b c'" in (r1.dir / "command.txt").read_text()
    assert not (r2.dir / "config.toml").exists()


def test_line_mode_marks_and_stop(tmp_path):
    runner = Runner(_cmd("--line-mode"), cwd=tmp_path, key_mode=KeyMode.LINES)
    assert not runner.pty_mode
    runner.start()
    _wait_for(runner, "Recording (line mode)")
    runner.mark()
    runner.mark()
    runner.stop_recording()
    lines, exit_ = _drain(runner)
    assert [ln.split("Marked ")[1] for ln in lines if "Marked" in ln] == [
        "mark_1",
        "mark_2",
    ]
    assert not any("ignored input" in ln for ln in lines)
    assert any("after 2 mark(s)" in ln for ln in lines)
    assert exit_.state is RunState.FINISHED
    with pytest.raises(RuntimeError):
        runner.mark()


def test_key_writes_are_separate(tmp_path, monkeypatch):
    """Mark and stop are never merged into one write."""
    import ate_lia.GUI.runner as runner_mod

    writes = []
    real_write = os.write

    def spy(fd, data):
        writes.append(bytes(data))
        return real_write(fd, data)

    monkeypatch.setattr(runner_mod.os, "write", spy)
    runner = Runner(_cmd("--interactive"), cwd=tmp_path, pty_mode=True)
    assert runner.key_mode is KeyMode.PTY
    runner.start()
    _wait_for(runner, "Recording: Enter = mark")
    runner.mark()
    runner.stop_recording()
    _drain(runner)
    assert writes == [b"\n", b"\x1b"]


def test_no_keys_for_plain_runs(tmp_path):
    runner = Runner(_cmd("--lines", "0"), cwd=tmp_path)
    assert runner.key_mode is KeyMode.NONE
    runner.start()
    _drain(runner)
    with pytest.raises(RuntimeError, match="no keys"):
        runner.mark()
