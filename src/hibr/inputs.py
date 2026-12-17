"""Turn any input (path, PDF, bytes, PIL image, numpy array) into a list of RGB page images."""
from __future__ import annotations

import io
from pathlib import Path
from typing import Iterable, Union

import numpy as np
from PIL import Image

Source = Union[str, Path, bytes, Image.Image, np.ndarray]
PDF_DPI = 200


def load_pages(source: Source, pages: Iterable[int] | None = None, dpi: int = PDF_DPI) -> list[Image.Image]:
    if isinstance(source, Image.Image):
        return [source.convert("RGB")]
    if isinstance(source, np.ndarray):
        return [Image.fromarray(source).convert("RGB")]
    if isinstance(source, (bytes, bytearray)):
        data = bytes(source)
        return _pdf(data, pages, dpi) if data[:5] == b"%PDF-" else [Image.open(io.BytesIO(data)).convert("RGB")]
    path = Path(source)
    if not path.exists():
        raise FileNotFoundError(path)
    if path.suffix.lower() == ".pdf":
        return _pdf(path, pages, dpi)
    img = Image.open(path)
    frames = []
    for i in range(getattr(img, "n_frames", 1)):  # multi-page TIFF
        img.seek(i)
        frames.append(img.convert("RGB"))
    return [frames[i] for i in pages] if pages is not None else frames


def _pdf(src, pages, dpi) -> list[Image.Image]:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(src)
    idx = list(pages) if pages is not None else range(len(doc))
    return [doc[i].render(scale=dpi / 72).to_pil().convert("RGB") for i in idx]
