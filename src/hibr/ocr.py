"""The public entry point: OCR(engine, langs).read(source)."""
from __future__ import annotations

import time
from typing import Iterable

from . import languages
from .engines import ENGINES, Engine, auto_order
from .errors import HibrError, NoEngine
from .isolation import make_engine
from .inputs import Source, open_pages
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
                 prompt: str | None = None, cache: bool = True, clean: str | None = None,
                 fallback: bool | None = None):
        self.langs = languages.normalize(langs)
        self.fix_digits = fix_digits
        self.refine_numbers = refine_numbers
        self.layout = layout
        self.keep_raw = keep_raw
        self._prompt = prompt
        #: Reuse an earlier result for the same page, engine and settings (HIBR_NO_CACHE=1 turns it off everywhere).
        self.cache = cache
        #: Clean each page up before reading ("basic": straighten and contrast); boxes are in the cleaned page.
        self.clean = clean or None
        #: When the engine fails on a page, read that page with the next suitable installed engine.
        #: None (the default) means: on for "auto", off for a named engine.
        self.fallback = (engine.strip().lower() == "auto") if fallback is None else fallback
        self._fallbacks: dict[str, Engine] = {}
        if self.clean:
            from .preprocess import get as pipeline

            pipeline(self.clean)  # an unknown name fails here, not on the first page
        #: Why "auto" chose this engine (None when the engine was named).
        self.auto_reason: str | None = None
        base, sep, variant = engine.strip().partition(":")
        # Names on Hugging Face, a cloud provider or your own server keep their case (vLLM: Qwen/Qwen3-VL-8B-Instruct)
        exact = base.lower() in ("hf", "server") or getattr(ENGINES.get(base.lower()), "cloud", False)
        self.engine: Engine = self._pick(base.lower() + sep + (variant if exact else variant.lower()), device)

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
        return self.read_images(open_pages(source, pages))

    def _use_prompt(self) -> None:
        """The prompt for this read: the one given to OCR(), else the user's saved one, else the default. Read
        every time, so a prompt edited in the app or CLI applies to engines that are already loaded."""
        default = getattr(self.engine, "cls", type(self.engine)).prompt  # RemoteEngine keeps the class
        if not isinstance(default, str):
            return
        from . import prompts

        own = self._prompt or prompts.saved(prompts.key(self.engine.name, self.engine.variant))
        finish = getattr(getattr(self.engine, "cls", type(self.engine)), "finish_prompt", None)
        self.engine.prompt = (finish(own) if finish else own) if own else default

    def read_images(self, images: list) -> Result:
        """OCR page images (a list of PIL images, or open_pages()). `read()` is open_pages() + this."""
        from . import cache, usage

        self._use_prompt()
        result = Result(engine=self.engine.name, languages=self.langs)
        use_cache = self.cache and not self.keep_raw and cache.enabled()
        numbers = getattr(images, "numbers", None) or range(len(images))  # which pages of the document these are
        for i, image in zip(numbers, images):
            k = cache.key(image, self._cache_settings()) if use_cache else None
            if k and (hit := cache.get(k, i)):
                usage.record(self.engine, cached=True)
                result.pages.append(hit)
                continue
            t = time.perf_counter()
            if self.clean:
                from .preprocess import get as pipeline

                image = pipeline(self.clean)(image)
            try:
                lines, used = usage.metered(self.engine, image), None
            except Exception as e:
                if not self.fallback:
                    raise
                lines, used = self._read_with_fallback(image, e)
                k = None  # don't keep a stand-in's answer as the chosen engine's
            page = Page(index=i, width=image.width, height=image.height, lines=lines, fallback=used)
            if self.keep_raw:
                page.raw = self.engine.last_raw
            if self.layout and not self.engine.layout_aware:
                from .postprocess.layout import apply_layout

                apply_layout(page, image)
            if self.fix_digits:
                normalize_page(page)
            if self.refine_numbers:
                refine_numeric_lines(page, image, lambda crop: usage.metered(self.engine, crop, "refine"), RefineOptions())
            page.seconds = round(time.perf_counter() - t, 3)
            if k:
                cache.put(k, page)
            result.pages.append(page)
        return result

    def _read_with_fallback(self, image, error: Exception):
        """The chosen engine failed on this page: try the other installed engines for these languages, in auto order."""
        from . import usage
        from .config import has_gpu

        tried = [f"{self.engine.name}: {type(error).__name__}: {error}"]
        for name, _ in auto_order(self.langs, has_gpu()):
            cls = ENGINES[name]
            if name == self.engine.name or not cls.available() or not all(cls.supports(l) for l in self.langs):
                continue
            try:
                if name not in self._fallbacks:
                    self._fallbacks[name] = make_engine(cls, self.langs, "auto")
                return usage.metered(self._fallbacks[name], image), f"{name} ({self.engine.name} failed: {error})"[:200]
            except Exception as e:
                tried.append(f"{name}: {type(e).__name__}: {e}")
        raise HibrError("Every engine failed on this page:\n" + "\n".join(tried)) from error

    def _cache_settings(self) -> dict:
        """Everything besides the pixels that changes what a read returns."""
        from . import __version__

        e = self.engine
        s = {"engine": e.name, "variant": e.variant, "langs": self.langs, "layout": self.layout,
             "fix_digits": self.fix_digits, "refine_numbers": self.refine_numbers, "hibr": __version__,
             "prompt": e.prompt if isinstance(e.prompt, str) else None, "clean": self.clean}
        if e.name == "server":  # the same model name on another server is another model
            from .config import server_url

            s["server"] = server_url()[0]
        return s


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
