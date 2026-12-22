"""Result cache: a page read again with the same engine and settings comes back at once, and cloud reads are not
paid twice.

One small JSON file per page in HIBR_HOME/cache/, named by a SHA-256 of the page's pixels and everything that changes
the answer: engine, model variant, languages, options, prompt and the Hibr version. Nothing else is stored (no file
names, no images). HIBR_NO_CACHE=1, OCR(..., cache=False) or `hibr run --no-cache` skip it; `hibr cache clear` empties it.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import asdict
from pathlib import Path

from .result import Line, Page

MAX_BYTES = 200 * 1024 * 1024  # past this, the oldest entries go first


def folder() -> Path:
    from .config import home

    return home() / "cache"


def enabled() -> bool:
    return os.environ.get("HIBR_NO_CACHE", "").strip().lower() not in ("1", "true", "yes")


def key(image, settings: dict) -> str:
    """SHA-256 of the image's pixels (size and mode included) and the settings that change the answer."""
    h = hashlib.sha256()
    h.update(f"{image.mode}:{image.width}x{image.height}:".encode())
    h.update(image.tobytes())
    h.update(json.dumps(settings, sort_keys=True, ensure_ascii=False).encode())
    return h.hexdigest()


def _path(k: str) -> Path:
    return folder() / k[:2] / f"{k}.json"


def get(k: str, index: int) -> Page | None:
    d = get_json(k)
    if d is None:
        return None
    lines = [Line(text=ln["text"], bbox=tuple(ln["bbox"]) if ln.get("bbox") else None,
                  confidence=ln.get("confidence"), label=ln.get("label")) for ln in d["lines"]]
    return Page(index=index, width=d["width"], height=d["height"], lines=lines, seconds=d["seconds"], cached=True)


def put(k: str, page: Page) -> None:
    put_json(k, {"width": page.width, "height": page.height, "seconds": page.seconds,
                 "lines": [asdict(ln) for ln in page.lines], "saved": time.time()})


def get_json(k: str) -> dict | None:
    try:
        return json.loads(_path(k).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def put_json(k: str, data: dict) -> None:
    p = _path(k)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)
        _prune_sometimes()
    except OSError:  # a full or read-only disk must never break a read
        pass


def _files() -> list[Path]:
    return list(folder().glob("*/*.json")) if folder().exists() else []


_writes = 0


def _prune_sometimes() -> None:
    global _writes
    _writes += 1
    if _writes % 50 == 1:
        prune()


def prune(max_bytes: int = MAX_BYTES) -> int:
    """Delete the oldest entries until the cache is under max_bytes. Returns how many were deleted."""
    files = [(f, f.stat()) for f in _files()]
    total = sum(s.st_size for _, s in files)
    gone = 0
    for f, s in sorted(files, key=lambda x: x[1].st_mtime):
        if total <= max_bytes:
            break
        try:
            f.unlink()
            total -= s.st_size
            gone += 1
        except OSError:
            pass
    return gone


def stats() -> dict:
    files = _files()
    return {"entries": len(files), "bytes": sum(f.stat().st_size for f in files), "folder": str(folder()),
            "enabled": enabled()}


def clear() -> int:
    n = 0
    for f in _files():
        try:
            f.unlink()
            n += 1
        except OSError:
            pass
    return n
