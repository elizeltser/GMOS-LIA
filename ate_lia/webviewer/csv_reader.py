"""Head of a CSV file: settings preamble, header and first rows (§5.4, W-VIEW-3).

The files written by ``SetupBase.save_results`` start with an optional settings
preamble: a device label row (``LIA``, ``PSU[ch1]``, ``config``) followed by
``setting,value`` rows (``SetupSnapshot.as_rows``), right-padded with empty
cells to the width of the data. Then come the header row and the data.

The header is the first row whose cells are all non-empty, that is not mostly
numbers, and that is followed by a row whose non-empty cells are mostly
numbers. The file is read line by line and reading stops after the header and
``n`` data rows, so a file is never loaded whole.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

MAX_PREAMBLE_ROWS = 2000  # give up looking for a header after this many rows
RAW_FALLBACK_ROWS = 50  # rows shown when no header is found


@dataclass
class CsvHead:
    preamble: dict[str, dict[str, str]] = field(default_factory=dict)
    preamble_raw: list[list[str]] = field(default_factory=list)  # rows that do
    # not fit the label / setting,value pattern
    header: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    header_found: bool = False
    more: bool = False  # the file has more rows than shown


def _trim(row: list[str]) -> list[str]:
    cells = [c.strip() for c in row]
    while cells and not cells[-1]:
        cells.pop()
    return cells


def _is_number(text: str) -> bool:
    try:
        float(text)
    except ValueError:
        return False
    return True


def _numeric_fraction(cells: list[str]) -> float:
    filled = [c for c in cells if c]
    if not filled:
        return 0.0
    return sum(_is_number(c) for c in filled) / len(filled)


def looks_like_header(row: list[str], following: list[str]) -> bool:
    head = _trim(row)
    if not head or any(not c for c in head):
        return False
    if sum(_is_number(c) for c in head) * 2 >= len(head) and len(head) > 1:
        return False
    if len(head) == 1 and _is_number(head[0]):
        return False
    return _numeric_fraction(following) > 0.5


def _looks_like_label(text: str, have_label: bool) -> bool:
    """A single-cell row is a device label (``LIA``, ``PSU[ch1]``, ``config``)
    rather than a setting with an empty value (``gas_bottle,,``) when it is the
    first row, or contains an upper-case letter or a bracket."""
    return not have_label or any(c.isupper() for c in text) or "[" in text


def parse_preamble(
    rows: list[list[str]],
) -> tuple[dict[str, dict[str, str]], list[list[str]]]:
    """Reverse ``SetupSnapshot.as_rows``: ``{label: {setting: value}}``, plus the
    rows that do not fit the pattern."""
    preamble: dict[str, dict[str, str]] = {}
    raw: list[list[str]] = []
    label: str | None = None
    for row in rows:
        cells = _trim(row)
        if not cells:
            continue
        if len(cells) == 1 and _looks_like_label(cells[0], label is not None):
            label = cells[0]
            preamble.setdefault(label, {})
        elif len(cells) <= 2 and cells[0]:
            settings = preamble.setdefault(label or "", {})
            settings[cells[0]] = cells[1] if len(cells) == 2 else ""
        else:
            raw.append(cells)
    return preamble, raw


def read_head(path: str | Path, n: int = 10) -> CsvHead:
    """Read the preamble, the header and the first ``n`` data rows."""
    head = CsvHead()
    seen: list[list[str]] = []
    with open(path, newline="", encoding="utf-8", errors="replace") as fh:
        reader = csv.reader(fh)
        try:
            for row in reader:
                if not head.header_found:
                    if seen and looks_like_header(seen[-1], row):
                        head.header_found = True
                        head.header = _trim(seen[-1])
                        head.preamble, head.preamble_raw = parse_preamble(seen[:-1])
                        if n <= 0:
                            head.more = True
                            break
                        head.rows.append(row)
                        continue
                    seen.append(row)
                    if len(seen) >= MAX_PREAMBLE_ROWS:
                        break
                    continue
                if len(head.rows) >= n:
                    head.more = True
                    break
                head.rows.append(row)
        except csv.Error:
            head.more = True
    if not head.header_found:
        # No table found: show the first rows as they are.
        head.preamble_raw = [_trim(r) for r in seen[:RAW_FALLBACK_ROWS]]
        head.more = len(seen) > RAW_FALLBACK_ROWS or len(seen) >= MAX_PREAMBLE_ROWS
    else:
        width = max(len(head.header), 1)
        head.rows = [r[:width] + [""] * (width - len(r)) for r in head.rows]
    return head
