"""Fetch the benchmark samples Hibr measures on, without downloading whole datasets.

Uses the Hugging Face dataset viewer API (rows endpoint): only the sampled images are fetched, spread evenly over
each split rather than taken from its start. Each set goes to <data>/<set>/ as images/NNN.png + labels.jsonl.

    python scripts/bench_fetch.py --data D:/hibr_bench/data

Sets (licences: see docs/benchmark.md; the images are not redistributed):
  khatt       ahmedheakl/arocrbench_khatt        Arabic handwriting lines        (MIT, KITAB-Bench)
  iam         Teklia/IAM-line (test)             English handwriting lines       (IAM terms: research use)
  hindi       meharuhanzz/OCR-Bench1000-Hindi    Hindi printed lines             (MIT)
  ru_printed  Foximaz/russian_ocr_small          Russian printed lines           (CC BY 4.0)
  ru_hand     Foximaz/russian_ocr_small          Russian handwritten words       (CC BY 4.0)
  xfund_zh    nnul/xfund-multilingual (val)      Chinese scanned forms           (XFUND, research use)
  xfund_ja    nnul/xfund-multilingual (val)      Japanese scanned forms          (XFUND, research use)
"""
from __future__ import annotations

import argparse
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://datasets-server.huggingface.co"

SETS = {
    "khatt": dict(ds="ahmedheakl/arocrbench_khatt", config="default", split="train", n=100),
    "iam": dict(ds="Teklia/IAM-line", config="default", split="test", n=100),
    "hindi": dict(ds="meharuhanzz/OCR-Bench1000-Hindi", config="default", split="train", n=100),
    "ru_printed": dict(ds="Foximaz/russian_ocr_small", config="printed", split="test", n=50),
    "ru_hand": dict(ds="Foximaz/russian_ocr_small", config="handwriting", split="test", n=100),
    "xfund_zh": dict(ds="nnul/xfund-multilingual", config="default", split="val", n=50, prefix="zh_"),
    "xfund_ja": dict(ds="nnul/xfund-multilingual", config="default", split="val", n=50, prefix="ja_"),
}


def _get(url: str, tries: int = 6):
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                time.sleep(0.4)  # stay well under the API's rate limit
                return r.read()
        except urllib.error.HTTPError as e:
            if i == tries - 1 or e.code not in (429, 500, 502, 503):
                raise
            time.sleep(int(e.headers.get("Retry-After") or 0) or 10 * (i + 1))
        except OSError:
            if i == tries - 1:
                raise
            time.sleep(5 * (i + 1))


def _rows(spec: dict, offset: int, length: int) -> list[dict]:
    q = urllib.parse.urlencode(dict(dataset=spec["ds"], config=spec["config"], split=spec["split"],
                                    offset=offset, length=length))
    return [r["row"] for r in json.loads(_get(f"{API}/rows?{q}"))["rows"]]


def _total(spec: dict) -> int:
    q = urllib.parse.urlencode(dict(dataset=spec["ds"]))
    for s in json.loads(_get(f"{API}/size?{q}"))["size"]["splits"]:
        if s["config"] == spec["config"] and s["split"] == spec["split"]:
            return s["num_rows"]
    raise SystemExit(f"no split {spec['config']}/{spec['split']} in {spec['ds']}")


def fetch(name: str, spec: dict, data: Path) -> None:
    out = data / name
    if (out / "labels.jsonl").exists():
        print(f"{name}: already there")
        return
    (out / "images").mkdir(parents=True, exist_ok=True)
    total = _total(spec)
    if "prefix" in spec:  # pick rows by id (one language of a multilingual split)
        rows = [r for off in range(0, total, 100) for r in _rows(spec, off, min(100, total - off))
                if str(r.get("id", "")).startswith(spec["prefix"])][: spec["n"]]
    else:  # evenly spread over the split, read 100 rows per request
        step = max(1, total // spec["n"])
        wanted = [i * step for i in range(min(spec["n"], total))]
        rows = []
        for off in range(0, total, 100):
            page = [w for w in wanted if off <= w < off + 100]
            if page:
                chunk = _rows(spec, off, min(100, total - off))
                rows += [chunk[w - off] for w in page]
    labels = []
    for i, row in enumerate(rows):
        img = row["image"]["src"]
        ext = Path(urllib.parse.urlparse(img).path).suffix or ".png"
        path = out / "images" / f"{i:03d}{ext}"
        path.write_bytes(_get(img))
        text = row["text"] if "text" in row else " ".join(row["words"])
        labels.append({"image": f"images/{path.name}", "text": text})
    (out / "labels.jsonl").write_text("\n".join(json.dumps(l, ensure_ascii=False) for l in labels) + "\n",
                                      encoding="utf-8")
    size = sum(p.stat().st_size for p in (out / "images").iterdir())
    print(f"{name}: {len(labels)} samples, {size / 1e6:.1f} MB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    for name, spec in SETS.items():
        if not a.only or name in a.only:
            fetch(name, spec, a.data)
