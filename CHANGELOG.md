# Changelog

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
