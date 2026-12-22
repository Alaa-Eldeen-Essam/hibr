"""Clean-up before reading: straighten crooked pages, lift faint ones, and add-on pipelines."""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from hibr import preprocess
from hibr.errors import HibrError
from hibr.ocr import OCR

IMG = Path(__file__).parent / "data" / "invoice_ar_en.png"


@pytest.mark.parametrize("turn", [-12, -4, 3, 9])
def test_tilted_pages_are_found_and_straightened(turn):
    page = Image.open(IMG).convert("RGB").rotate(turn, expand=True, fillcolor="white")
    assert preprocess.skew_angle(page) == pytest.approx(-turn, abs=0.3)
    assert preprocess.skew_angle(preprocess.straighten(page)) == pytest.approx(0, abs=0.3)


def test_straight_and_empty_pages_are_left_alone():
    page = Image.open(IMG).convert("RGB")
    assert preprocess.straighten(page) is page
    blank = Image.new("RGB", (400, 300), "white")
    assert preprocess.skew_angle(blank) == 0.0


def test_contrast_turns_faint_ink_dark():
    a = np.asarray(Image.open(IMG).convert("L"), dtype=np.float32)
    faint = Image.fromarray((150 + a * 95 / 255).astype(np.uint8)).convert("RGB")
    out = np.asarray(preprocess.contrast(faint).convert("L"))
    assert out.min() < 40 and out.max() > 230


def test_unknown_pipeline_fails_early_and_add_ons_are_found(monkeypatch):
    with pytest.raises(HibrError, match="Unknown clean-up 'nope'"):
        OCR("tesseract", langs="en", clean="nope")

    class EP:
        name = "invert"

        def load(self):
            return lambda im: im.point(lambda v: 255 - v)

    monkeypatch.setattr(preprocess, "entry_points", lambda group: [EP()] if group == "hibr.clean" else [])
    assert "invert" in preprocess.pipelines() and preprocess.get("invert") is not None
