"""Corrected lines kept as training data: off by default, one picture and text per line, ready to train with."""

import io
import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from hibr import corrections, server

IMG = Path(__file__).parent / "data" / "invoice_ar_en.png"
LINE = {"page": 1, "box": "10,10,200,40", "text": "Invoice 12", "was": "lnvoice 12", "engine": "tesseract", "langs": "en,fr"}


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    return TestClient(server.app)


def add(api, **change):
    return api.post("/api/corrections", files={"file": ("a.png", IMG.read_bytes())}, data={**LINE, **change})


def test_off_until_switched_on(api, tmp_path):
    assert add(api).status_code == 409 and not (tmp_path / "corrections").exists()
    assert api.put("/api/corrections", json={"enabled": True}).json()["enabled"]
    assert add(api).json()["count"] == 1
    api.put("/api/corrections", json={"enabled": False})
    assert add(api).status_code == 409 and api.get("/api/corrections").json()["count"] == 1


def test_a_line_is_kept_once_with_its_last_text(api):
    corrections.enable(True)
    add(api)
    add(api, text="Invoice 12.", was="Invoice 12")
    assert [(e["text"], e["was"], e["langs"]) for e in corrections.entries()] == [("Invoice 12.", "lnvoice 12", ["en", "fr"])]
    assert add(api, text="lnvoice 12").json() == {"kept": False, **corrections.status()}  # put back: nothing to learn
    assert corrections.status()["count"] == 0 and not list(corrections.folder().glob("*.png"))


def test_tables_and_empty_boxes_are_left_out(api):
    corrections.enable(True)
    assert not add(api, text="| a |\n| b |").json()["kept"] and not add(api, box="5000,5000,5001,5001").json()["kept"]
    assert add(api, box="1,2").status_code == 422


def test_export_and_clear(api, tmp_path):
    from typer.testing import CliRunner

    from hibr.cli import app

    corrections.enable(True)
    assert api.get("/api/corrections/export").status_code == 400
    add(api)
    z = zipfile.ZipFile(io.BytesIO(api.get("/api/corrections/export").content))
    meta = json.loads(z.read("metadata.jsonl"))
    assert meta["text"] == "Invoice 12" and z.read("rec_gt.txt").decode() == f"{meta['file_name']}\tInvoice 12\n"
    assert Image.open(io.BytesIO(z.read(meta["file_name"]))).size == (198, 38)
    keep = corrections.folder() / "mine.txt"
    keep.write_text("not Hibr's")
    assert CliRunner().invoke(app, ["corrections", "export", str(tmp_path / "x.zip")]).exit_code == 0 and (tmp_path / "x.zip").exists()
    assert "removed 1" in CliRunner().invoke(app, ["corrections", "clear", "-y"]).output
    assert [p.name for p in corrections.folder().iterdir()] == ["mine.txt"]
