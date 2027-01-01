<p align="center">
  <img src="https://raw.githubusercontent.com/Alaa-Eldeen-Essam/hibr/main/assets/logo/hibr-wordmark.svg" alt="Hibr OCR" width="420">
</p>

<h1 align="center">Hibr OCR: like Ollama, but for OCR</h1>

<p align="center">Pull, run and compare OCR models locally, in every language.</p>

<p align="center">
  <a href="https://alaa-eldeen-essam.github.io/hibr/"><img src="https://img.shields.io/badge/website-hibr%20OCR-22d3ee" alt="Website"></a>
  <a href="https://pypi.org/project/hibr/"><img src="https://img.shields.io/pypi/v/hibr?label=PyPI" alt="PyPI version"></a>
  <a href="https://github.com/Alaa-Eldeen-Essam/hibr/releases/latest"><img src="https://img.shields.io/github/v/release/Alaa-Eldeen-Essam/hibr?label=desktop%20app" alt="Desktop app release"></a>
  <a href="https://github.com/Alaa-Eldeen-Essam/hibr/actions/workflows/tests.yml"><img src="https://github.com/Alaa-Eldeen-Essam/hibr/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/LICENSE"><img src="https://img.shields.io/badge/licence-MITNC--1.1-blue" alt="MITNC-1.1 licence"></a>
  <a href="https://glama.ai/mcp/servers/Alaa-Eldeen-Essam/hibr"><img src="https://glama.ai/mcp/servers/Alaa-Eldeen-Essam/hibr/badges/score.svg" alt="Hibr OCR MCP server on Glama"></a>
  <a href="https://mcpservers.org/servers/alaa-eldeen-essam/hibr"><img src="https://mcpservers.org/badge.svg" alt="Listed on mcpservers.org"></a>
  <a href="https://www.tensorblock.co/mcp/servers/github-alaa-eldeen-essam-hibr-7b84deb5"><img src="https://mcp-index.tensorblock.co/v1/servers/github-alaa-eldeen-essam-hibr-7b84deb5/badge.svg" alt="Indexed on TensorBlock MCP Index"></a>
  <a href="https://mcprush.com/to/hibr-ocr-mcp?ref=badge"><img src="https://mcprush.com/badge/hibr-ocr-mcp/compact.svg" alt="Hibr OCR MCP server on mcprush"></a>
</p>

<p align="center"><img src="https://raw.githubusercontent.com/Alaa-Eldeen-Essam/hibr/main/docs/hibr.gif" alt="Photo in, text out: a paragraph on a handwritten page from Alexander Graham Bell's 1876 lab notebook is turned line by line into typed text next to it, then copied. Read offline by Hibr OCR" width="900"></p>

<p align="center"><a href="https://youtu.be/veR9GGnq6QQ"><b>▶ Watch the 6-minute walkthrough</b></a>: install, read, fix, get named fields, compare and watch a folder. Or see it <a href="https://youtu.be/jcxuG_A5rEQ">in 60 seconds</a>, or <a href="https://youtu.be/gj1c6k-yCoA">in Egyptian Arabic (بالمصري)</a>.</p>

**Hibr is like Ollama, but for OCR**:¹ pull an OCR model, run it on your own computer, offline, and compare it with
others. One interface for 25+ OCR engines and models: 17 local (Tesseract, PaddleOCR, EasyOCR, RapidOCR, docTR, Surya,
GLM-OCR, DeepSeek-OCR, dots.ocr, LightOnOCR, MiniCPM-OCR, Qianfan-OCR, Typhoon OCR, Nuqta, any GGUF vision model
from Hugging Face) and 8 cloud (Gemini, Claude, OpenAI, Mistral OCR, OpenRouter, Groq, Google Cloud Vision,
OCR.space), through the same command line, REST API, Python library and desktop app.

- **Local and private:** models download once, with every file and its size shown first; pages never leave your
  computer unless you pick a cloud engine.
- **Every language:** 100+ languages across Latin, Arabic, Cyrillic, Devanagari, Chinese, Japanese, Korean, Thai and
  more; `auto` picks the best installed engine for yours and says why.
- **Real documents:** line boxes, tables, reading order, and searchable PDFs; fix lines and re-read an area with
  another engine in the app.
- **Compare engines** on the same page, side by side, with their speed; benchmarks in seven scripts.

<sub>¹ Hibr is an independent project and is not affiliated with or endorsed by Ollama.</sub>

### How Hibr compares

| | Hibr | Ollama (vision models) | One OCR library (Tesseract, PaddleOCR, …) | Cloud OCR APIs |
|---|---|---|---|---|
| Pull models on demand, size shown first | ✅ | ✅ | by hand | – |
| Classic OCR engines and OCR vision models | ✅ 17 local + 8 cloud | general vision models | one engine | one provider |
| Line boxes, tables, searchable PDF | ✅ | text only | usually boxes | varies |
| Compare engines side by side, whole pages or named fields | ✅ | – | – | – |
| Works offline | ✅ | ✅ | ✅ | – |
| Desktop app to read, fix and save documents | ✅ | chat app | – | web console |

Hibr also works *with* Ollama: point the `server` engine at Ollama (or LM Studio, vLLM) and its vision models
appear as OCR engines.

## Install

