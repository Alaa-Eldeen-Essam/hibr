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
    # The fake reads the whole canvas, so its box maps back to the canvas edges; what matters is that a box
    # around the crop comes back where the crop was on the page.
    assert x1 < 94 < 306 < x2 and y1 < 44 < 96 < y2
    assert seen[0][0] >= 1000  # the crop is placed on a white page before reading
    assert page["width"] > 300 and r.json()["auto_reason"] is None
    bad = client.post("/api/ocr", files={"file": IMG.open("rb")}, data={"engine": "whole", "region": "1,2,3"})
    assert bad.status_code == 422


def test_region_maps_boxes_back_exactly():
    from PIL import Image

    from hibr.engines.base import Engine
    from hibr.ocr import OCR
    from hibr.result import Line
    import hibr.ocr as ocr_mod

    class Ink(Engine):  # finds the dark pixels and reports their box
        name, description = "ink", "test"

        def read_image(self, image):
            g = image.convert("L").point(lambda v: 255 if v < 128 else 0)
            return [Line("x", g.getbbox())]

    page = Image.new("RGB", (1240, 1340), "white")
    page.paste((0, 0, 0), (900, 390, 1100, 410))  # "text" at 900,390 - 1100,410
    ocr_mod.ENGINES["ink"] = Ink
    try:
        got = OCR("ink", langs="en", fix_digits=False).read_region(page, (850, 380, 1160, 420)).lines[0].bbox
    finally:
        del ocr_mod.ENGINES["ink"]
    assert [round(v) for v in got] == [900, 390, 1100, 410]


def test_region_line_without_box_gets_the_area():
    from PIL import Image

    from hibr.engines.base import Engine
    from hibr.ocr import OCR
    from hibr.result import Line
    import hibr.ocr as ocr_mod

    class Plain(Engine):
        name, description = "plain", "test"

        def read_image(self, image):
            return [Line("text without a box")]

    ocr_mod.ENGINES["plain"] = Plain
    try:
        line = OCR("plain", langs="en").read_region(Image.new("RGB", (800, 600), "white"), (100, 50, 300, 90)).lines[0]
    finally:
        del ocr_mod.ENGINES["plain"]
    assert line.bbox == (100.0, 50.0, 300.0, 90.0)


def test_pdf_from_an_edited_result_keeps_the_edits():
    pytest.importorskip("reportlab")
    pypdfium2 = pytest.importorskip("pypdfium2")
    from PIL import Image

    w, h = Image.open(IMG).size
    edited = {"engine": "tesseract", "languages": ["en"], "pages": [{"index": 0, "width": w, "height": h, "lines": [
        {"text": "EDITED BY HAND 42", "bbox": [20, 20, 400, 60], "confidence": None, "label": None, "edited": True}]}]}
    r = client.post("/api/pdf", files={"file": IMG.open("rb")}, data={"result": json.dumps(edited)})
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    text = pypdfium2.PdfDocument(r.content)[0].get_textpage().get_text_range()
    assert "EDITED BY HAND 42" in text
    assert client.post("/api/pdf", files={"file": IMG.open("rb")}, data={"result": "{}"}).status_code == 422


@pytest.fixture
def fake_model_server():
    """A tiny OpenAI-compatible server (like Ollama or LM Studio) on a free local port."""
    import http.server
    import threading

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, body):
            data = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self._json({"object": "list", "data": [{"id": "qwen3-vl:8b"}, {"id": "llava:7b"}]})

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self._json({"choices": [{"message": {"content": '{"lines": [{"text": "Invoice No. 2025-117"}]}'}}]})

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/v1"
    srv.shutdown()


def test_model_server_set_list_and_read(tmp_path, monkeypatch, fake_model_server):
    import hibr.server as srv

    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    monkeypatch.delenv("HIBR_SERVER_URL", raising=False)
    monkeypatch.setattr(srv, "_pool", {})
    assert client.get("/api/server").json()["url"] == "http://localhost:11434/v1"  # Ollama by default
    assert client.put("/api/server", json={"url": "localhost:1234"}).status_code == 422
    info = client.put("/api/server", json={"url": fake_model_server + "/"}).json()
    assert info["reachable"] and info["models"] == ["llava:7b", "qwen3-vl:8b"] and info["url"] == fake_model_server
    assert json.loads((tmp_path / "settings.json").read_text())["server_url"] == fake_model_server
    r = client.post("/api/ocr", files={"file": IMG.open("rb")}, data={"engine": "server:qwen3-vl:8b", "langs": "en"})
    assert r.status_code == 200 and r.json()["text"] == "Invoice No. 2025-117"
    assert client.put("/api/server", json={"url": None}).json()["url"] == "http://localhost:11434/v1"


def test_model_server_down_is_reported_not_raised(tmp_path, monkeypatch):
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    monkeypatch.setenv("HIBR_SERVER_URL", "http://127.0.0.1:9/v1")  # nothing listens on port 9
    info = client.get("/api/server").json()
    assert info["reachable"] is False and "no server answers" in info["error"] and info["source"].startswith("environment")


def test_engine_stops_when_the_app_that_started_it_ends():
    """hibr serve --parent-pid: a crashed or force-closed desktop app must not leave the engine holding the port."""
    import subprocess
    import sys
    import time

    app = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(1.5)"])
    engine = subprocess.Popen([sys.executable, "-c", f"from hibr.server import exit_with; exit_with({app.pid}, 0.2); "
                                                     "import time; time.sleep(60)"])
    app.wait()
    t = time.time()
    engine.wait(timeout=20)
    assert time.time() - t < 10


def test_serve_takes_the_parent_pid_from_the_environment(monkeypatch):
    """The desktop app sets HIBR_PARENT_PID (an old hibr just ignores it, so no version check is needed)."""
    from typer.testing import CliRunner

    import hibr.server as server
    from hibr.cli import app

    seen = []
    monkeypatch.setattr(server, "exit_with", lambda pid: seen.append(pid))
    monkeypatch.setattr(server, "run", lambda host, port: None)
    r = CliRunner().invoke(app, ["serve", "--port", "9"], env={"HIBR_PARENT_PID": "4242"})
    assert r.exit_code == 0 and seen == [4242]
