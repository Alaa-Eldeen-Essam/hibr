"""Turn any input (path, PDF, bytes, PIL image, numpy array) into RGB page images."""
from __future__ import annotations

import io
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Callable, Iterable, Union

import numpy as np
from PIL import Image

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
        img = (source if isinstance(source, Image.Image) else Image.fromarray(source)).convert("RGB")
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

        with _pdfium:
            doc = pdfium.PdfDocument(data)
            count = len(doc)

        def render(n: int) -> Image.Image:
            with _pdfium:
                page = doc[n]
                try:
                    return page.render(scale=dpi / 72).to_pil().convert("RGB")
                finally:
                    page.close()

        return _pick(render, count, pages)
    img = Image.open(io.BytesIO(data))
    if img.format != "TIFF":  # the only image format with pages; frames of a GIF or a phone photo (MPO) are not
        one = img.convert("RGB")
        return _pick(lambda n: one, 1, None)

    def frame(n: int) -> Image.Image:
        img.seek(n)
        return img.convert("RGB")

    return _pick(frame, getattr(img, "n_frames", 1), pages)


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