**Desktop app:** download it from [Releases](https://github.com/Alaa-Eldeen-Essam/hibr/releases/latest); it needs nothing else (see [Desktop app](#desktop-app)).

**Command line, API and Python library:** you need Python 3.10 or newer.

**1. Install Hibr.** The words in brackets are optional parts ("extras"); list the ones you want, separated by commas.

```bash
pip install hibr                          # just Hibr: the CLI and Python library, no engine packages
pip install "hibr[server,pdf]"            # the same, plus what the desktop app needs and PDF export
pip install "hibr[rapidocr,server,pdf]"   # or add one engine
pip install "hibr[all,server,pdf]"        # everything: every local engine, the desktop app's backend, PDF export
```

Plain `hibr` already reads with the models that run on llama.cpp (after `hibr pull llama.cpp` and a model):
`lighton-ocr` (English and other European languages, Chinese, Japanese), `glm-ocr` (Chinese, English, French,
Spanish, Russian, German, Japanese, Korean), `typhoon-ocr` (Thai), `nuqta` (Arabic) and any `hf:` model; also the
cloud engines (with your key) and your own model server. Add an engine's extra later whenever you want it.

| Extra | What it adds |
|---|---|
| `server` | The local API (`hibr serve`). **Needed for the desktop app.** |
| `pdf` | Save results as a searchable PDF. |
| `mcp` | The MCP server (`hibr mcp`) for AI assistants and agents. Needs Python 3.11 or newer. |
| `surya`, `paddle`, `easyocr`, `rapidocr`, `doctr` | That engine's Python library. `paddle`, `easyocr`, `doctr` and `surya` bring PyTorch or PaddlePaddle, which are large downloads. |
| `tesseract` | The Python link to Tesseract. Tesseract itself is a separate program: [Windows installer](https://github.com/UB-Mannheim/tesseract/wiki), `brew install tesseract`, or `sudo apt install tesseract-ocr`. |
| `claude` | The Anthropic library for the `claude` cloud engine (the other cloud engines need no extra). |
| `all` | All of the engines above, plus `claude`. It does not include `server` or `pdf`. |

The llama.cpp models need no extra: Hibr downloads llama.cpp itself with `hibr pull llama.cpp`.

**2. Download models.** Nothing downloads until you ask; Hibr shows every file and its size first.

```bash
hibr catalog                          # what can be pulled
hibr pull llama.cpp && hibr pull lighton-ocr  # e.g. a model for English and other European languages
hibr pull paddle:hi                   # engines with one model per language take the language after ':'
```

**3. Read a document.**

```bash
hibr run scan.pdf -l fr,en            # the languages in the document; Hibr picks the engine
```

**Not a programmer?** Get the desktop app for Windows, macOS or Linux from the
[Releases](https://github.com/Alaa-Eldeen-Essam/hibr/releases/latest) page instead: one download, no Python needed;
see [Desktop app](#desktop-app) below. On Windows, the installer isn't signed yet: when Windows warns you, click
**More info → Run anyway**.

## Desktop app

<p align="center"><img src="https://raw.githubusercontent.com/Alaa-Eldeen-Essam/hibr/main/docs/screenshots/hero.png" alt="Hibr OCR reading a Japanese invoice, a Hindi rent receipt and an English invoice, with a box around every line it found" width="900"></p>

Drop a scan, photo or PDF; Hibr draws what it found on the page and lists the text next to it. Tables become real
tables, and right-to-left lines stay right to left.

- **Read:** hover a line to see its box. The footer says which engine `auto` chose and why, and how many lines have
  low confidence; click that count to jump to each one.
- **Long PDFs:** move through the pages with the arrows or type a page number. Hibr reads page by page, shows each one as it is
  ready, and *Stop* keeps what is done. To read only some pages, type them at the top, such as `1-3,5`.
- **Updates:** when a new version is out, the sidebar says so and links to its release page. What each version added is in the
  [CHANGELOG](https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/CHANGELOG.md).
- **Cloud models:** under each cloud key in Settings, pick the model that provider uses: suggestions come from the
  provider's own model list (only the models that read images, where the list says so), or type any name. The
  choice also applies in the CLI (`hibr cloud use <provider> <model>`) and the API.
- **Prompt:** models that read with a prompt (the local vision-language models and the cloud chat engines) show a
  Prompt button: see the default, edit it, save your own, or go back to the default. Saved prompts also apply in the
  CLI and the API. With a cloud engine you keep the line boxes: Hibr adds the part that asks for them to your prompt.
- **Engine packs:** the desktop app comes without OCR engines. Pulling a model also installs the program that runs
  it (its engine pack: Paddle, EasyOCR, RapidOCR, docTR, Surya, Tesseract's Python link, Claude), with both sizes
  shown first; Models → Engine packs installs one on its own. **Each pack gets its own Python environment**
  (`HIBR_HOME/packs/<pack>`) and runs in its own worker process, so installing one engine can never break another
  over shared libraries (PyTorch, NumPy, …). Packs live in the models folder, so app updates keep them. With a pip
  install of Hibr the app shows the `pip install` command instead of changing your Python.
- **Hugging Face models:** Models → *From Hugging Face*: paste `org/repo` or a huggingface.co link
  of a GGUF vision model, see its files and size, and pull it. It then shows in every engine menu.
- **First launch:** a short setup asks which languages your documents are in, says what GPU it found, and lists
  the engines that read those languages, ranked, with download size, hardware and licence. Tick one or more and
  download, or add a cloud key instead, or skip. Run it again from Settings.
- **First scan:** if no installed engine reads your languages, Hibr shows the model it recommends for them, why, each
  download and its size, the hardware it wants and anything else it needs, and downloads only when you click.
- **Fix the text:** double-click a line (or ✎) to edit it, or drag a box over the page (or ↻ on a line) to read that
  area again with another engine, correct the result, and replace the old lines. When the engine gives no line
  positions, a *Replaces* menu shows which line will be replaced (the closest one is picked for you).
- **Corrections as training data** (off until you switch it on in Settings → General): each line you fix is kept as a small
  picture with its right text, on your computer only. *Export* gives a zip that Hugging Face datasets and PaddleOCR's
  recognition training read, to fine-tune an engine on your own documents.
- **Fields:** name what you want (an invoice number, a date, a total) and get each value, with a click showing where it
  is on the page. Copy or save them as JSON.
- **Options:** *Clean up* straightens a crooked scan and darkens a faint one before reading, and shows you the cleaned page.
  Number clean-up and page layout are under the same button.
- **Save** as text, Markdown, JSON with boxes, hOCR, ALTO, PAGE XML, or a **searchable PDF**; your edits are kept in
  every format.
- **Compare** several engines on the same page, side by side. *Another file* swaps the page and keeps your engines; in a PDF, pick which
  page they read. Choose *Named fields* to ask them all for the same values (a number, a date, a total) and see where they
  disagree first.
- **Batch:** add many files, pick an engine and a folder, and each result is saved as its own file, with a progress bar. Or **watch a folder**:
  scans that arrive in it are read on their own while Hibr is open.
- **Usage:** pages for each hour, day or month, how fast each engine is on your computer, what the cache saved you, and what
  cloud reads cost (an estimate). Pick today, the last 7 or 30 days, a month, all time, or your own dates and times. A monthly
  limit stops cloud reads. Counted on your computer only, without file names or text.
- **Models**, in four sections: *Get models* (search by name or language), *From Hugging Face*, *Installed* and *Engine
  packs*. Each card shows the languages a model reads, whether it returns boxes or plain text, what hardware it
  wants and its licence. Models with one pack per language (Paddle, EasyOCR, Tesseract) have a searchable language
  list. See the download plan, pull and delete models. **Read** warns when the chosen engine can't read a chosen
  language.
- **Settings**, in four sections: *General* (light, dark or your computer's theme, models folder, result cache, engine
  path), *Cloud engines* (keys and models), *Your model server*, and *About and updates* (with links to this guide and the
  local API docs). Cloud engines ask before the first page leaves your computer.
- **Your model server** (Ollama, LM Studio, vLLM): enter its address, test it, and its models appear in every engine menu
  as `server:<model>`. With Ollama, Settings marks which models can read images and downloads a vision model for you
  (with progress and a Stop button); the menus pick up new models when you come back to the window.
- **Add-ons:** a page that an installed [add-on](#add-ons) brings appears in the sidebar.

<p align="center"><img src="https://raw.githubusercontent.com/Alaa-Eldeen-Essam/hibr/main/docs/screenshots/fields.png" alt="The Fields tab: invoice number, date, customer, tax and total picked out of an invoice, with the total highlighted on the page" width="820"></p>

| Compare engines on the same page | Pull and manage models |
|---|---|
| ![Compare](https://raw.githubusercontent.com/Alaa-Eldeen-Essam/hibr/main/docs/screenshots/compare.png) | ![Models](https://raw.githubusercontent.com/Alaa-Eldeen-Essam/hibr/main/docs/screenshots/models.png) |
| **See what you read, how fast, and what it cost** (sample numbers) | **Light or dark, like your computer** |
| ![Usage](https://raw.githubusercontent.com/Alaa-Eldeen-Essam/hibr/main/docs/screenshots/usage.png) | ![Read, light theme](https://raw.githubusercontent.com/Alaa-Eldeen-Essam/hibr/main/docs/screenshots/read-light.png) |

The app is a small native window (Tauri; the Windows installer is about 37 MB, including its own Python). It starts the Hibr engine
(`hibr serve`) in the background and stops it when you close the window.

**Install:** download the app for your system from
[Releases](https://github.com/Alaa-Eldeen-Essam/hibr/releases/latest). It brings its own Python with Hibr, so
nothing else is needed; a short setup on first launch helps you get the engines for your languages.

| System | File |
|---|---|
| Windows | `Hibr_<version>_x64-setup.exe` (or `.msi`) |
| macOS (Apple silicon) | `Hibr_<version>_aarch64.dmg` (Intel Macs: `pip install hibr`) |
| Linux (64-bit Intel/AMD) | `.AppImage` (also in the [AppImage catalogue](https://appimage.github.io/Hibr/)), `.deb` or `.rpm`, for Ubuntu 22.04, Debian 12, Fedora 36 or newer (any system with glibc 2.35 or later) |

> [!WARNING]
> **Windows shows a blue "Windows protected your PC" screen when you run the installer.** This is expected: Hibr
> has no code-signing certificate yet, so Windows doesn't recognise the publisher. To install:
>
> 1. Click **More info**.
> 2. Click **Run anyway**.
>
> To check that the file is the real one first, see *Verify a download* below
> ([code signing policy](https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/docs/code-signing.md)).

On macOS (also unsigned), open the app once with right-click → *Open*; if macOS says the app is damaged, run
`xattr -cr /Applications/Hibr.app`.

**Verify a download:** each release has a `SHA256SUMS.txt`, and GitHub can confirm a file was built by this
repository's workflow: `gh attestation verify <file> -R Alaa-Eldeen-Essam/hibr`.

The app runs the Hibr inside it. To use a Hibr you installed with pip instead (for example with all engines), enter
its `hibr` command in Settings → Where Hibr runs.

Build it from source:

```bash
pip install -e ".[all,server,pdf]"     # the engine
cd desktop && npm install && npx tauri build
```

Screenshots are taken from the real app with `scripts/take_screenshots.ps1` on the bundled sample invoice
(`desktop/public/sample-invoice.png`, invented company and numbers).

## Command line

```bash
hibr catalog                          # what you can pull
hibr pull glm-ocr                     # shows every file and its size, then asks
hibr languages paddle                 # the languages one engine reads, by name, with their codes
hibr pull tesseract:de+fr             # one pack per language for paddle, easyocr and tesseract
hibr list                             # installed models
hibr run invoice.pdf -l de,en         # best installed engine for the languages (and says why it chose it)
hibr run scan.png -m surya -f md      # pick the engine and the output format
hibr run photo.jpg --clean basic      # straighten a crooked scan and lift a faint one before reading
hibr run book.pdf -f alto -o book.xml # also -f hocr (OCRmyPDF) and -f page (PAGE XML, one file per page)
hibr fields invoice.pdf "invoice number" date total   # named fields as JSON; --full adds page, box and a check
hibr batch ./scans -r -f md           # every image and PDF in a folder; skips files already done
hibr watch ./inbox -l fr,en            # read every image and PDF that arrives in a folder, until Ctrl+C
hibr run scan.png -m gemini -f json --raw   # a cloud engine; --raw keeps the provider's own response
hibr compare scan.png -m surya,glm-ocr,paddle -l ja   # also: -l ar,en, -l hi, -l ru ...
hibr compare invoice.pdf -m glm-ocr,paddle --fields "invoice number,total"   # the same fields, disagreements first
hibr corrections on                   # keep the lines you fix in the app as training data; then: export lines.zip, clear, off
hibr engines                          # every engine: ready, or what it still needs, and its licence
hibr key set gemini                   # a cloud key, typed without echo (also: hibr key list, hibr key rm)
hibr server url http://localhost:1234/v1   # your own model server (LM Studio here; Ollama is the default)
hibr server models                    # its models (Ollama: which read images); then -m server:<model>
hibr server pull glm-ocr:q8_0         # download a vision model into your Ollama
hibr serve                            # the REST API below
hibr mcp                              # the MCP server for AI assistants and agents (see below)
hibr rm glm-ocr
hibr cache                            # pages read again come back at once; hibr cache clear empties it
hibr usage                            # this month: pages and speed per engine, cache hits, cloud cost, what stands out
hibr usage --from 2026-12-22T09:00 --to 2026-12-22T17:30   # or any range, by date or down to the minute
hibr cloud limit 5                    # stop cloud reads at about $5 a month ('off' removes it)
hibr cloud models openrouter          # a cloud provider's models (from its own list); * marks the one in use
hibr cloud use openrouter x-ai/grok-4.7   # use it from now on (also in the app); 'default' goes back
hibr prompt deepseek-ocr               # the prompt a model reads with; hibr prompt <engine> "…" saves your own,
                                      #   --reset goes back to the default; hibr run … --prompt "…" for one run
hibr -h                               # help; every command has -h too (hibr run -h)
```

Hibr never downloads a model silently. `hibr pull` lists the files, sizes and sources first, verifies each file
after download, and reuses copies that already exist on disk (for example an existing Hugging Face or PaddleX
cache) instead of downloading them again.

**First run:** when `hibr run` (or `hibr batch`) finds no installed engine for your languages, it names the
recommended model, why, its download size and what else it needs, and asks before downloading; then it reads the
file. Without a terminal to ask in, it prints the `hibr pull` commands instead.

## MCP server (AI assistants and agents)

<!-- mcp-name: io.github.Alaa-Eldeen-Essam/hibr -->

`hibr mcp` lets an AI assistant or agent (Claude Desktop, Claude Code, Cursor, VS Code and any other MCP client) read
documents on your computer through Hibr. Install it with `pip install "hibr[mcp]"`, then add it to your client's MCP
settings:

```json
{ "mcpServers": { "hibr": { "command": "hibr", "args": ["mcp"] } } }
```

| Tool | What the agent gets |
|---|---|
| `read_document` | The text of an image or PDF, and every line with its pixel box on its page (and which engine `auto` chose, and why) |
| `find_text` | Every line that contains a word, phrase or number, with its page and box: the agent can show you where it found it |
| `extract_fields` | The fields it names (an invoice number, a date, a total), each with its page and box, and whether an OCR read found the same text |
| `list_engines` | Every OCR engine: whether it can read now, what is missing if not (such as the `hibr pull` command), and its languages |

Pages stay on your computer: cloud engines are hidden from the agent unless you start it with `hibr mcp --allow-cloud`.
`--root <folder>` (repeatable) limits which files it may read. Engines stay loaded between calls.

Setup for each client, step by step: [https://alaa-eldeen-essam.github.io/hibr/ocr-mcp-server.html](https://alaa-eldeen-essam.github.io/hibr/ocr-mcp-server.html). With [uv](https://docs.astral.sh/uv/) you
can start it without installing: `uvx --from "hibr[mcp]" hibr mcp`.

Hibr's MCP server is also [listed on Glama](https://glama.ai/mcp/servers/Alaa-Eldeen-Essam/hibr), where you can browse its tools, check its quality score and try the server
online with the [MCP Inspector](https://glama.ai/mcp/inspector). To read your own documents, run it on your computer.

## Cloud costs

Every cloud read is counted with the tokens the provider reports and its published price (Gemini, OpenAI, Claude, Mistral,
Groq, Google Cloud Vision; checked 22 December 2026). OpenRouter reports the exact cost. For a model Hibr has no price for,
give yours: `hibr cloud price <provider>:<model> --input <usd> --output <usd>` (per million tokens) or `--page <usd>`.

With a limit set (`hibr cloud limit 5`, or the app's Usage page), Hibr checks the month's total before each page and stops
cloud reads once it is reached, so a page may go slightly over. A model without a known price is refused until you give
one. These are estimates: free tiers and discounts can make your real bill lower, and reads made outside Hibr are not
counted, so set a budget at the provider too if it matters.

## REST API

```bash
hibr serve                              # http://127.0.0.1:8765  ·  interactive docs at /docs
curl -F file=@invoice.pdf -F engine=surya -F langs=fr,en http://127.0.0.1:8765/api/ocr
curl -F file=@scan.pdf -F langs=ja -F format=pdf http://127.0.0.1:8765/api/ocr -o scan.ocr.pdf
```

| Endpoint | What it does |
|---|---|
| `POST /api/ocr` | OCR an image or PDF → JSON (text, Markdown, lines with boxes), `text`, `md`, or a **searchable PDF**. `pages=1,3-5` reads only those pages (counted from 1; `index` in the answer is the page's place in the document, from 0). `region=x1,y1,x2,y2` with `pages=N` re-reads one area; `raw=true` adds each cloud provider's own response; `clean=basic` straightens and lifts faint pages first; `cache=false` reads again; `format=hocr`, `alto` or `page` (one page) for the standard OCR formats |
| `POST /api/fields` | Named fields as JSON: `fields=["date","total"]` → each value with its page, box and whether it was found on the page. `list=<name>` uses a field list from an [add-on](#add-ons) |
| `POST /api/pdf` · `POST /api/export` | A searchable PDF, or hOCR, ALTO or PAGE XML, from a result you already have (for example after editing), without reading again |
| `POST /api/compare` | Several engines on the same file |
| `POST /api/fields/compare` | The same `fields` from several `engines`, disagreements first: each row has a `verdict` (`number`, `missing`, `text` or `same`) and every engine's value with its page and box |
| `GET`/`PUT`/`POST`/`DELETE /api/corrections` · `GET /api/corrections/export` | Corrected lines kept as training data: how many, `{"enabled": true}`, add one (`file`, `page`, `box`, `text`), delete them all; the zip with images, `metadata.jsonl` and `rec_gt.txt` |
| `GET /api/usage` · `PUT /api/usage/limit` · `PUT /api/usage/price` | Pages, tokens and estimated cloud cost per engine for a month (`?month=2026-12`) or any range (`?start=2026-12-22T09:00&end=2026-12-22T17:30`); the monthly limit in USD; your own price for a model |
| `POST /api/watch` · `GET` · `DELETE` | Watch a folder: `{"folder": "...", "engine": "auto", "langs": "en", "format": "md"}`; the last files read; stop. Only from the computer Hibr runs on |
| `GET /api/addons` | Installed add-ons, with their pages, clean-ups and field lists |
| `GET /api/cache` · `DELETE /api/cache` | The result cache: pages and size; empty it. `POST /api/ocr` takes `cache=false` to read again |
| `GET /api/server` · `PUT /api/server` | Your own model server for the `server` engine: its address, whether it answers, its models |
| `POST /api/server/pull` · `GET /api/server/suggestions` | Download a vision model into your Ollama (streams progress, one JSON object per line); OCR models to suggest |
| `GET /api/models` · `GET /api/catalog` · `GET /api/engines` | What is installed and what can be pulled |
| `GET`/`PUT /api/cloud-models?provider=…` | A cloud provider's models (its own list) and the one in use; `PUT {"model": "…"}` chooses one, `null` resets |
| `GET`/`PUT /api/prompts?engine=…` | The prompt an engine reads with (default, saved); `PUT {"prompt": "…"}` saves your own, `null` resets. `/api/ocr` also takes `prompt` for one request |
| `GET /api/packs` · `GET /api/packs/plan?pack=…` · `POST /api/packs/install` | Engine packs: what is installed, what a pack downloads (sizes from pip), and installing one into its own environment (desktop app only; streams pip's progress; no restart needed) |
| `GET`/`PUT /api/update` | Is a newer release out (asks GitHub at most once a day); `PUT {"enabled": false}` switches the check off |
| `GET /api/setup?langs=de,en` | The first-launch list: the GPU found and every local engine for these languages, ranked, with download sizes |
| `GET /api/recommend?langs=hi` | What to download when no engine reads these languages (`/api/ocr` answers 424 with `no_engine`) |
| `GET /api/pull/plan?name=…` · `POST /api/pull` | See the download plan, then pull with streamed progress |
| `DELETE /api/models/{name}` | Delete a model |

Searchable PDFs keep the page image and add an invisible text layer on the OCR boxes. Right-to-left and mixed text
(for example Arabic with English) copies and searches in the right order in Chrome, Edge and other pdfium-based viewers (tested in
`tests/test_pdf.py`); other PDF readers can order right-to-left text differently, so when you need the exact text in
code, use the JSON or text output.

Engines stay loaded between requests: in a local test, Surya took 11.5 s on the first request and 0.65 s on the
second. Models that run on llama.cpp (such as `glm-ocr` and `lighton-ocr`) leave the memory after 10 minutes without work, or sooner when
another model needs the room; `HIBR_KEEP_ALIVE` sets the minutes (0 keeps them loaded). The API listens on 127.0.0.1 by default and has no
authentication. There it answers only requests addressed to this computer; behind a proxy with its own name, list that name in
`HIBR_ALLOWED_HOSTS` (separated by commas).

## Python

How the pieces fit together, from the file to the searchable PDF: [How Hibr reads a page](https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/docs/pipeline.md).

```python
from hibr import OCR

result = OCR("auto", langs="fr,en").read("invoice.pdf")
print(result.text)           # plain text
print(result.to_markdown())  # Markdown (tables stay tables)
print(result.to_json())      # every line with its box, confidence and label
print(result.to_alto())      # also to_hocr() and to_page_xml(page_index): standard OCR formats with every box
```

**Pick the engine, the pages and how to read.**

```python
ocr = OCR("tesseract", langs="de,en", layout=True, refine_numbers=True)  # layout needs `hibr pull paddle-layout`
result = ocr.read("report.pdf", pages=[0, 1])   # first two pages (counted from 0)
print(ocr.name, ocr.auto_reason)                 # auto_reason says why "auto" chose an engine (None if you named it)
# A page read again with the same engine and settings comes from the result cache (page.cached is True);
# OCR(..., cache=False), HIBR_NO_CACHE=1 or `hibr run --no-cache` read it again.
# OCR(..., clean="basic") straightens and lifts the contrast of each page first; boxes are then in the cleaned page.
# With "auto", a page the engine fails on is read by the next suitable installed engine (page.fallback says which);
# OCR(..., fallback=True) does the same for a named engine, fallback=False turns it off (CLI: --fallback/--no-fallback).

for page in result.pages:
    for line in page.lines:
        print(line.text, line.bbox, line.confidence, line.label)  # bbox: (x1, y1, x2, y2) in page pixels
print(f"{result.seconds:.1f} s")
```

**Named fields as JSON.** A vision model fills in the fields you name: GLM-OCR on your computer (`hibr pull glm-ocr`,
about 1.4 GB) unless you name another. Each value is then looked up in a separate OCR read of the page.

```python
import hibr

r = hibr.extract_fields("facture.pdf", ["Facture N°", "Date", "Total TTC", "IBAN"], langs="fr")
print(r.values)                    # {'Facture N°': '2026-0418', 'Date': '14 décembre 2026', 'Total TTC': '267,48 €', 'IBAN': None}
total = r.fields["Total TTC"]
print(total.page, total.box, total.found)   # where it is; found is False when OCR did not see that text
# engine="hf:<org>/<repo>", "server:<model>" or a cloud chat model such as "gemini" uses that model instead
```

The words printed on the document work best as field names. A field that is not in the document is `None`. Models can
still pick the wrong text (another date, say), so check the values that matter. A field with several values
(`"prices"`) has each of them in `.items`, and joined with `; ` in `.value`.

**Images in memory, one area again, and a searchable PDF.**

```python
from PIL import Image
from hibr.inputs import open_pages
from hibr.pdf import searchable_pdf

ocr = OCR("lighton-ocr", langs="ja")
receipt = ocr.read(Image.open("receipt.jpg"))     # a PIL image (or a numpy array) works too

pages = open_pages("scan.pdf")                     # the page images, each made when it is needed
result = ocr.read_images(pages)
again = OCR("tesseract", langs="ja").read_region(pages[0], (120, 400, 900, 640))  # re-read one area
open("scan.ocr.pdf", "wb").write(searchable_pdf(result, pages))                   # image + invisible text layer
```

**Several engines on the same page.**

```python
for name in ("tesseract", "lighton-ocr", "glm-ocr"):
    r = OCR(name, langs="en").read("form.png")
    print(f"{name:12} {r.seconds:5.1f} s  {r.text[:60]!r}")
```

**The same fields from several engines**, disagreements first. Engines that only transcribe (`paddle` here) show what they read
at the place where the value was found.

```python
from hibr.compare import compare_fields

found = compare_fields("facture.pdf", ["Date", "Total TTC"], ["glm-ocr", "paddle", "tesseract"], langs="fr")
for row in found.rows:
    print(row.verdict, row.name, {engine: v.value for engine, v in row.values.items()})   # verdict: number, missing, text or same
print(found.errors)                                # engines that failed, and why
```

Engines that agree can still all be wrong, so check the values that matter.

**Cloud engines** (they upload the page; your own key, saved once or read from `GEMINI_API_KEY` and the like).

```python
from hibr import OCR, keys

keys.set_key("gemini", "…")                        # or: hibr key set gemini
r = OCR("gemini", langs="hi").read("notice.png")             # Hibr's default model for the provider
r = OCR("openrouter:qwen/qwen3.8-flash", langs="de,en").read("invoice.pdf")  # any model with provider:<model>
r = OCR("claude", langs="ko", keep_raw=True).read("menu.jpg")
print(r.pages[0].raw)                              # the provider's own answer, kept with keep_raw=True

r = OCR("ocr-space", langs="en").read("form.png")  # OCR.space: a free key, word boxes
r = OCR("google-vision", langs="zh").read("sign.jpg")
```

**Your own model server and any Hugging Face model.**

```python
OCR("server:qwen3-vl", langs="en").read("page.png")      # Ollama, LM Studio or vLLM (hibr server url ...)
OCR("hf:ggml-org/GLM-OCR-GGUF", langs="zh").read("page.png")  # after: hibr pull hf:ggml-org/GLM-OCR-GGUF
```

**Prompts and default cloud models** (the same settings the app and CLI use).

```python
from hibr import OCR, cloud_models, prompts

OCR("glm-ocr", langs="en", prompt="Table Recognition:").read("table.png")  # this read only
prompts.save("deepseek-ocr", "OCR")                 # every read from now on; prompts.save(name, None) resets
cloud_models.save("openrouter", "x-ai/grok-4.7")    # openrouter's default model from now on
```

`OCR("auto", langs="ja")` picks the best installed engine for the language and the hardware. English, Chinese, Japanese,
Hindi, Russian and Arabic follow Hibr's own
[benchmark](https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/docs/benchmark.md); other languages follow
[published results](https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/docs/benchmark.md#languages-hibr-has-not-measured),
and the reason it gives says so. It never picks a cloud engine.
When nothing installed reads your languages it raises `hibr.NoEngine`; `hibr.recommend.recommend(["ja"])` says
what to download.

## Add-ons

Any Python package installed next to Hibr can extend it; Hibr finds it by its entry points:

| Entry point group | What it adds |
|---|---|
| `hibr.fields` | A named list of fields, used with `hibr fields <file> --list <name>` or in the app's Fields tab. It can also check the values and give them in a machine form |
| `hibr.clean` | One more way to clean up a page: a function from image to image, used with `--clean <name>` |
| `hibr.addons` | A page in the app's sidebar, routes in the local API, and commands |

```toml
# pyproject.toml of your package; bill_fields is ["Bill number", "Due date", "Amount due"]
[project.entry-points."hibr.fields"]
bill = "my_package:bill_fields"
```

An add-on that fails to load is skipped with a message. The details are at the top of
[addons.py](https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/src/hibr/addons.py).

## Engines

| Engine | Strength | Licence |
|---|---|---|
| `surya` | Layout + reading order + text, 90+ languages | Code Apache-2.0, weights modified OpenRAIL-M |
| `nuqta` | Arabic, keeps visible tashkeel | Apache-2.0 |
| `paddle` | 110 languages, fast. Variants: `paddle:server` (best zh/en/ja), `paddle:fix` (turn and straighten photos), `paddle:v3` | Apache-2.0 |
| `paddle-vl` | PaddleOCR-VL 1.5: layout, tables and formulas in one 0.9B model. Needs `paddlex[ocr]`; very slow on CPU (11 min for one page in our test) | Apache-2.0 |
| `easyocr` | 80+ languages, mixed scripts in one pass | Apache-2.0 |
| `tesseract` | 100+ languages, fastest | Apache-2.0 |
| `rapidocr` | Fastest CPU engine (Chinese + English) | Apache-2.0 |
| `doctr` | Latin-script documents | Apache-2.0 |
| `lighton-ocr` | LightOnOCR-2 1B: whole pages to text and Markdown tables; European languages, Chinese, Japanese | Apache-2.0 |
| `glm-ocr` | GLM-OCR 0.9B: Chinese, English, French, Spanish, Russian, German, Japanese, Korean | MIT |
| `minicpm-ocr` | MiniCPM-OCR 1.0: Chinese and English documents | Apache-2.0 |
| `typhoon-ocr` | Typhoon OCR 2: Thai and English, with layout categories | Apache-2.0 |
| `dots-ocr` | dots.ocr 1.7B: multilingual document parsing | MIT |
| `deepseek-ocr` | DeepSeek-OCR: multilingual document OCR | MIT |
| `qianfan-ocr` | Qianfan-OCR 4B: documents to Markdown | Apache-2.0 |
| `hf` | Any GGUF vision model on Hugging Face: `hibr pull hf:<org>/<repo>`, then `-m hf:<org>/<repo>`. Hibr picks the file (Q4_K_M or Q8_0) and shows the plan first; not checked by Hibr | the model's licence |
| `gemini` ☁ | Google Gemini with your API key: lines with boxes and labels (default model `gemini-3.1-flash-lite`, about 5 s a page; any other with `gemini:<model>`) | Gemini API terms |
| `claude` ☁ | Anthropic Claude with your API key (`pip install hibr[claude]`): lines with pixel boxes and labels (default `claude-opus-5-5`, any other with `claude:<model>`) | Anthropic API terms |
| `openai` ☁ | OpenAI with your API key: any GPT vision model (default `gpt-6.1-terra`, e.g. `openai:gpt-6-luna`) | OpenAI API terms |
| `openrouter` ☁ | Hundreds of vision models from one OpenRouter key: `openrouter:x-ai/grok-4.7`, `openrouter:qwen/qwen4-max`, … | OpenRouter and model terms |
| `groq` ☁ | Groq with your API key: fast vision models (default `qwen/qwen3.8-27b`, any other with `groq:<model>`) | Groq API terms |
| `google-vision` ☁ | Google Cloud Vision with your API key: document OCR with word boxes | Google Cloud terms |
| `ocr-space` ☁ | OCR.space with a free API key: word boxes; free tier 1 MB per image, 500 requests a day | OCR.space terms |
| `server` | Your own OpenAI-compatible server (Ollama, LM Studio, vLLM, llama.cpp): `server:<model>`. Address from `hibr server url` or the app's Settings (default Ollama, `http://localhost:11434/v1`; `HIBR_SERVER_URL` overrides), optional key with `hibr key set server` | the model's licence |
| `mistral` ☁ | Mistral OCR with your API key: Markdown with tables, and a box and confidence for each block (`mistral-ocr-latest`). Any Mistral vision chat model reads lines with boxes like Gemini: `mistral:mistral-medium-latest`, `mistral:mistral-small-latest`, `mistral:ministral-8b-latest` | Mistral API terms |

☁ Cloud engines upload the page to the provider and may cost money. Hibr never picks them on its own (`auto` is
always local); add a key with `hibr key set <provider>` or in the app's Settings, or set `GEMINI_API_KEY`,
`MISTRAL_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `OPENROUTER_API_KEY`, `GROQ_API_KEY`, `GOOGLE_VISION_API_KEY` or `OCR_SPACE_API_KEY`.

Models are stored in `HIBR_HOME` (default `~/.hibr`); in the desktop app, set it under Settings → Models folder.

**Layout for every engine:** `hibr pull paddle-layout`, then `hibr run scan.pdf --layout` (or the Layout switch in
the app). PP-DocLayoutV3 labels titles, headers, tables and figures, and puts the lines in reading order; pages that
are mostly Arabic, Persian, Hebrew or Urdu are read right to left.

Hibr grew out of the earlier experiments in
[Tessract_OCR_PDF](https://github.com/Alaa-Eldeen-Essam/Tessract_OCR_PDF).

## Benchmark

Samples from public test sets in seven scripts, run on one laptop (RTX 3060). Character error rate (CER), lower is
better; word or character F1, higher is better. `gemini` (cloud) was run on 30 samples per set. Full tables, times,
sources and method: [docs/benchmark.md](https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/docs/benchmark.md).

**Printed documents**

| Engine | English forms (word F1) | Chinese forms (char F1) | Japanese forms (char F1) | Hindi lines (CER) | Arabic lines (CER) | Russian printed ² (CER) |
|---|---|---|---|---|---|---|
| `paddle` | 0.808 | **0.990** | **0.974** | 0.095 | 0.236 | 0.507 |
| `gemini` | 0.780 | 0.903 | 0.828 | **0.063** | 0.305 | 0.550 |
| `minicpm-ocr` | **0.824** | 0.807 | – | – | – | – |
| `glm-ocr` | 0.812 | 0.945 | 0.922 | – | – | 0.648 |
| `surya` | 0.765 | 0.909 | 0.918 | 0.163 | 0.063 | **0.446** |
| `rapidocr` | 0.772 | **0.990** | – | – | – | – |
| `typhoon-ocr` | 0.760 | – | – | – | – | – |
| `doctr` | 0.757 | – | – | – | – | – |
| `lighton-ocr` | 0.752 | 0.883 | 0.863 | – | – | – |
| `easyocr` | 0.468 | 0.867 | 0.887 | 0.216 | 0.066 | 0.616 |
| `tesseract` | 0.555 | 0.743 | 0.816 | 0.242 | 0.127 | 0.655 |
| `nuqta` | – | – | – | – | **0.014** | – |

**Handwriting**

| Engine | English lines (CER) | Russian words (CER) | Arabic lines (CER) |
|---|---|---|---|
| `gemini` | **0.036** | **0.344** | 0.323 |
| `minicpm-ocr` | 0.052 | – | – |
| `glm-ocr` | 0.053 | 0.753 | – |
| `lighton-ocr` | 0.069 | – | – |
| `surya` | 0.076 | 0.559 | 0.342 |
| `typhoon-ocr` | 0.108 | – | – |
| `paddle` | 0.196 | 0.845 | 0.531 |
| `rapidocr` | 0.352 | – | – |
| `doctr` | 0.464 | – | – |
| `easyocr` | 0.515 | 0.892 | 0.474 |
| `tesseract` | 0.570 | 0.997 | 0.700 |
| `nuqta` | – | – | **0.149** |

**The same English forms on worse pages** (word F1, higher is better)

| Engine | As scanned | Tilted 2–10° | Faint and noisy | Photographed |
|---|---|---|---|---|
| `minicpm-ocr` | **0.824** | **0.807** | **0.803** | 0.770 |
| `glm-ocr` | 0.812 | 0.791 | 0.785 | **0.772** |
| `typhoon-ocr` | 0.760 | 0.770 | 0.777 | 0.756 |
| `paddle` | 0.808 | 0.770 | 0.752 | 0.725 |
| `surya` | 0.765 | 0.758 | 0.739 | 0.711 |
| `lighton-ocr` | 0.752 | 0.745 | 0.731 | 0.707 |
| `rapidocr` | 0.772 | 0.726 | 0.722 | 0.641 |
| `doctr` | 0.757 | 0.675 | 0.701 | 0.570 |
| `easyocr` | 0.468 | 0.372 | 0.366 | 0.192 |
| `tesseract` | 0.555 | 0.222 | 0.482 | 0.113 |

`--clean basic` straightens and cleans a page before reading. It helps the classic engines most on tilted pages: on tilted Arabic book pages
Tesseract's error rate fell from 0.725 to 0.330 and EasyOCR's from 0.660 to 0.204. On photographed forms it made nine
of the ten engines worse, so leave it off there. On English forms, OCR vision models gain little from it.

A dash means that engine was not run on that set. More sets (Arabic books and slides, tilted Chinese forms), clean-up results and times are in [docs/benchmark.md](https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/docs/benchmark.md).

² A synthetic stress test (mixed fonts, letter-spacing, distorted words), so every engine scores low.

## Questions

### Is there something like Ollama for OCR?

Yes, that is what Hibr is: `hibr pull` a model, `hibr run` it on your own computer, `hibr serve` for a local API. It covers
classic OCR engines (Tesseract, PaddleOCR, EasyOCR) and OCR vision models (GLM-OCR, DeepSeek-OCR, LightOnOCR) in one tool.

### What is the best free OCR engine that works offline?

It depends on the document. In [our benchmark](#benchmark), MiniCPM-OCR, GLM-OCR and PaddleOCR were close together
on English forms, PaddleOCR and RapidOCR led on Chinese forms and PaddleOCR on Japanese ones, MiniCPM-OCR and GLM-OCR were the best
local engines on English handwriting, Surya on Russian, Nuqta on Arabic, and Tesseract needs the least from the computer.
`hibr compare page.png -m tesseract,surya,paddle` shows them on your own page, which tells you more than any ranking
([how to compare OCR engines on your own computer](https://alaa-eldeen-essam.github.io/hibr/compare-ocr-engines.html)).

### Which OCR engines and providers can I use?

Local: Tesseract, PaddleOCR, PaddleOCR-VL, EasyOCR, RapidOCR, docTR, Surya, GLM-OCR, DeepSeek-OCR, dots.ocr, LightOnOCR,
MiniCPM-OCR, Qianfan-OCR, Typhoon OCR, Nuqta, and any GGUF vision model from Hugging Face or your own Ollama, LM Studio or
vLLM. Cloud, with your own key: Google Gemini, Anthropic Claude, OpenAI, Mistral OCR, OpenRouter, Groq, Google Cloud Vision
and OCR.space. The [Engines](#engines) table has what each is good at and its licence; [this page](https://alaa-eldeen-essam.github.io/hibr/ocr-engines.html) compares them.

### Can an AI agent or assistant read scanned documents with it?

Yes. `hibr mcp` is an MCP server with tools to read a document, find a phrase and extract fields, each with its place on the
page, so the agent can show where an answer came from. It works with Claude, Cursor, VS Code and other MCP clients, and pages stay on
your computer. Agents can also call the REST API or the Python library.

### How do I turn a scanned PDF into a searchable one?

`hibr run scan.pdf -f pdf -o searchable.pdf`, or Save → Searchable PDF in the desktop app. The pages look the same, with a text
layer you can search and copy. Long scans work too, and `--pages 1-3,5` reads only the pages you need.

### How do I get invoice data as JSON?

`hibr fields invoice.pdf "invoice number" date total` prints those fields as JSON. A small vision model reads them on your
computer, and Hibr looks each value up on the page. Models can still pick the wrong text, so check the values that matter.

### Can it read handwriting?

Yes, with the right engine. GLM-OCR read a page of Alexander Graham Bell's 1876 lab notebook (the animation at the top of the README)
with only small mistakes, while Tesseract returned nonsense for it. Handwriting is still the hardest case, so try a few engines on yours.

### Is it free, and does it send my documents anywhere?

It is free, for commercial use too, and its source code is public ([MITNC-1.1 licence](#licence)). Local engines never send a page anywhere. A page is uploaded only when you choose a cloud
engine and add your own key.

## Future work

Planned next, ranked by impact: the top rows help the most people the most. Ideas and pull requests are welcome in
[Issues](https://github.com/Alaa-Eldeen-Essam/hibr/issues); [CONTRIBUTING.md](https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/CONTRIBUTING.md)
explains how to set up, run the tests and add an engine.

| What | Why |
|---|---|
| **Speed of the newer models** | The benchmark has the accuracy of `minicpm-ocr`, `glm-ocr`, `lighton-ocr` and `typhoon-ocr`; next are their full-speed times and `dots-ocr`, so `auto` can weigh accuracy against speed. |
| **Clean up the image before reading** | A first step is in (`--clean basic`) and measured: it helps tilted pages, but not photographed ones. Next: try methods for faint and photographed pages, keeping what scores best. |
| **Comparison pages** | One page per language and document type on the website, with every engine's results with and without clean-up, the Hibr version, the date and one command to reproduce it. |
| **Score engines on your own pages** | Give a few pages with their correct text and get each engine's character and word error rate, to pick the best one for your documents. |
| **More engines (about 45 in all)** | More local models and cloud services, each checked against its official source. |
| **Verified engines** | Each engine marked as tested by Hibr, checked against its docs, or community, with its benchmark score. |

## Licence

[MITNC-1.1](https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/LICENSE) (MIT + No Capture). You may use, change, share and sell Hibr, for commercial work too. The licence gives no rights
to companies that train general AI models on public work and then restrict AI research with them, or keep their best models for a chosen few;
the [licence text](https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/LICENSE) has the exact rules. This makes Hibr source-available, not open source as the Open Source Initiative defines it.
Everything published before 1 January 2027 stays under Apache-2.0. Each engine and model keeps its own licence (see the table above).

[Code signing policy](https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/docs/code-signing.md) · Hibr has no telemetry. It sends nothing unless you pull a model or pick a cloud engine,
except one request a day to GitHub's public release list to tell you when a new version is out (nothing about you
or your documents is sent; switch it off in Settings or with `HIBR_NO_UPDATE_CHECK=1`).

## Logo

The logo files are in `assets/logo/` and are rebuilt with `python scripts/build_logo.py`.
Fonts: Inter and Noto Kufi Arabic (SIL Open Font License), converted to outlines. The desktop app bundles Inter,
Noto Kufi Arabic and Noto Naskh Arabic under the same licence (`desktop/src/fonts/OFL.txt`).
