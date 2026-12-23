"""Turn any input (path, PDF, bytes, PIL image, numpy array) into RGB page images."""
from __future__ import annotations

import io
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Callable, Iterable, Union

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from .errors import HibrError

Source = Union[str, Path, bytes, Image.Image, np.ndarray]
PDF_DPI = 200
_pdfium = threading.Lock()  # pdfium is not thread-safe


class Pages(Sequence):
    """The pages of a document, each made when it is asked for, so a long PDF does not fill the memory (an A4 page is
    about 12 MB). `numbers` are their places in the document, counted from 0."""

    def __init__(self, load: Callable[[int], Image.Image], numbers: list[int], count: int):
        self._load, self.numbers, self.count = load, numbers, count
        self._last: tuple[int, Image.Image] | None = None

    def __len__(self) -> int:
        return len(self.numbers)

    def __getitem__(self, i):
        if isinstance(i, slice):
            return Pages(self._load, self.numbers[i], self.count)
        n = self.numbers[i]
        last = self._last
        if last is None or last[0] != n:
            last = self._last = (n, self._load(n))
        return last[1]

    def map(self, change: Callable[[Image.Image], Image.Image]) -> "Pages":
        return Pages(lambda n: change(self._load(n)), self.numbers, self.count)


def open_pages(source: Source, pages: Iterable[int] | None = None, dpi: int = PDF_DPI) -> Pages:
    """Like load_pages, but each page is made only when it is used."""
    if isinstance(source, (Image.Image, np.ndarray)):
        img = _rgb(source if isinstance(source, Image.Image) else Image.fromarray(source))
        return _pick(lambda n: img, 1, None)
    if isinstance(source, (bytes, bytearray)):
        data = bytes(source)
    else:
        path = Path(source)
        if not path.exists():
            raise FileNotFoundError(path)
        data = path.read_bytes()  # not kept open: the user may move or delete the file meanwhile
    if data[:5] == b"%PDF-" or (not isinstance(source, (bytes, bytearray)) and Path(source).suffix.lower() == ".pdf"):
        import pypdfium2 as pdfium

        try:
            with _pdfium:
                doc = pdfium.PdfDocument(data)
                count = len(doc)
        except pdfium.PdfiumError as e:
            raise HibrError("This PDF is protected with a password. Save a copy without one, then read that" if "password" in str(e).lower()
                            else "This PDF is damaged or not complete, so it can't be opened") from e

        def render(n: int) -> Image.Image:
            with _pdfium:
                page = doc[n]
                try:
                    return page.render(scale=dpi / 72).to_pil().convert("RGB")
                finally:
                    page.close()

        return _pick(render, count, pages)
    try:
        img = Image.open(io.BytesIO(data))
    except UnidentifiedImageError as e:
        raise HibrError("This file is not a PDF or an image Hibr can open (PNG, JPEG, TIFF, WebP, BMP)") from e
    if img.format != "TIFF":  # the only image format with pages; frames of a GIF or a phone photo (MPO) are not
        one = _rgb(img)
        return _pick(lambda n: one, 1, None)

    turn = threading.Lock()

    def frame(n: int) -> Image.Image:
        with turn:
            img.seek(n)
            return _rgb(img)

    return _pick(frame, getattr(img, "n_frames", 1), pages)


def _rgb(img: Image.Image) -> Image.Image:
    """The page as it is meant to be seen: a phone photo turned upright (its EXIF note), a see-through background white
    instead of black, and 16-bit grey scans scaled to 8 bits instead of cut off to white."""
    img = ImageOps.exif_transpose(img)
    if img.mode.startswith("I;16") or (img.mode == "I" and img.format in ("PNG", "TIFF")):
        a = np.asarray(img).astype(np.float32)
        img = Image.fromarray((a / (257 if a.max(initial=0) > 255 else 1)).clip(0, 255).astype(np.uint8))
    if img.mode in ("RGBA", "LA", "PA", "RGBa", "La") or "transparency" in img.info:
        img = img.convert("RGBA")
        white = Image.new("RGBA", img.size, "white")
        white.alpha_composite(img)
        img = white
    return img.convert("RGB")


def parse_pages(spec: str | None) -> list[int] | None:
    """"1-3,5" (counted from 1) -> [0, 1, 2, 4]; None or empty: every page."""
    if not spec or not spec.strip():
        return None
    out: list[int] = []
    for part in spec.replace(" ", "").split(","):
        a, dash, b = part.partition("-")
        if not a.isdecimal() or (dash and not b.isdecimal()) or int(a) < 1 or (b and int(b) < int(a)):
            raise HibrError(f"Pages look like 1-3,5 (counted from 1), not {spec!r}")
        out.extend(range(int(a) - 1, int(b or a)))
    return list(dict.fromkeys(out))


def _pick(load, count: int, pages: Iterable[int] | None) -> Pages:
    numbers = list(pages) if pages is not None else list(range(count))
    if wrong := [n + 1 for n in numbers if not 0 <= n < count]:
        raise HibrError(f"There is no page {wrong[0]}: this document has {count} page{'' if count == 1 else 's'}")
    return Pages(load, numbers, count)


def load_pages(source: Source, pages: Iterable[int] | None = None, dpi: int = PDF_DPI) -> list[Image.Image]:
    """Every page image at once. For a long PDF, open_pages needs far less memory."""
    return list(open_pages(source, pages, dpi))


def change_pages(images, change: Callable[[Image.Image], Image.Image]):
    """The pages with `change` applied; still one at a time for Pages."""
    return images.map(change) if isinstance(images, Pages) else [change(im) for im in images]
