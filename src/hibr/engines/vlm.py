"""Vision-language OCR models served by llama.cpp (GGUF): slower than classic OCR, often more accurate."""
from __future__ import annotations

import html
import os
import re

from ..layout import poly_to_bbox
from ..result import Line
from ..errors import HibrError
from ..registry.catalog import GGUF, GGUFPackage
from ..runtime.llama import using
from .base import Engine


def _package(engine: Engine) -> GGUFPackage:
    name = engine.name if not engine.variant else f"{engine.name}:{engine.variant}"
    if name not in GGUF:
        raise HibrError(f"Unknown model '{name}'. Known: {', '.join(n for n in GGUF if n.startswith(engine.name))}")
    pkg = GGUFPackage(name)
    if not pkg.installed():
        from ..errors import ModelNotInstalled
        raise ModelNotInstalled(name)
    return pkg

_TAG = re.compile(r"<[^>]+>")
_BREAK = re.compile(r"<br\s*/?>|</(p|li|tr|h\d|div)>", re.I)


_ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.I | re.S)
_CELL = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.I | re.S)


def _clean(fragment: str) -> str:
    return " ".join(html.unescape(_TAG.sub(" ", fragment)).split())


def html_to_text(fragment: str) -> str:
    """Block HTML -> text. Tables become Markdown rows (| a | b |) with a header rule, so cells stay apart."""
    if "<tr" in fragment.lower():
        rows = [[_clean(c) for c in _CELL.findall(r)] for r in _ROW.findall(fragment)]
        rows = [r for r in rows if any(r)]
        if rows:
            out = ["| " + " | ".join(r) + " |" for r in rows]
            out.insert(1, "|" + "---|" * len(rows[0]))
            return "\n".join(out)
    text = _TAG.sub("", _BREAK.sub("\n", fragment))
    return "\n".join(l.strip() for l in html.unescape(text).splitlines() if l.strip())


class Surya(Engine):
    name = "surya"
    description = "Surya 2.5 (Datalab): layout + reading order + text in one model, 90+ languages"
    modules = ("surya",)
    layout_aware = True
    licence = "weights: modified OpenRAIL-M (limits some commercial use); code: Apache-2.0"

    def check(self):
        super().check()
        self.package = _package(self)

    #: The address of a llama-server the main process runs for this engine (set by hibr.worker): one process decides
    #: which models are on the graphics card.
    llama_url: str | None = None

    def read_image(self, image):
        if self.llama_url:
            return self._read(image, self.llama_url)
        with using(self.package) as srv:
            return self._read(image, srv.url)

    def _read(self, image, server: str):
        # Surya reads its settings at import time, so point it at Hibr's server before the first import.
        os.environ.update(SURYA_INFERENCE_BACKEND="llamacpp", SURYA_INFERENCE_URL=f"{server}/v1",
                          SURYA_INFERENCE_AUTOSTART="0")
        from surya.inference import SuryaInferenceManager
        from surya.recognition import RecognitionPredictor
        from surya.settings import settings

        if settings.SURYA_INFERENCE_URL != f"{server}/v1" or self.__dict__.get("_url") != server:  # on a new port
            settings.SURYA_INFERENCE_URL = f"{server}/v1"
            self.__dict__.pop("_rec", None)
            self._url = server
        if not hasattr(self, "_rec"):
            self._rec = RecognitionPredictor(SuryaInferenceManager())
        page = self._rec([image], full_page=True)[0]
        lines = []
        for block in sorted(page.blocks, key=lambda b: b.reading_order):
            if block.skipped or block.error:
                continue
            text = html_to_text(block.html)
            if text:
                lines.append(Line(text, poly_to_bbox(block.polygon), block.confidence, block.label))
        return lines


_IMG_TAG = re.compile(r"<img>.*?</img>|</?img>", re.I | re.S)


