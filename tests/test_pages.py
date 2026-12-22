"""Long documents: pages are made one at a time and keep their numbers."""
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from hibr import OCR, server
from hibr.engines import ENGINES
from hibr.engines.base import Engine
from hibr.errors import HibrError
from hibr.inputs import change_pages, load_pages, open_pages
from hibr.result import Line

client = TestClient(server.app)


def page(n: int) -> Image.Image:
    """A page that says which one it is by its width."""
    im = Image.new("RGB", (300 + n * 10, 400), "white")
    ImageDraw.Draw(im).text((20, 20), f"page {n + 1}", fill="black")
    return im


def document(count: int, fmt: str) -> bytes:
    buf = io.BytesIO()
    first, *rest = [page(n) for n in range(count)]
    first.save(buf, format=fmt, save_all=True, append_images=rest, **({"resolution": 200} if fmt == "PDF" else {}))
    return buf.getvalue()


class ByWidth(Engine):
    name = "bywidth"
    description = "for tests"

    @classmethod
    def available(cls):
        return True

    @classmethod
    def supports(cls, lang):
        return True

    def read_image(self, image):
        return [Line(text=f"page {round((image.width - 300) / 10) + 1}", bbox=(10, 10, 90, 30), confidence=0.9)]


@pytest.fixture
def engine(monkeypatch):
    monkeypatch.setitem(ENGINES, "bywidth", ByWidth)
    monkeypatch.setenv("HIBR_NO_CACHE", "1")
    monkeypatch.setattr(server, "_pool", {})


@pytest.mark.parametrize("fmt", ["PDF", "TIFF"])
def test_all_pages_from_bytes_and_from_a_file(fmt, tmp_path):
    data = document(3, fmt)
    f = tmp_path / f"scan.{fmt.lower()}"
    f.write_bytes(data)
    for source in (data, f):
        assert [round((im.width - 300) / 10) for im in load_pages(source)] == [0, 1, 2]
        assert [round((im.width - 300) / 10) for im in load_pages(source, [2, 0])] == [2, 0]
    f.unlink()  # not held open


def test_a_page_is_made_only_when_it_is_used():
    made = []
    pages = change_pages(open_pages(document(5, "PDF")), lambda im: made.append(im.width) or im)
    assert len(pages) == 5 and made == []
    assert pages[3] is pages[3] and len(made) == 1
    assert [p.width for p in pages[1:3]] and len(made) == 3


def test_a_page_that_is_not_there_says_so():
    for wrong in ([7], [-1]):
        with pytest.raises(HibrError, match="this document has 2 pages"):
            open_pages(document(2, "PDF"), wrong)


def test_pages_keep_their_numbers(engine):
    data = document(6, "PDF")
    read = OCR("bywidth", langs="en").read(data, pages=[2, 4])
    assert [(p.index, p.lines[0].text) for p in read.pages] == [(2, "page 3"), (4, "page 5")]
    got = client.post("/api/ocr", files={"file": ("a.pdf", data)}, data={"engine": "bywidth", "pages": "3,5-6"}).json()
    assert [(p["index"], p["lines"][0]["text"]) for p in got["pages"]] == [(2, "page 3"), (4, "page 5"), (5, "page 6")]
    bad = client.post("/api/ocr", files={"file": ("a.pdf", data)}, data={"engine": "bywidth", "pages": "9"})
    assert bad.status_code == 400 and "has 6 pages" in bad.json()["detail"]


def test_preview_of_any_page_of_a_long_document():
    data = document(25, "PDF")
    first = client.post("/api/preview", files={"file": ("a.pdf", data)}).json()
    assert first["page_count"] == 25 and len(first["pages"]) == 20
    late = client.post("/api/preview", files={"file": ("a.pdf", data)}, data={"pages": "24-25"}).json()
    assert late["page_count"] == 25 and [p["index"] for p in late["pages"]] == [23, 24]
    assert late["pages"][0]["ocr_width"] in (529, 530, 531)


def test_searchable_pdf_of_some_pages_uses_those_pages(engine):
    pytest.importorskip("reportlab")
    import pypdfium2 as pdfium

    r = client.post("/api/ocr", files={"file": ("a.pdf", document(6, "PDF"))},
                    data={"engine": "bywidth", "pages": "2,6", "format": "pdf"})
    doc = pdfium.PdfDocument(r.content)
    assert ["page 2", "page 6"] == [doc[i].get_textpage().get_text_range().strip() for i in range(len(doc))]


def test_compare_any_page(engine):
    r = client.post("/api/compare", files={"file": ("a.pdf", document(4, "PDF"))}, data={"engines": "bywidth", "pages": "4"}).json()
    assert r[0]["text"].strip() == "page 4" and r[0]["pages"][0]["index"] == 3


def test_a_grainy_scan_stays_small_and_a_clean_page_stays_exact():
    pytest.importorskip("reportlab")
    import numpy as np
    from hibr.pdf import _stored

    grain = np.random.default_rng(1).normal(225, 6, (1200, 900, 3)).clip(0, 255).astype("uint8")
    stored = _stored(Image.fromarray(grain))
    assert isinstance(stored, io.BytesIO) and len(stored.getvalue()) < grain.nbytes / 3
    clean = page(1)
    assert _stored(clean) is clean
