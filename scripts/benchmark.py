"""Score Hibr's engines on public OCR test sets and write docs/benchmark.md.

Data (download yourself; only scores are published):
  KITAB-Bench OCR (MIT): ahmedheakl/arocrbench_hindawi, _patsocr, _isippt   -> <data>/hindawi, patsocr, isippt
  FUNSD test (research use): docld/funsd-bench                              -> <data>/funsd
  Handwriting, Hindi, Russian, Chinese and Japanese samples: python scripts/bench_fetch.py --data <data>

    python scripts/benchmark.py --data D:/hibr_bench/data --out D:/hibr_bench/results.json [--limit 50]

Metrics
  Arabic (KITAB, KHATT): CER and WER after whitespace normalisation; CER* also ignores diacritics and tatweel,
                   because engines differ in whether they keep tashkeel.
  Lines (IAM, Hindi, Russian): CER and WER after whitespace normalisation.
  English forms (FUNSD): order-free word F1, because form ground truth has no reliable reading order.
  Chinese/Japanese forms (XFUND): order-free character F1 (no spaces between words in these scripts).
  Cloud engines (gemini) read at most 30 samples per set, to stay inside a free-tier quota.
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


def char_f1(ref: str, hyp: str) -> float:
    r, h = Counter(ref.replace(" ", "")), Counter(hyp.replace(" ", ""))
    common = sum((r & h).values())
    if not common:
        return 0.0
    p, rc = common / sum(h.values()), common / sum(r.values())
    return 2 * p * rc / (p + rc)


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


def folder(path: Path, limit: int):
    """Samples written by scripts/bench_fetch.py: labels.jsonl + images/."""
    for line in (path / "labels.jsonl").read_text(encoding="utf-8").splitlines()[:limit]:
        item = json.loads(line)
        yield Image.open(path / item["image"]).convert("RGB"), item["text"]


AR = ["surya", "nuqta", "paddle", "easyocr", "tesseract", "gemini"]
EN = ["surya", "paddle", "paddle:server", "easyocr", "tesseract", "rapidocr", "doctr",
      "glm-ocr", "lighton-ocr", "minicpm-ocr", "typhoon-ocr", "gemini"]
OTHER = ["surya", "paddle", "easyocr", "tesseract", "gemini"]
RU = OTHER[:-1] + ["glm-ocr", "gemini"]  # glm-ocr reads Russian; no local OCR vision model here lists Hindi
SETS = {
    "hindawi": dict(lang="ar", kind="ar", load=lambda p, n: kitab(p, "text", n), what="Arabic book pages", engines=AR),
    "patsocr": dict(lang="ar", kind="ar", load=lambda p, n: kitab(p, "answer", n), what="Arabic printed lines", engines=AR),
    "isippt": dict(lang="ar", kind="ar", load=lambda p, n: kitab(p, "text", n), what="Arabic slide lines", engines=AR),
    "khatt": dict(lang="ar", kind="ar", load=folder, what="Arabic handwriting lines", engines=AR),
    "funsd": dict(lang="en", kind="en", load=funsd, what="English scanned forms", engines=EN),
    "iam": dict(lang="en", kind="line", load=folder, what="English handwriting lines",
                engines=["surya", "paddle", "easyocr", "tesseract", "rapidocr", "doctr",
                         "glm-ocr", "lighton-ocr", "minicpm-ocr", "typhoon-ocr", "gemini"]),
    "hindi": dict(lang="hi", kind="line", load=folder, what="Hindi printed lines (Devanagari)", engines=OTHER),
    "ru_printed": dict(lang="ru", kind="line", load=folder, what="Russian printed lines (Cyrillic), a synthetic stress test: mixed fonts, letter-spacing, distorted words", engines=RU),
    "ru_hand": dict(lang="ru", kind="line", load=folder, what="Russian handwritten words (Cyrillic)", engines=RU),
    "xfund_zh": dict(lang="zh", kind="chars", load=folder, what="Chinese scanned forms",
                     engines=["surya", "paddle", "paddle:server", "easyocr", "tesseract", "rapidocr",
                              "glm-ocr", "lighton-ocr", "minicpm-ocr", "gemini"]),
    "xfund_ja": dict(lang="ja", kind="chars", load=folder, what="Japanese scanned forms",
                     engines=["surya", "paddle", "paddle:server", "easyocr", "tesseract",
                              "glm-ocr", "lighton-ocr", "gemini"]),
}
# Harder copies of the pages above (scripts/bench_derive.py): what cleaning a page up first (--clean) changes.
HARD = {
    "funsd_tilt": dict(SETS["funsd"], load=folder, what="English scanned forms, tilted 2-10 degrees"),
    "funsd_faint": dict(SETS["funsd"], load=folder, what="English scanned forms, faint and noisy"),
    "funsd_photo": dict(SETS["funsd"], load=folder, what="English scanned forms, photographed (perspective, uneven light)"),
    "hindawi_tilt": dict(SETS["hindawi"], load=folder, what="Arabic book pages, tilted 2-10 degrees"),
    "xfund_zh_tilt": dict(SETS["xfund_zh"], load=folder, what="Chinese scanned forms, tilted 2-10 degrees"),
}
SETS.update(HARD)
PAGE_SETS = {"hindawi", "funsd", "xfund_zh", "xfund_ja", *HARD}
CLOUD_LIMIT = 30


def save(path: Path, data: dict):
    """Write next to the file, then swap, so stopping at any moment never leaves half a file."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    for attempt in range(50):
        try:
            return tmp.replace(path)
        except PermissionError:  # Windows: another program is reading the file right now
            time.sleep(0.1)
    tmp.replace(path)


