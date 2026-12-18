<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Alaa-Eldeen-Essam/hibr/main/assets/logo/hibr-wordmark-dark.svg">
    <img src="https://raw.githubusercontent.com/Alaa-Eldeen-Essam/hibr/main/assets/logo/hibr-wordmark-light.svg" alt="Hibr (حبر)" width="420">
  </picture>
</p>

<p align="center"><b>Pull, run and compare OCR models locally, in every language.</b></p>

<p align="center">
  <a href="https://pypi.org/project/hibr/"><img src="https://img.shields.io/pypi/v/hibr?label=PyPI" alt="PyPI version"></a>
  <a href="https://github.com/Alaa-Eldeen-Essam/hibr/releases/latest"><img src="https://img.shields.io/github/v/release/Alaa-Eldeen-Essam/hibr?include_prereleases&label=desktop%20app" alt="Desktop app release"></a>
  <a href="https://github.com/Alaa-Eldeen-Essam/hibr/actions/workflows/tests.yml"><img src="https://github.com/Alaa-Eldeen-Essam/hibr/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/LICENSE"><img src="https://img.shields.io/badge/licence-Apache--2.0-blue" alt="Apache-2.0"></a>
</p>

> Status: early preview. Expect breaking changes; see the [CHANGELOG](https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/CHANGELOG.md) for what each version added.

<p align="center"><img src="https://raw.githubusercontent.com/Alaa-Eldeen-Essam/hibr/main/docs/screenshots/read.png" alt="Hibr desktop app reading a bilingual Arabic and English invoice" width="900"></p>

Hibr gives every OCR engine one interface. Install the engines you want, then read images and PDFs with
any of them through the same API, and compare the results.

## Install

You need Python 3.10 or newer.

**1. Install Hibr.** The words in brackets are optional parts ("extras"); list the ones you want, separated by commas.

```bash
pip install hibr                          # just Hibr: the CLI and Python library, no engine packages
pip install "hibr[server,pdf]"            # the same, plus what the desktop app needs and PDF export
pip install "hibr[rapidocr,server,pdf]"   # or add one engine
pip install "hibr[all,server,pdf]"        # everything: every local engine, the desktop app's backend, PDF export
```

Plain `hibr` already reads with `nuqta` (Arabic and English, after `hibr pull llama.cpp` and `hibr pull nuqta`), the
cloud engines `gemini`, `mistral`, `openai` and `openrouter` (with your key), and your own model server. Add an
engine's extra later whenever you want it.

