"""The tree of setups, sessions and files (§4.0, §5.1).

The roots are walked lazily, one folder level per request. Two things need a
recursive walk and are cached by path:

* "does this folder hold any visible file?" (built-in empty-folder rule,
  W-FLT-5); the scan stops at the first visible file;
* folder statistics (size, file count, newest modification time), computed in
  a background thread; until ready, callers get ``None``.

Cache entries are dropped when the hide rules change and expire after
``ttl`` seconds, so new results show up without a restart.
"""

from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

from ate_lia.webviewer.ignore import IgnoreRules
from ate_lia.webviewer.paths import ROOT_NAMES, Roots, join_rel

IMAGE_EXT = {".png", ".svg", ".jpg", ".jpeg", ".gif", ".webp"}
TEXT_EXT = {".log", ".txt", ".md", ".toml", ".json", ".yaml", ".yml", ".ini"}
ARCHIVE_EXT = {".zip", ".gz", ".tgz", ".tar", ".7z", ".bz2", ".xz"}


def kind_of(name: str) -> str:
    """File kind from its extension: csv, image, text, archive or other."""
    ext = os.path.splitext(name)[1].lower()
    if ext == ".csv":
        return "csv"
    if ext in IMAGE_EXT:
        return "image"
    if ext in TEXT_EXT:
        return "text"
    if ext in ARCHIVE_EXT:
        return "archive"
    return "other"


@dataclass(frozen=True)
class Entry:
    name: str
    rel_path: str  # relative to its root, "a/b/c.csv"
    root: str  # "Results" or "Plots"
    is_dir: bool
    size: int
    mtime: float
    kind: str  # "dir" for folders

    @property
    def vpath(self) -> str:
        """Virtual path used in /raw and /view URLs: ``Results/a/b.csv``."""
        return f"{self.root}/{self.rel_path}"


@dataclass(frozen=True)
class FolderStats:
    size: int = 0
    files: int = 0
    newest: float = 0.0

    def __add__(self, other: "FolderStats") -> "FolderStats":
        return FolderStats(
            self.size + other.size,
            self.files + other.files,
            max(self.newest, other.newest),
        )


@dataclass
class MergedDir:
    """A sub-folder in the merged Results + Plots view."""

    name: str
    rel: str
    sides: list[str] = field(default_factory=list)  # roots that hold it
    mtime: float = 0.0


@dataclass
class Listing:
    """One folder of the merged view: sub-folders and files of every side."""

    rel: str
    sides: list[str]  # the roots in which this folder exists and is visible
    dirs: list[MergedDir]
    files: list[Entry]


