"""Searchable PDF: each page image with an invisible, selectable text layer placed on the OCR line boxes."""
from __future__ import annotations

import io
import os
import re
import unicodedata
import zlib
from pathlib import Path

from PIL import Image

from .errors import HibrError
from .result import Result

# Arabic-script letters (and the marks and punctuation that go with them); digits are not included on purpose.
_RTL_LETTERS = re.compile(r"[\u0590-\u05ff\u0600-\u065f\u066b-\u06ef\u06fa-\u08ff\ufb1d-\ufdff\ufe70-\ufeff]")
_DIGITS = re.compile(r"[0-9\u0660-\u0669\u06f0-\u06f9]")


_RTL_RUN = re.compile(r"[\u0590-\u05ff\u0600-\u065f\u066e-\u06d3\u06d5-\u06ef\u06fa-\u08ff\ufb1d-\ufdff\ufe70-\ufeff]+")
_LTR_RUN = re.compile(r"[A-Za-z\u00c0-\u024f\u0370-\u03ff\u0400-\u04ff]+")


def rtl_row(text: str) -> bool:
    """How pdfium decides a row's direction (measured): right to left only when it has more runs of right-to-left
    letters than runs of left-to-right letters; a tie reads left to right. The words must be placed the same way."""
    return len(_RTL_RUN.findall(text)) > len(_LTR_RUN.findall(text))


def word_runs(text: str, rtl: bool | None = None) -> list[tuple[str, bool]]:
    """The words of one line as (glyphs to write, is the word right-to-left).

    Chrome, Edge and other pdfium-based viewers rebuild the text of a page from glyph positions and read the letters
    of a right-to-left word in reverse. So each word is written on its own at its place in the line, and the letters
    of Arabic, Persian, Hebrew and Urdu words are stored reversed; words with digits keep their order. In a mostly
    right-to-left row, pdfium also swaps the Latin-letter part and the rest of a mixed word (A4, V2, 0.5mm), so those
    parts are stored swapped. Measured with pdfium: phrases copy and search in logical order (tests/test_pdf.py).
    """
    rtl = rtl_row(text) if rtl is None else rtl
    out = []
    for word in text.split(" "):
        if not word:
            continue
        word_rtl = bool(_RTL_LETTERS.search(word)) and not _DIGITS.search(word) and not re.search(r"[A-Za-z]", word)
        if word_rtl and rtl:
            glyphs = word[::-1]
        elif word_rtl:  # in a left-to-right row pdfium keeps edge punctuation where it is (العميل: stays العميل:)
            lead, core, trail = re.match(r"^(\W*)(.*?)(\W*)$", word).groups()
            glyphs = lead + core[::-1] + trail
        elif rtl and re.search(r"[A-Za-z]", word) and re.search(r"[^A-Za-z]", word):
            glyphs = "".join(reversed(re.findall(r"[A-Za-z]+|[^A-Za-z]+", word)))
        else:
            glyphs = word
        out.append((glyphs, word_rtl))
    return out


# Invisible text only needs a font that maps every character; glyph shapes never show.
_FONT_CANDIDATES = [
    os.environ.get("HIBR_PDF_FONT", ""),
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
]


_reportlab_map: list = []


def _unicode_map(fontname, subset) -> str:
    """reportlab writes characters past U+FFFF (rare Chinese characters, emoji) as five hex digits, which readers take for
    another character. PDF wants UTF-16 there."""
    return re.sub(r"<([0-9A-F]{5,6})>", lambda m: f"<{chr(int(m.group(1), 16)).encode('utf-16-be').hex().upper()}>",
                  _reportlab_map[-1](fontname, subset))


def _font() -> str:
    from reportlab.pdfbase import pdfmetrics, ttfonts
    from reportlab.pdfbase.ttfonts import TTFont

    if ttfonts.makeToUnicodeCMap is not _unicode_map:
        _reportlab_map.append(ttfonts.makeToUnicodeCMap)
        ttfonts.makeToUnicodeCMap = _unicode_map
    if "HibrText" in pdfmetrics.getRegisteredFontNames():
        return "HibrText"
    for path in _FONT_CANDIDATES:
        if path and Path(path).exists():
            pdfmetrics.registerFont(TTFont("HibrText", path))
            return "HibrText"
    raise HibrError("No Unicode TrueType font found for the PDF text layer; set HIBR_PDF_FONT to a .ttf file")


def _cover(font: str, text: str) -> None:
    """Give every character the font lacks (Chinese, Japanese, Hindi, Thai, ... in Arial) a stand-in shape. The text is
    invisible, so only its Unicode value matters: without this it would be left out and could not be searched or copied."""
    from reportlab.pdfbase import pdfmetrics

    face = pdfmetrics.getFont(font).face
    for ch in set(text):
        code = ord(ch)
        if code not in face.charToGlyph and ch.isprintable():
            face.charToGlyph[code] = face.charToGlyph[ord("x")]
            face.charWidths[code] = 0 if unicodedata.combining(ch) else 1000 if unicodedata.east_asian_width(ch) in "WF" else 500


