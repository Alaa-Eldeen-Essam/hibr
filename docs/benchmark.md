# Benchmark

Measured with `scripts/benchmark.py` on Windows 11 with an NVIDIA GeForce RTX 3060 Laptop GPU. Lower CER/WER is better; higher F1 is better. Accuracy is from Hibr 0.10.1, except `gemini`, which was run with Hibr 0.2.2. `+basic` means the page was cleaned first (`--clean basic`).

Time = median seconds per item with the model already loaded, from an earlier full-speed run with Hibr 0.2.2 (Surya and Nuqta on the GPU through llama.cpp, the other engines on the CPU). A dash means the speed has not been measured at full speed yet.

These are samples, not the full test sets, so treat small differences as noise.

## hindawi: Arabic book pages (50 samples; cloud engines 30)

| Engine | CER | CER* (no diacritics) | WER | s / item |
|---|---|---|---|---|
| `gemini` | 0.040 | 0.021 | 0.132 | 3.35 |
| `nuqta` | 0.043 | 0.037 | 0.133 | 1.83 |
| `surya` | 0.091 | 0.070 | 0.283 | 5.34 |
| `easyocr` | 0.195 | 0.173 | 0.597 | 1.21 |
| `paddle` | 0.204 | 0.187 | 0.497 | 3.1 |
| `tesseract` | 0.324 | 0.314 | 0.495 | 0.37 |

## patsocr: Arabic printed lines (100 samples; cloud engines 30)

| Engine | CER | CER* (no diacritics) | WER | s / item |
|---|---|---|---|---|
| `nuqta` | 0.014 | 0.013 | 0.050 | 0.56 |
| `surya` | 0.063 | 0.035 | 0.138 | 0.64 |
| `easyocr` | 0.066 | 0.066 | 0.245 | 0.14 |
| `tesseract` | 0.127 | 0.125 | 0.296 | 0.11 |
| `paddle` | 0.236 | 0.234 | 0.366 | 0.84 |
| `gemini` | 0.305 | 0.305 | 0.348 | 1.38 |

## isippt: Arabic slide lines (100 samples; cloud engines 30)

| Engine | CER | CER* (no diacritics) | WER | s / item |
|---|---|---|---|---|
| `surya` | 0.087 | 0.072 | 0.231 | 0.4 |
| `nuqta` | 0.088 | 0.082 | 0.259 | 0.49 |
| `gemini` | 0.288 | 0.284 | 0.398 | 1.37 |
| `easyocr` | 0.332 | 0.326 | 0.645 | 0.07 |
| `tesseract` | 0.421 | 0.416 | 0.630 | 0.11 |
| `paddle` | 0.627 | 0.626 | 0.854 | 0.7 |

## khatt: Arabic handwriting lines (100 samples; cloud engines 30)

| Engine | CER | CER* (no diacritics) | WER | s / item |
|---|---|---|---|---|
| `nuqta` | 0.149 | 0.147 | 0.465 | 0.54 |
| `gemini` | 0.323 | 0.320 | 0.596 | 1.77 |
| `surya` | 0.342 | 0.283 | 0.801 | 0.69 |
| `easyocr` | 0.474 | 0.471 | 1.037 | 0.22 |
| `paddle` | 0.531 | 0.529 | 0.897 | 1.39 |
| `tesseract` | 0.700 | 0.697 | 1.139 | 0.15 |

## funsd: English scanned forms (50 samples; cloud engines 30)

