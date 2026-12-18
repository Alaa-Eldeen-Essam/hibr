# Benchmark

Measured with `scripts/benchmark.py` on Windows 11, NVIDIA GeForce RTX 3060 Laptop GPU, Hibr 0.2.2. Lower CER/WER is better; higher word F1 is better. Time = median seconds per item with the model already loaded (Surya and Nuqta run on the GPU through llama.cpp; the other engines on the CPU).

These are samples, not the full test sets, so treat small differences as noise.

## hindawi: Arabic book pages (50 samples; cloud engines 30)

| Engine | CER | CER* (no diacritics) | WER | s / item |
|---|---|---|---|---|
| `gemini` | 0.040 | 0.021 | 0.132 | 3.35 |
| `nuqta` | 0.043 | 0.037 | 0.135 | 1.83 |
| `surya` | 0.090 | 0.070 | 0.283 | 5.34 |
| `easyocr` | 0.195 | 0.173 | 0.597 | 1.21 |
| `paddle` | 0.204 | 0.187 | 0.497 | 3.1 |
| `tesseract` | 0.324 | 0.314 | 0.495 | 0.37 |

## patsocr: Arabic printed lines (100 samples; cloud engines 30)

| Engine | CER | CER* (no diacritics) | WER | s / item |
|---|---|---|---|---|
| `nuqta` | 0.014 | 0.013 | 0.050 | 0.56 |
| `surya` | 0.057 | 0.035 | 0.128 | 0.64 |
| `easyocr` | 0.066 | 0.066 | 0.245 | 0.14 |
| `tesseract` | 0.127 | 0.125 | 0.296 | 0.11 |
| `paddle` | 0.235 | 0.234 | 0.366 | 0.84 |
| `gemini` | 0.305 | 0.305 | 0.348 | 1.38 |

## isippt: Arabic slide lines (100 samples; cloud engines 30)

| Engine | CER | CER* (no diacritics) | WER | s / item |
|---|---|---|---|---|
| `nuqta` | 0.088 | 0.082 | 0.259 | 0.49 |
| `gemini` | 0.288 | 0.284 | 0.398 | 1.37 |
| `easyocr` | 0.332 | 0.326 | 0.645 | 0.07 |
| `tesseract` | 0.421 | 0.416 | 0.630 | 0.11 |
| `paddle` | 0.627 | 0.626 | 0.854 | 0.7 |
| `surya` | 15.457 | 15.442 | 2.381 | 0.4 |

## khatt: Arabic handwriting lines (100 samples; cloud engines 30)

| Engine | CER | CER* (no diacritics) | WER | s / item |
|---|---|---|---|---|
| `nuqta` | 0.153 | 0.150 | 0.468 | 0.54 |
| `surya` | 0.341 | 0.282 | 0.799 | 0.69 |
| `gemini` | 0.323 | 0.320 | 0.596 | 1.77 |
| `easyocr` | 0.474 | 0.471 | 1.037 | 0.22 |
| `paddle` | 0.531 | 0.528 | 0.897 | 1.39 |
| `tesseract` | 0.700 | 0.697 | 1.139 | 0.15 |

## funsd: English scanned forms (50 samples; cloud engines 30)

| Engine | Word F1 | s / item |
|---|---|---|
| `paddle` | 0.809 | 22.24 |
| `gemini` | 0.780 | 4.59 |
| `rapidocr` | 0.772 | 1.37 |
| `surya` | 0.759 | 3.61 |
| `doctr` | 0.757 | 0.23 |
| `paddle:server` | 0.674 | 34.13 |
| `tesseract` | 0.555 | 0.48 |
| `easyocr` | 0.468 | 1.2 |

## iam: English handwriting lines (100 samples; cloud engines 30)

| Engine | CER | WER | s / item |
|---|---|---|---|
| `gemini` | 0.036 | 0.233 | 1.53 |
| `surya` | 0.076 | 0.346 | 0.35 |
| `paddle` | 0.196 | 0.509 | 1.95 |
| `rapidocr` | 0.352 | 0.667 | 1.01 |
| `doctr` | 0.464 | 0.909 | 0.07 |
| `easyocr` | 0.516 | 0.993 | 0.12 |
| `tesseract` | 0.570 | 0.889 | 0.23 |

## hindi: Hindi printed lines (Devanagari) (100 samples; cloud engines 30)

| Engine | CER | WER | s / item |
|---|---|---|---|
| `gemini` | 0.063 | 0.094 | 1.24 |
| `paddle` | 0.095 | 0.279 | 0.45 |
| `surya` | 0.160 | 0.232 | 0.28 |
| `easyocr` | 0.216 | 0.534 | 0.04 |
| `tesseract` | 0.242 | 0.333 | 0.11 |

## ru_printed: Russian printed lines (Cyrillic), a synthetic stress test: mixed fonts, letter-spacing, distorted words (50 samples; cloud engines 30)

| Engine | CER | WER | s / item |
|---|---|---|---|
| `surya` | 0.447 | 0.845 | 3.27 |
| `paddle` | 0.506 | 0.878 | 4.03 |
| `gemini` | 0.550 | 1.260 | 4.35 |
| `easyocr` | 0.616 | 0.960 | 1.19 |
| `tesseract` | 0.655 | 0.841 | 0.45 |

## ru_hand: Russian handwritten words (Cyrillic) (100 samples; cloud engines 30)

| Engine | CER | WER | s / item |
|---|---|---|---|
| `gemini` | 0.344 | 0.528 | 3.81 |
| `surya` | 0.562 | 0.965 | 0.2 |
| `paddle` | 0.846 | 1.007 | 0.37 |
| `easyocr` | 0.892 | 1.577 | 0.04 |
| `tesseract` | 0.997 | 1.447 | 0.25 |

## xfund_zh: Chinese scanned forms (50 samples; cloud engines 30)

| Engine | Character F1 | s / item |
|---|---|---|
| `rapidocr` | 0.990 | 2.35 |
| `paddle` | 0.990 | 49.13 |
| `paddle:server` | 0.989 | 56.93 |
| `surya` | 0.908 | 7.49 |
| `gemini` | 0.903 | 6.36 |
| `easyocr` | 0.867 | 2.62 |
| `tesseract` | 0.743 | 2.78 |

## xfund_ja: Japanese scanned forms (50 samples; cloud engines 30)

| Engine | Character F1 | s / item |
|---|---|---|
| `paddle` | 0.974 | 53.59 |
| `paddle:server` | 0.962 | 71.87 |
| `surya` | 0.918 | 6.09 |
| `easyocr` | 0.887 | 2.85 |
| `gemini` | 0.828 | 8.73 |
| `tesseract` | 0.816 | 2.69 |

Data: KITAB-Bench OCR track incl. KHATT handwriting (MIT, Heakl et al., ACL Findings 2025); FUNSD test (Jaume et al., 2019; research use); IAM handwriting lines (Marti and Bunke, 2002; research use, via Teklia/IAM-line); OCR-Bench1000-Hindi (MIT); russian_ocr_small (CC BY 4.0); XFUND validation forms (Xu et al., 2022; research use). Samples are spread evenly over each split (`scripts/bench_fetch.py`). The images are not redistributed here.
