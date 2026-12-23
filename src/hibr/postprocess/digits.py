"""Arabic-Indic digit clean-up, ported from Tessract_OCR_PDF/PaddleOCR/numeric_refiner.py and made engine-agnostic.

Two levels:
1. normalize_line(): cheap text-only fixes, always safe (keeps one digit style per number, O->0, l->1,
   no spaces inside dates).
2. refine_numeric_lines(): re-reads lines that contain numbers from enhanced crops with any engine and
   keeps a candidate only if its score is clearly better. Slower; opt-in.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

import numpy as np
from PIL import Image

from ..result import Line, Page

ARABIC_INDIC = "٠١٢٣٤٥٦٧٨٩"
EASTERN_ARABIC = "۰۱۲۳۴۵۶۷۸۹"  # Persian/Urdu forms, often confused with Arabic-Indic
ASCII = "0123456789"
ALL_DIGITS = ASCII + ARABIC_INDIC + EASTERN_ARABIC

DATE_KEYWORDS = ("التاريخ", "تاريخ")
ID_KEYWORDS = ("رقم", "مرجع", "كتاب", "ملف", "مرفق", "فاتورة")
_D = "0-9\u0660-\u0669\u06f0-\u06f9"
DIGIT_RE = re.compile(f"[{_D}]")
SEP_RE = re.compile(r"[/:\-]")
LATIN_RE = re.compile(r"[A-Za-z]")
DATE_RE = re.compile(f"[{_D}]{{1,4}}\\s*[/:\\-]\\s*[{_D}]{{1,4}}(\\s*[/:\\-]\\s*[{_D}]{{1,4}})?")
_TO_ASCII = str.maketrans(ARABIC_INDIC + EASTERN_ARABIC, ASCII * 2)
_TO_ARABIC = str.maketrans(ASCII + EASTERN_ARABIC, ARABIC_INDIC * 2)
_NUMBER_RE = re.compile(f"[{_D}OoIl][{_D}OoIl.,٫٬/:\\-]*")
# A letter that must be a misread digit: between digits (2O25), or first in a number that has a separator (l5/03) or two
# more digits and is not a capital, as in codes such as O157 or I95.
_LETTER_IN_NUMBER = re.compile(f"(?<=[{_D}.,٫٬/:\\-])[OoIl]+(?=[{_D}])|^[OoIl](?=[{_D}]+[.,٫٬/:\\-][{_D}])|^[ol](?=[{_D}]{{2}})")
_LETTER_DIGIT = str.maketrans("OoIl", "0011")
_BIDI_MARKS = re.compile("[\u200e\u200f\u061c\u202a-\u202e\u2066-\u2069]")


def has_digits(text: str) -> bool:
    return bool(DIGIT_RE.search(text))


def digit_style(text: str) -> str:
    ascii_n = sum(c in ASCII for c in text)
    arabic_n = sum(c in ARABIC_INDIC or c in EASTERN_ARABIC for c in text)
    if arabic_n > ascii_n:
        return "arabic_indic"
    if ascii_n > arabic_n:
        return "ascii"
    return "unknown"


def normalize_line(text: str) -> str:
    """Text-only fixes; never changes a line without digits."""
    text = _BIDI_MARKS.sub("", text)  # Tesseract wraps Arabic numbers in LRM/RLM marks
    if not has_digits(text):
        return text
    text = re.sub(f"(?<=[{_D}])\\s*([/:\\-])\\s*(?=[{_D}])", r"\1", text)
    text = re.sub(f"(?<=[{_D}])([/:\\-])\\1+(?=[{_D}])", r"\1", text)  # 12//03 -> 12/03, but keep |---| rules
    return _NUMBER_RE.sub(_fix_number, text)


def _fix_number(m: re.Match) -> str:
    token = m.group(0)
    if not has_digits(token):  # a lone 'O' or 'l' is a letter, not a digit
        return token
    before, after = m.string[:m.start()][-1:], m.string[m.end():][:1]
    if not before.isalpha() and not after.isalpha():  # part of a word or a code (Model3, H2O, ISO9001): leave its letters
        token = _LETTER_IN_NUMBER.sub(lambda c: c.group().translate(_LETTER_DIGIT), token)
        if len(DIGIT_RE.findall(token)) > 1:  # 10O, 1O5O
            token = re.sub(f"(?<=[{_D}])[Oo]+$", lambda c: "0" * len(c.group()), token)
    # One number, one style: the majority wins (Tesseract mixes '١١1').
    style = digit_style(token)
    if style == "arabic_indic":
        return token.translate(_TO_ARABIC)
    if style == "ascii":
        return token.translate(_TO_ASCII)
    return token


def normalize_page(page: Page) -> Page:
    for line in page.lines:
        line.text = normalize_line(line.text)
    return page


# ---------------------------------------------------------------- re-read refinement


@dataclass
class RefineOptions:
    max_lines: int = 12
    min_improvement: float = 0.03


def refine_numeric_lines(page: Page, image: Image.Image,
                         read_crop: Callable[[Image.Image], list[Line]],
                         options: RefineOptions | None = None) -> Page:
    """Re-read number lines from enhanced crops with `read_crop` and keep clearly better candidates."""
    options = options or RefineOptions()
    picked = [i for i, l in enumerate(page.lines) if l.bbox and (has_digits(l.text) or _keyword(l.text))]
    picked.sort(key=lambda i: page.lines[i].confidence if page.lines[i].confidence is not None else 0)
    for i in picked[: options.max_lines]:
        line = page.lines[i]
        kind = _context_kind(line.text)
        best_text, best_score = line.text, score_candidate(line.text, line.confidence or 0.5, kind)
        for crop in _variants(_crop(image, line.bbox)):
            try:
                parts = read_crop(crop)
            except Exception:
                continue
            if not parts:
                continue
            text = normalize_line(" ".join(p.text for p in parts))
            confs = [p.confidence for p in parts if p.confidence is not None]
            score = score_candidate(text, sum(confs) / len(confs) if confs else 0.5, kind)
            if score - best_score >= options.min_improvement and (not has_digits(line.text) or has_digits(text)):
                best_text, best_score = text, score
        line.text = best_text
    return page


def score_candidate(text: str, confidence: float, kind: str) -> float:
    score = confidence
    if DATE_RE.search(text):
        score += 0.18
    if kind in {"id", "numeric"} and sum(c in ALL_DIGITS for c in re.sub(r"\s", "", text)) >= 4:
        score += 0.08
    seps = SEP_RE.findall(text)
    if seps:
        score += -0.06 if len(seps) > 3 else 0.08 if re.search(f"[{_D}]\\s*[/:\\-]\\s*[{_D}]", text) else 0.02
    compact = [c for c in text if not c.isspace()]
    if kind != "generic" and compact and sum(c in ALL_DIGITS for c in compact) / len(compact) >= 0.25:
        score += 0.08
    if kind != "generic" and not has_digits(text):
        score -= 0.35
    if kind in {"date", "id", "numeric"} and LATIN_RE.search(text) and digit_style(text) == "arabic_indic":
        score -= 0.20
    return score


def _keyword(text: str) -> bool:
    return any(k in text for k in DATE_KEYWORDS + ID_KEYWORDS)


def _context_kind(text: str) -> str:
    if any(k in text for k in DATE_KEYWORDS) or (has_digits(text) and SEP_RE.search(text)):
        return "date"
    if any(k in text for k in ID_KEYWORDS):
        return "id"
    return "numeric" if has_digits(text) else "generic"


def _crop(image: Image.Image, bbox) -> Image.Image:
    x1, y1, x2, y2 = bbox
    margin = max(8, min(14, int((y2 - y1) * 0.3)))
    return image.crop((max(0, x1 - margin), max(0, y1 - margin),
                       min(image.width, x2 + margin), min(image.height, y2 + margin)))


def _variants(crop: Image.Image) -> list[Image.Image]:
    import cv2

    arr = np.asarray(crop.convert("RGB"))
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    contrast = cv2.normalize(cv2.fastNlMeansDenoising(gray, None, 8, 7, 21), None, 0, 255, cv2.NORM_MINMAX)
    up = cv2.resize(arr, None, fx=1.4, fy=1.4, interpolation=cv2.INTER_CUBIC)
    sharp = cv2.filter2D(up, -1, np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]], dtype=np.float32))
    return [crop, Image.fromarray(contrast).convert("RGB"), Image.fromarray(sharp)]
