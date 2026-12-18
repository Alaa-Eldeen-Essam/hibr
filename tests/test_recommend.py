"""First run: when no installed engine reads the languages, Hibr recommends what to download (and asks first)."""
import pytest

from hibr import recommend as rec_mod
from hibr.engines import ENGINES
from hibr.errors import NoEngine


@pytest.fixture
def empty_home(monkeypatch, tmp_path):
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    monkeypatch.setattr("hibr.config.tesseract_binary", lambda: None)
    return tmp_path


@pytest.fixture
def core_only(monkeypatch, empty_home):
    """`pip install hibr`: no engine packages, so only engines without modules are available."""
    for cls in ENGINES.values():
        if cls.modules:
            monkeypatch.setattr(cls, "available", classmethod(lambda c: False))


def test_core_install_recommends_nuqta_for_arabic(core_only):
    r = rec_mod.recommend(["ar", "en"], gpu=False)
    assert r["engine"] == "nuqta" and r["models"] == ["llama.cpp", "nuqta"] and r["pip"] is None


def test_core_install_english_needs_a_package(core_only):
    r = rec_mod.recommend(["en"], gpu=False)
    assert r["engine"] == "rapidocr" and r["pip"] == "rapidocr"


def test_downloads_follow_the_language(empty_home, monkeypatch):
    monkeypatch.setattr(ENGINES["paddle"], "available", classmethod(lambda c: True))
    r = rec_mod.recommend(["el"], gpu=False)
    assert r["engine"] == "paddle" and r["models"] == ["paddle:el"]


def test_auto_raises_no_engine(core_only):
    from hibr import OCR

    with pytest.raises(NoEngine) as e:
        OCR("auto", langs="ar,en")
    assert e.value.langs == ["ar", "en"]


def test_api_reports_no_engine_and_recommends(core_only, monkeypatch):
    from fastapi.testclient import TestClient

    from hibr.server import app

    monkeypatch.setattr(rec_mod, "download_sizes", lambda models: [{"name": m, "bytes": 1000} for m in models])
    import io

    from PIL import Image

    c = TestClient(app)
    buf = io.BytesIO()
    Image.new("RGB", (40, 20), "white").save(buf, "PNG")
    r = c.post("/api/ocr", files={"file": ("a.png", buf.getvalue(), "image/png")}, data={"langs": "ar,en"})
    assert r.status_code == 424 and r.json()["detail"]["no_engine"] and r.json()["detail"]["langs"] == ["ar", "en"]
    r = c.get("/api/recommend", params={"langs": "ar,en"})
    assert r.status_code == 200
    body = r.json()
    assert body["engine"] == "nuqta" and [d["name"] for d in body["downloads"]] == ["llama.cpp", "nuqta"]


def test_cli_without_a_terminal_prints_the_pull_commands(core_only, monkeypatch, tmp_path):
    from PIL import Image
    from typer.testing import CliRunner

    from hibr.cli import app

    monkeypatch.setattr(rec_mod, "download_sizes", lambda models: [{"name": m, "bytes": 10**6} for m in models])
    img = tmp_path / "a.png"
    Image.new("RGB", (40, 20), "white").save(img)
    out = CliRunner().invoke(app, ["run", str(img), "-l", "ar,en"])
    assert out.exit_code == 1
    assert "Recommended: nuqta" in out.output and "hibr pull llama.cpp && hibr pull nuqta" in out.output
