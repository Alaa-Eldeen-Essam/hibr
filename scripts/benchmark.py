"""Score Hibr's local engines on public OCR test sets and write docs/benchmark.md.

Data (download yourself; only scores are published):
  KITAB-Bench OCR (MIT): ahmedheakl/arocrbench_hindawi, _patsocr, _isippt   -> <data>/hindawi, patsocr, isippt
  FUNSD test (research use): docld/funsd-bench                              -> <data>/funsd

    python scripts/benchmark.py --data D:/hibr_bench/data --out D:/hibr_bench/results.json [--limit 50]

Metrics
  Arabic (KITAB):  CER and WER after whitespace normalisation; CER* also ignores diacritics and tatweel,
                   because engines differ in whether they keep tashkeel.
  English (FUNSD): order-free word F1, because FUNSD's ground truth has no reliable reading order.
Times are the median seconds per item with the engine already loaded.
"""
from __future__ import annotations

import argparse
import io
import json
import platform
import re
import statistics
import time
import unicodedata
from collections import Counter
from pathlib import Path

from PIL import Image
from rapidfuzz.distance import Levenshtein

import hibr
from hibr import OCR, HibrError

DIACRITICS = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")  # harakat, Quranic marks, tatweel


def norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def strip_diacritics(text: str) -> str:
    return DIACRITICS.sub("", text)


def cer(ref: str, hyp: str) -> float:
    return Levenshtein.distance(ref, hyp) / max(1, len(ref))


def wer(ref: str, hyp: str) -> float:
    r, h = ref.split(), hyp.split()
    return Levenshtein.distance(r, h) / max(1, len(r))


def word_f1(ref: str, hyp: str) -> float:
    r, h = Counter(ref.lower().split()), Counter(hyp.lower().split())
    common = sum((r & h).values())
    if not common:
        return 0.0
    p, rc = common / sum(h.values()), common / sum(r.values())
    return 2 * p * rc / (p + rc)


# ---------------------------------------------------------------- data


def kitab(path: Path, text_col: str, limit: int):
    import pyarrow.parquet as pq

    table = pq.read_table(next(path.glob("data/*.parquet"))).to_pylist()
    for row in table[:limit]:
        yield Image.open(io.BytesIO(row["image"]["bytes"])).convert("RGB"), row[text_col]


def funsd(path: Path, limit: int):
    for ann in sorted((path / "annotations").glob("*.json"))[:limit]:
        img = next((path / "images").glob(ann.stem + ".*"))
        form = json.loads(ann.read_text(encoding="utf-8"))["form"]
        words = " ".join(e["text"] for e in sorted(form, key=lambda e: (e["box"][1], e["box"][0])) if e["text"].strip())
        yield Image.open(img).convert("RGB"), words


SETS = {
    "hindawi": dict(lang="ar", kind="ar", load=lambda p, n: kitab(p, "text", n), what="Arabic book pages"),
    "patsocr": dict(lang="ar", kind="ar", load=lambda p, n: kitab(p, "answer", n), what="Arabic printed lines"),
    "isippt": dict(lang="ar", kind="ar", load=lambda p, n: kitab(p, "text", n), what="Arabic slide lines"),
    "funsd": dict(lang="en", kind="en", load=funsd, what="English scanned forms"),
}
ENGINES = {
    "ar": ["surya", "nuqta", "paddle", "easyocr", "tesseract"],
    "en": ["surya", "paddle", "paddle:server", "easyocr", "tesseract", "rapidocr", "doctr"],
}


