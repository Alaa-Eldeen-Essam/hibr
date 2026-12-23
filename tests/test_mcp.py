"""Hibr's MCP server (hibr mcp): tools called in memory through the official SDK's client, with a fake engine."""

from pathlib import Path

import pytest

pytest.importorskip("mcp")
from mcp import Client  # noqa: E402

import hibr.ocr  # noqa: E402
from hibr.errors import HibrError  # noqa: E402
from hibr.mcp_server import _pages, build  # noqa: E402
from hibr.result import Line, Page, Result  # noqa: E402

IMG = Path(__file__).parent / "data" / "invoice_ar_en.png"


class FakeOCR:
    made: list[tuple] = []

    def __init__(self, engine="auto", langs="en", layout=False, **kw):
        if engine == "missing":
            raise HibrError("missing is not installed")
        FakeOCR.made.append((engine, langs, layout))
        self.name = "tesseract" if engine == "auto" else engine
        self.auto_reason = "best installed engine for en" if engine == "auto" else None

    def read(self, path, pages=None):
        lines = [Line("Invoice INV2025-117", (10, 20, 300, 44), 0.98), Line("Total 1,250.00", (10, 400, 200, 424))]
        return Result(self.name, ["en"], [Page(0, 800, 1000, lines), Page(1, 800, 1000, [Line("Total due 1,250.00")])])


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr(hibr.ocr, "OCR", FakeOCR)
    monkeypatch.setattr(hibr.ocr, "list_engines", lambda: [
        {"name": "tesseract", "installed": True, "cloud": False, "languages": "many", "description": "Tesseract"},
        {"name": "gemini", "installed": True, "cloud": True, "languages": "many", "description": "Gemini"}])
    monkeypatch.setattr("hibr.readiness.missing", lambda name: "hibr pull tesseract:<lang>")
    FakeOCR.made.clear()
    return build()


@pytest.mark.anyio
async def test_read_document_gives_text_and_boxes(server):
    async with Client(server, raise_exceptions=True) as c:
        out = (await c.call_tool("read_document", {"path": str(IMG), "langs": "en"})).structured_content
    assert out["engine"] == "tesseract" and out["why"] == "best installed engine for en"
    assert out["pages"][0]["page"] == 1 and out["pages"][0]["lines"][0]["box"] == [10, 20, 300, 44]
    assert "Total due" in out["text"]


@pytest.mark.anyio
async def test_find_text_says_where_and_engines_stay_loaded(server):
    async with Client(server, raise_exceptions=True) as c:
        hits = (await c.call_tool("find_text", {"path": str(IMG), "query": "1,250.00"})).structured_content["result"]
        await c.call_tool("find_text", {"path": str(IMG), "query": "inv 2025"})
    assert [(h["page"], h["box"]) for h in hits] == [(1, [10, 400, 200, 424]), (2, None)]
    assert len(FakeOCR.made) == 1  # the engine was loaded once, then reused


@pytest.mark.anyio
async def test_errors_reach_the_agent_and_cloud_needs_consent(server, tmp_path):
    async with Client(server) as c:
        engines = (await c.call_tool("list_engines", {})).structured_content["result"]
        assert engines[0]["ready"] is False and engines[0]["missing"] == "hibr pull tesseract:<lang>"
        assert [e["name"] for e in engines] == ["tesseract"]  # cloud engines are hidden without --allow-cloud
        r = await c.call_tool("read_document", {"path": str(IMG), "engine": "gemini"})
        assert r.is_error and "--allow-cloud" in r.content[0].text
        r = await c.call_tool("read_document", {"path": str(tmp_path / "nope.png")})
        assert r.is_error and "No file at" in r.content[0].text
        r = await c.call_tool("read_document", {"path": str(IMG), "engine": "missing"})
        assert r.is_error and "missing is not installed" in r.content[0].text


@pytest.mark.anyio
async def test_root_limits_which_files_are_read(monkeypatch, tmp_path):
    monkeypatch.setattr(hibr.ocr, "OCR", FakeOCR)
    async with Client(build(roots=[tmp_path])) as c:
        r = await c.call_tool("read_document", {"path": str(IMG)})
    assert r.is_error and "outside the folders" in r.content[0].text


def test_page_ranges():
    assert _pages("1,3-5") == [0, 2, 3, 4] and _pages("") is None


@pytest.mark.anyio
async def test_extract_fields_and_its_cloud_consent(server, monkeypatch):
    from hibr import fields

    got = fields.Fields("glm-ocr", {"total": fields.FieldValue("1,250.00", 0, (1, 2, 3, 4), True), "iban": fields.FieldValue()})
    monkeypatch.setattr(fields, "extract", lambda *a, **k: got)
    async with Client(server) as c:
        r = await c.call_tool("extract_fields", {"path": str(IMG), "fields": ["total", "iban"]})
        out = r.structured_content["result"]
        assert (out[0]["value"], out[0]["page"], out[0]["box"], out[0]["found"]) == ("1,250.00", 1, [1, 2, 3, 4], True)
        assert out[1]["value"] is None
        r = await c.call_tool("extract_fields", {"path": str(IMG), "fields": ["total"], "engine": "Gemini:x"})
        assert r.is_error and "--allow-cloud" in r.content[0].text
