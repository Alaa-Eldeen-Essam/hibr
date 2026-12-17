"""Vision-language OCR models served by llama.cpp (GGUF). Slower, but the most accurate on Arabic."""
from __future__ import annotations

import html
import os
import re

from ..layout import poly_to_bbox
from ..result import Line
from ..errors import HibrError
from ..registry.catalog import GGUF, GGUFPackage
from ..runtime.llama import get_server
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

    def read_image(self, image):
        srv = get_server(self.package)
        # Surya reads its settings at import time, so point it at Hibr's server before the first import.
        os.environ.update(SURYA_INFERENCE_BACKEND="llamacpp", SURYA_INFERENCE_URL=f"{srv.url}/v1",
                          SURYA_INFERENCE_AUTOSTART="0")
        from surya.inference import SuryaInferenceManager
        from surya.recognition import RecognitionPredictor
        from surya.settings import settings

        if settings.SURYA_INFERENCE_URL != f"{srv.url}/v1":  # server restarted on a new port
            settings.SURYA_INFERENCE_URL = f"{srv.url}/v1"
            self.__dict__.pop("_rec", None)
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
        text = get_server(self.package).chat(image, self.prompt)
        return [Line(l.strip()) for l in text.splitlines() if l.strip()]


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