def run(data: Path, out: Path, limit: dict[str, int], only: list[str] | None, clean: str | None = None,
        sets: list[str] | None = None):
    results = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    for name, spec in SETS.items():
        if sets and name not in sets:
            continue
        if not (data / name).exists():
            print(f"{name}: no data in {data / name}, skipped")
            continue
        all_items = list(spec["load"](data / name, limit[name]))
        for engine in spec["engines"]:
            cloud = engine.split(":")[0] in ("gemini", "mistral", "claude", "openai", "openrouter")
            items = all_items[:CLOUD_LIMIT] if cloud else all_items
            if only and engine not in only:
                continue
            key = f"{name}/{engine}" + (f"+{clean}" if clean else "")
            if key in results:
                continue
            try:
                ocr = OCR(engine, langs=spec["lang"], cache=False, clean=clean)  # the engine, not the cache
                ocr.read_images([items[0][0]])  # warm-up: load models before timing
            except Exception as e:  # an engine that cannot start is reported, the run goes on
                results[key] = {"error": f"{type(e).__name__}: {str(e).splitlines()[0][:80] if str(e) else ''}"}
                save(out, results)
                continue
            part = out.with_suffix(".part.json")  # the items already read, so a stopped run continues at the next one
            kept = json.loads(part.read_text(encoding="utf-8")) if part.exists() else {}
            kept = kept if kept.get("key") == key and kept.get("n") == len(items) else {}
            scores, times, failed = kept.get("scores", []), kept.get("times", []), kept.get("failed", 0)
            for img, ref in items[len(times):]:
                hyp, t = "", time.perf_counter()
                for attempt in range(4 if cloud else 1):
                    try:
                        t = time.perf_counter()
                        hyp = ocr.read_images([img]).text
                        break
                    except Exception as e:  # cloud: wait out rate limits; local: count a crash as an empty answer
                        print(f"  {key}: {type(e).__name__}: {str(e)[:120]}")
                        if cloud and attempt < 3 and any(c in str(e) for c in ("429", "503", "500", "rate", "reach")):
                            time.sleep(30 * (attempt + 1))
                        else:
                            failed += 1
                            break
                times.append(time.perf_counter() - t)
                if cloud:
                    time.sleep(4)  # free tiers allow about 15 requests a minute
                ref_n, hyp_n = norm(ref), norm(hyp)
                if spec["kind"] == "ar":
                    scores.append((cer(ref_n, hyp_n), wer(ref_n, hyp_n),
                                   cer(strip_diacritics(ref_n), strip_diacritics(hyp_n))))
                elif spec["kind"] == "line":
                    scores.append((cer(ref_n, hyp_n), wer(ref_n, hyp_n)))
                elif spec["kind"] == "chars":
                    scores.append((char_f1(ref_n, hyp_n),))
                else:
                    scores.append((word_f1(ref_n, hyp_n),))
                save(part, {"key": key, "n": len(items), "scores": scores, "times": times, "failed": failed})
            cols = list(zip(*scores))
            metric = ({"cer": statistics.mean(cols[0]), "wer": statistics.mean(cols[1]),
                       "cer_nodiac": statistics.mean(cols[2])} if spec["kind"] == "ar"
                      else {"cer": statistics.mean(cols[0]), "wer": statistics.mean(cols[1])} if spec["kind"] == "line"
                      else {"char_f1": statistics.mean(cols[0])} if spec["kind"] == "chars"
                      else {"word_f1": statistics.mean(cols[0])})
            results[key] = {"n": len(items), "median_s": round(statistics.median(times), 2), "failed": failed, **metric}
            print(key, results[key], flush=True)
            save(out, results)
            part.unlink(missing_ok=True)
    return results


