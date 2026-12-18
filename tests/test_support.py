"""The language lists in hibr.support match what the engines and catalog really accept."""
import pytest

from hibr import support


def test_paddle_lists_match_paddleocr():
    pytest.importorskip("paddleocr")
    from hibr.registry.catalog import paddle_model_names

    for version, listed in ((None, support.PADDLE), ("PP-OCRv3", support.PADDLE_V3)):
        for lang in listed:
            paddle_model_names(lang, version)  # raises for a language Paddle has no model for
    with pytest.raises(Exception):
        paddle_model_names("el", "PP-OCRv3")


def test_easyocr_list_matches_easyocr():
    pytest.importorskip("easyocr")
    from easyocr import config as ec

    from hibr.registry.catalog import EASYOCR_CODES

    assert sorted(EASYOCR_CODES.get(c, c) for c in support.EASYOCR) == sorted(ec.all_lang_list)


def test_catalog_cards_have_facts():
    from fastapi.testclient import TestClient

    from hibr.server import app

    cards = {c["name"]: c for c in TestClient(app).get("/api/catalog").json()}
    assert cards["paddle:<lang>"]["pick"] == "one" and "ar" in cards["paddle:<lang>"]["langs"]
    assert cards["easyocr:<langs>"]["pick"] == "many" and cards["easyocr:<langs>"]["join"] == ","
    assert cards["tesseract:<langs>"]["join"] == "+"
    assert cards["nuqta"]["langs"] == ["ar", "en"] and cards["nuqta"]["boxes"] is False
    assert isinstance(cards["surya"]["langs"], str) and cards["surya"]["licence"]
    for c in cards.values():
        assert "hardware" in c and "licence" in c


def test_engines_report_real_language_lists():
    from hibr import list_engines

    engines = {e["name"]: e for e in list_engines()}
    assert "hi" in engines["paddle"]["languages"] and "hi" not in engines["doctr"]["languages"]
    assert engines["surya"]["languages"] == "many"
