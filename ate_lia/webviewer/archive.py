"""Streamed zip downloads (§5.5).

``zipfile.ZipFile`` writes into a non-seekable sink; the bytes written so far
are handed to the HTTP response after every chunk. Nothing is built in memory
or in a temporary file, so a zip of several GB is fine. ZIP64 is on for every
entry.
"""

from __future__ import annotations

import io
import os
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, Iterator

CHUNK = 1 << 20
STORED_EXT = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".zip",
    ".gz",
    ".tgz",
    ".bz2",
    ".xz",
    ".7z",
    ".npz",
}


@dataclass(frozen=True)
class ZipItem:
    path: Path
    arcname: str
    size: int = 0


class _Sink(io.RawIOBase):
    """Write-only, non-seekable buffer that is emptied by :meth:`take`."""

    def __init__(self) -> None:
        super().__init__()
        self._buf = bytearray()

    def writable(self) -> bool:
        return True

    def write(self, b) -> int:  # type: ignore[override]
        self._buf += b
        return len(b)

    def take(self) -> bytes:
        data = bytes(self._buf)
        self._buf.clear()
        return data


def compress_type(name: str) -> int:
    ext = os.path.splitext(name)[1].lower()
    return zipfile.ZIP_STORED if ext in STORED_EXT else zipfile.ZIP_DEFLATED


def stream_zip(items: Iterable[ZipItem], chunk: int = CHUNK) -> Iterator[bytes]:
    """Yield the bytes of a zip archive holding ``items``. Files that vanish
    or cannot be read are skipped."""
    sink = _Sink()
    with zipfile.ZipFile(sink, "w", allowZip64=True) as zf:
        for item in items:
            try:
                src = open(item.path, "rb")
            except OSError:
                continue
            with src:
                zinfo = zipfile.ZipInfo.from_file(item.path, item.arcname)
                zinfo.compress_type = compress_type(item.arcname)
                with zf.open(zinfo, "w", force_zip64=True) as dst:
                    while block := src.read(chunk):
                        dst.write(block)
                        data = sink.take()
                        if data:
                            yield data
            data = sink.take()
            if data:
                yield data
    yield sink.take()


def archive_name(folder: str, now: datetime | None = None) -> str:
    """``<folder>_<YYYYMMDD_HHMMSS>.zip``."""
    stamp = (now or datetime.now()).strftime("%Y%m%d_%H%M%S")
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in folder) or "results"
    return f"{safe}_{stamp}.zip"
