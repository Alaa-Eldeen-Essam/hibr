from .base import Engine
from .classic import DocTR, EasyOCR, Paddle, RapidOCR, Tesseract
from .cloud import Claude, Gemini, GoogleVision, Groq, MistralOCR, OCRSpace, OpenAI, OpenRouter, Server
from .vlm import GGUF_OCR, HFModel, Nuqta, PaddleVL, Surya

ENGINES: dict[str, type[Engine]] = {e.name: e for e in (Tesseract, Paddle, EasyOCR, RapidOCR, DocTR, Surya, Nuqta, PaddleVL,
                                                     *GGUF_OCR, HFModel, Gemini, MistralOCR, Claude, OpenAI, OpenRouter, Groq, GoogleVision,
                                                     OCRSpace, Server)}

# "auto" never uses a cloud engine: a page only leaves the computer when the user picks one by name.
# It tries these in order and uses the first that is installed, has its model pulled and reads every language.
# The order follows docs/benchmark.md (Arabic: KITAB-Bench samples; English: FUNSD) and each engine's languages.
AUTO_RULES = {
    "arabic": [("surya", "second-lowest Arabic error rate, and the only Arabic engine that also returns lines, boxes "
                         "and tables (nuqta has the lowest error rate, but plain text)"),
               ("nuqta", "lowest error rate on all three Arabic benchmark sets (plain text, no boxes)"),
               ("easyocr", "third on the Arabic benchmark; runs on any CPU"),
               ("paddle", "reads Arabic on any CPU"),
               ("tesseract", "fastest; reads 100+ languages")],
    "latin_gpu": [("surya", "accurate on English forms and fast with a GPU"),
                  ("paddle", "most accurate on English forms (slow without a GPU)"),
                  ("rapidocr", "close to the best on English forms, fast on CPU"),
                  ("doctr", "close to the best on English forms, fastest"),
                  ("easyocr", "reads 80+ languages"), ("tesseract", "fastest; reads 100+ languages"),
                  ("lighton-ocr", "reads whole pages and tables; needs no extra Python package (runs on llama.cpp)"), ("glm-ocr", "Chinese, English and 6 more languages; needs no extra Python package (runs on llama.cpp)")],
    "latin_cpu": [("rapidocr", "close to the best on English forms at about 1 s a page on CPU"),
                  ("doctr", "close to the best on English forms, fastest on CPU"),
                  ("paddle", "most accurate on English forms, but slow on CPU"),
                  ("easyocr", "reads 80+ languages"), ("tesseract", "fastest; reads 100+ languages"),
                  ("surya", "accurate, but slow without a GPU"), ("lighton-ocr", "reads whole pages and tables; needs no extra Python package (runs on llama.cpp)"), ("glm-ocr", "Chinese, English and 6 more languages; needs no extra Python package (runs on llama.cpp)")],
    "chinese": [("rapidocr", "as accurate as paddle on Chinese forms and about 20 times faster"),
                ("paddle", "most accurate on Chinese forms, but slow on CPU"),
                ("surya", "reads 90+ languages"), ("easyocr", "reads CJK and mixed scripts"),
                ("tesseract", "reads 100+ languages"), ("glm-ocr", "Chinese, English and 6 more languages; needs no extra Python package (runs on llama.cpp)"), ("lighton-ocr", "reads whole pages and tables; needs no extra Python package (runs on llama.cpp)")],
    "cjk": [("paddle", "most accurate on Japanese forms; built for Chinese, Japanese and Korean"), ("rapidocr", "fast Chinese and English on CPU"),
            ("easyocr", "reads CJK and mixed scripts"), ("surya", "reads 90+ languages"),
            ("tesseract", "reads 100+ languages"), ("glm-ocr", "Chinese, English and 6 more languages; needs no extra Python package (runs on llama.cpp)"), ("lighton-ocr", "reads whole pages and tables; needs no extra Python package (runs on llama.cpp)")],
    "other": [("paddle", "reads 110 languages"), ("easyocr", "reads 80+ languages, mixed scripts in one pass"),
              ("surya", "reads 90+ languages"), ("tesseract", "reads 100+ languages"), ("typhoon-ocr", "Thai and English documents; needs no extra Python package (runs on llama.cpp)")],
}


def auto_order(langs: list[str], gpu: bool) -> list[tuple[str, str]]:
    """(engine, reason) in the order "auto" tries them for these languages."""
    from ..languages import script_group

    group = script_group(langs)
    if group == "latin":
        group = "latin_gpu" if gpu else "latin_cpu"
    return AUTO_RULES[group]


__all__ = ["Engine", "ENGINES", "AUTO_RULES", "auto_order", *ENGINES]
