# Changelog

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
