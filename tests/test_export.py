"""hOCR, ALTO and PAGE XML export. (Checked against the official ALTO 4.4 and PAGE 2019 schemas while writing it;
these tests check the structure without downloading the schemas.)"""

import xml.etree.ElementTree as ET

from fastapi.testclient import TestClient

from hibr.export import ALTO_NS, PAGE_NS, words
from hibr.result import Line, Page, Result

R = Result("tesseract", ["en"], [
    Page(0, 800, 600, [Line("Invoice No. 2025-117 & <x>", (10.4, 20, 400, 44), 0.91), Line("no box"),
                       Line("Total 1,250", (10, 400, 200, 424))]),
    Page(1, 800, 600, []),
])
XH = "{http://www.w3.org/1999/xhtml}"


def test_word_boxes_share_the_line_in_order():
    ws = words(Line("ab cdef", (0, 0, 80, 10)), Page(0, 100, 100))
    assert [w for w, _ in ws] == ["ab", "cdef"]
    (_, a), (_, b) = ws
    assert a[0] == 0 and a[2] <= b[0] and b[2] == 80


def test_hocr_has_pages_lines_words_and_confidence():
    root = ET.fromstring(R.to_hocr())
    pages = root.findall(f".//{XH}div[@class='ocr_page']")
    assert [p.get("title") for p in pages] == ["bbox 0 0 800 600; ppageno 0", "bbox 0 0 800 600; ppageno 1"]
    line = root.find(f".//{XH}span[@class='ocr_line']")
    assert line.get("title") == "bbox 10 20 400 44"
    first = line.find(f"{XH}span[@class='ocrx_word']")
    assert first.text == "Invoice" and first.get("title").endswith("x_wconf 91")
    assert ">&amp;<" in R.to_hocr() and ">&lt;x&gt;<" in R.to_hocr()


def test_alto_positions_and_content():
    root = ET.fromstring(R.to_alto())
    ns = {"a": ALTO_NS}
    assert root.find("a:Description/a:MeasurementUnit", ns).text == "pixel"
    assert len(root.findall("a:Layout/a:Page", ns)) == 2
    tl = root.find(".//a:TextLine", ns)
    assert (tl.get("HPOS"), tl.get("VPOS"), tl.get("WIDTH"), tl.get("HEIGHT")) == ("10", "20", "390", "24")
    assert [s.get("CONTENT") for s in tl.findall("a:String", ns)][-1] == "<x>"
    assert tl.find("a:String", ns).get("WC") == "0.91"


def test_page_xml_one_page_with_coords_and_text():
    root = ET.fromstring(R.to_page_xml(0, "scan.png"))
    ns = {"p": PAGE_NS}
    page = root.find("p:Page", ns)
    assert (page.get("imageFilename"), page.get("imageWidth")) == ("scan.png", "800")
    lines = page.findall(".//p:TextLine", ns)
    assert lines[0].find("p:Coords", ns).get("points") == "10,20 400,20 400,44 10,44"
    assert lines[1].find("p:Coords", ns).get("points") == "0,0 800,0 800,600 0,600"  # no box: the whole page
    assert lines[0].find("p:TextEquiv/p:Unicode", ns).text == "Invoice No. 2025-117 & <x>"


def test_api_formats(monkeypatch, tmp_path):
    import hibr.server as srv

    class Reader:
        name, langs, auto_reason = "tesseract", ["en"], None

        def read_images(self, images):
            return R

    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    monkeypatch.setattr(srv, "_engine", lambda *a: (Reader(), __import__("threading").Lock()))
    monkeypatch.setattr(srv, "load_pages", lambda data, pages: [None, None])
    client = TestClient(srv.app)
    send = lambda fmt: client.post("/api/ocr", files={"file": ("s.png", b"x")}, data={"format": fmt})  # noqa: E731
    assert "ocr_page" in send("hocr").text and send("alto").headers["content-type"].startswith("application/xml")
    assert send("page").status_code == 422  # two pages: PAGE XML holds one


def test_export_endpoint_keeps_edits_and_zips_page_xml():
    import io
    import json
    import zipfile

    import hibr.server as srv

    client = TestClient(srv.app)
    send = lambda pages, fmt: client.post("/api/export", data={  # noqa: E731
        "result": json.dumps({"engine": "e", "languages": ["en"], "pages": pages}), "format": fmt, "name": "scan.pdf"})
    page = lambda i: {"index": i, "width": 100, "height": 50, "lines": [{"text": f"edited {i}", "bbox": [1, 2, 60, 12]}]}  # noqa: E731
    assert "edited" in send([page(0)], "hocr").text and ET.fromstring(send([page(0)], "alto").content) is not None
    assert "edited 0" in send([page(0)], "page").text
    z = zipfile.ZipFile(io.BytesIO(send([page(0), page(2)], "page").content))
    assert z.namelist() == ["page_0001.xml", "page_0003.xml"] and b"edited 2" in z.read("page_0003.xml")
    assert send([page(0)], "docx").status_code == 422 and send([], "hocr").status_code == 422
    assert client.post("/api/export", data={"result": "[]", "format": "hocr"}).status_code == 422


def test_preview_and_pdf_use_the_cleaned_page():
    import io
    import json
    from pathlib import Path

    import pypdfium2 as pdfium
    from PIL import Image

    import hibr.server as srv
    from hibr.preprocess import basic

    page = Image.open(Path(__file__).parent / "data" / "invoice_ar_en.png").convert("RGB").rotate(
        6, expand=True, fillcolor="white")
    buf = io.BytesIO()
    page.save(buf, "PNG")
    client, want = TestClient(srv.app), basic(page).size
    assert want != page.size
    files = lambda: {"file": ("s.png", buf.getvalue())}  # noqa: E731
    raw = client.post("/api/preview", files=files()).json()["pages"][0]
    cleaned = client.post("/api/preview", files=files(), data={"clean": "basic"}).json()["pages"][0]
    assert (raw["ocr_width"], raw["ocr_height"]) == page.size
    assert (cleaned["ocr_width"], cleaned["ocr_height"]) == want
    assert client.post("/api/preview", files=files(), data={"clean": "nope"}).status_code == 400
    result = json.dumps({"engine": "e", "languages": ["en"], "pages": [
        {"index": 0, "width": want[0], "height": want[1], "lines": [{"text": "hi", "bbox": [5, 5, 60, 25]}]}]})
    r = client.post("/api/pdf", files=files(), data={"result": result, "clean": "basic"})
    w, h = pdfium.PdfDocument(r.content)[0].get_size()
    assert abs(w / h - want[0] / want[1]) < 0.01