| Extra | What it adds |
|---|---|
| `server` | The local API (`hibr serve`). **Needed for the desktop app.** |
| `pdf` | Save results as a searchable PDF. |
| `surya`, `paddle`, `easyocr`, `rapidocr`, `doctr` | That engine's Python library. `paddle`, `easyocr`, `doctr` and `surya` bring PyTorch or PaddlePaddle, which are large downloads. |
| `tesseract` | The Python link to Tesseract. Tesseract itself is a separate program: [Windows installer](https://github.com/UB-Mannheim/tesseract/wiki), `brew install tesseract`, or `sudo apt install tesseract-ocr`. |
| `claude` | The Anthropic library for the `claude` cloud engine (the other cloud engines need no extra). |
| `all` | All of the engines above, plus `claude`. It does not include `server` or `pdf`. |

`nuqta` needs no extra: it runs on llama.cpp, which Hibr downloads with `hibr pull llama.cpp`.

**2. Download models.** Nothing downloads until you ask; Hibr shows every file and its size first.

```bash
hibr catalog                          # what can be pulled
hibr pull llama.cpp && hibr pull nuqta  # e.g. the Arabic model
hibr pull paddle:ar                   # engines with one model per language take the language after ':'
```

**3. Read a document.**

```bash
hibr run scan.pdf -l ar,en
```

The desktop app for Windows, macOS and Linux is on the
[Releases](https://github.com/Alaa-Eldeen-Essam/hibr/releases/latest) page; see [Desktop app](#desktop-app) below.

## Desktop app

Drop a scan, photo or PDF; Hibr draws what it found on the page and lists the text next to it. Tables become real
tables, and right-to-left lines stay right to left.

- **Read:** hover a line to see its box. The footer says which engine `auto` chose and why, and how many lines have
  low confidence; click that count to jump to each one.
- **Prompt:** models that read with a prompt (the local vision-language models and the cloud chat engines) show a
  Prompt button: see the default, edit it, save your own, or go back to the default. Saved prompts also apply in the
  CLI and the API.
- **First scan:** if no installed engine reads your languages, Hibr shows the model it recommends for them, why, each
  download and its size, the hardware it wants and anything else it needs, and downloads only when you click.
- **Fix the text:** double-click a line (or ✎) to edit it, or drag a box over the page (or ↻ on a line) to read that
  area again with another engine, correct the result, and replace the old lines.
- **Save** as text, Markdown, JSON with boxes, or a **searchable PDF**; your edits are kept in every format.
- **Compare** several engines on the same page, side by side.
- **Batch:** add many files, pick an engine and a folder, and each result is saved as its own file.
- **Models:** each card shows the languages a model reads, whether it returns boxes or plain text, what hardware it
  wants and its licence. Models with one pack per language (Paddle, EasyOCR, Tesseract) have a searchable language
  list. See the download plan, pull and delete models. **Read** warns when the chosen engine can't read a chosen
  language. **Settings:** links to the user guide and the local API docs, models folder, engine path, cloud keys,
  and your own model server (Ollama, LM Studio, vLLM): enter its address, test it, and its models appear in every
  engine menu as `server:<model>`. Cloud engines ask before the first page leaves your computer.

| Compare engines on the same page | Pull and manage models | Light theme |
|---|---|---|
| ![Compare](https://raw.githubusercontent.com/Alaa-Eldeen-Essam/hibr/main/docs/screenshots/compare.png) | ![Models](https://raw.githubusercontent.com/Alaa-Eldeen-Essam/hibr/main/docs/screenshots/models.png) | ![Light theme](https://raw.githubusercontent.com/Alaa-Eldeen-Essam/hibr/main/docs/screenshots/read-light.png) |

The app is a small native window (Tauri; the Windows installer is about 3 MB). It starts the Hibr engine
(`hibr serve`) in the background and stops it when you close the window.

**Install:** first install Hibr with the `server` extra (step 1 of [Install](#install), e.g.
`pip install "hibr[all,server,pdf]"`), then download the app for your system from
[Releases](https://github.com/Alaa-Eldeen-Essam/hibr/releases/latest):

| System | File |
|---|---|
| Windows | `Hibr_<version>_x64-setup.exe` (or `.msi`) |
| macOS (Apple silicon and Intel) | `Hibr_<version>_universal.dmg` |
| Linux | `.AppImage`, `.deb` or `.rpm` |

The installers are not code-signed yet; check a download with its checksum or build attestation instead ([code signing policy](https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/docs/code-signing.md)).
On Windows, choose *More info → Run anyway*. On macOS, open the app once with right-click → *Open*; if macOS says the
app is damaged, run `xattr -cr /Applications/Hibr.app`.

**Verify a download:** each release has a `SHA256SUMS.txt`, and GitHub can confirm a file was built by this
repository's workflow: `gh attestation verify <file> -R Alaa-Eldeen-Essam/hibr`.

The app looks for the `hibr` command on PATH and in the usual pip, pipx, Homebrew and conda folders; you can also
set its path in Settings.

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
hibr pull nuqta                       # shows every file and its size, then asks
hibr languages paddle                 # the languages one engine reads, by name, with their codes
hibr pull tesseract:ar+fr             # one pack per language for paddle, easyocr and tesseract
hibr list                             # installed models
hibr run invoice.pdf -l ar,en         # best installed engine for the languages (and says why it chose it)
hibr run scan.png -m surya -f md      # pick the engine and the output format
hibr batch ./scans -r -f md           # every image and PDF in a folder; skips files already done
hibr run scan.png -m gemini -f json --raw   # a cloud engine; --raw keeps the provider's own response
hibr compare scan.png -m surya,nuqta,tesseract -l ar,en
hibr engines                          # every engine, installed or not, with its licence
hibr key set gemini                   # a cloud key, typed without echo (also: hibr key list, hibr key rm)
hibr server url http://localhost:1234/v1   # your own model server (LM Studio here; Ollama is the default)
hibr server models                    # its models; read with one: hibr run scan.png -m server:<model>
hibr serve                            # the REST API below
hibr rm nuqta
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

## REST API

```bash
hibr serve                              # http://127.0.0.1:8765  ·  interactive docs at /docs
curl -F file=@invoice.pdf -F engine=surya -F langs=ar,en http://127.0.0.1:8765/api/ocr
curl -F file=@scan.pdf -F langs=ar,en -F format=pdf http://127.0.0.1:8765/api/ocr -o scan.ocr.pdf
```

| Endpoint | What it does |
|---|---|
| `POST /api/ocr` | OCR an image or PDF → JSON (text, Markdown, lines with boxes), `text`, `md`, or a **searchable PDF**. `region=x1,y1,x2,y2` with `pages=N` re-reads one area; `raw=true` adds each cloud provider's own response |
| `POST /api/pdf` | A searchable PDF from a result you already have (for example after editing), without reading again |
| `POST /api/compare` | Several engines on the same file |
| `GET /api/server` · `PUT /api/server` | Your own model server for the `server` engine: its address, whether it answers, its models |
| `GET /api/models` · `GET /api/catalog` · `GET /api/engines` | What is installed and what can be pulled |
| `GET`/`PUT /api/prompts?engine=…` | The prompt an engine reads with (default, saved); `PUT {"prompt": "…"}` saves your own, `null` resets. `/api/ocr` also takes `prompt` for one request |
| `GET /api/recommend?langs=ar,en` | What to download when no engine reads these languages (`/api/ocr` answers 424 with `no_engine`) |
| `GET /api/pull/plan?name=…` · `POST /api/pull` | See the download plan, then pull with streamed progress |
| `DELETE /api/models/{name}` | Delete a model |

Searchable PDFs keep the page image and add an invisible text layer on the OCR boxes. Arabic and mixed
Arabic-English text copies and searches in the right order in Chrome, Edge and other pdfium-based viewers (tested in
`tests/test_pdf.py`); other PDF readers can order right-to-left text differently, so when you need the exact text in
code, use the JSON or text output.

Engines stay loaded between requests: in a local test, Surya took 11.5 s on the first request and 0.65 s on the
second. The API listens on 127.0.0.1 by default and has no authentication.

## Python

```python
from hibr import OCR

result = OCR("surya", langs="ar,en").read("invoice.pdf")
print(result.text)           # plain text
print(result.to_markdown())  # Markdown (headings from layout-aware engines)
print(result.to_json())      # lines with boxes and confidences
```

`OCR("auto", langs="ar")` picks the best installed engine for the script (Arabic, Latin, Chinese, Japanese/Korean or other) and the
hardware, following the [benchmark](https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/docs/benchmark.md); `ocr.auto_reason` says why. It never picks a cloud engine.
`OCR(..., keep_raw=True)` keeps each cloud provider's own response in `page.raw`, and
`ocr.read_region(image, (x1, y1, x2, y2))` re-reads one area of a page.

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
| `mistral` ☁ | Mistral OCR with your API key: Markdown with tables (`mistral-ocr-latest`). Any Mistral vision chat model reads lines with boxes like Gemini: `mistral:mistral-medium-latest`, `mistral:mistral-small-latest`, `mistral:ministral-8b-latest` | Mistral API terms |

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

**Arabic and English**

| Engine | Arabic books (CER) | Arabic lines (CER) | Arabic slides (CER) | Arabic handwriting (CER) | English forms (word F1) | English handwriting (CER) |
|---|---|---|---|---|---|---|
| `nuqta` | 0.043 | **0.014** | **0.088** | **0.153** | – | – |
| `gemini` | **0.040** | 0.305 | 0.288 | 0.323 | 0.780 | **0.036** |
| `surya` | 0.090 | 0.057 | 0.078 ¹ | 0.341 | 0.759 | 0.076 |
| `easyocr` | 0.195 | 0.066 | 0.332 | 0.474 | 0.468 | 0.516 |
| `paddle` | 0.204 | 0.235 | 0.627 | 0.531 | **0.809** | 0.196 |
| `tesseract` | 0.324 | 0.127 | 0.421 | 0.700 | 0.555 | 0.570 |
| `rapidocr` | – | – | – | – | 0.772 | 0.352 |
| `doctr` | – | – | – | – | 0.757 | 0.464 |

¹ Without one slide where Surya returned 1,538 characters of repeated text for a one-character line (15.46 with it).

**Other scripts**

| Engine | Hindi lines (CER) | Russian handwriting (CER) | Russian printed ² (CER) | Chinese forms (char F1) | Japanese forms (char F1) |
|---|---|---|---|---|---|
| `gemini` | **0.063** | **0.344** | 0.550 | 0.903 | 0.828 |
| `paddle` | 0.095 | 0.846 | 0.506 | **0.990** | **0.974** |
| `surya` | 0.160 | 0.562 | **0.447** | 0.908 | 0.918 |
| `easyocr` | 0.216 | 0.892 | 0.616 | 0.867 | 0.887 |
| `tesseract` | 0.242 | 0.997 | 0.655 | 0.743 | 0.816 |
| `rapidocr` | – | – | – | **0.990** | – |

² A synthetic stress test (mixed fonts, letter-spacing, distorted words), so every engine scores low.

## Licence

Apache-2.0. Each engine and model keeps its own licence (see the table above).
[Code signing policy](https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/docs/code-signing.md) · Hibr has no telemetry and sends nothing unless you pull a model
or pick a cloud engine.

## Logo

The logo files are in `assets/logo/` and are rebuilt with `python scripts/build_logo.py`.
Fonts: Inter and Noto Kufi Arabic (SIL Open Font License), converted to outlines. The desktop app bundles Inter,
Noto Kufi Arabic and Noto Naskh Arabic under the same licence (`desktop/src/fonts/OFL.txt`).
