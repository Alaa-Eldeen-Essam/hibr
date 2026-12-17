"""Vision-language OCR models served by llama.cpp (GGUF). Slower, but the most accurate on Arabic."""
from __future__ import annotations

import html
import os
import re

from ..layout import poly_to_bbox
from ..result import Line
from ..runtime.llama import GGUFModel, get_server
from .base import Engine

SURYA_MODEL = GGUFModel(
    repo="datalab-to/surya-ocr-2.5-gguf", model_file="surya-2.5-Q8_0.gguf",
    mmproj_file="surya-2.5-mmproj.gguf", alias="datalab-to/surya-ocr-2.5", extra_args=("--special",))

NUQTA_MODEL = GGUFModel(
    repo="SalahALHaismawi/Nuqta-Arabic-OCR-0.8B-GGUF", model_file="nuqta-ocr-0.8b-Q4_K_M.gguf",
    mmproj_file="nuqta-ocr-0.8b-mmproj-f16.gguf", alias="nuqta-0.8b",
    extra_args=("--jinja", "--reasoning-budget", "0"))

_TAG = re.compile(r"<[^>]+>")
_BREAK = re.compile(r"<br\s*/?>|</(p|li|tr|h\d|div)>", re.I)


def html_to_text(fragment: str) -> str:
    text = _TAG.sub("", _BREAK.sub("\n", fragment))
    return "\n".join(l.strip() for l in html.unescape(text).splitlines() if l.strip())


class Surya(Engine):
    name = "surya"
    description = "Surya 2.5 (Datalab): layout + reading order + text in one model, 90+ languages"
    modules = ("surya", "huggingface_hub")
    layout_aware = True
    licence = "weights: modified OpenRAIL-M (limits some commercial use); code: Apache-2.0"

    def check(self):
        super().check()
        SURYA_MODEL.paths()  # raises ModelNotInstalled

    def read_image(self, image):
        srv = get_server(SURYA_MODEL)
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
    modules = ("huggingface_hub",)
    languages = frozenset({"ar", "en"})
    licence = "Apache-2.0"
    prompt = ("Transcribe the Arabic text in this image exactly as written. "
              "Include only the diacritics (tashkeel) that are visible in the image.")

    def check(self):
        super().check()
        NUQTA_MODEL.paths()

    def read_image(self, image):
        text = get_server(NUQTA_MODEL).chat(image, self.prompt)
        return [Line(l.strip()) for l in text.splitlines() if l.strip()]
