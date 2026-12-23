"""Reading files into result files: what `hibr batch`, `hibr watch` and the app's watch folder share."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

OUT_SUFFIX = {"md": ".md", "text": ".txt", "json": ".json", "pdf": ".ocr.pdf", "hocr": ".hocr", "alto": ".alto.xml",
              "page": ".page.xml"}
INPUTS = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}


def render(result, fmt: str, name: str) -> str | None:
    """The result as text in one of the text formats (pdf is written separately)."""
    if fmt == "page":
        return result.to_page_xml(0, name)
    make = {"text": lambda: result.text, "md": result.to_markdown, "json": lambda: result.to_json(indent=2),
            "hocr": result.to_hocr, "alto": result.to_alto}.get(fmt)
    return make() if make else None


def write(result, images: list, target: Path, fmt: str, name: str) -> None:
    """Save one file's result. PAGE XML holds one page, so more pages become <target>.p<N>.page.xml."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "pdf":
        from .pdf import searchable_pdf

        target.write_bytes(searchable_pdf(result, images))
    elif fmt == "page" and len(result.pages) > 1:
        stem = target.name.removesuffix(OUT_SUFFIX["page"])
        for i, p in enumerate(result.pages):
            target.with_name(f"{stem}.p{p.index + 1}.page.xml").write_text(result.to_page_xml(i, name), encoding="utf-8")
    else:
        target.write_text(render(result, fmt, name), encoding="utf-8")


def inputs(folder: Path, out: Path, recursive: bool = False) -> list[Path]:
    """Images and PDFs in the folder, without anything in the output folder."""
    return sorted(p for p in (folder.rglob("*") if recursive else folder.glob("*"))
                  if p.suffix.lower() in INPUTS and out not in p.parents and p.is_file())


def target_for(f: Path, folder: Path, out: Path, fmt: str) -> Path:
    """Where a file's result goes: scan.pdf -> scan.md. Files that differ only in their ending (scan.pdf, scan.png) keep
    it (scan.pdf.md, scan.png.md), or one result would replace the other."""
    name = f.relative_to(folder)
    twins = any(f.with_suffix(s).is_file() for s in INPUTS if s != f.suffix.lower())
    return out / (name.with_name(name.name + OUT_SUFFIX[fmt]) if twins else name.with_suffix(OUT_SUFFIX[fmt]))


def is_done(target: Path, fmt: str) -> bool:
    return target.exists() or (fmt == "page" and
                               target.with_name(target.name.removesuffix(OUT_SUFFIX["page"]) + ".p1.page.xml").exists())


class Watch:
    """Read files as they arrive in a folder. A file is read once its size and time stop changing (a scanner or a
    download may still be writing it), and again when it is replaced by a newer one.

    read(path) -> (result, images); on(path, None or an error message) after each file."""

    def __init__(self, folder: Path, out: Path, read: Callable, fmt: str = "md", recursive: bool = False,
                 on: Callable = lambda f, error: None, every: float = 2.0):
        self.folder, self.out, self.read, self.fmt = folder, out, read, fmt
        self.recursive, self.on, self.every = recursive, on, every
        self.stop = threading.Event()
        self._seen: dict[Path, tuple] = {}  # size and time at the last look
        self._locked: dict[Path, int] = {}
        self._tried: dict[Path, tuple] = {}  # size and time when it was read (also when that failed: no endless retries)

    def look(self) -> int:
        """One look at the folder: read what is ready. Returns how many files were read or failed."""
        n = 0
        for f in inputs(self.folder, self.out, self.recursive):
            if self.stop.is_set():
                break
            try:
                st = f.stat()
            except OSError:  # gone since the listing
                continue
            now = (st.st_size, st.st_mtime_ns)
            steady, self._seen[f] = self._seen.get(f) == now, now
            if not steady or not st.st_size or self._tried.get(f) == now:
                continue
            target = target_for(f, self.folder, self.out, self.fmt)
            if f not in self._tried and is_done(target, self.fmt):  # read before Hibr started watching
                self._tried[f] = now
                continue
            self._tried[f] = now
            error = None
            try:
                result, images = self.read(f)
                write(result, images, target, self.fmt, f.name)
            except PermissionError as e:  # another program still has it open: look again later, for a minute or so
                self._locked[f] = self._locked.get(f, 0) + 1
                if self._locked[f] < 30:
                    del self._tried[f]
                    continue
                error = f"another program keeps it open ({e.strerror})"
            except Exception as e:  # one bad file must not stop the watch
                error = f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}"
            self.on(f, error)
            n += 1
        return n

    def run(self) -> None:
        while not self.stop.is_set():
            self.look()
            self.stop.wait(self.every)
