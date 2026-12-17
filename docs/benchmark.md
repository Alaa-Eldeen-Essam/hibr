# Benchmark

Measured with `scripts/benchmark.py` on Windows 11, NVIDIA GeForce RTX 3060 Laptop GPU, Hibr 0.1.0.dev0. Lower CER/WER is better; higher word F1 is better. Time = median seconds per item with the model already loaded (Surya and Nuqta run on the GPU through llama.cpp; the other engines on the CPU).

These are samples, not the full test sets, so treat small differences as noise.

## hindawi: Arabic book pages (50 samples)

| Engine | CER | CER* (no diacritics) | WER | s / item |
|---|---|---|---|---|
| `nuqta` | 0.043 | 0.037 | 0.135 | 1.83 |
| `surya` | 0.090 | 0.070 | 0.283 | 5.34 |
| `easyocr` | 0.195 | 0.173 | 0.597 | 1.21 |
| `paddle` | 0.204 | 0.187 | 0.497 | 3.1 |
| `tesseract` | 0.324 | 0.314 | 0.495 | 0.37 |

## patsocr: Arabic printed lines (100 samples)

| Engine | CER | CER* (no diacritics) | WER | s / item |
|---|---|---|---|---|
| `nuqta` | 0.014 | 0.013 | 0.050 | 0.56 |
| `surya` | 0.057 | 0.035 | 0.128 | 0.64 |
| `easyocr` | 0.066 | 0.066 | 0.245 | 0.14 |
| `tesseract` | 0.127 | 0.125 | 0.296 | 0.11 |
| `paddle` | 0.235 | 0.234 | 0.366 | 0.84 |

## isippt: Arabic slide lines (100 samples)

| Engine | CER | CER* (no diacritics) | WER | s / item |
|---|---|---|---|---|
| `nuqta` | 0.088 | 0.082 | 0.259 | 0.49 |
| `easyocr` | 0.332 | 0.326 | 0.645 | 0.07 |
| `tesseract` | 0.421 | 0.416 | 0.630 | 0.11 |
| `paddle` | 0.627 | 0.626 | 0.854 | 0.7 |
| `surya` | 15.457 | 15.442 | 2.381 | 0.4 |

Surya's isippt score comes from one item: a slide whose reference text is a single character, where Surya returned 1,538 characters of repeated text. Without that item its CER is 0.078; its median CER is 0.0.

## funsd: English scanned forms (50 samples)

| Engine | Word F1 | s / item |
|---|---|---|
| `paddle` | 0.809 | 22.24 |
| `rapidocr` | 0.772 | 1.37 |
| `surya` | 0.759 | 3.61 |
| `doctr` | 0.757 | 0.23 |
| `paddle:server` | 0.674 | 34.13 |
| `tesseract` | 0.555 | 0.48 |
| `easyocr` | 0.468 | 1.2 |

Data: KITAB-Bench OCR track (MIT, Heakl et al., ACL Findings 2025) and the FUNSD test set (Jaume et al., 2019; research use). The images are not redistributed here.
