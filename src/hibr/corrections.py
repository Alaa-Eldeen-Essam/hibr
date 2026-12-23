"""Lines you corrected, kept as training data: a picture of each line with its right text.

Off until you switch it on (Settings in the app, or `hibr corrections on`). Everything stays in HIBR_HOME/corrections/ on
this computer: one PNG per line and lines.jsonl. `export` packs them for training: metadata.jsonl as Hugging Face's
imagefolder reads it, and rec_gt.txt as PaddleOCR's recognition training reads it.
"""

from __future__ import annotations

import hashlib
import io
import json
import threading
import time
import zipfile
from pathlib import Path

from . import config
from .errors import HibrError

PAD = 4  # pixels kept around the line
_lock = threading.Lock()


def folder() -> Path:
    return config.home() / "corrections"


def enabled() -> bool:
    return config.get_setting("keep_corrections") is True


def enable(on: bool) -> None:
    config.set_setting("keep_corrections", True if on else None)


def entries() -> list[dict]:
    """[{image, text, was, engine, langs, time}], oldest first."""
    try:
        lines = (folder() / "lines.jsonl").read_text(encoding="utf-8").split("\n")
    except OSError:
        return []
    return [json.loads(ln) for ln in lines if ln.strip()]


def save(page, box, text: str, was: str = "", engine: str = "", langs=()) -> dict | None:
    """Keep one corrected line of a page (a PIL image). A line corrected again replaces its earlier text; one put back to
    what the engine read is dropped. None when there is nothing to learn from it: no text, a table, or an empty box."""
    text = text.strip()
    x1, y1, x2, y2 = (round(v) for v in box)
    x1, y1, x2, y2 = max(0, x1 - PAD), max(0, y1 - PAD), min(page.width, x2 + PAD), min(page.height, y2 + PAD)
    if not text or "\n" in text or x2 - x1 <= 2 * PAD or y2 - y1 <= 2 * PAD:
        return None
    crop = page.crop((x1, y1, x2, y2)).convert("RGB")
    name = hashlib.sha256(repr(crop.size).encode() + crop.tobytes()).hexdigest()[:20] + ".png"
    with _lock:
        kept = entries()
        before = next((e for e in kept if e["image"] == name), None)
        kept = [e for e in kept if e["image"] != name]
        was = before["was"] if before else was
        entry = None
        if text != was:
            entry = {"image": name, "text": text, "was": was, "engine": engine, "langs": list(langs), "time": round(time.time())}
            kept.append(entry)
            folder().mkdir(parents=True, exist_ok=True)
            crop.save(folder() / name)
        else:
            (folder() / name).unlink(missing_ok=True)
        if entry or before:
            config.write_whole(folder() / "lines.jsonl", "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in kept))
    return entry


def export() -> bytes:
    """A zip with every line's picture and its text, ready for training."""
    kept = [e for e in entries() if (folder() / e["image"]).is_file()]
    if not kept:
        raise HibrError("No corrected lines are kept yet")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for e in kept:
            z.write(folder() / e["image"], f"images/{e['image']}")
        z.writestr("metadata.jsonl", "".join(json.dumps({"file_name": f"images/{e['image']}", "text": e["text"], "was": e["was"],
                                                         "engine": e["engine"], "langs": e["langs"]}, ensure_ascii=False) + "\n" for e in kept))
        z.writestr("rec_gt.txt", "".join(f"images/{e['image']}\t{' '.join(e['text'].split())}\n" for e in kept))
    return buf.getvalue()


def clear() -> int:
    """Delete every kept line. Only files this module wrote are touched."""
    with _lock:
        kept = entries()
        for e in kept:
            (folder() / e["image"]).unlink(missing_ok=True)
        (folder() / "lines.jsonl").unlink(missing_ok=True)
    return len(kept)


def status() -> dict:
    return {"enabled": enabled(), "count": len(entries()), "folder": str(folder())}
