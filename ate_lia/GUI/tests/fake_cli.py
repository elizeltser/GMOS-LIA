"""A stand-in for ``ate_lia/sources/main.py`` used by the runner tests.

It touches no instrument. It logs in the CLI's format
(``HH:MM:SS [LEVEL] name: msg``) to stderr, prints some plain lines to stdout,
sleeps, and on SIGINT (``KeyboardInterrupt``) logs a cleanup message and
re-raises, like ``SetupBase.setup_ate``'s ``try/finally``. With
``--interactive`` it reads single keys from stdin in terminal cbreak mode, like
``setups/lia_setup.py``: Enter marks, Esc stops (fails without a TTY).
"""

import argparse
import logging
import os
import signal
import subprocess
import sys
import time

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("fake_cli")


def _interactive(mark_prefix: str) -> int:
    import termios
    import tty

    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)  # raises termios.error on a pipe
    marks = 0
    log.info("Recording: Enter = mark, Esc = stop")
    try:
        tty.setcbreak(fd)
        while True:
            ch = sys.stdin.read(1)
            if ch in ("\r", "\n"):
                marks += 1
                log.info(f"Marked {mark_prefix}_{marks}")
            elif ch == "\x1b":
                log.info(f"Esc: stopping recording after {marks} mark(s)")
                return 0
            elif ch == "":
                log.error("stdin closed")
                return 4
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def _line_mode(mark_prefix: str) -> int:
    """Like the cli-support line mode: empty line or ``mark`` = mark, ``stop``
    or a line containing Esc = stop, EOF = stop."""
    marks = 0
    log.info("Recording (line mode): empty line or 'mark' = mark, 'stop' = stop")
    for line in sys.stdin:
        text = line.strip()
        if "\x1b" in line or text == "stop":
            break
        if text in ("", "mark"):
            marks += 1
            log.info(f"Marked {mark_prefix}_{marks}")
        else:
            log.warning(f"ignored input {text!r}")
    log.info(f"Esc: stopping recording after {marks} mark(s)")
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--experiment", "-e")
    p.add_argument("--config", "-c")
    p.add_argument("--output-name")
    p.add_argument("--duration", type=float, default=0.2)
    p.add_argument("--lines", type=int, default=3)
    p.add_argument("--exit-code", type=int, default=0)
    p.add_argument("--ignore-sigint", action="store_true")
    p.add_argument("--ignore-sigterm", action="store_true")
    p.add_argument("--spawn-child", metavar="PIDFILE")
    p.add_argument("--interactive", action="store_true")
    p.add_argument("--line-mode", action="store_true")
    args = p.parse_args()

    if args.ignore_sigint:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
    if args.ignore_sigterm:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)

    log.info(f"Starting experiment: {args.experiment}")
    log.info(f"config={args.config} output_name={args.output_name}")
    log.info(f"cwd={os.getcwd()}")
    log.info(
        f"env PYTHONUNBUFFERED={os.environ.get('PYTHONUNBUFFERED')} "
        f"PYVISA_LIBRARY={os.environ.get('PYVISA_LIBRARY')}"
    )
    print(f"stdout line isatty={sys.stdout.isatty()}", flush=True)

    if args.spawn_child:
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        with open(args.spawn_child, "w") as f:
            f.write(str(child.pid))
        log.info(f"spawned child {child.pid}")

    if args.interactive:
        return _interactive("mark")
    if args.line_mode:
        return _line_mode("mark")

    try:
        for i in range(args.lines):
            log.debug(f"SCPI write 'FREQ {i}'")
            log.info(f"step {i + 1}/{args.lines}")
            time.sleep(args.duration / max(args.lines, 1))
        if args.exit_code:
            log.warning("about to fail")
            log.error(f"measurement failed with code {args.exit_code}")
            return args.exit_code
        while args.ignore_sigint or args.ignore_sigterm:
            time.sleep(0.05)
    except KeyboardInterrupt:
        log.info("KeyboardInterrupt: cleanup, instruments de-energized")
        raise
    log.info("Experiment complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
