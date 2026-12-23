"""Hibr as an MCP server: AI assistants and agents read documents through Hibr, on this computer.

    hibr mcp                      # stdio; add it to your MCP client (Claude Desktop, Claude Code, Cursor, ...)
    hibr mcp --allow-cloud        # also let the agent pick cloud engines (they upload the page)
    hibr mcp --root D:/docs       # only read files inside these folders

Tools: read_document (text plus every line with its pixel box), find_text (where a word or number is, with its page
and box), extract_fields (named fields as JSON) and list_engines. Needs `pip install hibr[mcp]` (the official MCP Python SDK, v2).
"""

from __future__ import annotations

import threading
from pathlib import Path

from pydantic import BaseModel, Field

from . import __version__
from .errors import HibrError
from .inputs import parse_pages

try:
    from mcp.server import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import ToolAnnotations

    READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
except ImportError:  # pragma: no cover - the CLI explains how to install it
    MCPServer = None  # type: ignore[assignment,misc]
    ToolError = HibrError  # type: ignore[assignment,misc]
    READ_ONLY = None


class LineOut(BaseModel):
    text: str
    box: list[float] | None = Field(None, description="[x1, y1, x2, y2] in pixels of the page, origin top left")
    confidence: float | None = None
    label: str | None = Field(None, description="layout label when known: Text, Title, Table, ...")


class PageOut(BaseModel):
    page: int = Field(description="page number, counted from 1")
    width: int
    height: int
    lines: list[LineOut]


class ReadOut(BaseModel):
    engine: str
    why: str | None = Field(None, description="why 'auto' chose this engine")
    text: str
    pages: list[PageOut]


class Match(BaseModel):
    page: int = Field(description="page number, counted from 1")
    text: str = Field(description="the whole line the match is in")
    box: list[float] | None = Field(None, description="[x1, y1, x2, y2] of that line, in page pixels")


class FieldOut(BaseModel):
    name: str
    value: str | None = Field(description="as printed; null when the field is not in the document")
    page: int | None = Field(None, description="page number, counted from 1")
    box: list[float] | None = Field(None, description="[x1, y1, x2, y2] of the line it is in, in page pixels")
    found: bool | None = Field(None, description="whether an OCR read of the page has this text too")


class EngineOut(BaseModel):
    name: str
    ready: bool = Field(description="can read now: its package and a model are on this computer (local), or its key is set (cloud)")
    missing: str | None = Field(None, description="what the user still has to run or do first; null when ready")
    cloud: bool
    languages: list[str] | str
    description: str


def _pages(spec: str | None) -> list[int] | None:
    try:
        return parse_pages(spec)
    except HibrError as e:
        raise ToolError(str(e)) from e


