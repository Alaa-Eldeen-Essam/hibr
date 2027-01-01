# Changelog

## Unreleased

- **New licence:** Hibr is now under the MIT + No Capture License (MITNC-1.1) instead of Apache-2.0. It stays free, for commercial use too, but gives no rights to
  companies that train general AI models on public work and then restrict AI research with them, or keep their best models for a chosen few. Hibr is therefore
  source-available, no longer open source by the OSI definition. Everything published before 1 January 2027 (0.10.2 and earlier) stays under Apache-2.0.
- The MCP server is listed on mcpservers.org (https://mcpservers.org/servers/alaa-eldeen-essam/hibr); the README links to it.
- The MCP server is listed on the TensorBlock MCP Index (https://www.tensorblock.co/mcp/servers/github-alaa-eldeen-essam-hibr-7b84deb5); the README links to it.
- The MCP server is listed on mcprush (https://mcprush.com/alaa-eldeen-essam/hibr-ocr-mcp); the README links to it.
- The logo in the README has its own dark background, so the name can be read on light and dark pages.
- The Linux app is in the AppImage catalogue (https://appimage.github.io/Hibr/); the README links to it.
- The README has a proper title, and says which Linux systems the desktop app runs on (glibc 2.35 or later, such as Ubuntu 22.04).
- The benchmark now covers MiniCPM-OCR, GLM-OCR, LightOnOCR and Typhoon OCR, and tilted, faint and photographed pages with and without clean-up.
- `auto` follows the new benchmark for English, Chinese, Japanese, Hindi, Russian and Arabic, and published results for each other language
  (such as Korean, Thai, French or Tamil). It can now also pick MiniCPM-OCR, dots.ocr, PaddleOCR-VL and DeepSeek-OCR, and says when a choice is not from Hibr's own test.

## 0.10.2 (24 Dec 2026)

- The MCP server is listed on Glama (https://glama.ai/mcp/servers/Alaa-Eldeen-Essam/hibr); the README links to it.
- New walkthrough video of the current app (https://youtu.be/veR9GGnq6QQ) and a 60-second one (https://youtu.be/jcxuG_A5rEQ), and the walkthrough in Egyptian Arabic (https://youtu.be/gj1c6k-yCoA).

Fixed:

- `list_engines` in the MCP server said that engines such as `glm-ocr` were ready before their model was downloaded. `ready` now
  means that the engine can read now, and the new `missing` says what to do first, such as `hibr pull glm-ocr`. `hibr engines` shows the same.
- The MCP tools' descriptions say when to use each one and what happens when a model is missing.

Fixed in the app:

- Menus such as Options and the language list no longer run off the right edge of a narrow window.
- A file's row in Batch keeps its layout while the file is being read.
- The Models page fills in when it was opened before the engine had started.

## 0.10.1 (23 Dec 2026)

- Two new website pages: [compare OCR engines on your own computer](https://alaa-eldeen-essam.github.io/hibr/compare-ocr-engines.html) and
  [the OCR MCP server](https://alaa-eldeen-essam.github.io/hibr/ocr-mcp-server.html), with the setup for Claude, Cursor and VS Code.
- The MCP server is described in `server.json`, for the official MCP registry, and tells clients its version.

## 0.10.0 (23 Dec 2026)

New:

- **Compare named fields.** Ask several engines for the same values (a number, a date, a total) and see where they disagree
  first (a field with several values, such as "prices", is compared value by value): in the app's Compare page, `hibr compare --fields`, `POST /api/fields/compare` and `hibr.compare.compare_fields`.
- **Corrections as training data** (off by default). Lines you fix in the app are kept on your computer as a picture and its
  right text, and exported as a zip for Hugging Face or PaddleOCR training: Settings → General, or `hibr corrections`.
- **Vision models share the graphics card.** A model that is not in use leaves the memory after 10 minutes (`HIBR_KEEP_ALIVE`) or when
  another one needs the room, so several can be used in a row on a small card. On Windows none stays behind, even if Hibr is killed.
- **Boxes with your own cloud prompt.** Hibr adds the answer format to your prompt, so lines keep their boxes.
- **Mistral OCR gives boxes and confidence** for each block.
- Read, Compare and Batch stay as you left them when you open another page, and a batch goes on in the background with its
  progress and Stop button.

Fixed, results:

- A named field with several values, such as "prices", came back as raw `[180, 25, 60]` without its place on the page. The values
  are now looked up one by one (`items` in the API and the library), and a model's filler such as `[list of prices]` counts as no answer.
- Number clean-up changed letters in codes and names (`H2O`, `ISO9001`, `O157`). It now leaves them and still repairs `2O25` and `1O5.l5`.
- Searchable PDFs could not be searched in Chinese, Japanese, Korean, Hindi and Thai.
- Photos taken with the phone turned were read sideways, transparent images came out black, and 16-bit greyscale scans came out white.
- A cloud answer that was cut off or wrapped in other text lost all its lines; the complete ones are now kept. An empty answer is an error.
- ALTO, hOCR and PAGE XML could hold characters that XML does not allow.

Fixed, app:

- *Add more* in Batch dropped the new files, two files with one name (`scan.pdf` and `scan.png`) overwrote each other's result, and
  different files with the same name and size counted as one.
- Opening a second file while the first was loading could show the first one again, and a cancelled area could come back on another page.
- Esc in a line edit always drops the edit.

Fixed, API and command line:

- The API no longer stops answering during a comparison. A wrong page range or format gives a clear error, and file names in any script work.
- A new cloud key or model, a deleted key and a newly installed engine apply at once, without a restart.
- An engine whose worker process crashed starts again on the next read.
- The local API refuses requests addressed to another host name, so a web page cannot reach it through DNS tricks (`HIBR_ALLOWED_HOSTS`
  allows more names).
- Downloads resume correctly when the file is already complete or the connection closes early.
- Settings and keys are saved in one step, so a crash cannot leave half a file.
- `hibr batch` and `hibr watch` give `scan.pdf` and `scan.png` separate results, and wait for a file that is still being copied.
- Model names of your own server and Hugging Face keep their capital letters.

## 0.9.1 (22 Dec 2026)

- **Long PDFs in the app.** Every page can be opened with the arrows or its number, pages are read one by one and appear as they
  are ready, and *Stop* keeps what is done. A document over 10 pages waits for your click before it is read.
- **Pick the pages to read** in the app, such as `1-3,5`.
- **Compare any page** of a PDF, not only the first.
- **Real page numbers.** When only some pages are read, the results, the API, the MCP server and the command line now give each page its number
  in the document instead of counting from the first page read.
- **Faster, smaller searchable PDFs.** A 100-page grainy scan took 11 seconds and 32 MB instead of 157 seconds and 306 MB in our
  test, with a fraction of the memory. Clean pages are still stored without loss.
- **Large documents need far less memory:** pages are opened one at a time (`hibr.inputs.open_pages`), also from multi-page TIFFs.
- `POST /api/preview` takes `pages`, and gives each page's `index`.
- **Questions and an engine comparison** in the README and on the [website](https://alaa-eldeen-essam.github.io/hibr/ocr-engines.html),
  also as plain text for AI assistants ([llms.txt](https://alaa-eldeen-essam.github.io/hibr/llms.txt)).
- Hibr is now marked as beta, no longer alpha.
- **Read, Compare, Batch and Models have the calmer layout** that Usage and Settings got:
  - Batch: files and the watched folder on the left, how to read them on the right, a progress bar, and the reason when the
    Read button is off.
  - Models: sections for *Get models*, *From Hugging Face*, *Installed* and *Engine packs*, and a search by name or language.
  - Compare: the document and your choices stay together above the results, with *Another file* to swap the page.
  - Read: number clean-up, layout and page clean-up are together under one *Options* button.
- **Downloading a model into your Ollama:** an Ollama without any models no longer gives an error, a failed download stays on
  the screen with its reason, and an Ollama that is too old for the model says so. Hibr suggests `glm-ocr:q8_0`, about 1.8 GB.
- **Mistral prices** for Mistral OCR (by page), Large, Small, 5 Flash, 5 Nano and Ministral, so their cost is estimated too.

## 0.9.0 (22 Dec 2026)

- **A calmer look.** Warm paper-like light theme and a soft dark one, more readable greys, no glow. The theme follows your
  computer unless you pick one in Settings.
- **Usage shows more:** pages for each day, the speed of each engine on your computer, what the cache saved you, and short
  insights (also in `hibr usage`). `GET /api/usage` adds `bars`, `insights`, `saved_seconds` and `saved_cost`. The seconds a
  page are now the typical page, so loading the model no longer distorts them.
- **Usage for any period:** today, the last 7 or 30 days, this or last month, all time, or your own start and end down to the
  minute. The chart shows hours, days or months to fit. Also `hibr usage --from … --to …` and `GET /api/usage?start=…&end=…`.
- **Add-ons.** Another installed package can add a page to the app, routes to the local API, commands, clean-ups and named
  field lists ([addons.py](src/hibr/addons.py)). `GET /api/addons` lists them; a broken one is skipped. A field list can also
  normalise and complete the values (`finish`), and the API gives the machine form as `normal`.
- A vision model whose llama-server dies while reading, for example because another program took the graphics card's memory,
  is started again once instead of failing.
- **Settings in sections:** General, Cloud engines, Your model server, About and updates, using the full window.
- New guide, [How Hibr reads a page](docs/pipeline.md): reading order, number clean-up, the searchable PDF and the cache, with
  examples that the tests run.
- Website: named fields, AI agents, watch folder, page clean-up and the cloud spending limit.

## 0.8.0 (22 Dec 2026)

- **Cloud costs and a monthly limit.** Every cloud read is counted with its tokens and an estimated cost, from the
  providers' published prices (OpenRouter's exact cost). `hibr cloud limit 5` stops cloud reads once the month's estimate
  reaches it; `hibr cloud price <provider>:<model>` sets a price of your own. `PUT /api/usage/limit` and `/api/usage/price`.
- **Usage page** in the app and `hibr usage`: pages, cache hits, fields, seconds a page, tokens and cost per engine and
  month. Kept on your computer in HIBR_HOME/usage, without file names or text; `HIBR_NO_USAGE=1` keeps nothing.
- **Watch a folder.** `hibr watch <folder>`, a panel in the app's Batch page, and `POST /api/watch`: every image or PDF
  that arrives is read once it is complete, and its result is saved. A bad file is reported and the rest go on.
- `hibr batch -f page` skips files with several pages that were already read.

## 0.7.0 (22 Dec 2026)

- **Named fields as JSON.** Name what you want (an invoice number, a date, a total) and get the values: a Fields tab in
  the app, `hibr fields invoice.pdf "invoice number" date total`, `hibr.extract_fields(...)`, `POST /api/fields`, and
  `extract_fields` in the MCP server. GLM-OCR fills them in on your computer; `hf:`, `server:` and cloud chat models work
  too. Every value is looked up in a separate OCR read, which gives its box and says whether the page has that text;
  fields that are not in the document are null. Other packages can add field lists through the `hibr.fields` entry
  point group.

## 0.6.0 (22 Dec 2026)

- App: a **Clean up** switch in Read (the page shown, its boxes, area re-reads and the PDF all use the cleaned page), and
  hOCR, ALTO and PAGE XML in the Save menu, edits included. New `POST /api/export`; `clean=basic` also on
  `POST /api/preview` and `/api/pdf`.
- **hOCR, ALTO and PAGE XML.** `-f hocr | alto | page` in `hibr run` and `batch`, `format=` on `POST /api/ocr`,
  `result.to_hocr()`, `to_alto()`, `to_page_xml(i)`: every line's box and confidence, for OCRmyPDF, Transkribus,
  eScriptorium and archives. Word boxes are estimated from the line's box. ALTO and PAGE output is checked against
  the official ALTO 4.4 and PAGE 2019 schemas.
- **Automatic fallback.** With `auto`, a page the engine fails on is read by the next suitable installed engine;
  the page's `fallback` field (and the CLI and app) say which engine stepped in and why. `fallback=True` /
  `--fallback` for a named engine, `--no-fallback` to turn it off.
- `scripts/make_compare_pages.py` writes the website's engine comparison pages from benchmark results (version, date,
  machine, the test pages' source and the commands to reproduce each one).
- **Clean pages up before reading: `--clean basic`.** Straightens a crooked scan (finds the tilt up to 15 degrees
  from the text lines) and lifts faint, grey pages with auto-contrast; boxes are in the cleaned page.
  `OCR(..., clean="basic")`, `clean=basic` on `POST /api/ocr`, `--clean` on run, batch and compare. Other packages can
  add pipelines through the `hibr.clean` entry point group.
- Benchmark: `scripts/bench_derive.py` makes tilted, faint and photographed copies of the test pages, and
  `scripts/benchmark.py --clean basic` scores each engine on cleaned pages; the benchmark no longer uses the cache.
- **Result cache.** A page read again with the same engine, model, languages, options and prompt comes back at
  once, and cloud engines are not paid twice. Only results are kept (no images or file names), in HIBR_HOME/cache,
  oldest first past 200 MB. `hibr cache` / `hibr cache clear`, `--no-cache` on run, batch and compare,
  `OCR(..., cache=False)`, `HIBR_NO_CACHE=1`, `GET`/`DELETE /api/cache`. In the app: "From cache · read again" under
  the result, and a Result cache panel in Settings.
- **MCP server: `hibr mcp`.** AI assistants and agents read documents on your computer through Hibr, with the tools
  `read_document` (text and every line's pixel box), `find_text` (the page and box of a word or number) and
  `list_engines`. Cloud engines only with `--allow-cloud`; `--root` limits which folders it may read. New extra
  `hibr[mcp]` (official MCP Python SDK v2, Python 3.11 or newer).
- **Ollama models in the app.** Settings lists your model server's models and, with Ollama, marks which can read
  images (Ollama's `/api/show` capabilities) and downloads a vision model for you, with progress and Stop, plus
  suggestions (`glm-ocr`, `qwen3-vl:2b`, `deepseek-ocr`). Engine menus refresh when the window gets focus and leave out
  text-only models. New `hibr server pull <model>`, `POST /api/server/pull` and `GET /api/server/suggestions`.
- README: Future work is now ranked by impact.
- README and website: the engine count now says what it is, 17 local and 8 cloud (25 in all), instead of
  "25+ local". The README links CONTRIBUTING.md, and the GitHub repo links the website.

## 0.5.1 (19 Dec 2026)

- A 6-minute walkthrough video, linked from the README and the website: https://youtu.be/Gw3_e3u_kMw
- Picking an engine whose model is here but whose engine pack is not installs the pack at once. Paddle and EasyOCR
  models, whose files their own library names, install their pack first and then show the model's files.

## 0.5.0 (19 Dec 2026)

- **Engines can no longer break each other.** Each engine pack is installed into its own Python environment
  (`HIBR_HOME/packs/<pack>`) and its engine runs in a worker process started from it (`hibr.worker`), kept loaded
  between pages. Read, Compare, Batch, `auto`, re-read, the layout model and model lists work the same. Packs
  installed by older versions (`HIBR_HOME/env`) keep working. Installing a pack no longer restarts the engine.
- Pulling a model also installs its engine pack (both sizes shown first). Models already on disk whose pack is
  missing say so in Models and in every engine menu ("engine pack not installed"), with an Install button;
  Compare's "Get" installs the pack directly. Before, those engines were silently missing from the menus.
- Models: a field to pull any GGUF OCR model from Hugging Face (`org/repo` or a link), with a "Find models" link.
- The "engine is not installed" message tells desktop users to install the engine pack, not to run pip.

## 0.4.7 (19 Dec 2026)

- The project is now called **Hibr OCR** in its descriptions (GitHub, PyPI, README, CLI help), so it is not confused with other projects named Hibr.
- README: a new main image shows the app reading a Japanese invoice, a Hindi rent receipt and an English invoice (`scripts/make_hero_docs.py` draws the pages).
- A website: https://alaa-eldeen-essam.github.io/hibr/ (in `site/`, published by `.github/workflows/pages.yml`); PyPI's Homepage link points to it.
- README: the benchmark shows one set per script (the extra Arabic sets moved to docs/benchmark.md); the cloud example uses German.

## 0.4.6 (19 Dec 2026)

- README Future work: hOCR/ALTO/PAGE XML export, image clean-up, scoring engines on your own pages, fields as JSON, corrections as training data.
- Re-read area → Replace with engines that give no line positions (LightOn, other VLMs, cloud): a new **Replaces** menu shows which line the new text replaces, with the closest line picked for you (digits in any script compare equal, so a misread ID number is found). Before, a misread number was kept and the new text was added below it. When an engine returns the whole page as one line (Nuqta), only the matching words in that line are replaced. The guess follows your edits to the new text until you pick from the menu.
- Nuqta: drops the `<img>image here</img>` placeholder it writes for photos.
- README: a clear warning box for the Windows "Windows protected your PC" screen (installer not signed yet): click **More info → Run anyway**.

## 0.4.5 (19 Dec 2026)

- Fixed: "Replace" after re-reading an area added the new text instead of replacing the old lines when the page was
  read by an engine without line positions (LightOn, GLM, Nuqta, most cloud chat models), or when the drawn box cut
  through a line. Lines are now matched by overlap (half of the line inside the area) or, without positions, by
  their words; when nothing matches the app says the lines were added.
- Compare: engines are chosen from one grouped, searchable list (ready on this computer, cloud, needs a download,
  with a Get button) instead of a crowded row of chips; engines that cannot read the chosen languages are greyed
  with the reason, and pulled Hugging Face models (`hf:`) and your own server's models are listed. Read and Batch
  group their engine menus the same way.
- Update notice: the app tells you when a newer release is out and links to it (one request a day to GitHub's
  public release list; off in Settings or with `HIBR_NO_UPDATE_CHECK=1`). New `/api/update`.
- The app shows its developer under the logo, with a link to his GitHub profile.

## 0.4.4 (18 Dec 2026)

- Settings: each cloud provider's model is chosen from a searchable list in the app's own style (display name and
  id, the model in use and Hibr's default first, models that cannot read a page such as speech, embedding or
  agent models last), or any typed name; it replaces the browser's plain suggestion list.
- README: the main screenshot shows the bilingual Arabic and English invoice again, taken in the current app.

## 0.4.3 (18 Dec 2026)

- Fixed: the desktop app showed "0 models" when the models folder held Paddle or EasyOCR models, because listing
  them needs those engines' packages, which the app does not ship. Their files are now listed (with sizes) even
  without the engine pack.

## 0.4.2 (18 Dec 2026)

- The release workflow puts each version's CHANGELOG section back on its GitHub release after the installers are
  uploaded (the upload step emptied the text on several releases; restored).
- The app starts with the languages chosen in setup, in Read, Compare and Batch (it used to start with Arabic and
  English), and remembers changes.
- Compare pre-selects only engines that can read the chosen languages right now (no more "model not downloaded").
- `hibr catalog` and the Models page list multilingual models first.
- README: a much longer Python section (engines, pages, boxes, images in memory, re-reading an area, searchable
  PDFs, comparing engines, cloud engines, your own server, Hugging Face models, prompts, default cloud models), a
  Future work section, and new screenshots in French, German and Japanese.

## 0.4.1 (18 Dec 2026)

- The app passes its process id to the engine in `HIBR_PARENT_PID` instead of a command-line flag, so a `hibr`
  installed with pip (any version) also stops with the app; no more reading `hibr serve --help` to decide. Fixes the
  failing CI test, where coloured help output split the option name.
- README: what Hibr is, in one line (it works like Ollama, but for OCR), with a note that Hibr is not affiliated
  with Ollama.

## 0.4.0 (18 Dec 2026)

- Desktop installers carry their own Python with Hibr (no engines): install the app and it works, with nothing
  else on the computer. The Windows installer is 37 MB. macOS installers are now for Apple silicon (the bundled
  Python is per chip, and llama.cpp no longer builds for Intel Macs); Intel Macs can `pip install hibr`.
- Engine packs from the app: Models → Engine packs installs an engine's Python packages (Paddle, EasyOCR, RapidOCR,
  docTR, Surya, ...) after showing pip's own download list and size, into `HIBR_HOME/env` on top of the app's
  Python; the engine then restarts from there. The setup screen offers the same for engines that need a pack.
  With a pip install of Hibr the app only shows the command. New `/api/packs` endpoints.
- First-launch setup in the app: pick your languages; Hibr shows the GPU it found and every engine that reads
  them, ranked (one-click downloads first), with size, hardware and licence. Download what you tick, add a cloud
  key instead, or skip; "Run setup again" in Settings. New `GET /api/setup`.
- Choose each cloud provider's model: Settings shows the provider's own model list under its key (only models that
  read images, where the list says so) and takes any typed name; `hibr cloud models|use`, `/api/cloud-models`.
  OpenRouter's list is public, so it shows before a key is added.
- The engine stops by itself when the app that started it ends, even after a crash (`hibr serve --parent-pid`).
- `python -m hibr` works like the `hibr` command.

## 0.3.1 (18 Dec 2026)

- Fixed: on a plain `pip install hibr` (no engine packages), the first-scan recommendation crashed with "No module
  named easyocr" instead of recommending a model. The tests now simulate a clean install.
- First scan on an install without engine packages recommends a model that needs no extra Python package and
  downloads in one step: `lighton-ocr` for English and other European languages, `glm-ocr` for Chinese, Japanese and
  Korean, `typhoon-ocr` for Thai (Arabic keeps `nuqta`). `auto` also uses these when no classic engine is installed.
- Fixed: the hint `pip install "hibr[paddle]"` lost the part in brackets; a first scan without a terminal to answer
  in now prints the `hibr pull` commands instead of an error.

## 0.3.0 (18 Dec 2026)

- Seven document OCR models run locally by llama.cpp, from files published by ggml-org (the llama.cpp team) or the
  models' makers, each with the prompt from its model card: `lighton-ocr`, `glm-ocr`, `minicpm-ocr`,
  `typhoon-ocr`, `dots-ocr`, `deepseek-ocr`, `qianfan-ocr`. Pull them like any model (`hibr pull lighton-ocr`).
- `hf:` models: `hibr pull hf:<org>/<repo>` fetches any GGUF vision model from Hugging Face (Hibr picks the file and
  shows the plan first), then `-m hf:<org>/<repo>` reads with it, offline.
- Editable prompts: every engine that reads with a prompt (the local vision-language models and the cloud chat
  engines) has a default (the model card's, or the llama.cpp example's where llama.cpp expects its own short prompt)
  that you can replace in the app (Prompt button in Read), the CLI (`hibr prompt <engine>`, `hibr run --prompt`)
  or the API (`/api/prompts`, `prompt` in `/api/ocr`). For the cloud engines Hibr's default asks for JSON lines
  with boxes; a prompt that changes that format gives the text without boxes.
- Cloud engines: `groq` (fast vision models), `google-vision` (Google Cloud Vision document OCR with word boxes) and
  `ocr-space` (free key, word boxes).
- Fixed: `hibr run -f json` (and long text lines) printed to a pipe or file was wrapped at the terminal width, which
  broke the JSON.
- Fixed: models pulled from the newer catalog entries now show up in `hibr list` and the app's Installed table.
- Weekly upstream check (`.github/workflows/upstream.yml`, `scripts/check_upstream.py`): every catalog model still
  resolves, and Hibr pulls llama.cpp and a model and reads the sample invoice on Windows, Linux and macOS.

## 0.2.5 (18 Dec 2026)

- First scan: when no installed engine reads the chosen languages, the app shows the recommended model, why, each
  download with its size, the hardware it wants and anything else it needs (a Python package, Tesseract), and
  downloads only after you click; then it reads the file. `hibr run` and `hibr batch` ask the same way in the
  terminal. New `GET /api/recommend`; `/api/ocr` answers 424 with `no_engine` and the languages.
- Fixed: links in the app (user guide, API docs, issues, "Get a key") did not open; the app was allowed to open
  links but not given the web addresses it may open.
- Fixed: `hibr pull llama.cpp` failed since llama.cpp's v1.2.0 release, which has no binaries; Hibr now follows
  the release to the nightly build it names.
- README: `pip install hibr` on its own, and what it can already read.

## 0.2.4 (18 Dec 2026)

- Model cards in the app show what each model reads (languages, with the full list one click away), whether it
  returns boxes or plain text, the hardware it wants and its licence. Paddle, EasyOCR and Tesseract packs are chosen
  from a searchable list of the languages they support, instead of typing codes. `GET /api/catalog` returns these
  facts and `GET /api/engines` the real language lists.
- Read warns when the chosen engine can't read one of the chosen languages, with a button to switch to `auto`.
- Settings: links to the user guide, the local API docs and the issue tracker open in your browser; so do the "Get a key"
  links.
- `paddle:sr` reads Serbian in Cyrillic.
- CLI: `hibr languages <engine>` lists the languages one engine reads, by name, with their codes; `hibr engines`
  shows how many. `-h` works as well as `--help`, and the main help ends with first steps and a link to the guide.
- README: the install steps explain each extra and what `[all]` does and does not include.

## 0.2.3 (18 Dec 2026)

- `auto` reads Chinese (alone or with Latin-script languages) with `rapidocr` first: in the new benchmark it matches
  `paddle` on Chinese forms (character F1 0.990) at about 2 s a page instead of 49 s. Japanese and Korean still
  start with `paddle`.
- Your own model server in the app: Settings has a panel for its address (Ollama, LM Studio, vLLM, llama.cpp) with a
  connection test, and its models appear in every engine menu as `server:<model>`. The address is saved in
  HIBR_HOME and shared with the CLI (`hibr server url`, `hibr server models`) and the API (`GET`/`PUT /api/server`);
  `HIBR_SERVER_URL` still overrides it.
- Replies wrapped in Markdown bold (`**text**`) are read without the markers.
- Releases get a `SHA256SUMS.txt` and GitHub build attestations for every installer
  (`gh attestation verify <file> -R Alaa-Eldeen-Essam/hibr`).
- Code signing policy (`docs/code-signing.md`) for free Windows signing through the SignPath Foundation; the release
  workflow signs the Windows installers once the project is approved and its settings are added.
- Wider benchmark: Arabic and English handwriting (KHATT, IAM), Hindi, Russian printed and handwritten, and Chinese
  and Japanese forms (XFUND), with `gemini` on 30 samples per set. New `scripts/bench_fetch.py` downloads the samples;
  the benchmark now reports failed items instead of stopping.

## 0.2.2 (18 Dec 2026)

- Searchable PDF: Arabic and mixed Arabic-English text now copies and searches in the right order in Chrome, Edge
  and other pdfium-based viewers. Words are placed one by one, each row gets the direction pdfium will read it in,
  and an English and an Arabic line on the same row are handled together. On the sample invoice every line now
  copies and searches intact (before: Arabic phrases came out with their words reversed).
- The app shows an error when a file cannot be saved, instead of doing nothing.
- README: live version badges instead of a fixed version number; full links so the PyPI page works; every desktop
  feature listed; Install section points to the installers for all three systems; CONTRIBUTING asks for docs with
  every change.

## 0.2.1 (18 Dec 2026)

- Edit the text: double-click a line (or ✎) to fix it; Enter saves, Esc cancels, an empty line deletes it. The text
  that comes back from a re-read area can be fixed before you replace. Edited lines are marked in the app and in JSON.
- Save as searchable PDF keeps your edits and replaced areas (new `POST /api/pdf` builds the PDF from a result
  instead of reading the document again).
- Re-read area: the crop is read on a white page, so Surya no longer returns nothing for a dragged box around one
  line, and Tesseract finds more. A single line from an engine without boxes (Nuqta) gets the area as its box.

## 0.2.0 (18 Dec 2026)

- New engines: `claude` (Anthropic SDK; pixel boxes, refusal fallback), `openai`, `openrouter` (Grok, Qwen and
  hundreds more from one key) and `server` for your own OpenAI-compatible server (Ollama, LM Studio, vLLM).
- `auto` routes by script (Arabic, Latin, CJK, other) and hardware, following the benchmark, and says why it chose
  an engine (CLI, API `auto_reason`, app footer).
- `hibr batch <folder>`: every image and PDF in a folder, sub-folders mirrored, finished files skipped, one bad
  file never stops the batch. The app has a Batch view.
- Re-read an area: drag a box on the page (or click ↻ on a line), read it with another engine, replace the lines.
  API: `region` on `/api/ocr`; Python: `OCR.read_region()`.
- Jump to the lines with low confidence from the app footer.
- `keep_raw` / `--raw` / `raw=true`: keep each cloud provider's own response.
- Replies that are not the JSON asked for keep their tables (HTML and Markdown).

## 0.1.0 (17 Dec 2026)

First public preview.

- One Python API, CLI and REST API over 10 OCR engines: Tesseract, PaddleOCR (+ server, fix, v3 variants),
  EasyOCR, RapidOCR, docTR, Surya 2.5, Nuqta Arabic OCR, PaddleOCR-VL, and optional cloud engines Gemini and
  Mistral OCR with your own key.
- `hibr pull / list / rm`: model packages with a download plan (files, sizes, sources) before anything downloads,
  checksum checks, and reuse of copies already on disk.
- `hibr run` and `hibr compare`; output as text, Markdown, JSON with boxes, or searchable PDF (Arabic search works).
- `hibr serve`: local REST API with engines kept loaded between requests.
- Layout for every engine (PP-DocLayoutV3): labels and reading order, right to left on Arabic pages.
- Arabic-Indic digit clean-up and number-line re-reading.
- Desktop app (Tauri): read, compare, manage models, cloud keys; light and dark themes.