def _os_name() -> str:
    import sys

    if sys.platform == "win32":  # platform.release() says "10" on Windows 11
        return f"Windows {'11' if sys.getwindowsversion().build >= 22000 else '10'}"
    return f"{platform.system()} {platform.release()}"


def _secs(v: dict) -> str:
    """Seconds per item, plus how many items the engine failed on (a failed item scores as an empty answer)."""
    return f"{v['median_s']}" + (f" ({v['failed']} of {v['n']} failed)" if v.get("failed") else "")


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
        lines += [f"## {name}: {spec['what']} ({limit[name]} samples; cloud engines {CLOUD_LIMIT})", ""]
        if spec["kind"] == "line":
            lines += ["| Engine | CER | WER | s / item |", "|---|---|---|---|"]
            for eng, v in sorted(rows, key=lambda r: r[1].get("cer", 9)):
                lines.append(f"| `{eng}` | – | – | {v['error']} |" if "error" in v else
                             f"| `{eng}` | {v['cer']:.3f} | {v['wer']:.3f} | {_secs(v)} |")
        elif spec["kind"] == "chars":
            lines += ["| Engine | Character F1 | s / item |", "|---|---|---|"]
            for eng, v in sorted(rows, key=lambda r: -r[1].get("char_f1", -1)):
                lines.append(f"| `{eng}` | – | {v['error']} |" if "error" in v else
                             f"| `{eng}` | {v['char_f1']:.3f} | {_secs(v)} |")
        elif spec["kind"] == "ar":
            lines += ["| Engine | CER | CER* (no diacritics) | WER | s / item |", "|---|---|---|---|---|"]
            for eng, v in sorted(rows, key=lambda r: r[1].get("cer_nodiac", 9)):
                lines.append(f"| `{eng}` | – | – | – | {v['error']} |" if "error" in v else
                             f"| `{eng}` | {v['cer']:.3f} | {v['cer_nodiac']:.3f} | {v['wer']:.3f} | {_secs(v)} |")
        else:
            lines += ["| Engine | Word F1 | s / item |", "|---|---|---|"]
            for eng, v in sorted(rows, key=lambda r: -r[1].get("word_f1", -1)):
                lines.append(f"| `{eng}` | – | {v['error']} |" if "error" in v else
                             f"| `{eng}` | {v['word_f1']:.3f} | {_secs(v)} |")
        lines.append("")
    lines += ["Data: KITAB-Bench OCR track incl. KHATT handwriting (MIT, Heakl et al., ACL Findings 2025); FUNSD test "
              "(Jaume et al., 2019; research use); IAM handwriting lines (Marti and Bunke, 2002; research use, via "
              "Teklia/IAM-line); OCR-Bench1000-Hindi (MIT); russian_ocr_small (CC BY 4.0); XFUND validation forms "
              "(Xu et al., 2022; research use). Samples are spread evenly over each split "
              "(`scripts/bench_fetch.py`). The images are not redistributed here."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--report", type=Path, default=Path(__file__).resolve().parent.parent / "docs" / "benchmark.md")
    ap.add_argument("--pages", type=int, default=50, help="pages per page-level set (hindawi, funsd, xfund_*)")
    ap.add_argument("--lines", type=int, default=100, help="lines per line-level set")
    ap.add_argument("--engines", nargs="*")
    ap.add_argument("--sets", nargs="*", choices=list(SETS), help="only these test sets (default: all)")
    ap.add_argument("--clean", help="clean pages up first (e.g. basic); results are stored as <set>/<engine>+<clean>")
    a = ap.parse_args()
    limit = {n: (a.pages if n in PAGE_SETS else a.lines) for n in SETS}
    limit["ru_printed"] = min(limit["ru_printed"], 50)
    res = run(a.data, a.out, limit, a.engines, a.clean, a.sets)
    a.report.write_text(report(res, limit), encoding="utf-8")
    print("wrote", a.report)