def _row_directions(rows: list[tuple]) -> list[bool]:
    """One direction per drawn row. pdfium joins rows that sit side by side (an English and an Arabic line on the
    same baseline) and reads the joined row in one direction, so all of them are placed with that direction."""
    groups: list[list[int]] = []
    for i, (_, _, _, y1, y2, _) in enumerate(rows):
        for g in groups:
            gy1, gy2 = min(rows[j][3] for j in g), max(rows[j][4] for j in g)
            if min(y2, gy2) - max(y1, gy1) > 0.5 * min(y2 - y1, gy2 - gy1):
                g.append(i)
                break
        else:
            groups.append([i])
    out = [False] * len(rows)
    for g in groups:
        rtl = rtl_row(" ".join(rows[j][0] for j in g))
        for j in g:
            out[j] = rtl
    return out


def _draw_words(text, pdf, font: str, row: str, x1: float, x2: float, base: float, size: float, fit: bool,
                rtl: bool) -> None:
    """Write one row word by word across x1..x2: left to right, or right to left for a right-to-left row."""
    runs = word_runs(row, rtl)
    if not runs:
        return
    space = pdf.stringWidth(" ", font, size)
    widths = [pdf.stringWidth(g, font, size) for g, _ in runs]
    natural = sum(widths) + space * (len(runs) - 1)
    k = (x2 - x1) / natural if fit and natural else 1.0  # stretch to the box so selection matches the image
    acc = 0.0
    text.setFont(font, size)
    for n, ((glyphs, _), width) in enumerate(zip(runs, widths)):
        x = x1 + acc * k if not rtl else x2 - (acc + width) * k
        last = n == len(runs) - 1
        content = glyphs if last else glyphs + " "  # the space keeps words apart for extractors that join runs
        content_w = width + (0 if last else space)
        text.setHorizScale(100 * k)
        text.setTextOrigin(x, base)
        text.textOut(content)
        acc += content_w


def _stored(image: Image.Image):
    """What to put in the PDF for a page image. The grain of a scan or photo does not compress without loss (a scanned
    A4 page: about 3 MB), so those pages are stored as JPEG. Clean pages compress well and stay exactly as they are."""
    middle = image.crop((0, image.height // 2 - 100, image.width, image.height // 2 + 100)).tobytes()
    if len(zlib.compress(middle, 1)) < len(middle) / 12:
        return image
    buf = io.BytesIO()
    image.save(buf, format="JPEG", quality=80, dpi=(200, 200))
    buf.seek(0)
    return buf


def searchable_pdf(result: Result, images: list[Image.Image], dpi: int = 200) -> bytes:
    try:
        from reportlab import rl_config
        from reportlab.lib.utils import ImageReader
        from reportlab.pdfgen import canvas
    except ImportError as e:
        raise HibrError("Searchable PDF needs reportlab: pip install hibr[pdf]") from e

    rl_config.useA85 = 0  # plain bytes: smaller files, written several times faster
    font = _font()
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf)
    scale = 72 / dpi  # image pixels -> PDF points
    for page, image in zip(result.pages, images):
        w, h = image.width * scale, image.height * scale
        pdf.setPageSize((w, h))
        picture = ImageReader(_stored(image))
        pdf.drawImage(picture, 0, 0, w, h)
        picture._data = picture._image = None  # reportlab keeps the reader, and with it the whole decoded page
        text = pdf.beginText()
        text.setTextRenderMode(3)  # invisible
        unboxed_y = h - 12
        rows = []  # (text, x1, x2, y1, y2, fit) in PDF points, y measured from the top
        for line in page.lines:
            parts = [r for r in line.text.split("\n") if r.strip()]  # a table is one line with several rows
            for n, row in enumerate(parts):
                if line.bbox:
                    x1, y1, x2, y2 = (v * scale for v in line.bbox)
                    row_h = (y2 - y1) / len(parts)
                    rows.append((row, x1, x2, y1 + row_h * n, y1 + row_h * (n + 1), True))
                else:  # engines without boxes (e.g. Nuqta): stack lines from the top, still searchable
                    rows.append((row, 12.0, w - 12.0, h - unboxed_y - 10, h - unboxed_y + 2, False))
                    unboxed_y -= 12
        _cover(font, "".join(r[0] for r in rows))
        for (row, x1, x2, y1, y2, fit), rtl in zip(rows, _row_directions(rows)):
            _draw_words(text, pdf, font, row, x1, x2, h - y2 + (y2 - y1) * 0.2, max(1.0, (y2 - y1) * 0.8), fit, rtl)
        pdf.drawText(text)
        pdf.showPage()
    pdf.save()
    return buf.getvalue()
