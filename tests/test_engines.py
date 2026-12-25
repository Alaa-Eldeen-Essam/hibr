"""Real engines on the Arabic + English invoice line. Slow; skipped when an engine or model is missing.

Run: pytest -m slow   (set HIBR_HOME to where the models are)
"""
import os
from pathlib import Path

import pytest

from hibr import OCR, HibrError
from hibr.engines import ENGINES

IMG = Path(__file__).parent / "data" / "invoice_ar_en.png"
ENGLISH = "Invoice No. 2025-117 Total: 1,250 EGP"
ARABIC_WORDS = ["فاتورة", "رقم", "الإجمالي"]

LANGS = {"rapidocr": "en", "doctr": "en", "paddle": "ar", "nuqta": "ar"}


def _engine(name):
    if name == "paddle-vl" and not os.environ.get("HIBR_TEST_VL"):
        pytest.skip("paddle-vl takes ~11 min per page on CPU; set HIBR_TEST_VL=1 to run it")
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


@pytest.mark.slow
@pytest.mark.parametrize("model,langs", [("paddle:server", "en"), ("paddle:v3", "ar"), ("paddle:fix", "ar")])
def test_paddle_variants(model, langs):
    text = _engine_for(model, langs).read(IMG).text
    assert "2025-117" in text  # paddle:v3 (older models) drops letters, e.g. "nvoice No. 2025-117"


@pytest.mark.slow
def test_layout_labels_and_order():
    try:
        r = OCR("tesseract", langs="ar,en", layout=True).read(SAMPLE)
    except HibrError as e:
        pytest.skip(str(e))
    labels = [l.label for l in r.pages[0].lines]
    assert "Table" in labels and "PageHeader" in labels
    texts = [l.text for l in r.pages[0].lines]
    assert texts.index(next(t for t in texts if "Thank you" in t)) > texts.index(next(t for t in texts if "Stapler" in t))


def _engine_for(model, langs):
    try:
        return OCR(model, langs=langs)
    except HibrError as e:
        pytest.skip(str(e))


SAMPLE = Path(__file__).parent.parent / "desktop" / "public" / "sample-invoice.png"


def test_auto_routing_follows_script_and_hardware():
    from hibr.engines import ENGINES, auto_order

    def names(langs, gpu):
        return [n for n, _ in auto_order(langs, gpu)]

    assert names(["ar", "en"], True)[:2] == ["surya", "nuqta"]  # boxes and tables first, then the lowest error rate
    assert names(["fa"], False)[0] == "surya"
    assert names(["en"], False)[:2] == ["rapidocr", "doctr"]  # fast on CPU, close to the best
    assert names(["en"], True)[0] == "surya"
    assert names(["ja"], True)[0] == "paddle"
    assert names(["zh"], True)[0] == "rapidocr"  # as accurate as paddle on Chinese forms, much faster
    assert names(["zh", "en"], False)[0] == "rapidocr"
    assert names(["zh", "ja"], False)[0] == "paddle"
    assert names(["ru"], False)[0] == "paddle"
    for langs in (["ar"], ["en"], ["zh"], ["hi"]):
        for gpu in (True, False):
            order = auto_order(langs, gpu)
            assert all(not ENGINES[n].cloud for n, _ in order) and all(why for _, why in order)


def test_auto_uses_published_results_for_languages_hibr_has_not_measured():
    from hibr.engines import ENGINES, auto_order
    from hibr.languages import TESSERACT

    def names(langs, gpu=True):
        return [n for n, _ in auto_order(langs, gpu)]

    assert names(["fr"])[0] == "surya" and names(["vi"])[0] == "paddle"  # both Latin script, but Surya is weak on Vietnamese
    assert names(["th"])[:2] == ["paddle", "typhoon-ocr"]
    assert names(["gu"])[0] == "dots-ocr" and "dots-ocr" not in names(["gu"], gpu=False)  # too slow without a GPU
    assert names(["am"]).index("tesseract") < names(["am"]).index("surya")  # Surya's makers report 29% for Amharic
    assert names(["zh-tw"])[0] == names(["zh-tw"], False)[0] == "paddle"
    assert names(["en", "fr"]) == names(["fr"]) and "rapidocr" not in names(["fr"])
    assert "not measured by Hibr" in auto_order(["fr"], True)[0][1]
    assert "same script" in auto_order(["fa"], True)[0][1] and "not measured" not in auto_order(["hi"], True)[0][1]
    for lang in TESSERACT:
        for gpu in (True, False):
            order = auto_order([lang], gpu)
            assert order and len({n for n, _ in order}) == len(order), lang
            assert all(n in ENGINES and not ENGINES[n].cloud and why for n, why in order), lang


def test_auto_explains_its_choice(monkeypatch):
    import hibr.ocr as ocr_mod
    from hibr import OCR

    picked = []

    class Fake:
        cloud = False

        def __init__(self, langs, device, variant=None):
            picked.append(langs)

        @classmethod
        def available(cls):
            return True

        @classmethod
        def supports(cls, lang):
            return True

    monkeypatch.setattr(ocr_mod, "ENGINES", {n: Fake for n in ("nuqta", "surya", "easyocr", "paddle", "tesseract")})
    o = OCR("auto", langs="ar")
    assert "Arabic" in o.auto_reason and picked == [["ar"]]
    assert OCR("tesseract", langs="ar").auto_reason is None