| Engine | Word F1 | s / item |
|---|---|---|
| `minicpm-ocr+basic` | 0.825 | – |
| `minicpm-ocr` | 0.824 | – |
| `glm-ocr+basic` | 0.813 | – |
| `glm-ocr` | 0.812 | – |
| `paddle` | 0.808 | 22.24 |
| `gemini` | 0.780 | 4.59 |
| `rapidocr` | 0.772 | 1.37 |
| `typhoon-ocr+basic` | 0.768 | – |
| `surya` | 0.765 | 3.61 |
| `rapidocr+basic` | 0.765 | – |
| `surya+basic` | 0.760 | – |
| `typhoon-ocr` | 0.760 | – |
| `doctr` | 0.757 | 0.23 |
| `lighton-ocr` | 0.752 | – |
| `doctr+basic` | 0.750 | – |
| `lighton-ocr+basic` | 0.747 | – |
| `paddle:server` | 0.673 | 34.13 |
| `tesseract` | 0.555 | 0.48 |
| `tesseract+basic` | 0.550 | – |
| `easyocr` | 0.468 | 1.2 |
| `easyocr+basic` | 0.458 | – |

## iam: English handwriting lines (100 samples; cloud engines 30)

| Engine | CER | WER | s / item |
|---|---|---|---|
| `gemini` | 0.036 | 0.233 | 1.53 |
| `minicpm-ocr` | 0.052 | 0.313 | – |
| `glm-ocr` | 0.053 | 0.302 | – |
| `lighton-ocr` | 0.069 | 0.332 | – |
| `surya` | 0.076 | 0.346 | 0.35 |
| `typhoon-ocr` | 0.108 | 0.345 | – |
| `paddle` | 0.196 | 0.509 | 1.95 |
| `rapidocr` | 0.352 | 0.667 | 1.01 |
| `doctr` | 0.464 | 0.909 | 0.07 |
| `easyocr` | 0.515 | 0.993 | 0.12 |
| `tesseract` | 0.570 | 0.889 | 0.23 |

## hindi: Hindi printed lines (Devanagari) (100 samples; cloud engines 30)

| Engine | CER | WER | s / item |
|---|---|---|---|
| `gemini` | 0.063 | 0.094 | 1.24 |
| `paddle` | 0.095 | 0.280 | 0.45 |
| `surya` | 0.163 | 0.232 | 0.28 |
| `easyocr` | 0.216 | 0.534 | 0.04 |
| `tesseract` | 0.242 | 0.333 | 0.11 |

## ru_printed: Russian printed lines (Cyrillic), a synthetic stress test: mixed fonts, letter-spacing, distorted words (50 samples; cloud engines 30)

| Engine | CER | WER | s / item |
|---|---|---|---|
| `surya` | 0.446 | 0.844 | 3.27 |
| `paddle` | 0.507 | 0.879 | 4.03 |
| `gemini` | 0.550 | 1.260 | 4.35 |
| `easyocr` | 0.616 | 0.960 | 1.19 |
| `glm-ocr` | 0.648 | 0.824 | – |
| `tesseract` | 0.655 | 0.841 | 0.45 |

## ru_hand: Russian handwritten words (Cyrillic) (100 samples; cloud engines 30)

| Engine | CER | WER | s / item |
|---|---|---|---|
| `gemini` | 0.344 | 0.528 | 3.81 |
| `surya` | 0.559 | 0.965 | 0.2 |
| `glm-ocr` | 0.753 | 1.098 | – |
| `paddle` | 0.845 | 1.007 | 0.37 |
| `easyocr` | 0.892 | 1.577 | 0.04 |
| `tesseract` | 0.997 | 1.447 | 0.25 |

## xfund_zh: Chinese scanned forms (50 samples; cloud engines 30)

| Engine | Character F1 | s / item |
|---|---|---|
| `rapidocr` | 0.990 | 2.35 |
| `paddle` | 0.990 | 49.13 |
| `paddle:server` | 0.990 | 56.93 |
| `glm-ocr` | 0.945 | – |
| `surya` | 0.909 | 7.49 |
| `gemini` | 0.903 | 6.36 |
| `lighton-ocr` | 0.883 | – |
| `easyocr` | 0.867 | 2.62 |
| `minicpm-ocr` | 0.807 | – |
| `tesseract` | 0.743 | 2.78 |

