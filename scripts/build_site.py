"""Build the parts of the website that come from the README, so they never fall behind it.

Writes into site/: the questions (visible and as FAQPage data) in index.html, ocr-engines.html (every engine and the
benchmark), compare-ocr-engines.html, ocr-mcp-server.html, llms.txt and llms-full.txt (plain text for AI assistants) and sitemap.xml. The pages workflow runs it on a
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


def shell(name: str, title: str, about: str, style: str, body: str) -> str:
    """A whole page around body, with the look of index.html."""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{about}">
<link rel="canonical" href="{SITE}{name}">
<link rel="icon" href="icon.png">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{about}">
<meta property="og:url" content="{SITE}{name}">
<meta property="og:image" content="{SITE}hero.png">
<script>try {{ if (localStorage.getItem("hibr.site.theme") === "dark") document.documentElement.dataset.theme = "dark"; }} catch {{}}</script>
{style}
<style>h2 {{ margin-top: 52px; }} td:nth-child(2) {{ color: inherit; font-weight: inherit; }} td:first-child code {{ white-space: nowrap; }}</style>
</head>
<body><div class="wrap">
<nav><a class="brand" href="./"><img src="icon.png" alt="">Hibr OCR</a><a href="compare-ocr-engines.html">Compare OCR</a><a href="ocr-engines.html">Engines</a><a href="ocr-mcp-server.html">MCP server</a><a href="{REPO}">GitHub</a></nav>
{body}
<footer><a href="./">Hibr OCR</a> · <a href="{REPO}">Source</a> · <a href="{REPO}/blob/main/docs/benchmark.md">Full benchmark</a> · MITNC-1.1 licence</footer>
</div></body>
</html>
"""


