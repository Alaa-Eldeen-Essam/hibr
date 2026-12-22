"""Build the parts of the website that come from the README, so they never fall behind it.

Writes into site/: the questions (visible and as FAQPage data) in index.html, ocr-engines.html (every engine and the
benchmark), llms.txt and llms-full.txt (plain text for AI assistants) and sitemap.xml. The pages workflow runs it on a
fresh checkout before publishing; the results are not committed.
"""
import html
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://alaa-eldeen-essam.github.io/hibr/"
REPO = "https://github.com/Alaa-Eldeen-Essam/hibr"


def inline(text: str) -> str:
    text = html.escape(text.replace(r"\|", "|"), quote=False)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)",
                  lambda m: f'<a href="{REPO + m[2] if m[2].startswith("#") else m[2]}">{m[1]}</a>', text)


def plain(text: str) -> str:
    return re.sub(r"[`*]", "", re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text))


def section(readme: str, title: str) -> str:
    return re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", readme, re.S | re.M)[1].strip()


def table(lines: list[str]) -> str:
    rows = [[c.strip() for c in re.split(r"(?<!\\)\|", ln.strip().strip("|"))] for ln in lines]
    out = "<tr>" + "".join(f"<th>{inline(c)}</th>" for c in rows[0]) + "</tr>"
    for r in rows[2:]:
        out += "\n<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>"
    return f'<div class="tw"><table>{out}</table></div>'


def blocks(text: str) -> str:
    out = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.splitlines()
        out.append(table(lines) if lines[0].startswith("|") else f"<p>{inline(' '.join(lines))}</p>")
    return "\n".join(out)


def build(out: Path) -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    index = (ROOT / "site/index.html").read_text(encoding="utf-8")
    faq = [(q, a.strip()) for q, a in re.findall(r"^### (.+?)\n(.*?)(?=^### |\Z)", section(readme, "Questions"), re.S | re.M)]
    data = json.dumps({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": plain(" ".join(a.split()))}}
        for q, a in faq]}, ensure_ascii=False)
    shown = "\n".join(f"<h3>{inline(q)}</h3>\n{blocks(a)}" for q, a in faq)
    assert "<!-- questions -->" in index and "</head>" in index
    style = re.search(r"<style>.*?</style>", index, re.S)[0]
    index = index.replace("<!-- questions -->", shown, 1)
    index = index.replace("</head>", f'<script type="application/ld+json">{data}</script>\n</head>', 1)

    engines = section(readme, "Engines")
    rows = [ln for ln in engines.splitlines() if ln.startswith("|")]
    local = rows[:2] + [r for r in rows[2:] if "☁" not in r]
    cloud = rows[:2] + [r.replace(" ☁", "") for r in rows[2:] if "☁" in r]
    title = "OCR engines, models and cloud OCR providers compared"
    about = ("What each OCR engine is good at, its languages, licence and measured accuracy: Tesseract, PaddleOCR, EasyOCR, "
             "Surya, GLM-OCR, DeepSeek-OCR, Gemini, Mistral OCR, Google Cloud Vision and more.")
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{about}">
<link rel="canonical" href="{SITE}ocr-engines.html">
<link rel="icon" href="icon.png">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{about}">
<meta property="og:image" content="{SITE}hero.png">
<script>try {{ if (localStorage.getItem("hibr.site.theme") === "dark") document.documentElement.dataset.theme = "dark"; }} catch {{}}</script>
{style}
<style>td:nth-child(2) {{ color: inherit; font-weight: inherit; }} td:first-child code {{ white-space: nowrap; }}</style>
</head>
<body><div class="wrap">
<nav><a class="brand" href="./"><img src="icon.png" alt="">Hibr OCR</a><a href="./#start">Get started</a><a href="{REPO}">GitHub</a></nav>
<h1 style="margin-top:48px">{title}</h1>
<p class="lead" style="margin-left:0">There is no single best OCR engine: it depends on the language, the kind of page and your computer. These are the
engines <a href="./">Hibr OCR</a> runs, a free and open-source tool, so you can try several on your own page with one command.</p>
<pre><code>hibr compare page.png -m tesseract,surya,paddle -l en</code></pre>
<h2>Engines that run on your own computer, offline</h2>
{table(local)}
<h2>Cloud OCR providers</h2>
<p>These upload the page to the provider and may cost money. You use your own key.</p>
{table(cloud)}
<h2>Measured accuracy</h2>
{blocks(section(readme, "Benchmark").replace("Samples from", "Measured by the author of Hibr. Samples from", 1))}
<footer><a href="./">Hibr OCR</a> · <a href="{REPO}">Source</a> · <a href="{REPO}/blob/main/docs/benchmark.md">Full benchmark</a> · Apache-2.0</footer>
</div></body>
</html>
"""
    today = date.today().isoformat()
    lead = re.search(r"^\*\*Hibr is like Ollama.*?(?=\n\n<sub>)", readme, re.S | re.M)[0].replace("**¹", "**").replace(":¹", ":")
    llms = f"""# Hibr OCR

> Like Ollama, but for OCR: a free, open-source tool (Apache-2.0) to pull, run and compare OCR engines and models on your own computer, with optional cloud OCR providers. Desktop app, command line, REST API, Python library and MCP server for AI agents.

{lead}

Install: `pip install hibr`, or the desktop app for Windows, macOS and Linux.

## Docs

- [README]({REPO}/blob/main/README.md): install, desktop app, command line, REST API, Python, MCP server
- [OCR engines and cloud OCR providers compared]({SITE}ocr-engines.html): strengths, licences, measured accuracy
- [Benchmark]({REPO}/blob/main/docs/benchmark.md): method, sources and full tables
- [How Hibr reads a page]({REPO}/blob/main/docs/pipeline.md)
- [Everything above in one text file]({SITE}llms-full.txt)

## Links

- [Website]({SITE})
- [PyPI](https://pypi.org/project/hibr/)
- [Downloads]({REPO}/releases/latest)
- [Changelog]({REPO}/blob/main/CHANGELOG.md)

## Questions

""" + "\n\n".join(f"### {q}\n\n{a}" for q, a in faq) + "\n"
    text = re.sub(r"</?(?:p|picture|source|img|a|b|br|sub)\b[^>]*>", "", readme)
    full = "\n\n---\n\n".join([re.sub(r"\n{3,}", "\n\n", text).strip()] + [
        (ROOT / "docs" / f).read_text(encoding="utf-8").strip() for f in ("pipeline.md", "benchmark.md")]) + "\n"
    urls = "".join(f"  <url><loc>{SITE}{u}</loc><lastmod>{today}</lastmod></url>\n" for u in ("", "ocr-engines.html"))
    out.mkdir(parents=True, exist_ok=True)
    for name, content in {
        "index.html": index, "ocr-engines.html": page, "llms.txt": llms, "llms-full.txt": full,
        "sitemap.xml": '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                       + urls + "</urlset>\n"}.items():
        (out / name).write_text(content, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "site")