## xfund_ja: Japanese scanned forms (50 samples; cloud engines 30)

| Engine | Character F1 | s / item |
|---|---|---|
| `paddle` | 0.974 | 53.59 |
| `paddle:server` | 0.962 | 71.87 |
| `glm-ocr` | 0.922 | – |
| `surya` | 0.918 | 6.09 |
| `easyocr` | 0.887 | 2.85 |
| `lighton-ocr` | 0.863 | – |
| `gemini` | 0.828 | 8.73 |
| `tesseract` | 0.816 | 2.69 |

## funsd_tilt: English scanned forms, tilted 2-10 degrees (50 samples; cloud engines 30)

| Engine | Word F1 | s / item |
|---|---|---|
| `minicpm-ocr+basic` | 0.808 | – |
| `minicpm-ocr` | 0.807 | – |
| `glm-ocr` | 0.791 | – |
| `glm-ocr+basic` | 0.779 | – |
| `typhoon-ocr+basic` | 0.773 | – |
| `paddle` | 0.770 | – |
| `typhoon-ocr` | 0.770 | – |
| `paddle+basic` | 0.768 | – |
| `surya` | 0.758 | – |
| `lighton-ocr` | 0.745 | – |
| `surya+basic` | 0.738 | – |
| `rapidocr+basic` | 0.737 | – |
| `lighton-ocr+basic` | 0.729 | – |
| `rapidocr` | 0.726 | – |
| `doctr` | 0.675 | – |
| `doctr+basic` | 0.665 | – |
| `tesseract+basic` | 0.466 | – |
| `easyocr+basic` | 0.379 | – |
| `easyocr` | 0.372 | – |
| `tesseract` | 0.222 | – |

## funsd_faint: English scanned forms, faint and noisy (50 samples; cloud engines 30)

| Engine | Word F1 | s / item |
|---|---|---|
| `minicpm-ocr+basic` | 0.804 | – |
| `minicpm-ocr` | 0.803 | – |
| `glm-ocr+basic` | 0.796 | – |
| `glm-ocr` | 0.785 | – |
| `typhoon-ocr` | 0.777 | – |
| `typhoon-ocr+basic` | 0.771 | – |
| `paddle` | 0.752 | – |
| `paddle+basic` | 0.749 | – |
| `surya` | 0.739 | – |
| `surya+basic` | 0.735 | – |
| `lighton-ocr` | 0.731 | – |
| `lighton-ocr+basic` | 0.723 | – |
| `rapidocr` | 0.722 | – |
| `rapidocr+basic` | 0.705 | – |
| `doctr` | 0.701 | – |
| `doctr+basic` | 0.696 | – |
| `tesseract` | 0.482 | – |
| `tesseract+basic` | 0.435 | – |
| `easyocr+basic` | 0.405 | – |
| `easyocr` | 0.366 | – |

## funsd_photo: English scanned forms, photographed (perspective, uneven light) (50 samples; cloud engines 30)

| Engine | Word F1 | s / item |
|---|---|---|
| `glm-ocr` | 0.772 | – |
| `minicpm-ocr` | 0.770 | – |
| `minicpm-ocr+basic` | 0.759 | – |
| `glm-ocr+basic` | 0.758 | – |
| `typhoon-ocr` | 0.756 | – |
| `typhoon-ocr+basic` | 0.742 | – |
| `paddle` | 0.725 | – |
| `surya` | 0.711 | – |
| `lighton-ocr+basic` | 0.708 | – |
| `lighton-ocr` | 0.707 | – |
| `surya+basic` | 0.693 | – |
| `paddle+basic` | 0.652 | – |
| `rapidocr` | 0.641 | – |
| `rapidocr+basic` | 0.605 | – |
| `doctr` | 0.570 | – |
| `doctr+basic` | 0.490 | – |
| `easyocr` | 0.192 | – |
| `easyocr+basic` | 0.142 | – |
| `tesseract` | 0.113 | – |
| `tesseract+basic` | 0.072 | – |

