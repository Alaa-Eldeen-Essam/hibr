from .base import Engine
from .classic import DocTR, EasyOCR, Paddle, RapidOCR, Tesseract
from .vlm import Nuqta, PaddleVL, Surya

ENGINES: dict[str, type[Engine]] = {e.name: e for e in (Tesseract, Paddle, EasyOCR, RapidOCR, DocTR, Surya, Nuqta, PaddleVL)}

# "auto" tries these in order and uses the first one that is installed and reads every requested language.
# Arabic: Surya was the most accurate in the Phase 0 smoke test; Nuqta is a close second and Arabic-only.
AUTO_ORDER = {
    "ar": ["surya", "nuqta", "easyocr", "paddle", "tesseract"],
    "default": ["paddle", "easyocr", "surya", "tesseract", "rapidocr", "doctr"],
}

__all__ = ["Engine", "ENGINES", "AUTO_ORDER", *ENGINES]
