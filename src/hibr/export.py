"""Standard OCR formats: hOCR, ALTO and PAGE XML, read by OCRmyPDF, Transkribus, eScriptorium and digital archives.

Every line keeps its box (page pixels) and confidence. Engines give lines, not words; the word boxes these formats
also carry are estimated by splitting the line's box in proportion to each word's length.

    result.to_hocr()      # one HTML file, all pages
    result.to_alto()      # one ALTO v4 file, all pages
    result.to_page_xml(0) # one PAGE XML (2019) file per page
"""

from __future__ import annotations

import datetime as _dt
import re
from typing import TYPE_CHECKING
from xml.sax import saxutils

if TYPE_CHECKING:
    from .result import Line, Page, Result

# Characters XML does not allow; engines and models do return some (a form feed, for example).
_NOT_XML = re.compile("[^\t\n\r\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def escape(text: str) -> str:
    return saxutils.escape(_NOT_XML.sub("", text))


def quoteattr(text: str) -> str:
    return saxutils.quoteattr(_NOT_XML.sub("", text))


ALTO_NS = "http://www.loc.gov/standards/alto/ns-v4#"
ALTO_XSD = "http://www.loc.gov/standards/alto/v4/alto-4-4.xsd"
PAGE_NS = "http://schema.primaresearch.org/PAGE/gts/pagecontent/2019-07-15"
PAGE_XSD = PAGE_NS + "/pagecontent.xsd"


def _version() -> str:
    from . import __version__

    return __version__


def _box(line: Line, page: Page) -> tuple[int, int, int, int]:
    """The line's box as ints inside the page; a line without a box (some engines) gets the whole page."""
    if not line.bbox:
        return 0, 0, page.width, page.height
    x1, y1, x2, y2 = line.bbox
    x1, x2 = sorted((max(0, round(x1)), min(page.width, round(x2))))
    y1, y2 = sorted((max(0, round(y1)), min(page.height, round(y2))))
    return x1, y1, max(x2, x1 + 1), max(y2, y1 + 1)


def words(line: Line, page: Page) -> list[tuple[str, tuple[int, int, int, int]]]:
    """Split a line into words with estimated boxes: the line's width shared in proportion to word length."""
    x1, y1, x2, y2 = _box(line, page)
    parts = line.text.split()
    if not parts:
        return []
    total = sum(len(w) for w in parts) + len(parts) - 1  # count one space between words
    per = (x2 - x1) / max(total, 1)
    out, at = [], 0
    for w in parts:
        a = x1 + round(at * per)
        b = max(a + 1, x1 + round((at + len(w)) * per))
        out.append((w, (a, y1, min(b, x2), y2)))
        at += len(w) + 1
    return out


def hocr(result: Result) -> str:
    """hOCR 1.2: ocr_page > ocr_line > ocrx_word, with bbox and x_wconf (0-100)."""
    body = []
    for p in result.pages:
        n = p.index + 1
        body.append(f'  <div class="ocr_page" id="page_{n}" title="bbox 0 0 {p.width} {p.height}; ppageno {p.index}">')
        for i, ln in enumerate(p.lines, 1):
            if not ln.text.strip():
                continue
            x1, y1, x2, y2 = _box(ln, p)
            conf = f"; x_wconf {round(ln.confidence * 100)}" if ln.confidence is not None else ""
            ws = " ".join(
                f'<span class="ocrx_word" id="word_{n}_{i}_{j}" title="bbox {a} {b} {c} {d}{conf}">{escape(w)}</span>'
                for j, (w, (a, b, c, d)) in enumerate(words(ln, p), 1))
            body.append(f'   <span class="ocr_line" id="line_{n}_{i}" title="bbox {x1} {y1} {x2} {y2}">{ws}</span>')
        body.append("  </div>")
    langs = " ".join(result.languages)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN" "http://www.w3.org/TR/xhtml1/DTD/xhtml1-transitional.dtd">
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="{escape(result.languages[0] if result.languages else "en")}">
 <head>
  <title></title>
  <meta http-equiv="Content-Type" content="text/html; charset=utf-8"/>
  <meta name="ocr-system" content={quoteattr(f"Hibr {_version()} ({result.engine})")}/>
  <meta name="ocr-capabilities" content="ocr_page ocr_line ocrx_word"/>
  <meta name="ocr-langs" content={quoteattr(langs)}/>
 </head>
 <body>
{chr(10).join(body)}
 </body>
</html>
"""


def alto(result: Result) -> str:
    """ALTO v4: Page > PrintSpace > TextBlock > TextLine > String/SP, positions in pixels, WC = confidence (0-1)."""
    pages = []
    for p in result.pages:
        n = p.index + 1
        lines = []
        for i, ln in enumerate(p.lines, 1):
            ws = words(ln, p)
            if not ws:
                continue
            x1, y1, x2, y2 = _box(ln, p)
            wc = f' WC="{ln.confidence:.2f}"' if ln.confidence is not None else ""
            strings = '<SP/>'.join(
                f'<String ID="s{n}_{i}_{j}" HPOS="{a}" VPOS="{b}" WIDTH="{c - a}" HEIGHT="{d - b}" CONTENT={quoteattr(w)}{wc}/>'
                for j, (w, (a, b, c, d)) in enumerate(ws, 1))
            lines.append(f'      <TextLine ID="l{n}_{i}" HPOS="{x1}" VPOS="{y1}" WIDTH="{x2 - x1}" HEIGHT="{y2 - y1}">'
                         f'{strings}</TextLine>')
        block = (f'     <TextBlock ID="b{n}" HPOS="0" VPOS="0" WIDTH="{p.width}" HEIGHT="{p.height}">\n'
                 + "\n".join(lines) + "\n     </TextBlock>\n") if lines else ""
        pages.append(f'   <Page ID="p{n}" PHYSICAL_IMG_NR="{n}" WIDTH="{p.width}" HEIGHT="{p.height}">\n'
                     f'    <PrintSpace HPOS="0" VPOS="0" WIDTH="{p.width}" HEIGHT="{p.height}">\n{block}'
                     f'    </PrintSpace>\n   </Page>')
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<alto xmlns="{ALTO_NS}" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:schemaLocation="{ALTO_NS} {ALTO_XSD}">
 <Description>
  <MeasurementUnit>pixel</MeasurementUnit>
  <OCRProcessing ID="ocr">
   <ocrProcessingStep>
    <processingSoftware><softwareName>Hibr</softwareName><softwareVersion>{_version()}</softwareVersion></processingSoftware>
   </ocrProcessingStep>
  </OCRProcessing>
 </Description>
 <Layout>
{chr(10).join(pages)}
 </Layout>
</alto>
"""


def page_xml(result: Result, index: int = 0, image_name: str = "page.png") -> str:
    """PAGE XML (2019-07-15) for one page: one TextRegion around all lines, each TextLine with Coords and TextEquiv."""
    p = result.pages[index]
    now = _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()
    pts = lambda x1, y1, x2, y2: f"{x1},{y1} {x2},{y1} {x2},{y2} {x1},{y2}"  # noqa: E731
    lines, boxes = [], []
    for i, ln in enumerate(p.lines, 1):
        if not ln.text.strip():
            continue
        b = _box(ln, p)
        boxes.append(b)
        conf = f' conf="{ln.confidence:.2f}"' if ln.confidence is not None else ""
        lines.append(f'   <TextLine id="l{i}"><Coords points="{pts(*b)}"/>'
                     f'<TextEquiv{conf}><Unicode>{escape(ln.text)}</Unicode></TextEquiv></TextLine>')
    region = ""
    if boxes:
        r = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
        region = (f'  <TextRegion id="r1"><Coords points="{pts(*r)}"/>\n' + "\n".join(lines) + "\n  </TextRegion>\n")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<PcGts xmlns="{PAGE_NS}" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:schemaLocation="{PAGE_NS} {PAGE_XSD}">
 <Metadata>
  <Creator>Hibr {_version()} ({escape(result.engine)})</Creator>
  <Created>{now}</Created>
  <LastChange>{now}</LastChange>
 </Metadata>
 <Page imageFilename={quoteattr(image_name)} imageWidth="{p.width}" imageHeight="{p.height}">
{region} </Page>
</PcGts>
"""
