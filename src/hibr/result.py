"""Result types shared by every engine."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

BBox = tuple[float, float, float, float]  # x1, y1, x2, y2 in page pixels


@dataclass
class Line:
    text: str
    bbox: BBox | None = None
    confidence: float | None = None  # 0..1 when the engine reports it
    label: str | None = None  # layout label when the engine reports it (Text, Title, Table, ...)


@dataclass
class Page:
    index: int
    width: int
    height: int
    lines: list[Line] = field(default_factory=list)
    seconds: float = 0.0
    raw: Any = None  # the provider's own response, when asked for with keep_raw (cloud and server engines)
    cached: bool = False  # True when this page came from the result cache (same pixels, engine and settings)
    fallback: str | None = None  # the engine that read this page after the chosen one failed on it (and why)

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines if line.text)


@dataclass
class Result:
    engine: str
    languages: list[str]
    pages: list[Page] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n\n".join(p.text for p in self.pages)

    @property
    def seconds(self) -> float:
        return sum(p.seconds for p in self.pages)

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self, **kw) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, **kw)

    def to_markdown(self) -> str:
        heads = {"Title": "# ", "SectionHeader": "## ", "Section-header": "## "}
        out = []
        for page in self.pages:
            for line in page.lines:
                out.append(heads.get(line.label or "", "") + line.text)
            out.append("")
        return "\n".join(out).strip() + "\n"

    def to_hocr(self) -> str:
        """hOCR (HTML with line and word boxes), all pages: for OCRmyPDF and other hOCR tools."""
        from .export import hocr

        return hocr(self)

    def to_alto(self) -> str:
        """ALTO v4 XML, all pages: the format libraries and archives use."""
        from .export import alto

        return alto(self)

    def to_page_xml(self, index: int = 0, image_name: str = "page.png") -> str:
        """PAGE XML (2019) for one page: for Transkribus, eScriptorium and other PAGE tools."""
        from .export import page_xml

        return page_xml(self, index, image_name)

    def __str__(self) -> str:
        return self.text