## hindawi_tilt: Arabic book pages, tilted 2-10 degrees (50 samples; cloud engines 30)

| Engine | CER | CER* (no diacritics) | WER | s / item |
|---|---|---|---|---|
| `nuqta+basic` | 0.063 | 0.053 | 0.175 | – |
| `nuqta` | 0.063 | 0.056 | 0.169 | – |
| `surya+basic` | 0.096 | 0.069 | 0.294 | – |
| `surya` | 0.102 | 0.079 | 0.298 | – |
| `easyocr+basic` | 0.204 | 0.178 | 0.574 | – |
| `paddle+basic` | 0.251 | 0.229 | 0.551 | – |
| `paddle` | 0.286 | 0.268 | 0.545 | – |
| `tesseract+basic` | 0.330 | 0.319 | 0.537 | – |
| `easyocr` | 0.660 | 0.657 | 0.930 | – |
| `tesseract` | 0.725 | 0.720 | 0.831 | – |

## xfund_zh_tilt: Chinese scanned forms, tilted 2-10 degrees (50 samples; cloud engines 30)

| Engine | Character F1 | s / item |
|---|---|---|
| `rapidocr+basic` | 0.995 | – |
| `rapidocr` | 0.995 | – |
| `paddle+basic` | 0.994 | – |
| `paddle` | 0.993 | – |
| `glm-ocr+basic` | 0.951 | – |
| `glm-ocr` | 0.915 | – |
| `surya+basic` | 0.910 | – |
| `surya` | 0.903 | – |
| `lighton-ocr+basic` | 0.878 | – |
| `easyocr+basic` | 0.871 | – |
| `minicpm-ocr+basic` | 0.851 | – |
| `lighton-ocr` | 0.843 | – |
| `minicpm-ocr` | 0.811 | – |
| `easyocr` | 0.801 | – |
| `tesseract+basic` | 0.776 | – |
| `tesseract` | 0.356 | – |

## Languages Hibr has not measured

For any other language, `auto` ranks the engines by published results for the model versions Hibr runs:

- [MDPBench](https://github.com/Yuliang-Liu/MultimodalOCR/tree/main/MDPBench): independent, whole pages in 17 languages
  (dots.ocr, PaddleOCR-VL, GLM-OCR, LightOnOCR-2, DeepSeek-OCR). Typhoon OCR 2's Thai result on it is from
  [its makers](https://huggingface.co/typhoon-ai/typhoon-ocr2-2b).
- [GlotOCR Bench](https://arxiv.org/abs/2604.12978): independent, by script (dots.ocr, PaddleOCR-VL), where MDPBench has no result.
- [Surya's results for 91 languages](https://github.com/datalab-to/surya/blob/master/static/docs/multilingual.md): from its makers.
- [PaddleOCR's results by script](https://github.com/PaddlePaddle/PaddleOCR/blob/main/docs/version3.x/algorithm/PP-OCRv5/PP-OCRv5_multi_languages.en.md):
  from its makers.

These tests differ, so the order is a guide, not a measurement. Engines that return line boxes win close calls, an engine that
scores under 50 comes after the general ones, and without a GPU the fast engines come first. Persian, Urdu and other languages in
Arabic script follow Hibr's Arabic results. The numbers are in
[official.py](https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/src/hibr/official.py).

## Data

KITAB-Bench OCR track incl. KHATT handwriting (MIT, Heakl et al., ACL Findings 2025); FUNSD test (Jaume et al., 2019; research use); IAM handwriting lines (Marti and Bunke, 2002; research use, via Teklia/IAM-line); OCR-Bench1000-Hindi (MIT); russian_ocr_small (CC BY 4.0); XFUND validation forms (Xu et al., 2022; research use). Samples are spread evenly over each split (`scripts/bench_fetch.py`). The images are not redistributed here.