class Nuqta(Engine):
    name = "nuqta"
    description = "Nuqta Arabic OCR 0.8B: best published Arabic accuracy, keeps visible tashkeel"
    modules = ()
    languages = frozenset({"ar", "en"})
    licence = "Apache-2.0"
    prompt = ("Transcribe the Arabic text in this image exactly as written. "
              "Include only the diacritics (tashkeel) that are visible in the image.")

    def check(self):
        super().check()
        self.package = _package(self)

    def read_image(self, image):
        with using(self.package) as srv:
            text = _IMG_TAG.sub(" ", srv.chat(image, self.prompt))  # it marks photos as <img>image here</img>
        return [Line(" ".join(l.split())) for l in text.splitlines() if l.strip()]


class PaddleVL(Engine):
    name = "paddle-vl"
    description = "PaddleOCR-VL 1.5: layout + text, tables and formulas in one 0.9B model, 100+ languages (slow on CPU)"
    modules = ("paddleocr",)
    layout_aware = True
    licence = "Apache-2.0"

    def check(self):
        super().check()
        from paddlex.utils.deps import is_extra_available

        from ..errors import EngineNotInstalled, ModelNotInstalled
        from ..registry.catalog import PADDLE_SETS, PaddleModels

        if not is_extra_available("ocr"):
            raise EngineNotInstalled(self.name, 'PaddleOCR-VL needs: pip install "paddlex[ocr]"')
        if not PaddleModels("paddle-vl", *PADDLE_SETS["paddle-vl"]).installed():
            raise ModelNotInstalled("paddle-vl")

    def read_image(self, image):
        import numpy as np

        from ..registry.catalog import paddle_model_dir

        if not hasattr(self, "_vl"):
            from paddleocr import PaddleOCRVL

            self._vl = PaddleOCRVL(
                vl_rec_model_name="PaddleOCR-VL-1.5-0.9B", vl_rec_model_dir=str(paddle_model_dir("PaddleOCR-VL-1.5")),
                layout_detection_model_name="PP-DocLayoutV3",
                layout_detection_model_dir=str(paddle_model_dir("PP-DocLayoutV3")),
                use_doc_orientation_classify=False, use_doc_unwarping=False)
        res = self._vl.predict(np.asarray(image.convert("RGB"))[:, :, ::-1])[0]
        from ..postprocess.layout import LABELS

        lines = []
        for block in res["parsing_res_list"]:
            get = (lambda k: block.get(k)) if isinstance(block, dict) else (lambda k: getattr(block, k, None))
            content = get("block_content") or get("content") or ""
            text = html_to_text(content) if "<" in content else content.strip()
            bbox = get("block_bbox") or get("bbox")
            label = get("block_label") or get("label") or "text"
            if text:
                lines.append(Line(text, tuple(float(v) for v in bbox) if bbox is not None else None, None,
                                  LABELS.get(label, label)))
        return lines


class GGUFOCR(Engine):
    """A document OCR model from the catalog, run by llama.cpp. Each subclass is one model: its catalog name, the
    prompt its makers publish, and the shape of its answer (text, Markdown, or a JSON list of layout elements)."""
    modules = ()
    prompt: str = ""
    output: str = "markdown"  # "markdown" (also plain text and HTML tables) or "layout-json"
    text_first: bool = False  # the prompt before the image, as some models' llama.cpp examples send it
    max_tokens = 8192

    def check(self):
        super().check()
        self.package = _package(self)

    def read_image(self, image):
        with using(self.package) as srv:
            raw = srv.chat(image, self.prompt, self.max_tokens, self.text_first)
        return parse_vlm_answer(raw, self.output)


_LAYOUT_LABEL = {"title": "Title", "header": "PageHeader", "page-header": "PageHeader", "footer": "PageFooter",
                 "page-footer": "PageFooter", "table": "Table", "formula": "Formula", "section-header": "SectionHeader"}


