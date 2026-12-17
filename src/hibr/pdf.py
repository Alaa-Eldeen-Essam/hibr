"""Searchable PDF: each page image with an invisible, selectable text layer placed on the OCR line boxes."""
from __future__ import annotations

import io
import os
import re
from pathlib import Path

from PIL import Image

from .errors import HibrError
from .languages import is_rtl_text
from .result import Result

# Runs that keep left-to-right order inside a right-to-left line: Latin words and numbers (incl. Arabic-Indic digits).
_LTR_RUN = re.compile(r"[A-Za-z0-9\u0660-\u0669\u06f0-\u06f9\u00c0-\u024f]+(?:[.,:/\-][A-Za-z0-9\u0660-\u0669\u06f0-\u06f9]+)*")


def visual_order(text: str) -> str:
    """Logical -> visual order for one right-to-left line (a minimal Unicode bidi for invisible text).

    PDF viewers rebuild Arabic and Hebrew by reading glyphs right to left, so the text layer must be laid out
    in visual order or search and copy return the words reversed. LTR runs (numbers, Latin) keep their order.
    """
    if not is_rtl_text(text):
        return text
    out, pos = [], 0
    for m in _LTR_RUN.finditer(text):
        out.append(text[pos:m.start()][::-1])
        out.append(m.group(0))
        pos = m.end()
    out.append(text[pos:][::-1])
    return "".join(reversed(out))

# Invisible text only needs a font that maps every character; glyph shapes never show.
_FONT_CANDIDATES = [
    os.environ.get("HIBR_PDF_FONT", ""),
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
]


def _font() -> str:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    if "HibrText" in pdfmetrics.getRegisteredFontNames():
        return "HibrText"
    for path in _FONT_CANDIDATES:
        if path and Path(path).exists():
            pdfmetrics.registerFont(TTFont("HibrText", path))
            return "HibrText"
    raise HibrError("No Unicode TrueType font found for the PDF text layer; set HIBR_PDF_FONT to a .ttf file")


def searchable_pdf(result: Result, images: list[Image.Image], dpi: int = 200) -> bytes:
    try:
        from reportlab.lib.utils import ImageReader
        from reportlab.pdfgen import canvas
    except ImportError as e:
        raise HibrError("Searchable PDF needs reportlab: pip install hibr[pdf]") from e

    font = _font()
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf)
    scale = 72 / dpi  # image pixels -> PDF points
    for page, image in zip(result.pages, images):
        w, h = image.width * scale, image.height * scale
        pdf.setPageSize((w, h))
        pdf.drawImage(ImageReader(image), 0, 0, w, h)
        text = pdf.beginText()
        text.setTextRenderMode(3)  # invisible
        unboxed_y = h - 12
        for line in page.lines:
            if not line.text:
                continue
            content = visual_order(line.text)
            if line.bbox:
                x1, y1, x2, y2 = (v * scale for v in line.bbox)
                size = max(1.0, (y2 - y1) * 0.8)
                natural = pdf.stringWidth(content, font, size) or 1
                text.setFont(font, size)
                text.setHorizScale(100 * (x2 - x1) / natural)  # stretch to the box so selection matches
                text.setTextOrigin(x1, h - y2 + (y2 - y1) * 0.2)
            else:  # engines without boxes (e.g. Nuqta): stack lines from the top, still searchable
                text.setFont(font, 10)
                text.setHorizScale(100)
                text.setTextOrigin(12, unboxed_y)
                unboxed_y -= 12
            text.textOut(content)
        pdf.drawText(text)
        pdf.showPage()
    pdf.save()
    return buf.getvalue()
