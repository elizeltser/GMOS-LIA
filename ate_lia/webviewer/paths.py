"""Safe path resolution under the results root and the plots root (§5.6).

Every path that comes from a URL goes through :func:`clean_rel` and
:meth:`Roots.resolve`. A path that leaves its root, after symlinks are
resolved, is treated as not existing.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

RESULTS = "Results"
PLOTS = "Plots"
ROOT_NAMES = (RESULTS, PLOTS)


def clean_rel(rel: str) -> str | None:
    """Normalise a relative URL path to ``a/b/c`` form.

    Returns ``""`` for the root and ``None`` for anything suspicious
    (``..``, backslashes, NUL bytes).
    """
    if "\\" in rel or "\x00" in rel:
        return None
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        return None
    return "/".join(parts)


def join_rel(rel: str, name: str) -> str:
    return f"{rel}/{name}" if rel else name


def parent_rel(rel: str) -> str:
    return rel.rpartition("/")[0]


def split_virtual(vpath: str) -> tuple[str, str] | None:
    """Split ``Results/a/b`` into ``("Results", "a/b")``."""
    cleaned = clean_rel(vpath)
    if not cleaned:
        return None
    root, _, rel = cleaned.partition("/")
    if root not in ROOT_NAMES:
        return None
    return root, rel


@dataclass(frozen=True)
class Roots:
    """The two data roots, resolved once at start-up (they may be symlinks)."""

    results: Path
    plots: Path

    @classmethod
    def create(cls, results: str | Path, plots: str | Path) -> "Roots":
        return cls(Path(results).resolve(), Path(plots).resolve())

    def get(self, name: str) -> Path:
        if name == RESULTS:
            return self.results
        if name == PLOTS:
            return self.plots
        raise KeyError(name)

    def contains(self, path: Path) -> bool:
        """True if an already resolved ``path`` lies inside one of the roots."""
        return any(
            path == base or base in path.parents for base in (self.results, self.plots)
        )

    def resolve(self, root_name: str, rel: str) -> Path | None:
        """Resolve ``rel`` under the named root, or ``None`` if it escapes."""
        if root_name not in ROOT_NAMES:
            return None
        cleaned = clean_rel(rel)
        if cleaned is None:
            return None
        base = self.get(root_name)
        try:
            path = (base / cleaned).resolve()
        except (OSError, RuntimeError):
            return None
        if path == base or base in path.parents:
            return path
        return None
