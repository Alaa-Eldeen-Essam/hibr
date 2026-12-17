# Hibr (حبر)

**Pull, run and compare OCR models locally. Arabic-first, every language.**

> Status: early prototype (Phase 1 of 6). Expect breaking changes.

Hibr gives every OCR engine one interface. Install the engines you want, then read images and PDFs with
any of them through the same API, and compare the results.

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

Models are stored in `HIBR_HOME` (default `~/.hibr`). Hibr never downloads a model silently.

Hibr grew out of the earlier experiments in
[Tessract_OCR_PDF](https://github.com/Alaa-Eldeen-Essam/Tessract_OCR_PDF).

## Licence

Apache-2.0. Each engine and model keeps its own licence (see the table above).
