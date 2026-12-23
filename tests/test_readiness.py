"""An engine is ready only when it can read: package, model files and runtime, or its key."""
import pytest

from hibr import config, keys
from hibr.engines import ENGINES
from hibr.readiness import missing
from hibr.registry.catalog import DocTRPackage, GGUFPackage


@pytest.fixture
def empty(monkeypatch, tmp_path):
    """A computer with every engine package, and no model, key or server."""
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    for cls in ENGINES.values():
        monkeypatch.setattr(cls, "available", classmethod(lambda c: True))
    monkeypatch.setattr(keys, "get", lambda provider: (None, None))
    monkeypatch.setattr(config, "tesseract_binary", lambda: str(tmp_path / "bin" / "tesseract"))
    monkeypatch.setattr(config, "llama_server_binary", lambda: "llama-server")
    monkeypatch.setattr("hibr.engines.cloud.server_models", lambda timeout: {"reachable": False, "models": [], "error": "no server answers"})
    return tmp_path


def touch(*paths):
    for p in paths:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.touch()


def test_without_models_only_the_engine_that_brings_its_own_is_ready(empty):
    assert [n for n in ENGINES if missing(n) is None] == ["rapidocr"]
    assert missing("glm-ocr") == "hibr pull glm-ocr" and missing("nuqta") == "hibr pull nuqta"
    assert missing("gemini") == "hibr key set gemini" and "no server answers" in missing("server")


def test_a_package_that_is_not_there_comes_first(empty, monkeypatch):
    monkeypatch.setattr(ENGINES["paddle-vl"], "available", classmethod(lambda c: False))
    assert missing("paddle-vl") == "pip install hibr[paddle]"


def test_vision_models_need_their_files_and_llama_cpp(empty, monkeypatch):
    touch(*GGUFPackage("glm-ocr").paths())
    assert missing("glm-ocr") is None and missing("dots-ocr") == "hibr pull dots-ocr"
    monkeypatch.setattr(config, "llama_server_binary", lambda: None)
    assert missing("glm-ocr") == "hibr pull llama.cpp"


def test_another_size_of_the_model_is_named(empty):
    touch(*GGUFPackage("nuqta:4b").paths())
    assert missing("nuqta") == "use engine nuqta:4b (downloaded), or hibr pull nuqta"


def test_classic_engines_need_one_model(empty):
    paddle = empty / "paddle" / "official_models"
    touch(paddle / "PP-OCRv6_medium_det" / "inference.yml", paddle / "PP-OCRv5_server_rec" / "inference.yml",
          paddle / "arabic_PP-OCRv3_mobile_rec" / "inference.yml", empty / "easyocr" / "craft_mlt_25k.pth",
          empty / "tesseract" / "tessdata" / "osd.traineddata")
    assert missing("paddle") and missing("easyocr") and missing("tesseract")  # detectors and other variants' models only
    touch(paddle / "PP-OCRv6_medium_rec" / "inference.yml", empty / "easyocr" / "english_g2.pth",
          empty / "tesseract" / "tessdata" / "fra.traineddata", *DocTRPackage().paths())
    assert [missing(n) for n in ("paddle", "easyocr", "tesseract", "doctr")] == [None] * 4


def test_a_server_with_a_model_is_ready(empty, monkeypatch):
    monkeypatch.setattr("hibr.engines.cloud.server_models", lambda timeout: {"reachable": True, "models": ["glm-ocr"], "error": None})
    assert missing("server") is None