class Catalog:
    def __init__(self, roots: Roots, rules: IgnoreRules, ttl: float = 60.0) -> None:
        self.roots = roots
        self.rules = rules
        self.ttl = ttl
        self._lock = threading.Lock()
        self._visible: dict[tuple[str, str], tuple[float, int, bool]] = {}
        self._stats: dict[tuple[str, str], tuple[float, int, FolderStats]] = {}
        self._pending: set[tuple[str, str]] = set()
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="stats")

    # -- one level -------------------------------------------------------------

    def _path(self, root: str, rel: str) -> Path:
        base = self.roots.get(root)
        return base / rel if rel else base

    def scan(self, root: str, rel: str) -> list[Entry]:
        """Children of a folder that the hide rules let through (no empty-folder
        rule). Symlinks that lead out of the roots are skipped."""
        folder = self._path(root, rel)
        out: list[Entry] = []
        try:
            it = os.scandir(folder)
        except OSError:
            return out
        with it:
            for de in it:
                try:
                    if de.is_symlink() and not self.roots.contains(
                        Path(de.path).resolve()
                    ):
                        continue
                    is_dir = de.is_dir()
                    child = join_rel(rel, de.name)
                    if self.rules.is_hidden_entry(root, child, is_dir):
                        continue
                    st = de.stat()
                except OSError:
                    continue
                out.append(
                    Entry(
                        name=de.name,
                        rel_path=child,
                        root=root,
                        is_dir=is_dir,
                        size=0 if is_dir else st.st_size,
                        mtime=st.st_mtime,
                        kind="dir" if is_dir else kind_of(de.name),
                    )
                )
        return out

    def list_dir(self, root: str, rel: str) -> list[Entry]:
        """Visible children: hidden entries and folders with no visible file are
        left out."""
        return [
            e
            for e in self.scan(root, rel)
            if not e.is_dir or self.has_visible(root, e.rel_path)
        ]

    def folder_visible(self, root: str, rel: str) -> bool:
        """The folder exists, is not hidden, and (unless it is the root) holds a
        visible file somewhere below it."""
        if not self._path(root, rel).is_dir():
            return False
        if not rel:
            return True
        if self.rules.is_hidden(root, rel, True):
            return False
        return self.has_visible(root, rel)

    def file_visible(self, root: str, rel: str) -> bool:
        return (
            bool(rel)
            and self._path(root, rel).is_file()
            and not self.rules.is_hidden(root, rel, False)
        )

    # -- empty-folder rule (W-FLT-5) ------------------------------------------

    def has_visible(self, root: str, rel: str) -> bool:
        if not self.rules.enabled:
            return True
        key = (root, rel)
        now = time.monotonic()
        version = self.rules.version
        with self._lock:
            cached = self._visible.get(key)
        if cached is not None and cached[1] == version and now - cached[0] < self.ttl:
            return cached[2]
        result = False
        children = self.scan(root, rel)
        if any(not e.is_dir for e in children):
            result = True
        else:
            result = any(self.has_visible(root, e.rel_path) for e in children)
        with self._lock:
            self._visible[key] = (now, version, result)
        return result

    # -- recursive walks ------------------------------------------------------

    def walk_files(
        self, root: str, rel: str, recursive: bool = True
    ) -> Iterator[Entry]:
        """Every visible file below a folder. Does not enter hidden folders or
        symlinked folders (loop protection)."""
        for e in sorted(self.scan(root, rel), key=lambda e: e.name):
            if not e.is_dir:
                yield e
            elif recursive and not os.path.islink(self._path(root, e.rel_path)):
                yield from self.walk_files(root, e.rel_path)

    def compute_stats(self, root: str, rel: str, recursive: bool = True) -> FolderStats:
        total = FolderStats()
        for e in self.walk_files(root, rel, recursive):
            total = total + FolderStats(e.size, 1, e.mtime)
        return total

    def stats(self, root: str, rel: str, wait: bool = False) -> FolderStats | None:
        """Folder statistics from the cache; starts a background job when they
        are missing or old. Returns ``None`` until the first result is ready."""
        key = (root, rel)
        version = self.rules.version
        now = time.monotonic()
        with self._lock:
            cached = self._stats.get(key)
        fresh = (
            cached is not None and cached[1] == version and now - cached[0] < self.ttl
        )
        if fresh and cached is not None:
            return cached[2]
        if wait:
            return self._run_stats(key, version)
        with self._lock:
            if key not in self._pending:
                self._pending.add(key)
                self._pool.submit(self._run_stats, key, version)
        if cached is not None and cached[1] == version:
            return cached[2]  # stale but still meaningful
        return None

    def _run_stats(self, key: tuple[str, str], version: int) -> FolderStats:
        try:
            result = self.compute_stats(*key)
            with self._lock:
                self._stats[key] = (time.monotonic(), version, result)
            return result
        finally:
            with self._lock:
                self._pending.discard(key)

    def merged_stats(
        self, rel: str, sides: list[str] | tuple[str, ...], wait: bool = False
    ) -> FolderStats | None:
        """Sum of the statistics of ``rel`` in each side; ``None`` until all are
        ready. Sides in which the folder is missing count as empty."""
        total = FolderStats()
        ready = True
        for root in sides:
            if not self._path(root, rel).is_dir():
                continue
            s = self.stats(root, rel, wait=wait)
            if s is None:
                ready = False
            else:
                total = total + s
        return total if ready else None

    # -- merged view ------------------------------------------------------------

    def listing(
        self, rel: str, sides: list[str] | tuple[str, ...] = ROOT_NAMES
    ) -> Listing | None:
        """The merged listing of ``rel`` over the given roots, or ``None`` when the
        folder is not visible in any of them."""
        present = [root for root in sides if self.folder_visible(root, rel)]
        if not present:
            return None
        dirs: dict[str, MergedDir] = {}
        files: list[Entry] = []
        for root in present:
            for e in self.list_dir(root, rel):
                if e.is_dir:
                    d = dirs.setdefault(e.name, MergedDir(e.name, e.rel_path))
                    d.sides.append(root)
                    d.mtime = max(d.mtime, e.mtime)
                else:
                    files.append(e)
        return Listing(rel=rel, sides=present, dirs=list(dirs.values()), files=files)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
