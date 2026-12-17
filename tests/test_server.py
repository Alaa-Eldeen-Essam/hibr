import json
from pathlib import Path

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from hibr.server import app  # noqa: E402

IMG = Path(__file__).parent / "data" / "invoice_ar_en.png"
client = TestClient(app)


def test_version_and_catalog():
    assert client.get("/api/version").json()["version"]
    names = [m["name"] for m in client.get("/api/catalog").json()]
    assert "nuqta:4b" in names


def test_engines_listed():
    assert {e["name"] for e in client.get("/api/engines").json()} >= {"tesseract", "surya", "nuqta"}


def test_missing_model_is_424(tmp_path, monkeypatch):
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    r = client.post("/api/ocr", files={"file": IMG.open("rb")}, data={"engine": "nuqta", "langs": "ar"})
    assert r.status_code == 424
    assert "hibr pull nuqta" in r.json()["detail"]


def test_bad_format_and_empty_file():
    assert client.post("/api/ocr", files={"file": ("x.png", b"")}).status_code == 400


def test_unknown_model_delete():
    assert client.delete("/api/models/nonsense").status_code == 400


@pytest.mark.slow
def test_ocr_json_text_and_pdf():
    form = {"engine": "tesseract", "langs": "ar,en"}
    r = client.post("/api/ocr", files={"file": IMG.open("rb")}, data=form)
    assert r.status_code == 200, r.text
    body = r.json()
    assert "Invoice No. 2025-117" in body["text"]
    assert body["pages"][0]["lines"][0]["bbox"] is not None

    r = client.post("/api/ocr", files={"file": IMG.open("rb")}, data={**form, "format": "text"})
    assert r.headers["content-type"].startswith("text/plain") and "فاتورة" in r.text

    pytest.importorskip("reportlab")
    r = client.post("/api/ocr", files={"file": IMG.open("rb")}, data={**form, "format": "pdf"})
    assert r.status_code == 200 and r.content[:5] == b"%PDF-"
    import pypdfium2 as pdfium

    text = pdfium.PdfDocument(r.content)[0].get_textpage().get_text_range()
    assert "Invoice" in text and "2025-117" in text  # the invisible layer is selectable and searchable
    page = pdfium.PdfDocument(r.content)[0].get_textpage()
    for word in ("فاتورة", "الإجمالي", "جنيه"):  # Arabic must come back in logical order, not reversed
        assert page.search(word).get_next(), word


@pytest.mark.slow
def test_compare_reports_errors_per_engine():
    r = client.post("/api/compare", files={"file": IMG.open("rb")},
                    data={"engines": "tesseract,nonsense", "langs": "ar,en"})
    rows = {row["engine"]: row for row in r.json()}
    assert "Invoice" in rows["tesseract"]["text"]
    assert "Unknown engine" in rows["nonsense"]["error"]


def test_pull_plan_needs_network_or_fails_cleanly():
    r = client.get("/api/pull/plan", params={"name": "nonsense"})
    assert r.status_code == 400 and "Unknown model" in r.json()["detail"]


def test_region_rereads_one_area_and_returns_page_coordinates(monkeypatch):
    import hibr.ocr as ocr_mod
    import hibr.server as srv
    from hibr.engines.base import Engine
    from hibr.result import Line

    seen = []

    class Whole(Engine):
        name = "whole"
        description = "test"

        def read_image(self, image):
            seen.append(image.size)
            return [Line("2025-117", (0, 0, image.width, image.height), 0.99)]

    monkeypatch.setitem(ocr_mod.ENGINES, "whole", Whole)
    monkeypatch.setattr(srv, "_pool", {})
    r = client.post("/api/ocr", files={"file": IMG.open("rb")},
                    data={"engine": "whole", "langs": "en", "pages": "1", "region": "100,50,300,90"})
    assert r.status_code == 200, r.text
    page = r.json()["pages"][0]
    x1, y1, x2, y2 = page["lines"][0]["bbox"]
    assert (round(x1), round(y1), round(x2), round(y2)) == (94, 44, 306, 96)  # 6 px padding, back in page pixels
    assert max(seen[0]) >= 400  # a small crop is upscaled before reading
    assert page["width"] > 300 and r.json()["auto_reason"] is None
    bad = client.post("/api/ocr", files={"file": IMG.open("rb")}, data={"engine": "whole", "region": "1,2,3"})
    assert bad.status_code == 422
