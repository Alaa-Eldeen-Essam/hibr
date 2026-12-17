# Phase 0: engine smoke test (17 Dec 2026)

**TL;DR:** All 7 engines run on this laptop. No engine read the Arabic line perfectly. Surya came closest (digits
right, one letter wrong). Every classic engine got Arabic-Indic digits wrong.

Test image: `tests/data/invoice_ar_en.png`, one English line and one Arabic line:
`Invoice No. 2025-117  Total: 1,250 EGP` / `فاتورة رقم ١١٧ الإجمالي ١٢٥٠ جنيه`
Run: `python scripts/smoke.py [engine ...]` in conda env `ocrhub`.

| Engine | English | Arabic output | Errors | Time* |
|---|---|---|---|---|
| Surya 2.5 (Q8, llama.cpp) | exact | `فاتورة رقم ١١٧ الإجمالي ١٢٥٠ جنبه` | 1 letter (ي→ب) | 63.7 s |
| Nuqta 0.8B (Q4, llama.cpp) | exact | `فاتورة رقم ١١١٧ الإجمالي ١٢٥٠ جنيه` | 1 extra digit | 95.0 s |
| EasyOCR (ar+en) | exact, split in 2 | `فاتورة رقم` · `١٧` · `الإجمالي ١٢٥٠ جنيه` | `١١٧`→`١٧`, order broken | 17.3 s |
| Tesseract 5.5 (ara+eng) | exact | `فاتورة رقم ١١1 الإجمالي ١75٠١ جنيه` | both numbers wrong | 2.1 s |
| PaddleOCR 3.8 (ar) | exact | `فاتورة رقم الإجمالى١٢٥جنيه` | `١١٧` lost, `١٢٥٠`→`١٢٥`, no spaces | 26.1 s |
| RapidOCR 3.10 | exact | (line skipped) | no Arabic model by default | 5.4 s |
| docTR 1.2 | exact | garbage | Latin-only models | 59.4 s** |

\* One run each, CPU for the Python engines, RTX 3060 via Vulkan for the llama.cpp engines. The time includes model
loading and server start, so it is not throughput. \*\* Includes a 129 MB first-time weight download.

## What this means for Hibr

1. **Arabic digits are the most common failure.** The digit post-processor from `Tessract_OCR_PDF` is worth
   porting (Phase 1).
2. **The vision models (Surya, Nuqta) are the most accurate but the slowest.** Hibr should keep llama-server
   running between requests (`hibr serve`) instead of starting it for each file.
3. **Hibr runs llama-server itself.** Surya 0.24.1's own launcher crashes on Windows (`os.WNOHANG`), so Hibr starts
   the server and points Surya at it (`SURYA_INFERENCE_URL`, `--alias datalab-to/surya-ocr-2.5`). Nuqta uses the
   same runtime.
4. **One image is not a benchmark.** Phase 6 needs a real Arabic test set (for example KITAB-Bench) before the
   README states any accuracy.

## Where things are

| What | Path | Size |
|---|---|---|
| llama.cpp b13413 (Vulkan) | `$HIBR_HOME\llama.cpp` | 77 MB |
| Nuqta + Surya GGUF (HF cache) | `$HIBR_HOME\hf` | 1.5 GB |
| EasyOCR weights (md5 verified) | `$HIBR_HOME\easyocr` | 300 MB |
| Paddle models (older) | `~\.paddlex\official_models` | 2.2 GB |
| docTR weights | `~\.cache\doctr\models` | 129 MB |

Licence note: Surya's weights use a restrictive OpenRAIL licence. Hibr pulls them only when the user asks and never
bundles them.
