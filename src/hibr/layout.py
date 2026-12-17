"""Reading order for engines that return loose word/segment boxes (EasyOCR, RapidOCR)."""
from __future__ import annotations

from .languages import is_rtl_text
from .result import Line


def merge_rows(lines: list[Line], overlap: float = 0.5) -> list[Line]:
    """Group boxes that share a text row, order each row (RTL-aware), and join it into one Line.

    Two boxes share a row when their vertical overlap is at least `overlap` of the shorter box.
    Lines without a bbox are kept as they are, after the merged rows.
    """
    boxed = sorted((l for l in lines if l.bbox), key=lambda l: (l.bbox[1] + l.bbox[3]) / 2)
    rows: list[list[Line]] = []
    for line in boxed:
        for row in rows:
            if _same_row(row[-1], line, overlap):
                row.append(line)
                break
        else:
            rows.append([line])

    out = []
    for row in rows:
        rtl = is_rtl_text("".join(l.text for l in row))
        row.sort(key=lambda l: l.bbox[0], reverse=rtl)
        confs = [l.confidence for l in row if l.confidence is not None]
        out.append(Line(
            text=" ".join(l.text for l in row),
            bbox=(min(l.bbox[0] for l in row), min(l.bbox[1] for l in row),
                  max(l.bbox[2] for l in row), max(l.bbox[3] for l in row)),
            confidence=sum(confs) / len(confs) if confs else None,
        ))
    return out + [l for l in lines if not l.bbox]


def _same_row(a: Line, b: Line, overlap: float) -> bool:
    top, bottom = max(a.bbox[1], b.bbox[1]), min(a.bbox[3], b.bbox[3])
    shorter = min(a.bbox[3] - a.bbox[1], b.bbox[3] - b.bbox[1]) or 1
    return (bottom - top) / shorter >= overlap


def poly_to_bbox(points) -> tuple[float, float, float, float]:
    xs = [float(p[0]) for p in points]
    ys = [float(p[1]) for p in points]
    return min(xs), min(ys), max(xs), max(ys)
