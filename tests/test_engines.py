"""Real engines on the Arabic + English invoice line. Slow; skipped when an engine or model is missing.

Run: pytest -m slow   (set HIBR_HOME to where the models are)
"""
from pathlib import Path

import pytest

from hibr import OCR, HibrError
from hibr.engines import ENGINES

IMG = Path(__file__).parent / "data" / "invoice_ar_en.png"
ENGLISH = "Invoice No. 2025-117 Total: 1,250 EGP"
ARABIC_WORDS = ["فاتورة", "رقم", "الإجمالي"]

LANGS = {"rapidocr": "en", "doctr": "en", "paddle": "ar", "nuqta": "ar"}


def _engine(name):
    try:
        return OCR(name, langs=LANGS.get(name, "ar,en"))
    except HibrError as e:
        pytest.skip(str(e))


@pytest.mark.slow
@pytest.mark.parametrize("name", list(ENGINES))
def test_english_line(name):
    if name == "nuqta":
        pytest.skip("nuqta is prompted for Arabic only")
    text = " ".join(_engine(name).read(IMG).text.split())
    assert ENGLISH in text


@pytest.mark.slow
@pytest.mark.parametrize("name", ["surya", "nuqta", "easyocr", "tesseract", "paddle"])
def test_arabic_words(name):
    text = _engine(name).read(IMG).text
    found = [w for w in ARABIC_WORDS if w in text]
    assert len(found) >= 2, text
