"""Engine packs in their own environments: the worker protocol, run against a real `python -m hibr.worker` process.

The "pack environment" here is the test's own Python, so no packages are installed; what is tested is that an engine
whose libraries do not import in the main process is built and run in the worker, with the same results and errors.
"""
import sys

import pytest
from PIL import Image, ImageDraw, ImageFont

from hibr import isolation
from hibr.errors import HibrError, ModelNotInstalled


@pytest.fixture
def fake_pack(tmp_path, monkeypatch):
    """Every pack is 'ready' and its worker runs this Python."""
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    monkeypatch.setattr(isolation, "pack_python", lambda pack: __import__("pathlib").Path(sys.executable))
    monkeypatch.setattr(isolation, "ready", lambda pack: bool(pack))
    yield
    isolation.stop_workers()


def test_values_cross_the_boundary_unchanged():
    from hibr.result import Line

    img = Image.new("RGB", (30, 20), "red")
    out = isolation.decode(isolation.encode({"a": (1, 2), "img": img, "lines": [Line("x", (1, 2, 3, 4), 0.5, "Text")]}))
    assert out["a"] == [1, 2] and out["img"].size == (30, 20) and out["img"].getpixel((0, 0)) == (255, 0, 0)
    assert out["lines"][0] == Line("x", (1, 2, 3, 4), 0.5, "Text")


def test_call_runs_in_the_worker_and_print_does_not_break_replies(fake_pack):
    assert isolation.call("paddle", "builtins:print", "noise on stdout") is None  # printed to the worker's stderr
    info = isolation.worker("paddle").ask({"op": "ping"})
    assert info["python"]


def test_worker_errors_come_back_as_the_same_hibr_error(fake_pack):
    with pytest.raises(HibrError, match="no-such-model"):
        isolation.call("paddle", "hibr.registry.catalog:resolve", "no-such-model")
    with pytest.raises(ModelNotInstalled) as e:
        isolation.raise_error({"type": "ModelNotInstalled", "message": "Model 'x' is not downloaded", "attrs": {"model": "x"}})
    assert e.value.model == "x" and "not downloaded" in str(e.value)


def test_engine_without_local_libraries_reads_in_its_worker(fake_pack, monkeypatch):
    pytest.importorskip("rapidocr")
    from hibr import OCR
    from hibr.engines import ENGINES

    monkeypatch.setattr(ENGINES["rapidocr"], "importable", classmethod(lambda cls: False))
    ocr = OCR("rapidocr", langs="en")
    assert type(ocr.engine).__name__ == "RemoteEngine"

    img = Image.new("RGB", (900, 200), "white")
    font = ImageFont.truetype("arial.ttf", 64) if sys.platform == "win32" else ImageFont.load_default()
    ImageDraw.Draw(img).text((30, 60), "Invoice 2025", fill="black", font=font)
    page = ocr.read_images([img]).pages[0]
    text = " ".join(l.text for l in page.lines)
    assert "2025" in text and page.lines[0].bbox is not None
