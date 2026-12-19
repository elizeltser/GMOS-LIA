"""Log lines with their level, for the log view (REQUIREMENTS G-LOG-1/2).

A line without a ``[LEVEL]`` (traceback lines, plain prints) takes the level
of the last line that had one, so a traceback after an ERROR line is shown
and hidden with it. The buffer keeps at most ``max_lines`` lines (the view
limit of §5.6); ``output.log`` keeps everything.

No toolkit import.
"""

from __future__ import annotations

import collections
from dataclasses import dataclass

from .runner import LEVELS, line_level

FILTER_LEVELS: tuple[str, ...] = ("DEBUG", "INFO", "WARNING", "ERROR")
MAX_VIEW_LINES = 20_000


def level_rank(level: str) -> int:
    return LEVELS.index(level) if level in LEVELS else LEVELS.index("INFO")


@dataclass(frozen=True)
class LogLine:
    text: str
    level: str
    has_level: bool


class LogBuffer:
    def __init__(self, max_lines: int = MAX_VIEW_LINES) -> None:
        self.lines: collections.deque[LogLine] = collections.deque(maxlen=max_lines)
        self._last_level = "INFO"

    def clear(self) -> None:
        self.lines.clear()
        self._last_level = "INFO"

    def add(self, text: str) -> LogLine:
        level = line_level(text)
        if level is not None:
            self._last_level = level
        line = LogLine(text, level or self._last_level, level is not None)
        self.lines.append(line)
        return line

    @staticmethod
    def visible(line: LogLine, min_level: str) -> bool:
        return level_rank(line.level) >= level_rank(min_level)

    def filtered(self, min_level: str) -> list[LogLine]:
        return [ln for ln in self.lines if self.visible(ln, min_level)]

    def text(self) -> str:
        return "\n".join(ln.text for ln in self.lines) + ("\n" if self.lines else "")
