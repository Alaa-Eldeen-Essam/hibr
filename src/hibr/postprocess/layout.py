"""Layout for any engine: label every OCR line (title, header, table, ...) and put the page in reading order.

Uses PaddleX PP-DocLayoutV3 (`hibr pull paddle-layout`). Lines are matched to layout regions by overlap.
Left-to-right pages keep the model's own reading order; on right-to-left pages (Arabic, Persian, Hebrew, Urdu)
regions on the same row are read right to left.
"""
from __future__ import annotations

import threading

import numpy as np
from PIL import Image

from ..errors import ModelNotInstalled
from ..isolation import in_pack
from ..languages import is_rtl_text
from ..result import Line, Page

LABELS = {
    "doc_title": "Title", "paragraph_title": "SectionHeader", "text": "Text", "abstract": "Text", "content": "Text",
    "reference": "Text", "reference_content": "Text", "aside_text": "Text", "table": "Table", "header": "PageHeader",
    "footer": "PageFooter", "number": "PageNumber", "figure_title": "Caption", "table_title": "Caption",
    "chart_title": "Caption", "image": "Picture", "chart": "Picture", "header_image": "Picture",
    "footer_image": "Picture", "formula": "Formula", "display_formula": "Formula", "inline_formula": "Formula",
    "footnote": "Footnote", "vision_footnote": "Footnote", "algorithm": "Code", "seal": "Seal",
}

_model = None
_lock = threading.RLock()  # re-entrant: detect_regions() holds it while _detector() loads the model


def _detector():
    global _model
    with _lock:
        if _model is None:
            from ..registry.catalog import PADDLE_SETS, PaddleModels, paddle_model_dir

            pkg = PaddleModels("paddle-layout", *PADDLE_SETS["paddle-layout"])
            if not pkg.installed():
                raise ModelNotInstalled("paddle-layout")
            from paddlex import create_model

            _model = create_model("PP-DocLayoutV3", model_dir=str(paddle_model_dir("PP-DocLayoutV3")))
        return _model


@in_pack("paddle", "paddlex")
def detect_regions(image: Image.Image) -> list[dict]:
    """[{label, bbox, score, order}] in image pixels."""
    with _lock:
        out = list(_detector().predict(np.asarray(image.convert("RGB"))[:, :, ::-1]))[0]
    return [{"label": LABELS.get(b["label"], "Text"), "bbox": tuple(float(v) for v in b["coordinate"]),
             "score": float(b["score"]), "order": b.get("order")} for b in out["boxes"]]


def _overlap(a, b) -> float:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return max(0.0, w) * max(0.0, h)


def _same_row(a, b) -> bool:
    shorter = min(a[3] - a[1], b[3] - b[1]) or 1
    return (min(a[3], b[3]) - max(a[1], b[1])) / shorter >= 0.5


def order_regions(regions: list[dict], rtl: bool) -> list[dict]:
    if not rtl and any(r["order"] is not None for r in regions):
        # The model's order, with unnumbered regions (headers, tables, figures) placed by their top edge.
        numbered = sorted((r for r in regions if r["order"] is not None), key=lambda r: r["order"])
        out = list(numbered)
        for r in sorted((r for r in regions if r["order"] is None), key=lambda r: r["bbox"][1]):
            pos = next((i for i, o in enumerate(out) if o["bbox"][1] > r["bbox"][1]), len(out))
            out.insert(pos, r)
        return out
    rows: list[list[dict]] = []
    for r in sorted(regions, key=lambda r: r["bbox"][1]):
        row = next((row for row in rows if _same_row(row[0]["bbox"], r["bbox"])), None)
        (row.append(r) if row else rows.append([r]))
    return [r for row in rows for r in sorted(row, key=lambda r: r["bbox"][0], reverse=rtl)]


def apply_layout(page: Page, image: Image.Image) -> Page:
    boxed = [l for l in page.lines if l.bbox]
    if not boxed:
        return page
    rtl = is_rtl_text(" ".join(l.text for l in page.lines))
    regions = order_regions(detect_regions(image), rtl)
    buckets: list[list[Line]] = [[] for _ in regions]
    loose: list[Line] = []
    for line in boxed:
        area = max(1.0, (line.bbox[2] - line.bbox[0]) * (line.bbox[3] - line.bbox[1]))
        best = max(range(len(regions)), key=lambda i: _overlap(line.bbox, regions[i]["bbox"]), default=None)
        share = _overlap(line.bbox, regions[best]["bbox"]) / area if best is not None else 0.0
        if share >= 0.25 and not line.label:  # lines that straddle regions still get the main region's label
            line.label = regions[best]["label"]
        (buckets[best] if share >= 0.5 else loose).append(line)
    # Lines outside every region become their own one-line regions, placed by position.
    ordered: list[Line] = []
    pseudo = [{"bbox": l.bbox, "lines": [l], "order": None} for l in loose]
    seq = order_regions([{**r, "lines": b} for r, b in zip(regions, buckets)] + pseudo, rtl)
    for region in seq:
        ordered.extend(sorted(region["lines"], key=lambda l: (l.bbox[1], -l.bbox[0] if rtl else l.bbox[0])))
    page.lines = ordered + [l for l in page.lines if not l.bbox]
    return page