def build(allow_cloud: bool = False, roots: list[Path] | None = None):
    """The MCP server, with its tools. Engines stay loaded between calls."""
    if MCPServer is None:
        raise HibrError("The MCP server needs the MCP SDK (Python 3.11 or newer): pip install hibr[mcp]")
    from .ocr import OCR, list_engines

    roots = [r.resolve() for r in roots or []]
    pool: dict[tuple, OCR] = {}
    lock = threading.Lock()  # one read at a time: engines are not thread-safe and share the GPU

    mcp = MCPServer(
        "hibr",
        title="Hibr OCR",
        version=__version__,
        instructions=("Reads documents (images and PDFs) on this computer with local OCR engines. read_document returns "
                      "the text and every line with its pixel box; find_text says on which page and where a word or "
                      "number is; extract_fields picks out named fields. Give the document's languages as codes, e.g. 'en' or 'fr,en'."),
        website_url="https://alaa-eldeen-essam.github.io/hibr/",
    )

    def allow(engine: str) -> None:
        cloud = {e["name"] for e in list_engines() if e["cloud"]}
        if engine.strip().lower().split(":")[0] in cloud and not allow_cloud:
            raise ToolError(f"{engine} is a cloud engine and would upload the page. The user must start the "
                            "server with `hibr mcp --allow-cloud` to allow it; use a local engine or 'auto'.")

    def ocr_for(engine: str, langs: str, layout: bool) -> OCR:
        key = (engine, langs, layout)
        if key not in pool:
            allow(engine)
            try:
                pool[key] = OCR(engine, langs=langs, layout=layout)
            except HibrError as e:
                raise ToolError(str(e)) from e
        return pool[key]

    def checked(path: str) -> Path:
        p = Path(path).expanduser().resolve()
        if roots and not any(p == r or r in p.parents for r in roots):
            raise ToolError(f"{p} is outside the folders this server may read: {', '.join(map(str, roots))}")
        if not p.is_file():
            raise ToolError(f"No file at {p}")
        return p

    def run(path: str, langs: str, engine: str, pages: str | None, layout: bool):
        p = checked(path)
        with lock:
            ocr = ocr_for(engine.strip() or "auto", langs, layout)
            try:
                return ocr, ocr.read(p, pages=_pages(pages))
            except HibrError as e:
                raise ToolError(str(e)) from e

    @mcp.tool(annotations=READ_ONLY)
    def read_document(path: str, langs: str = "en", engine: str = "auto", pages: str | None = None,
                      layout: bool = False) -> ReadOut:
        """Read an image or PDF on this computer: its text, and every line with its pixel box on its page.

        Use it for the whole text; use find_text to locate one word or number, and extract_fields for named values.
        The file is not changed and nothing is downloaded: if a model is missing, the error names the command the user
        has to run. The first read loads the model, so it is slower than the next ones.
        path: absolute path of the file. langs: the document's languages, e.g. "en", "fr,en", "ja", "ar,en".
        engine: "auto" (the best installed engine for the languages) or a name from list_engines.
        pages: for PDFs, e.g. "1" or "1,3-5" (counted from 1); all pages when empty.
        layout: True to find tables and reading order first (needs the paddle-layout model)."""
        ocr, res = run(path, langs, engine, pages, layout)
        return ReadOut(engine=ocr.name, why=ocr.auto_reason, text=res.text, pages=[
            PageOut(page=pg.index + 1, width=pg.width, height=pg.height, lines=[
                LineOut(text=ln.text, box=list(ln.bbox) if ln.bbox else None, confidence=ln.confidence, label=ln.label)
                for ln in pg.lines]) for pg in res.pages])

    @mcp.tool(annotations=READ_ONLY)
    def find_text(path: str, query: str, langs: str = "en", engine: str = "auto", pages: str | None = None) -> list[Match]:
        """Find where a word, phrase or number is in a document: each line that contains it, with its page and box.

        Matching ignores case and spaces, so "INV 2025" finds "Invoice inv2025-117". An empty list means the OCR
        text does not contain it. Use it to show where something is; use read_document for the whole text and
        extract_fields when you know a value's name but not the value. query: what to look for. path, langs, engine and
        pages: as in read_document."""
        want = "".join(query.split()).casefold()
        if not want:
            raise ToolError("Give a word, phrase or number to find")
        _, res = run(path, langs, engine, pages, False)
        return [Match(page=pg.index + 1, text=ln.text, box=list(ln.bbox) if ln.bbox else None)
                for pg in res.pages for ln in pg.lines if want in "".join(ln.text.split()).casefold()]

    @mcp.tool(annotations=READ_ONLY)
    def extract_fields(path: str, fields: list[str], langs: str = "en", engine: str = "auto",
                       pages: str | None = None) -> list[FieldOut]:
        """Pick named fields out of a document, e.g. ["invoice number", "date", "total"]: each value with its page and box.

        Use it when you know what a value is called; use find_text when you know the value itself, and read_document for
        the whole text. The file is not changed and nothing is downloaded: if a model is missing, the error names the
        command the user has to run. A field that is not in the document has value null. found=false means an OCR read of the page did not find that
        text, so don't rely on it. Use the names printed on the document when you know them.
        path: absolute path of the file. fields: the names to look for. langs and pages: as in read_document.
        engine: "auto" is a local model (glm-ocr)."""
        from .fields import extract

        p = checked(path)
        with lock:
            allow(engine)
            try:
                got = extract(p, fields, langs=langs, engine=engine, pages=_pages(pages))
            except HibrError as e:
                raise ToolError(str(e)) from e
        return [FieldOut(name=n, value=v.value, page=None if v.page is None else v.page + 1,
                         box=list(v.box) if v.box else None, found=v.found) for n, v in got.fields.items()]

    @mcp.tool(name="list_engines", annotations=READ_ONLY)
    def list_engines_tool() -> list[EngineOut]:
        """List Hibr's OCR engines: which can read now, what is missing for the others, which are cloud, and their languages.

        Call it before you name an engine in read_document, find_text or extract_fields, or when one of them says that a
        model is missing; with engine "auto" you don't need it. It checks the computer at the time of the call, loads no
        model and downloads nothing. ready=false comes with `missing`: the command or step for the user. An engine with
        one model per language (paddle, easyocr, tesseract) is ready when at least one language is there."""
        from .readiness import missing

        shown = [(e, missing(e["name"])) for e in list_engines() if allow_cloud or not e["cloud"]]
        return [EngineOut(name=e["name"], ready=need is None, missing=need, cloud=e["cloud"], languages=e["languages"],
                          description=e["description"]) for e, need in shown]

    return mcp
