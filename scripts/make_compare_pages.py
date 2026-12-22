"""Turn benchmark results into the website's comparison pages: one page per language and document type.

Each page shows every engine's score and speed on that set (and with --clean, the same engines on cleaned pages),
the Hibr version, the date, the machine, where the test pages come from, and the commands to reproduce it.

    python scripts/make_compare_pages.py --results D:/hibr_bench/results_0.5.1.json --out site/compare \\
        --version 0.5.1 --date 2026-12-22 --machine "Windows 11, RTX 3060 Laptop GPU" [--sitemap site/sitemap.xml]
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from benchmark import SETS  # noqa: E402

SITE = "https://alaa-eldeen-essam.github.io/hibr/"
REPO = "https://github.com/Alaa-Eldeen-Essam/hibr"

# Where each set's pages come from (the images are not redistributed; bench_fetch.py fetches the same samples).
SOURCES = {
    "hindawi": ("KITAB-Bench, Hindawi books", "https://huggingface.co/datasets/ahmedheakl/arocrbench_hindawi", "MIT"),
    "patsocr": ("KITAB-Bench, PATS-OCR", "https://huggingface.co/datasets/ahmedheakl/arocrbench_patsocr", "MIT"),
    "isippt": ("KITAB-Bench, ISI-PPT", "https://huggingface.co/datasets/ahmedheakl/arocrbench_isippt", "MIT"),
    "khatt": ("KITAB-Bench, KHATT", "https://huggingface.co/datasets/ahmedheakl/arocrbench_khatt", "MIT"),
    "funsd": ("FUNSD (Jaume et al., 2019)", "https://huggingface.co/datasets/docld/funsd-bench", "research use"),
    "iam": ("IAM handwriting lines (Marti and Bunke, 2002)", "https://huggingface.co/datasets/Teklia/IAM-line", "research use"),
    "hindi": ("OCR-Bench1000-Hindi", "https://huggingface.co/datasets/meharuhanzz/OCR-Bench1000-Hindi", "MIT"),
    "ru_printed": ("russian_ocr_small", "https://huggingface.co/datasets/Foximaz/russian_ocr_small", "CC BY 4.0"),
    "ru_hand": ("russian_ocr_small", "https://huggingface.co/datasets/Foximaz/russian_ocr_small", "CC BY 4.0"),
    "xfund_zh": ("XFUND validation (Xu et al., 2022)", "https://huggingface.co/datasets/nnul/xfund-multilingual", "research use"),
    "xfund_ja": ("XFUND validation (Xu et al., 2022)", "https://huggingface.co/datasets/nnul/xfund-multilingual", "research use"),
}
MANUAL = {"hindawi", "patsocr", "isippt", "funsd"}  # whole datasets, downloaded by hand (not by bench_fetch.py)
DERIVED_FROM = {"funsd_tilt": "funsd", "funsd_faint": "funsd", "funsd_photo": "funsd", "hindawi_tilt": "hindawi",
                "xfund_zh_tilt": "xfund_zh"}
NAMES = {"surya": "Surya", "nuqta": "Nuqta", "paddle": "PaddleOCR", "paddle:server": "PaddleOCR (server)",
         "easyocr": "EasyOCR", "tesseract": "Tesseract", "rapidocr": "RapidOCR", "doctr": "docTR", "glm-ocr": "GLM-OCR",
         "lighton-ocr": "LightOnOCR", "minicpm-ocr": "MiniCPM-OCR", "typhoon-ocr": "Typhoon OCR", "gemini": "Gemini"}
METRIC = {  # kind -> (result key, column name, lower is better, explanation)
    "ar": ("cer", "Character error rate", True, "the share of characters an engine got wrong (0 = perfect)"),
    "line": ("cer", "Character error rate", True, "the share of characters an engine got wrong (0 = perfect)"),
    "en": ("word_f1", "Word F1", False, "how many of the page's words an engine found, in any order (1 = perfect)"),
    "chars": ("char_f1", "Character F1", False, "how many of the page's characters an engine found (1 = perfect)"),
}


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", SETS[name]["what"].split(",")[0].split("(")[0].lower()).strip("-") + \
        ("" if name not in DERIVED_FROM else "-" + name.rsplit("_", 1)[1])


def rows(results: dict, name: str, clean: str | None):
    key, _, lower, _ = METRIC[SETS[name]["kind"]]
    out = []
    for k, v in results.items():
        s, _, eng = k.partition("/")
        eng, _, c = eng.partition("+")
        if s == name and (c or None) == clean and key in v:
            out.append((eng, v[key], v.get("median_s"), v.get("n")))
    return sorted(out, key=lambda r: r[1] if lower else -r[1])


def page(results: dict, name: str, a) -> str | None:
    spec = SETS[name]
    raw = rows(results, name, None)
    if not raw:
        return None
    key, col, lower, explain = METRIC[spec["kind"]]
    cleaned = {e: v for e, v, _, _ in rows(results, name, a.clean)} if a.clean else {}
    what = spec["what"]
    best = NAMES.get(raw[0][0], raw[0][0])
    engines = [NAMES.get(e, e) for e, *_ in raw]
    title = f"Best OCR for {what.split(',')[0]}: {' vs '.join(engines[:4])}{' and more' if len(engines) > 4 else ''}"
    src_set = DERIVED_FROM.get(name, name)
    src_name, src_url, src_lic = SOURCES[src_set]
    n = raw[0][3]
    fmt = (lambda v: f"{v:.3f}")
    head = f"<tr><th>Engine</th><th>{col}</th>" + (f"<th>With clean-up ({a.clean})</th>" if cleaned else "") + \
           "<th>Seconds per item</th></tr>"
    body = "".join(
        f"<tr><td>{html.escape(NAMES.get(e, e))} <code>{html.escape(e)}</code></td><td><b>{fmt(v)}</b></td>"
        + (f"<td>{fmt(cleaned[e]) if e in cleaned else '–'}</td>" if cleaned else "")
        + f"<td>{s if s is not None else '–'}</td></tr>" for e, v, s, _ in raw)
    engine_list = " ".join(e for e, *_ in raw)
    derived = (f"<p>These pages were made harder from {html.escape(SETS[src_set]['what'])} with "
               f"<code>scripts/bench_derive.py</code> (fixed seed, so the same pages every time).</p>"
               if name in DERIVED_FROM else "")
    get = (f"python scripts/bench_fetch.py --data bench" if src_set not in MANUAL
           else f"# download {src_url} into bench/{src_set} (scripts/benchmark.py says how)")
    fetch = ("python scripts/bench_derive.py --data bench\n" if name in DERIVED_FROM else "")
    desc = (f"{n} samples of {what} read by {len(raw)} OCR engines on one laptop: {best} scored best "
            f"({col.lower()} {fmt(raw[0][1])}). Hibr {a.version}, {a.date}; reproduce it with one command.")
    lang = spec["lang"]
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} | Hibr OCR</title>
<meta name="description" content="{html.escape(desc)}">
<link rel="canonical" href="{SITE}compare/{slug(name)}.html">
<link rel="icon" href="../icon.png">
<style>
  :root {{ --bg:#0a0e1f; --panel:#131a38; --line:#222c5c; --text:#e8ecff; --muted:#8f9acc; --accent:#22d3ee; }}
  body {{ margin:0; background:var(--bg); color:var(--text); font:17px/1.6 system-ui,"Segoe UI",Inter,sans-serif; }}
  main {{ max-width:880px; margin:0 auto; padding:32px 20px 64px; }}
  a {{ color:var(--accent); }} h1 {{ font-size:clamp(28px,4vw,40px); line-height:1.2; margin:8px 0 12px; }}
  .meta {{ color:var(--muted); font-size:15px; }}
  table {{ width:100%; border-collapse:collapse; margin:18px 0; background:var(--panel); border-radius:12px; overflow:hidden; }}
  th, td {{ text-align:left; padding:10px 14px; border-bottom:1px solid var(--line); }} th {{ color:var(--muted); font-weight:600; }}
  code, pre {{ font-family:ui-monospace,Consolas,monospace; font-size:14px; }}
  pre {{ background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:14px; overflow:auto; }}
</style>
</head>
<body><main>
<p class="meta"><a href="../">Hibr OCR</a> › <a href="./">Engine comparisons</a></p>
<h1>{html.escape(title)}</h1>
<p class="meta">Hibr {html.escape(a.version)} · measured {html.escape(a.date)} · {html.escape(a.machine)} · {n} samples</p>
<p><b>{html.escape(best)}</b> read {html.escape(what)} best. {col}: {explain}{' (lower is better)' if lower else ' (higher is better)'}.
Seconds per item are the median with the model already loaded.</p>
<table>{head}{body}</table>
<h2>The test pages</h2>
<p>{n} samples of <a href="{src_url}">{html.escape(src_name)}</a> ({html.escape(src_lic)}), spread evenly over the set.
The images are not copied here; the commands below fetch exactly the same ones.</p>
{derived}
<h2>Reproduce it</h2>
<pre>git clone {REPO} &amp;&amp; cd hibr
pip install -e ".[all]"
hibr pull &lt;engine&gt;                     # each engine's model first (hibr catalog lists them)
{get}
{fetch}python scripts/benchmark.py --data bench --out results.json --engines {engine_list}</pre>
<h2>Try it on your own pages</h2>
<p>Scores on public test sets are a starting point: your documents may rank the engines differently. Hibr compares
them on any page, on your computer:</p>
<pre>pip install hibr
hibr compare your-page.png -m {",".join(e for e, *_ in raw[:3])} -l {lang}</pre>
<p>Or use the <a href="../">desktop app</a>'s Compare view. Full tables for every set:
<a href="{REPO}/blob/main/docs/benchmark.md">docs/benchmark.md</a>.</p>
</main></body>
</html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--version", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--machine", required=True)
    ap.add_argument("--clean", default="basic", help="the clean-up the results were also measured with ('' for none)")
    ap.add_argument("--sitemap", type=Path)
    a = ap.parse_args()
    a.clean = a.clean or None
    results = json.loads(a.results.read_text(encoding="utf-8"))
    a.out.mkdir(parents=True, exist_ok=True)
    made = []
    for name in SETS:
        text = page(results, name, a)
        if text:
            (a.out / f"{slug(name)}.html").write_text(text, encoding="utf-8")
            made.append((name, slug(name)))
    items = "".join(f'<li><a href="{s}.html">{html.escape(SETS[n]["what"])}</a></li>' for n, s in made)
    (a.out / "index.html").write_text(f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>OCR engines compared by language and document type | Hibr OCR</title>
<meta name="description" content="Which OCR engine reads your language best: Tesseract, PaddleOCR, EasyOCR, Surya, GLM-OCR and more, scored on public test sets with Hibr {html.escape(a.version)}.">
<link rel="canonical" href="{SITE}compare/">
<style>body{{margin:0;background:#0a0e1f;color:#e8ecff;font:17px/1.6 system-ui,sans-serif}}main{{max-width:880px;margin:0 auto;padding:32px 20px}}a{{color:#22d3ee}}</style>
</head><body><main><p><a href="../">Hibr OCR</a></p><h1>OCR engines compared</h1>
<p>Hibr {html.escape(a.version)}, measured {html.escape(a.date)} on {html.escape(a.machine)}. One page per language and document type.</p>
<ul>{items}</ul></main></body></html>
""", encoding="utf-8")
    if a.sitemap:
        urls = [f"{SITE}compare/"] + [f"{SITE}compare/{s}.html" for _, s in made]
        text = a.sitemap.read_text(encoding="utf-8")
        text = re.sub(r"\s*<url><loc>[^<]*/compare/[^<]*</loc>.*?</url>", "", text)
        add = "".join(f"\n  <url><loc>{u}</loc><lastmod>{a.date}</lastmod></url>" for u in urls)
        a.sitemap.write_text(text.replace("\n</urlset>", add + "\n</urlset>"), encoding="utf-8")
    print(f"wrote {len(made)} page(s) to {a.out}")


if __name__ == "__main__":
    main()
