""".webviewignore handling (§4.5, §5.7).

Specs are applied from the outermost to the innermost file, and the last
matching pattern decides:

1. the default file (``ate_lia/webviewer/.webviewignore`` or ``--ignore-file``),
   matched against ``Results/...`` and ``Plots/...``;
2. ``<root>/.webviewignore``, matched against the path inside that root;
3. ``.webviewignore`` in any sub-folder, matched against the path inside that
   sub-folder.

A path is hidden when any of its parent folders is hidden. The built-in
empty-folder rule (W-FLT-5) lives in ``catalog.py``.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path

from pathspec import GitIgnoreSpec

from ate_lia.webviewer.paths import Roots

IGNORE_NAME = ".webviewignore"
DEFAULT_IGNORE_FILE = Path(__file__).resolve().parent / IGNORE_NAME


class IgnoreRules:
    """Answers "is this path hidden?" for the two roots."""

    def __init__(
        self, roots: Roots, default_file: Path | None, enabled: bool = True
    ) -> None:
        self.roots = roots
        self.default_file = default_file
        self.enabled = enabled
        # Bumped whenever a spec file appears, changes or disappears, so that
        # the catalog can drop cached results (W-FLT-6).
        self.version = 0
        self._lock = threading.Lock()
        self._specs: dict[Path, tuple[float, GitIgnoreSpec | None]] = {}

    # -- spec loading -------------------------------------------------------

    def _spec(self, file: Path) -> GitIgnoreSpec | None:
        try:
            mtime = os.stat(file).st_mtime
        except OSError:
            mtime = -1.0
        with self._lock:
            cached = self._specs.get(file)
            if cached is not None and cached[0] == mtime:
                return cached[1]
            spec: GitIgnoreSpec | None = None
            if mtime >= 0:
                try:
                    with open(file, encoding="utf-8", errors="replace") as fh:
                        spec = GitIgnoreSpec.from_lines(fh.read().splitlines())
                except OSError:
                    spec = None
            if cached is not None:
                # A first load cannot change an earlier answer: any earlier
                # check below this folder would have loaded the file.
                self.version += 1
            self._specs[file] = (mtime, spec)
            return spec

    def refresh(self) -> None:
        """Re-check the default file and the two root files (once per request)."""
        if not self.enabled:
            return
        if self.default_file is not None:
            self._spec(self.default_file)
        for base in (self.roots.results, self.roots.plots):
            self._spec(base / IGNORE_NAME)

    # -- matching -----------------------------------------------------------

    def is_hidden_entry(self, root_name: str, rel: str, is_dir: bool) -> bool:
        """Decide for this entry only, assuming its parent folders are visible."""
        if not self.enabled or not rel:
            return False
        name = rel.rpartition("/")[2]
        if name == IGNORE_NAME:
            return True
        suffix = "/" if is_dir else ""
        base = self.roots.get(root_name)
        candidates: list[tuple[Path, str]] = []
        if self.default_file is not None:
            candidates.append((self.default_file, f"{root_name}/{rel}"))
        candidates.append((base / IGNORE_NAME, rel))
        parts = rel.split("/")
        for i in range(1, len(parts)):
            folder = "/".join(parts[:i])
            candidates.append((base / folder / IGNORE_NAME, "/".join(parts[i:])))
        hidden = False
        for file, path in candidates:
            spec = self._spec(file)
            if spec is None:
                continue
            result = spec.check_file(path + suffix).include
            if result is not None:
                hidden = result
        return hidden

    def is_hidden(self, root_name: str, rel: str, is_dir: bool) -> bool:
        """True if the path or any of its parent folders is hidden."""
        if not self.enabled or not rel:
            return False
        parts = rel.split("/")
        for i in range(1, len(parts)):
            if self.is_hidden_entry(root_name, "/".join(parts[:i]), True):
                return True
        return self.is_hidden_entry(root_name, rel, is_dir)