def run(data: Path, out: Path, limit: dict[str, int], only: list[str] | None):
    results = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    for name, spec in SETS.items():
        items = list(spec["load"](data / name, limit[name]))
        for engine in ENGINES[spec["kind"]]:
            if only and engine not in only:
                continue
            key = f"{name}/{engine}"
            if key in results:
                continue
            try:
                ocr = OCR(engine, langs=spec["lang"])
                ocr.read_images([items[0][0]])  # warm-up: load models before timing
            except HibrError as e:
                results[key] = {"error": str(e)}
                continue
            scores, times = [], []
            for img, ref in items:
                t = time.perf_counter()
                try:
                    hyp = ocr.read_images([img]).text
                except Exception as e:  # count a crash as an empty answer
                    hyp = ""
                    print(f"  {key}: {type(e).__name__}: {e}")
                times.append(time.perf_counter() - t)
                ref_n, hyp_n = norm(ref), norm(hyp)
                if spec["kind"] == "ar":
                    scores.append((cer(ref_n, hyp_n), wer(ref_n, hyp_n),
                                   cer(strip_diacritics(ref_n), strip_diacritics(hyp_n))))
                else:
                    scores.append((word_f1(ref_n, hyp_n),))
            cols = list(zip(*scores))
            results[key] = {"n": len(items), "median_s": round(statistics.median(times), 2),
                            **({"cer": statistics.mean(cols[0]), "wer": statistics.mean(cols[1]),
                                "cer_nodiac": statistics.mean(cols[2])} if spec["kind"] == "ar"
                               else {"word_f1": statistics.mean(cols[0])})}
            print(key, results[key], flush=True)
            out.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    return results


def _os_name() -> str:
    import sys

    if sys.platform == "win32":  # platform.release() says "10" on Windows 11
        return f"Windows {'11' if sys.getwindowsversion().build >= 22000 else '10'}"
    return f"{platform.system()} {platform.release()}"


def report(results: dict, limit: dict[str, int]) -> str:
    gpu = "unknown GPU"
    try:
        import torch

        gpu = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "no CUDA GPU"
    except Exception:
        pass
    lines = ["# Benchmark", "",
             f"Measured with `scripts/benchmark.py` on {_os_name()}, {gpu}, "
             f"Hibr {hibr.__version__}. Lower CER/WER is better; higher word F1 is better. "
             "Time = median seconds per item with the model already loaded (Surya and Nuqta run on the GPU through "
             "llama.cpp; the other engines on the CPU).", "",
             "These are samples, not the full test sets, so treat small differences as noise.", ""]
    for name, spec in SETS.items():
        rows = [(k.split("/")[1], v) for k, v in results.items() if k.startswith(name + "/")]
        if not rows:
            continue
        lines += [f"## {name}: {spec['what']} ({limit[name]} samples)", ""]
        if spec["kind"] == "ar":
            lines += ["| Engine | CER | CER* (no diacritics) | WER | s / item |", "|---|---|---|---|---|"]
            for eng, v in sorted(rows, key=lambda r: r[1].get("cer_nodiac", 9)):
                lines.append(f"| `{eng}` | – | – | – | {v['error']} |" if "error" in v else
                             f"| `{eng}` | {v['cer']:.3f} | {v['cer_nodiac']:.3f} | {v['wer']:.3f} | {v['median_s']} |")
        else:
            lines += ["| Engine | Word F1 | s / item |", "|---|---|---|"]
            for eng, v in sorted(rows, key=lambda r: -r[1].get("word_f1", -1)):
                lines.append(f"| `{eng}` | – | {v['error']} |" if "error" in v else
                             f"| `{eng}` | {v['word_f1']:.3f} | {v['median_s']} |")
        lines.append("")
    lines += ["Data: KITAB-Bench OCR track (MIT, Heakl et al., ACL Findings 2025) and the FUNSD test set "
              "(Jaume et al., 2019; research use). The images are not redistributed here."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--report", type=Path, default=Path(__file__).resolve().parent.parent / "docs" / "benchmark.md")
    ap.add_argument("--pages", type=int, default=50, help="hindawi and funsd pages")
    ap.add_argument("--lines", type=int, default=100, help="patsocr and isippt lines")
    ap.add_argument("--engines", nargs="*")
    a = ap.parse_args()
    limit = {"hindawi": a.pages, "funsd": a.pages, "patsocr": a.lines, "isippt": a.lines}
    res = run(a.data, a.out, limit, a.engines)
    a.report.write_text(report(res, limit), encoding="utf-8")
    print("wrote", a.report)
