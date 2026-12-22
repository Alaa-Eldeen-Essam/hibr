"""Automatic fallback: when the chosen engine fails on a page, the next suitable installed engine reads it."""

import pytest
from PIL import Image

import hibr.ocr as ocr_mod
from hibr.engines import ENGINES
from hibr.engines.base import Engine
from hibr.errors import HibrError
from hibr.ocr import OCR
from hibr.result import Line


class Flaky(Engine):
    name = "flaky"
    description = "fails on dark pages"
    licence = "test"

    def check(self):
        pass

    def read_image(self, image):
        if image.getpixel((0, 0)) == (0, 0, 0):
            raise RuntimeError("model crashed")
        return [Line("flaky read it")]


class Steady(Engine):
    name = "steady"
    description = "always works"
    licence = "test"

    def check(self):
        pass

    def read_image(self, image):
        return [Line("steady read it")]


class Broken(Steady):
    name = "broken"

    def read_image(self, image):
        raise RuntimeError("also crashed")


@pytest.fixture
def engines(monkeypatch, tmp_path):
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    for cls in (Flaky, Steady, Broken):
        monkeypatch.setitem(ENGINES, cls.name, cls)
        monkeypatch.setattr(cls, "importable", classmethod(lambda c: True), raising=False)
        monkeypatch.setattr(cls, "available", classmethod(lambda c: True))
    order = [("flaky", "first choice"), ("broken", "second"), ("steady", "third")]
    monkeypatch.setattr(ocr_mod, "auto_order", lambda langs, gpu: order)
    monkeypatch.setattr("hibr.config.has_gpu", lambda: False)


PAGES = [Image.new("RGB", (40, 20), "white"), Image.new("RGB", (40, 20), "black")]


def test_auto_falls_back_page_by_page(engines):
    reader = OCR("auto", langs="en")
    assert reader.name == "flaky"
    result = reader.read_images(PAGES)
    assert [p.text for p in result.pages] == ["flaky read it", "steady read it"]
    assert result.pages[0].fallback is None
    assert result.pages[1].fallback.startswith("steady (flaky failed: model crashed")


def test_a_named_engine_fails_unless_asked(engines):
    with pytest.raises(RuntimeError, match="model crashed"):
        OCR("flaky", langs="en").read_images(PAGES)
    result = OCR("flaky", langs="en", fallback=True).read_images(PAGES)
    assert result.pages[1].text == "steady read it"


def test_when_every_engine_fails_the_error_lists_them(engines, monkeypatch):
    monkeypatch.setattr(ocr_mod, "auto_order", lambda langs, gpu: [("flaky", ""), ("broken", "")])
    with pytest.raises(HibrError, match="(?s)Every engine failed.*flaky: RuntimeError: model crashed.*broken"):
        OCR("auto", langs="en").read_images(PAGES)
