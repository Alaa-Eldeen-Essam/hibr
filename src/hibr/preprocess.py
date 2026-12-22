"""Clean a page up before an engine reads it: straighten a crooked scan, lift a faint one.

    OCR("tesseract", langs="en", clean="basic")      # or: hibr run scan.png --clean basic

The "basic" pipeline: straighten (deskew up to 15 degrees), then auto-contrast for faint or grey pages. Line boxes
come back in the coordinates of the cleaned page, which is what the app and the searchable PDF show.

More pipelines can come from other installed packages, through the "hibr.clean" entry point group: each entry is a
function (PIL image) -> PIL image, named by the entry's name.
"""

from __future__ import annotations

from importlib.metadata import entry_points
from typing import Callable

import numpy as np
from PIL import Image, ImageOps

Pipeline = Callable[[Image.Image], Image.Image]


def skew_angle(image: Image.Image, limit: float = 15.0) -> float:
    """The angle (degrees, counter-clockwise) that makes the text lines horizontal.

    Ink pixels of a downscaled page are projected onto the vertical axis at each candidate angle; text lines are
    horizontal where that projection is most peaked (highest variance). Coarse 0.5-degree search, then 0.1."""
    small = image.convert("L")
    small.thumbnail((1000, 1000))
    a = np.asarray(small, dtype=np.float32)
    ink = a < min(200.0, a.mean() - 2 * a.std() / 3)  # dark relative to the page: works on grey and faint pages too
    ys, xs = np.nonzero(ink)
    if len(xs) < 200:  # an empty or nearly empty page
        return 0.0
    if len(xs) > 60000:  # plenty for a stable answer, and quick
        keep = np.random.default_rng(0).choice(len(xs), 60000, replace=False)
        ys, xs = ys[keep], xs[keep]
    xs = xs - xs.mean()
    ys = ys - ys.mean()

    def score(deg: float) -> float:
        t = np.deg2rad(deg)
        rows = np.round(ys * np.cos(t) - xs * np.sin(t)).astype(np.int64)
        return float(np.bincount(rows - rows.min()).astype(np.float64).var())

    coarse = max(np.arange(-limit, limit + 0.01, 0.5), key=score)
    fine = max(np.arange(coarse - 0.5, coarse + 0.51, 0.1), key=score)
    return round(float(fine), 1)


def straighten(image: Image.Image) -> Image.Image:
    angle = skew_angle(image)
    if abs(angle) < 0.3:  # straight enough: rotating would only blur it
        return image
    # skew_angle is the turn that levels the rows; PIL's rotate turns counter-clockwise by the same convention
    return image.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor="white")


def contrast(image: Image.Image) -> Image.Image:
    """Stretch the darkest and lightest 1% to black and white: faint and grey pages get dark ink on white."""
    return ImageOps.autocontrast(image.convert("RGB"), cutoff=1)


def basic(image: Image.Image) -> Image.Image:
    return contrast(straighten(image))


basic.label, basic.hint = "Straighten", "Straighten a crooked scan and darken a faint one before reading"
PIPELINES: dict[str, Pipeline] = {"basic": basic, "straighten": straighten, "contrast": contrast}


def pipelines() -> dict[str, Pipeline]:
    """Built-in pipelines plus any that installed packages add (entry point group "hibr.clean")."""
    found = dict(PIPELINES)
    for ep in entry_points(group="hibr.clean"):
        if ep.name not in found:
            try:
                found[ep.name] = ep.load()
            except Exception:  # a broken add-on must not break reading
                continue
    return found


def get(name: str) -> Pipeline:
    from .errors import HibrError

    available = pipelines()
    if name not in available:
        raise HibrError(f"Unknown clean-up '{name}'. Known: {', '.join(available)}")
    return available[name]
