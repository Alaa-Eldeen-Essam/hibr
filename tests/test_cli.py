from pathlib import Path

import pytest
from typer.testing import CliRunner

from hibr.cli import app
from hibr.registry.catalog import EasyOCRPackage, GGUFPackage, PaddlePackage, TesseractPackage, resolve
from hibr.registry.download import FileSpec, fetch

runner = CliRunner()


def test_catalog_lists_models():
    out = runner.invoke(app, ["catalog"]).output
    assert "nuqta:4b" in out and "tesseract:<langs>" in out


def test_list_empty_home(tmp_path, monkeypatch):
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    out = runner.invoke(app, ["list"]).output
    assert "No models" in out


def test_run_without_model_says_how_to_pull(tmp_path, monkeypatch):
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    img = Path(__file__).parent / "data" / "invoice_ar_en.png"
    res = runner.invoke(app, ["run", str(img), "-m", "nuqta", "-l", "ar"])
    assert res.exit_code == 1
    assert "hibr pull nuqta" in res.output


def test_unknown_model():
    res = runner.invoke(app, ["pull", "nonsense"])
    assert res.exit_code == 1 and "Unknown model" in res.output


def test_resolve_names():
    pytest.importorskip("paddleocr")
    pytest.importorskip("easyocr")
    assert isinstance(resolve("nuqta:4b"), GGUFPackage)
    assert resolve("tesseract:ar+fr").paths()[1].name == "fra.traineddata"
    assert isinstance(resolve("easyocr:ar,en"), EasyOCRPackage)
    assert resolve("paddle:ar").models[1] == "arabic_PP-OCRv5_mobile_rec"


def test_easyocr_model_choice_matches_easyocr():
    pytest.importorskip("easyocr")
    names = [p.name for p in EasyOCRPackage(["ar", "en"]).paths()]
    assert names == ["craft_mlt_25k.pth", "arabic.pth"]
    assert EasyOCRPackage(["en"]).paths()[1].name == "english_g2.pth"


def test_fetch_reuses_local_copy_and_verifies(tmp_path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"hibr" * 1000)
    import hashlib

    spec = FileSpec(tmp_path / "out" / "model.bin", "http://invalid.example/never-used", size=4000,
                    sha256=hashlib.sha256(src.read_bytes()).hexdigest(), local_sources=[src])
    assert fetch(spec) in ("linked", "copied")
    assert fetch(spec) == "present"


def test_fetch_rejects_bad_checksum(tmp_path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"x" * 10)
    spec = FileSpec(tmp_path / "out.bin", "http://invalid.example/", size=10, sha256="0" * 64, local_sources=[src])
    with pytest.raises(IOError):
        fetch(spec)
    assert not spec.dest.exists()


def test_batch_mirrors_folders_skips_done_and_survives_bad_files(tmp_path, monkeypatch):
    import shutil

    import hibr.ocr
    from hibr.result import Line, Page, Result

    class FakeOCR:
        name = "fake"
        auto_reason = None

        def __init__(self, *a, **kw):
            pass

        def read_images(self, images):
            return Result("fake", ["en"], [Page(0, im.width, im.height, [Line("hello")]) for im in images])

    monkeypatch.setattr(hibr.ocr, "OCR", FakeOCR)
    src = tmp_path / "scans"
    (src / "sub").mkdir(parents=True)
    img = Path(__file__).parent / "data" / "invoice_ar_en.png"
    shutil.copy(img, src / "a.png")
    shutil.copy(img, src / "sub" / "b.png")
    (src / "broken.png").write_text("not an image")
    (src / "notes.txt").write_text("ignored")

    res = runner.invoke(app, ["batch", str(src), "-r"])
    assert res.exit_code == 1  # broken.png failed, but the others were written
    assert (src / "hibr-out" / "a.md").read_text(encoding="utf-8").strip() == "hello"
    assert (src / "hibr-out" / "sub" / "b.md").exists()
    assert "2 read" in res.output and "broken.png" in res.output

    res = runner.invoke(app, ["batch", str(src), "-r", "-f", "json"])
    assert (src / "hibr-out" / "a.json").exists() and "2 read" in res.output
    res = runner.invoke(app, ["batch", str(src), "-r", "-f", "json"])
    assert "0 read, 2 already done" in res.output


def test_server_url_and_models_commands(tmp_path, monkeypatch):
    import http.server
    import json
    import threading

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            data = json.dumps({"data": [{"id": "qwen3-vl:8b"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    monkeypatch.delenv("HIBR_SERVER_URL", raising=False)
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/v1"
        out = runner.invoke(app, ["server", "url", url]).output
        assert url in out and "1 model" in out
        assert "server:qwen3-vl:8b" in runner.invoke(app, ["server", "models"]).output
        assert "11434" in runner.invoke(app, ["server", "url", "default"]).output
        assert runner.invoke(app, ["server", "url", "nonsense"]).exit_code == 1
    finally:
        srv.shutdown()


def test_short_help_and_languages_command():
    from typer.testing import CliRunner

    from hibr.cli import app

    r = CliRunner()
    assert r.invoke(app, ["-h"]).exit_code == 0
    assert r.invoke(app, ["run", "-h"]).exit_code == 0
    out = r.invoke(app, ["languages", "doctr"])
    assert out.exit_code == 0 and "French" in out.output and "Arabic" not in out.output
    assert "Hindi" in r.invoke(app, ["languages", "paddle"]).output
    assert "detects them itself" in r.invoke(app, ["languages", "surya"]).output
    assert r.invoke(app, ["languages", "nope"]).exit_code == 1
