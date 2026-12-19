"""
Tests for the operator mark input of lia_gas_response_interactive
(setups.lia_setup._watch_for_marks_or_esc): line mode when stdin is not a
terminal, and that terminal mode is still chosen for a TTY.
"""

import io
import os
import queue
import threading

import pytest

import setups.lia_setup as lia_setup
from setups.lia_setup import _watch_for_marks_or_esc


def _drain(q: "queue.Queue[None]") -> int:
    n = 0
    while True:
        try:
            q.get_nowait()
        except queue.Empty:
            return n
        n += 1


def _run(stream, timeout: float = 2.0):
    marks: "queue.Queue[None]" = queue.Queue()
    stop = threading.Event()
    mode = _watch_for_marks_or_esc(marks, stop, stream=stream)
    assert stop.wait(timeout), "watcher never set the stop event"
    return mode, marks, stop


def test_line_mode_marks_on_empty_line_and_mark_and_stops_on_stop():
    stream = io.StringIO("\nmark\n  MARK \r\nnonsense\nstop\n\n")
    mode, marks, _stop = _run(stream)
    assert mode == "lines"
    # Three marks before "stop"; the empty line after "stop" is never read.
    assert _drain(marks) == 3
    assert stream.read() == "\n"


def test_line_mode_stops_on_escape_character():
    mode, marks, _stop = _run(io.StringIO("mark\n\x1b\nmark\n"))
    assert mode == "lines"
    assert _drain(marks) == 1


def test_line_mode_stops_on_eof():
    mode, marks, _stop = _run(io.StringIO("\n\n"))
    assert mode == "lines"
    assert _drain(marks) == 2


@pytest.fixture
def _no_stdin(monkeypatch):
    monkeypatch.setattr(lia_setup.sys, "stdin", None)


@pytest.mark.usefixtures("_no_stdin")
def test_missing_stdin_uses_line_mode_and_stops():
    mode, marks, _stop = _run(None)
    assert mode == "lines"
    assert _drain(marks) == 0


def test_line_mode_reads_marks_from_a_pipe_as_they_arrive():
    read_fd, write_fd = os.pipe()
    with os.fdopen(read_fd, "r") as reader, os.fdopen(write_fd, "w") as writer:
        marks: "queue.Queue[None]" = queue.Queue()
        stop = threading.Event()
        assert _watch_for_marks_or_esc(marks, stop, stream=reader) == "lines"

        writer.write("mark\n")
        writer.flush()
        marks.get(timeout=2.0)  # arrives while the pipe stays open
        assert not stop.is_set()

        writer.write("\n")
        writer.flush()
        marks.get(timeout=2.0)

        writer.write("stop\n")
        writer.flush()
        assert stop.wait(2.0)
        assert _drain(marks) == 0


def test_default_stream_is_sys_stdin(monkeypatch):
    monkeypatch.setattr(lia_setup.sys, "stdin", io.StringIO("mark\nstop\n"))
    mode, marks, _stop = _run(None)
    assert mode == "lines"
    assert _drain(marks) == 1


def test_terminal_stdin_keeps_cbreak_keypress_mode(monkeypatch):
    calls = []

    class _FakeTermios:
        TCSADRAIN = 1

        @staticmethod
        def tcgetattr(fd):
            calls.append(("tcgetattr", fd))
            return "saved"

        @staticmethod
        def tcsetattr(fd, when, settings):
            calls.append(("tcsetattr", fd, settings))

    class _FakeTty:
        @staticmethod
        def setcbreak(fd):
            calls.append(("setcbreak", fd))

    class _FakeTerminal(io.StringIO):
        def isatty(self):
            return True

        def fileno(self):
            return 99

    monkeypatch.setattr(lia_setup, "termios", _FakeTermios)
    monkeypatch.setattr(lia_setup, "tty", _FakeTty)

    # Keypresses, not lines: Enter (\r and \n) marks, Esc stops at once, and
    # the "mark" word is just ignored characters.
    stream = _FakeTerminal("\r\nm\x1b\n")
    mode, marks, _stop = _run(stream)
    assert mode == "tty"
    assert _drain(marks) == 2
    assert stream.read() == "\n"
    # Terminal settings are saved, cbreak is set, and settings are restored.
    deadline = threading.Event()
    for _ in range(100):
        if ("tcsetattr", 99, "saved") in calls:
            break
        deadline.wait(0.01)
    assert calls[0] == ("tcgetattr", 99)
    assert ("setcbreak", 99) in calls
    assert ("tcsetattr", 99, "saved") in calls