def best_local(benchmark: str) -> str:
    """The two best engines that run on your own computer for each test set, from the README's benchmark tables."""
    out = ["| Your page | Best local engine | Second |", "|---|---|---|"]
    for kind, part in re.findall(r"\*\*(Printed documents|Handwriting)\*\*\n\n((?:\|.*\n?)+)", benchmark):
        rows = [[c.strip() for c in ln.strip("|").split("|")] for ln in part.strip().splitlines()]
        for col, head in enumerate(rows[0][1:], 1):
            name, unit = re.match(r"(.+?)(?: ²)? \((.+)\)", head).groups()
            got = sorted(((float(r[col].strip("*")), r[0]) for r in rows[2:] if r[col] != "–" and r[0] != "`gemini`"),
                         reverse="F1" in unit)
            out.append(f"| {name}{', handwritten' if kind == 'Handwriting' else ''} | "
                       + " | ".join(f"{e} ({unit} {v:.3f})" for v, e in got[:2]) + " |")
    return table(out)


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
    page = shell("ocr-engines.html", title, about, style, f"""<h1 style="margin-top:48px">{title}</h1>
<p class="lead" style="margin-left:0">There is no single best OCR engine: it depends on the language, the kind of page and your computer. These are the
engines <a href="./">Hibr OCR</a> runs, a free tool with public source code, so you can try several on your own page with one command.</p>
<pre><code>hibr compare page.png -m tesseract,surya,paddle -l en</code></pre>
<h2>Engines that run on your own computer, offline</h2>
{table(local)}
<h2>Cloud OCR providers</h2>
<p>These upload the page to the provider and may cost money. You use your own key.</p>
{table(cloud)}
<h2>Measured accuracy</h2>
{blocks(section(readme, "Benchmark").replace("Samples from", "Measured by the author of Hibr. Samples from", 1))}
<p>Next: <a href="compare-ocr-engines.html">compare them on your own page</a>.</p>""")
    bench = section(readme, "Benchmark")
    title = "Compare OCR engines on your own computer"
    about = ("Run Tesseract, PaddleOCR, Surya, EasyOCR, GLM-OCR and more on the same page, side by side, offline and free. "
             "See which OCR engine reads your documents best, with measured accuracy to start from.")
    compare = shell("compare-ocr-engines.html", title, about, style, f"""<h1 style="margin-top:48px">{title}</h1>
<p class="lead" style="margin-left:0">Published scores tell you how an engine did on someone else's pages. <a href="./">Hibr OCR</a> is a
free tool that runs several engines on yours and puts the results next to each other.</p>
<img class="hero shot" src="compare.png" width="1440" height="860" alt="Two OCR engines reading the same German letter, side by side, with their speed">
<p class="cap">The Compare page in the desktop app for Windows, macOS and Linux.</p>
<h2 style="margin-top:0">Compare three engines</h2>
<pre><code>pip install "hibr[paddle,easyocr]"
hibr pull paddle:en &amp;&amp; hibr pull easyocr:en      # each shows its size before it downloads
hibr pull llama.cpp &amp;&amp; hibr pull glm-ocr
hibr compare page.png -m paddle,easyocr,glm-ocr -l en</code></pre>
<p>You get each engine's text and how many seconds it took. Change <code>-l en</code> to your language: <code>fr</code>, <code>ja</code>,
<code>hi</code>, <code>ru</code>, or several, such as <code>de,en</code>. In the desktop app, open Compare, drop a page and pick the engines.</p>
<h2>Compare only the values that matter</h2>
<p>For invoices and forms, the total matters more than the commas. Name the values, and the ones the engines disagree on come first:</p>
<pre><code>hibr compare invoice.pdf -m glm-ocr,paddle --fields "invoice number,date,total"</code></pre>
<h2>Which engines to try first</h2>
<p>The two best engines that run on your own computer, for each kind of page in the Hibr benchmark. CER is the share of wrong characters, so
lower is better; for F1, higher is better.</p>
{best_local(bench)}
<p class="note">Measured by the author of Hibr on samples from public test sets, on one laptop. Not every engine was run on every set, and the
Russian printed set is a deliberately hard one. <a href="ocr-engines.html">All results, with licences and languages</a> ·
<a href="{REPO}/blob/main/docs/benchmark.md">Method and sources</a></p>
<h2>How to judge the results</h2>
<div class="grid">
  <div class="card"><h3>Use your worst page</h3><p>A clean print is easy for every engine. A faint, tilted or handwritten page shows the difference.</p></div>
  <div class="card"><h3>Check numbers first</h3><p>A wrong digit looks as sure as a right one. When two engines give different numbers, look at the page.</p></div>
  <div class="card"><h3>Weigh the speed</h3><p>Vision models read hard pages better, but are slow without a graphics card. Classic engines run on any computer.</p></div>
  <div class="card"><h3>Read the licence</h3><p>Some engines limit commercial use. Hibr shows each licence before you download.</p></div>
</div>
<p>Pages stay on your computer, unless you add a cloud engine such as Gemini or Mistral OCR to the comparison with your own key.</p>
<p><a class="btn primary" href="{REPO}/releases/latest">Download the desktop app</a> <a class="btn" href="{REPO}">View on GitHub</a></p>""")

    tools = [ln for ln in section(readme, "MCP server (AI assistants and agents)").splitlines() if ln.startswith("|")]
    title = "OCR MCP server for AI agents: local and offline"
    about = ("Give Claude, Cursor, VS Code or any MCP client OCR that runs on your own computer: read scans, photos and PDFs, "
             "find text with its place on the page, and extract fields. Free, no API key.")
    config = html.escape(json.dumps({"mcpServers": {"hibr": {"command": "hibr", "args": ["mcp"]}}}, indent=2), quote=False)
    vscode = html.escape(json.dumps({"mcpServers": {"hibr": {"type": "stdio", "command": "hibr", "args": ["mcp"], "tools": ["*"]}}}), quote=False)
    mcp = shell("ocr-mcp-server.html", title, about, style, f"""<h1 style="margin-top:48px">{title}</h1>
<p class="lead" style="margin-left:0"><a href="./">Hibr OCR</a> lets your AI assistant read scanned documents, photos and PDFs with an OCR engine on
your own computer. It's free, its source code is public, and it needs no API key.</p>
<h2>1. Install Hibr and one engine</h2>
<pre><code>pip install "hibr[mcp]"         # Python 3.11 or newer
hibr pull llama.cpp
hibr pull glm-ocr               # about 1.4 GB: reads documents and extracts fields</code></pre>
<p>Any other engine works for reading too: <code>hibr catalog</code> lists them with their sizes and languages.</p>
<h2>2. Add it to your assistant</h2>
<h3>Claude Code</h3>
<pre><code>claude mcp add hibr -- hibr mcp</code></pre>
<h3>Claude Desktop</h3>
<p>Settings → Developer → Edit Config, add this, then restart the app:</p>
<pre><code>{config}</code></pre>
<h3>Cursor</h3>
<p>Put the same JSON in <code>.cursor/mcp.json</code> in your project.</p>
<h3>VS Code with Copilot</h3>
<p>Put this in <code>.mcp.json</code> in your workspace folder:</p>
<pre><code>{vscode}</code></pre>
<h3>Other MCP clients</h3>
<p>Add a local (stdio) server with the command <code>hibr</code> and the argument <code>mcp</code>.</p>
<h2>3. Ask</h2>
<p>Give the full path of the file, for example: <i>"Read C:/scans/lease.pdf and tell me the notice period. Which page is it on?"</i></p>
<h2>What the agent can do</h2>
{table(tools)}
<h2>Privacy and limits</h2>
<ul>
<li>Hibr reads the page on your computer. The text it finds goes to your assistant, so if the assistant runs in the cloud, that text does too.</li>
<li>Cloud OCR engines are hidden from the agent unless you start the server with <code>hibr mcp --allow-cloud</code>.</li>
<li><code>hibr mcp --root D:/scans</code> lets the agent read files in that folder only.</li>
<li>The tools only read: they can't change or delete your documents.</li>
<li>OCR makes mistakes. The agent gets the place of each line, so ask it where a value came from and check the ones that matter.</li>
</ul>
<p><a class="btn primary" href="{REPO}#mcp-server-ai-assistants-and-agents">Read the documentation</a> <a class="btn" href="compare-ocr-engines.html">Compare OCR engines</a></p>""")
    today = date.today().isoformat()
    lead = re.search(r"^\*\*Hibr is like Ollama.*?(?=\n\n<sub>)", readme, re.S | re.M)[0].replace("**¹", "**").replace(":¹", ":")
    llms = f"""# Hibr OCR

> Like Ollama, but for OCR: a free, source-available tool (MITNC-1.1 licence) to pull, run and compare OCR engines and models on your own computer, with optional cloud OCR providers. Desktop app, command line, REST API, Python library and MCP server for AI agents.

{lead}

Install: `pip install hibr`, or the desktop app for Windows, macOS and Linux.

## Docs

- [README]({REPO}/blob/main/README.md): install, desktop app, command line, REST API, Python, MCP server
- [OCR engines and cloud OCR providers compared]({SITE}ocr-engines.html): strengths, licences, measured accuracy
- [Compare OCR engines on your own computer]({SITE}compare-ocr-engines.html): how to run several on one page, and which to try first
- [OCR MCP server for AI agents]({SITE}ocr-mcp-server.html): setup for Claude, Cursor, VS Code and other MCP clients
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
    urls = "".join(f"  <url><loc>{SITE}{u}</loc><lastmod>{today}</lastmod></url>\n" 
                   for u in ("", "ocr-engines.html", "compare-ocr-engines.html", "ocr-mcp-server.html"))
    out.mkdir(parents=True, exist_ok=True)
    for name, content in {
        "index.html": index, "ocr-engines.html": page, "compare-ocr-engines.html": compare,
        "ocr-mcp-server.html": mcp, "llms.txt": llms, "llms-full.txt": full,
        "sitemap.xml": '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                       + urls + "</urlset>\n"}.items():
        (out / name).write_text(content, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "site")
