"""The public entry point: OCR(engine, langs).read(source)."""
from __future__ import annotations

import time
from typing import Iterable

from . import languages
from .engines import ENGINES, Engine, auto_order
from .errors import HibrError
from .inputs import Source, load_pages
from .postprocess.digits import RefineOptions, normalize_page, refine_numeric_lines
from .result import Page, Result


class OCR:
    """Run one OCR engine.

    >>> from hibr import OCR
    >>> OCR("paddle", langs="ar").read("scan.pdf").text

    engine:      an engine name (see `hibr.list_engines()`) or "auto".
    langs:       ISO 639-1 codes, e.g. "ar,en" or ["fr"].
    fix_digits:  clean Arabic-Indic / Western digits (cheap, on by default).
    refine_numbers: re-read number lines from enhanced crops (slower, more accurate).
    layout:      label lines and fix the reading order with the layout model (`hibr pull paddle-layout`).
    device:      "auto", "cpu" or "cuda".
    keep_raw:    keep each provider's own response in page.raw (cloud and server engines).
    """

    def __init__(self, engine: str = "auto", langs="en", *, fix_digits: bool = True,
                 refine_numbers: bool = False, layout: bool = False, device: str = "auto", keep_raw: bool = False):
        self.langs = languages.normalize(langs)
        self.fix_digits = fix_digits
        self.refine_numbers = refine_numbers
        self.layout = layout
        self.keep_raw = keep_raw
        #: Why "auto" chose this engine (None when the engine was named).
        self.auto_reason: str | None = None
        self.engine: Engine = self._pick(engine.lower(), device)

    def _pick(self, name: str, device: str) -> Engine:
        if name != "auto":
            base, _, variant = name.partition(":")  # e.g. "nuqta:4b"
            if base not in ENGINES:
                raise HibrError(f"Unknown engine '{base}'. Known: {', '.join(ENGINES)}")
            return ENGINES[base](self.langs, device, variant or None)
        from .config import has_gpu

        gpu = device in ("cuda", "gpu") or (device == "auto" and has_gpu())
        errors = []
        for candidate, why in auto_order(self.langs, gpu):
            cls = ENGINES[candidate]
            if not cls.available() or not all(cls.supports(l) for l in self.langs):
                continue
            try:
                engine = cls(self.langs, device)
            except HibrError as e:
                errors.append(f"{candidate}: {e}")
                continue
            self.auto_reason = why
            return engine
        raise HibrError(f"No installed engine reads {self.langs}.\n" + "\n".join(errors))

    @property
    def name(self) -> str:
        return self.engine.name

    def read(self, source: Source, pages: Iterable[int] | None = None) -> Result:
        return self.read_images(load_pages(source, pages))

    def read_images(self, images: list) -> Result:
        """OCR already-loaded page images (PIL). `read()` is load_pages() + this."""
        result = Result(engine=self.engine.name, languages=self.langs)
        for i, image in enumerate(images):
            t = time.perf_counter()
            self.engine.last_raw = None
            page = Page(index=i, width=image.width, height=image.height, lines=self.engine.read_image(image))
            if self.keep_raw:
                page.raw = self.engine.last_raw
            if self.layout and not self.engine.layout_aware:
                from .postprocess.layout import apply_layout

                apply_layout(page, image)
            if self.fix_digits:
                normalize_page(page)
            if self.refine_numbers:
                refine_numeric_lines(page, image, self.engine.read_image, RefineOptions())
            page.seconds = round(time.perf_counter() - t, 3)
            result.pages.append(page)
        return result


    def read_region(self, image, box, pad: int = 6) -> Page:
        """Re-read one area of a page (x1, y1, x2, y2 in page pixels). Boxes come back in page pixels.
        Small crops are upscaled first: detectors miss text in a crop of a single short line."""
        x1, y1, x2, y2 = (int(round(v)) for v in box)
        x1, y1 = max(0, min(x1, x2) - pad), max(0, min(y1, y2) - pad)
        x2, y2 = min(image.width, max(x1 + 1, x2 + pad)), min(image.height, max(y1 + 1, y2 + pad))
        crop = image.crop((x1, y1, x2, y2))
        scale = 1.0
        if max(crop.size) < 400:
            scale = min(4.0, 400 / max(crop.size))
            crop = crop.resize((round(crop.width * scale), round(crop.height * scale)))
        layout, self.layout = self.layout, False  # layout models need a whole page
        try:
            page = self.read_images([crop]).pages[0]
        finally:
            self.layout = layout
        for line in page.lines:
            if line.bbox:
                bx1, by1, bx2, by2 = line.bbox
                line.bbox = (x1 + bx1 / scale, y1 + by1 / scale, x1 + bx2 / scale, y1 + by2 / scale)
        page.width, page.height = image.width, image.height
        return page


def read(source: Source, engine: str = "auto", langs="en", **kw) -> Result:
    """One-shot helper: hibr.read("scan.png", langs="ar,en")."""
    return OCR(engine, langs, **kw).read(source)


def list_engines() -> list[dict]:
    from . import keys

    out = []
    for n, c in ENGINES.items():
        ready = c.available() and (not c.cloud or bool(keys.get(c.provider)[0]))
        out.append({"name": n, "installed": ready, "description": c.description, "licence": c.licence,
                    "languages": sorted(c.languages) if c.languages else "many", "layout": c.layout_aware,
                    "cloud": c.cloud})
    return out
