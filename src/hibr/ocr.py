"""The public entry point: OCR(engine, langs).read(source)."""
from __future__ import annotations

import time
from typing import Iterable

from . import languages
from .engines import ENGINES, Engine, auto_order
from .errors import HibrError, NoEngine
from .isolation import make_engine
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
    prompt:      for engines that read with a prompt (vision-language models): use this one instead of the
                 saved prompt (hibr.prompts) or the engine's default.
    """

    def __init__(self, engine: str = "auto", langs="en", *, fix_digits: bool = True,
                 refine_numbers: bool = False, layout: bool = False, device: str = "auto", keep_raw: bool = False,
                 prompt: str | None = None):
        self.langs = languages.normalize(langs)
        self.fix_digits = fix_digits
        self.refine_numbers = refine_numbers
        self.layout = layout
        self.keep_raw = keep_raw
        self._prompt = prompt
        #: Why "auto" chose this engine (None when the engine was named).
        self.auto_reason: str | None = None
        base, sep, variant = engine.strip().partition(":")  # hf:<org>/<repo> keeps its case (Hugging Face ids do)
        self.engine: Engine = self._pick(base.lower() + sep + (variant if base.lower() == "hf" else variant.lower()),
                                          device)

    def _pick(self, name: str, device: str) -> Engine:
        if name != "auto":
            base, _, variant = name.partition(":")  # e.g. "nuqta:4b"
            if base not in ENGINES:
                raise HibrError(f"Unknown engine '{base}'. Known: {', '.join(ENGINES)}")
            return make_engine(ENGINES[base], self.langs, device, variant or None)
        from .config import has_gpu

        gpu = device in ("cuda", "gpu") or (device == "auto" and has_gpu())
        errors = []
        for candidate, why in auto_order(self.langs, gpu):
            cls = ENGINES[candidate]
            if not cls.available() or not all(cls.supports(l) for l in self.langs):
                continue
            try:
                engine = make_engine(cls, self.langs, device)
            except HibrError as e:
                errors.append(f"{candidate}: {e}")
                continue
            self.auto_reason = why
            return engine
        raise NoEngine(self.langs, "\n".join(errors))

    @property
    def name(self) -> str:
        return self.engine.name

    def read(self, source: Source, pages: Iterable[int] | None = None) -> Result:
        return self.read_images(load_pages(source, pages))

    def _use_prompt(self) -> None:
        """The prompt for this read: the one given to OCR(), else the user's saved one, else the default. Read
        every time, so a prompt edited in the app or CLI applies to engines that are already loaded."""
        default = getattr(self.engine, "cls", type(self.engine)).prompt  # RemoteEngine keeps the class
        if not isinstance(default, str):
            return
        from . import prompts

        self.engine.prompt = self._prompt or prompts.saved(prompts.key(self.engine.name, self.engine.variant)) \
            or default

    def read_images(self, images: list) -> Result:
        """OCR already-loaded page images (PIL). `read()` is load_pages() + this."""
        self._use_prompt()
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
        The crop is upscaled if small and centred on a white page: layout-first engines such as Surya return
        nothing for a thin strip on its own, and detectors find more text with a margin around it."""
        from PIL import Image

        x1, y1, x2, y2 = (int(round(v)) for v in box)
        x1, y1 = max(0, min(x1, x2) - pad), max(0, min(y1, y2) - pad)
        x2, y2 = min(image.width, max(x1 + 1, x2 + pad)), min(image.height, max(y1 + 1, y2 + pad))
        crop = image.crop((x1, y1, x2, y2)).convert("RGB")
        scale = min(4.0, max(1.0, 400 / max(crop.size)))
        if scale > 1:
            crop = crop.resize((round(crop.width * scale), round(crop.height * scale)))
        width = max(1000, crop.width + 100)
        height = max(width * 3 // 4, crop.height + 100)
        canvas = Image.new("RGB", (width, height), "white")
        ox, oy = (width - crop.width) // 2, (height - crop.height) // 2
        canvas.paste(crop, (ox, oy))
        layout, self.layout = self.layout, False  # layout models need a whole page
        try:
            page = self.read_images([canvas]).pages[0]
        finally:
            self.layout = layout
        for line in page.lines:
            if line.bbox:
                bx1, by1, bx2, by2 = line.bbox
                line.bbox = (x1 + (bx1 - ox) / scale, y1 + (by1 - oy) / scale,
                             x1 + (bx2 - ox) / scale, y1 + (by2 - oy) / scale)
        if len(page.lines) == 1 and page.lines[0].bbox is None:  # engines without boxes (nuqta): the area is the box
            page.lines[0].bbox = (float(min(box[0], box[2])), float(min(box[1], box[3])),
                                  float(max(box[0], box[2])), float(max(box[1], box[3])))
        page.width, page.height = image.width, image.height
        return page


def read(source: Source, engine: str = "auto", langs="en", **kw) -> Result:
    """One-shot helper: hibr.read("scan.png", langs="ar,en")."""
    return OCR(engine, langs, **kw).read(source)


def list_engines() -> list[dict]:
    from . import keys
    from .support import ENGINE_LANGUAGES

    out = []
    for n, c in ENGINES.items():
        ready = c.available() and (not c.cloud or bool(keys.get(c.provider)[0]))
        out.append({"name": n, "installed": ready, "description": c.description, "licence": c.licence,
                    "languages": ENGINE_LANGUAGES.get(n) or (sorted(c.languages) if c.languages else "many"), "layout": c.layout_aware,
                    "cloud": c.cloud, "prompt": c.prompt if isinstance(c.prompt, str) else None})
    return out