def parse_vlm_answer(raw: str, output: str = "markdown") -> list[Line]:
    """A model's answer -> lines. Markdown and HTML tables stay whole; layout JSON keeps each element's category."""
    from .cloud import plain_lines

    raw = re.sub(r"<\|[^|>]*\|>|<think>.*?</think>", "", raw, flags=re.S).strip()  # special tokens, thinking
    if output == "layout-json":
        import json

        m = re.search(r"```(?:json)?\s*(.*?)(?:```|$)", raw, re.S)
        text = (m.group(1) if m else raw).strip()
        try:
            items = json.loads(text)
        except json.JSONDecodeError:  # cut off at the token limit: drop the last, unfinished element
            cut = text.rfind("{")
            try:
                items = json.loads(text[:cut].rstrip().rstrip(",") + "]") if cut > 0 else []
            except json.JSONDecodeError:
                items = []
        if isinstance(items, dict):
            items = items.get("elements") or items.get("layout") or [items]
        if items:
            lines = []
            for el in items:
                if not isinstance(el, dict) or not str(el.get("text") or "").strip():
                    continue
                label = _LAYOUT_LABEL.get(str(el.get("category", "")).lower())
                for line in plain_lines(str(el["text"])):
                    lines.append(Line(line.text, label=line.label or label))
            return lines
    return plain_lines(raw)


def _vlm(name: str, prompt: str, languages=None, output: str = "markdown", text_first: bool = False) -> type[GGUFOCR]:
    from ..registry.catalog import GGUF_INFO

    description, licence = GGUF_INFO[name]
    return type(name.replace("-", "_").title().replace("_", ""), (GGUFOCR,), dict(
        name=name, description=description, licence=licence, prompt=prompt, output=output, text_first=text_first,
        languages=frozenset(languages) if languages else None))


# Prompts as published on each model's card, or in the llama.cpp pull request that added the model where llama.cpp
# expects its own short prompt (DeepSeek-OCR: ggml-org/llama.cpp#17400; dots.ocr: #17575; Qianfan-OCR: #20847).
GLMOCR = _vlm("glm-ocr", "Text Recognition:", ["zh", "en", "fr", "es", "ru", "de", "ja", "ko"])
LightOnOCR = _vlm("lighton-ocr", "", ["en", "fr", "de", "es", "it", "nl", "pt", "sv", "da", "zh", "ja"])
MiniCPMOCR = _vlm("minicpm-ocr", "Text Recognition:", ["zh", "en"])
TyphoonOCR = _vlm("typhoon-ocr", """- Extract layout information from the provided PDF image.
- For each layout element, output its bbox, category, and the text content within the bbox.
- Bbox format: [x1, y1, x2, y2].
- Allowed layout categories: ['header', 'title', 'text', 'figure', 'table', 'formula', 'figure_caption', \
'table_caption', 'formula_caption', 'figure_footnote', 'table_footnote', 'page_footnote', 'footer'].
- Text extraction and formatting:
  1) For 'figure', the text field must be an empty string.
  2) For 'formula', format text as LaTeX.
  3) For 'table', format text as HTML.
  4) For all other categories (e.g., text, title), format text as Markdown.
- The output text must be exactly the original text from the image, with no translation or rewriting.
- Sort all layout elements in human reading order.
- Final output must be a single JSON object.""", ["th", "en"], output="layout-json")
DotsOCR = _vlm("dots-ocr", "OCR", text_first=True)
DeepSeekOCR = _vlm("deepseek-ocr", "OCR markdown", text_first=True)
QianfanOCR = _vlm("qianfan-ocr", "Parse this document to Markdown.")
GGUF_OCR = (GLMOCR, LightOnOCR, MiniCPMOCR, TyphoonOCR, DotsOCR, DeepSeekOCR, QianfanOCR)


class HFModel(GGUFOCR):
    """Any GGUF vision model from Hugging Face, pulled with `hibr pull hf:<org>/<repo>`; read with -m hf:<org>/<repo>."""
    name = "hf"
    description = ("Any GGUF vision model on Hugging Face: hibr pull hf:<org>/<repo>, then -m hf:<org>/<repo>. "
                   "Hibr has not checked these models; quality and licences vary")
    licence = "the model's own licence"
    prompt = ("Read all the text in this image, in reading order. Write tables as Markdown tables. "
              "Output only the text.")

    def check(self):
        from ..errors import ModelNotInstalled
        from ..registry.catalog import HFGGUFPackage

        if not self.variant:
            raise HibrError("Name the model: -m hf:<org>/<repo>, e.g. hf:ggml-org/GLM-OCR-GGUF")
        self.package = HFGGUFPackage(self.variant)
        if not self.package.installed():
            raise ModelNotInstalled(self.package.name)
