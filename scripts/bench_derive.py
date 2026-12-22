"""Make harder copies of benchmark pages: tilted scans, faint scans and phone-style photos.

They measure what cleaning up a page before reading does. Each set is written like bench_fetch.py's
(<data>/<set>/images/NNN.png + labels.jsonl) and keeps its source's ground truth. Fixed seed, so the same pages come
out every time. The source licences apply; nothing here is published, only scores.

    python scripts/bench_derive.py --data D:/hibr_bench/data [--pages 30]

Sets:
  funsd_tilt, hindawi_tilt, xfund_zh_tilt   pages rotated 2-10 degrees, either way (a crooked scan)
  funsd_faint                               low contrast, grey paper, speckle noise (a faded copy)
  funsd_photo                               perspective, uneven light and blur (a page photographed by phone)
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from benchmark import folder, funsd, kitab  # noqa: E402


def tilt(img: Image.Image, rnd: random.Random) -> Image.Image:
    angle = rnd.uniform(2, 10) * rnd.choice((-1, 1))
    return img.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor="white")


def faint(img: Image.Image, rnd: random.Random) -> Image.Image:
    a = np.asarray(img.convert("L"), dtype=np.float32)
    a = 150 + a * (95 / 255)  # ink becomes light grey on grey paper
    a += np.random.default_rng(rnd.randrange(1 << 30)).normal(0, 9, a.shape)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).convert("RGB")


def photo(img: Image.Image, rnd: random.Random) -> Image.Image:
    w, h = img.size
    d = lambda s: rnd.uniform(0.04, 0.13) * s  # noqa: E731
    # source corners outside the image: the whole page shrinks into a tilted trapezoid, nothing is cut off
    quad = (-d(w), -d(h), -d(w), h + d(h), w + d(w), h + d(h), w + d(w), -d(h))  # TL, BL, BR, TR
    img = img.transform((w, h), Image.QUAD, quad, resample=Image.BICUBIC, fillcolor=(235, 232, 225))
    a = np.asarray(img, dtype=np.float32)
    ys, xs = np.mgrid[0:h, 0:w]
    cx, cy = rnd.uniform(0, w), rnd.uniform(0, h)
    light = 1 - 0.55 * np.hypot(xs - cx, ys - cy) / np.hypot(w, h)  # brighter near one spot, darker far away
    a = a * light[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(rnd.uniform(0.6, 1.2)))


SOURCES = {
    "funsd": lambda p, n: funsd(p, n),
    "hindawi": lambda p, n: kitab(p, "text", n),
    "xfund_zh": lambda p, n: folder(p, n),
}
DERIVED = {  # new set: (source, change)
    "funsd_tilt": ("funsd", tilt),
    "hindawi_tilt": ("hindawi", tilt),
    "xfund_zh_tilt": ("xfund_zh", tilt),
    "funsd_faint": ("funsd", faint),
    "funsd_photo": ("funsd", photo),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--pages", type=int, default=30)
    a = ap.parse_args()
    for name, (src, change) in DERIVED.items():
        rnd = random.Random(f"hibr-{name}")
        out = a.data / name
        (out / "images").mkdir(parents=True, exist_ok=True)
        labels = []
        for i, (img, text) in enumerate(SOURCES[src](a.data / src, a.pages)):
            rel = f"images/{i:03d}.png"
            change(img, rnd).save(out / rel)
            labels.append(json.dumps({"image": rel, "text": text}, ensure_ascii=False))
        (out / "labels.jsonl").write_text("\n".join(labels) + "\n", encoding="utf-8")
        print(f"{name}: {len(labels)} pages from {src}")


if __name__ == "__main__":
    main()
