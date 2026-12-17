"""The public entry point: OCR(engine, langs).read(source)."""
from __future__ import annotations

import time
from typing import Iterable

from . import languages
from .engines import AUTO_ORDER, ENGINES, Engine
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
    """

    def __init__(self, engine: str = "auto", langs="en", *, fix_digits: bool = True,
                 refine_numbers: bool = False, layout: bool = False, device: str = "auto"):
        self.langs = languages.normalize(langs)
        self.fix_digits = fix_digits
        self.refine_numbers = refine_numbers
        self.layout = layout
        self.engine: Engine = self._pick(engine.lower(), device)

    def _pick(self, name: str, device: str) -> Engine:
        if name != "auto":
            base, _, variant = name.partition(":")  # e.g. "nuqta:4b"
            if base not in ENGINES:
                raise HibrError(f"Unknown engine '{base}'. Known: {', '.join(ENGINES)}")
            return ENGINES[base](self.langs, device, variant or None)
        order = AUTO_ORDER["ar"] if "ar" in self.langs else AUTO_ORDER["default"]
        errors = []
        for candidate in order:
            cls = ENGINES[candidate]
            if not cls.available() or not all(cls.supports(l) for l in self.langs):
                continue
            try:
                return cls(self.langs, device)
            except HibrError as e:
                errors.append(f"{candidate}: {e}")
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
            page = Page(index=i, width=image.width, height=image.height, lines=self.engine.read_image(image))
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
