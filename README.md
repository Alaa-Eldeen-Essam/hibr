<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/hibr-wordmark-dark.svg">
    <img src="assets/logo/hibr-wordmark-light.svg" alt="Hibr (حبر)" width="420">
  </picture>
</p>

<p align="center"><b>Pull, run and compare OCR models locally. Arabic-first, every language.</b></p>

> Status: early prototype (Phase 2 of 6). Expect breaking changes.

Hibr gives every OCR engine one interface. Install the engines you want, then read images and PDFs with
any of them through the same API, and compare the results.

## Command line

```bash
hibr catalog                          # what you can pull
hibr pull nuqta                       # shows every file and its size, then asks
hibr pull tesseract:ar+fr             # any of 100+ languages
hibr list                             # installed models
hibr run invoice.pdf -l ar,en         # best installed engine for the languages
hibr run scan.png -m surya -f md      # pick the engine and the output format
hibr compare scan.png -m surya,nuqta,tesseract -l ar,en
hibr rm nuqta
```

Hibr never downloads a model silently. `hibr pull` lists the files, sizes and sources first, verifies each file
after download, and reuses copies that already exist on disk (for example an existing Hugging Face or PaddleX
cache) instead of downloading them again.

## Python

```python
from hibr import OCR

result = OCR("surya", langs="ar,en").read("invoice.pdf")
print(result.text)           # plain text
print(result.to_markdown())  # Markdown (headings from layout-aware engines)
print(result.to_json())      # lines with boxes and confidences
```

`OCR("auto", langs="ar")` picks the best installed engine for the languages.

## Engines

| Engine | Strength | Licence |
|---|---|---|
| `surya` | Layout + reading order + text, 90+ languages | Code Apache-2.0, weights modified OpenRAIL-M |
| `nuqta` | Arabic, keeps visible tashkeel | Apache-2.0 |
| `paddle` | 80+ languages, fast | Apache-2.0 |
| `easyocr` | 80+ languages, mixed scripts in one pass | Apache-2.0 |
| `tesseract` | 100+ languages, fastest | Apache-2.0 |
| `rapidocr` | Fastest CPU engine (Chinese + English) | Apache-2.0 |
| `doctr` | Latin-script documents | Apache-2.0 |

Models are stored in `HIBR_HOME` (default `~/.hibr`).

Hibr grew out of the earlier experiments in
[Tessract_OCR_PDF](https://github.com/Alaa-Eldeen-Essam/Tessract_OCR_PDF).

## Licence

Apache-2.0. Each engine and model keeps its own licence (see the table above).

## Logo

The logo files are in `assets/logo/` and are rebuilt with `python scripts/build_logo.py`.
Fonts: Inter and Noto Kufi Arabic (SIL Open Font License), converted to outlines.
