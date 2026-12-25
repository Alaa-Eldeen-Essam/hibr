from .base import Engine
from .classic import DocTR, EasyOCR, Paddle, RapidOCR, Tesseract
from .cloud import Claude, Gemini, GoogleVision, Groq, MistralOCR, OCRSpace, OpenAI, OpenRouter, Server
from .vlm import GGUF_OCR, HFModel, Nuqta, PaddleVL, Surya

ENGINES: dict[str, type[Engine]] = {e.name: e for e in (Tesseract, Paddle, EasyOCR, RapidOCR, DocTR, Surya, Nuqta, PaddleVL,
                                                     *GGUF_OCR, HFModel, Gemini, MistralOCR, Claude, OpenAI, OpenRouter, Groq, GoogleVision,
                                                     OCRSpace, Server)}

# "auto" never uses a cloud engine: a page only leaves the computer when the user picks one by name.
# It tries the engines in order and uses the first that is installed, has its model pulled and reads every language.
# Languages in docs/benchmark.md follow Hibr's own results; the others follow published results (hibr/official.py).
_WHOLE = "reads whole pages and tables; needs no extra Python package (runs on llama.cpp)"
AUTO_RULES = {
    "arabic": [("surya", "second-lowest Arabic error rate, and the only accurate Arabic engine that also returns lines, boxes "
                         "and tables (nuqta has the lowest error rate, but plain text)"),
               ("nuqta", "lowest error rate on Arabic books, lines and handwriting (plain text, no boxes)"),
               ("easyocr", "third on the Arabic benchmark; runs on any CPU"),
               ("paddle", "reads Arabic on any CPU"),
               ("tesseract", "fastest; reads 100+ languages")],
    "english_gpu": [("surya", "accurate on English forms and handwriting, with boxes, and fast with a GPU"),
                    ("paddle", "best of the engines with line boxes on English forms (slow without a GPU)"),
                    ("rapidocr", "close to the best on English forms, fast on CPU"),
                    ("doctr", "close to the best on English forms, fastest"),
                    ("minicpm-ocr", "most accurate on English forms and handwriting (text without line boxes)"),
                    ("glm-ocr", "second on English forms and handwriting (text without line boxes)"),
                    ("lighton-ocr", _WHOLE), ("tesseract", "fastest; reads 100+ languages"), ("easyocr", "reads 80+ languages"),
                    ("typhoon-ocr", "reads English and Thai pages (text without line boxes)")],
    "english_cpu": [("rapidocr", "close to the best on English forms at about 1 s a page on CPU"),
                    ("doctr", "close to the best on English forms, fastest on CPU"),
                    ("paddle", "best of the engines with line boxes on English forms, but slow on CPU"),
                    ("tesseract", "fastest; reads 100+ languages"), ("easyocr", "reads 80+ languages"),
                    ("surya", "accurate, but slow without a GPU"),
                    ("minicpm-ocr", "most accurate on English forms and handwriting, but slow without a GPU"),
                    ("glm-ocr", "second on English forms and handwriting, but slow without a GPU"), ("lighton-ocr", _WHOLE),
                    ("typhoon-ocr", "reads English and Thai pages, but slow without a GPU")],
    "chinese": [("rapidocr", "as accurate as paddle on Chinese forms and about 20 times faster"),
                ("paddle", "most accurate on Chinese forms, but slow on CPU"),
                ("surya", "third on Chinese forms with line boxes; reads 90+ languages"),
                ("glm-ocr", "close to the best on Chinese forms (text without line boxes)"),
                ("lighton-ocr", _WHOLE), ("easyocr", "reads CJK and mixed scripts"),
                ("minicpm-ocr", "reads Chinese and English pages (text without line boxes)"),
                ("tesseract", "reads 100+ languages")],
    "japanese": [("paddle", "most accurate on Japanese forms"), ("surya", "second on Japanese forms with line boxes"),
                 ("glm-ocr", "second on Japanese forms (text without line boxes)"), ("easyocr", "reads CJK and mixed scripts"),
                 ("lighton-ocr", _WHOLE), ("tesseract", "reads 100+ languages")],
    "hindi": [("paddle", "lowest error rate of the local engines on Hindi lines"), ("surya", "second on Hindi lines"),
              ("easyocr", "third on Hindi lines; runs on any CPU"), ("tesseract", "fourth on Hindi lines; fastest")],
    "russian": [("surya", "lowest error rate of the local engines on Russian print and handwriting"),
                ("paddle", "second on Russian print; runs on any CPU"), ("easyocr", "third on Russian print; runs on any CPU"),
                ("glm-ocr", "second on Russian handwriting (text without line boxes)"), ("tesseract", "fastest; reads 100+ languages")],
}
MEASURED = [("english", {"en"}), ("chinese", {"en", "zh"}), ("japanese", {"en", "zh", "ja"}), ("hindi", {"en", "hi"}),
            ("russian", {"en", "ru"})]
_ON_CPU = ("paddle", "rapidocr", "doctr", "easyocr", "tesseract")  # the others take minutes a page without a GPU
_NEEDS_GPU = ("dots-ocr", "paddle-vl", "deepseek-ocr")
_BOXES = ("surya", "paddle")
_BOX_BONUS = 10  # line boxes make searchable PDFs and corrections possible, so they win a close call
_WEAK = 50  # an engine that publishes less than this for a language goes after the general engines


def _published_order(langs: list[str], gpu: bool) -> list[tuple[str, str]]:
    from ..official import published
    from ..support import ENGINE_LANGUAGES

    def reads(name: str) -> bool:
        known = ENGINE_LANGUAGES.get(name)
        return all(ENGINES[name].supports(l) and (known is None or l in known) for l in langs)

    general = [("doctr", "reads Latin-script languages, fastest"), ("easyocr", "reads 80+ languages"),
               ("tesseract", "reads 100+ languages")]
    good, weak = [], []
    for name in ("paddle", "surya", "typhoon-ocr", "dots-ocr", "paddle-vl", "glm-ocr", "lighton-ocr", "deepseek-ocr"):
        found = [published(name, l) for l in langs if l != "en"]
        if None in found:
            general += [(name, "reads this language; no published result")] if name in ("paddle", "surya") else []
            continue
        score, source = min(found)
        why = f"not measured by Hibr; {source.format(score)}" + (" in the harder language" if len(found) > 1 else "")
        (good if score >= _WEAK else weak).append((score + _BOX_BONUS * (name in _BOXES), name, why))
    order = [(n, why) for part in (good, None, weak) for n, why in
             (general if part is None else [x[1:] for x in sorted(part, key=lambda x: -x[0])])]
    order = [(n, why) for n, why in order if reads(n)]
    if gpu:
        return order
    return sorted((x for x in order if x[0] not in _NEEDS_GPU), key=lambda x: x[0] not in _ON_CPU)


def auto_order(langs: list[str], gpu: bool) -> list[tuple[str, str]]:
    """(engine, reason) in the order "auto" tries them for these languages."""
    from ..languages import ARABIC_SCRIPT

    s = set(langs)
    if s & ARABIC_SCRIPT:
        if "ar" in s:
            return AUTO_RULES["arabic"]
        # Same script as Arabic, which Hibr measured: that says more than two makers' figures on different scales.
        rules = [(n, f"from Hibr's Arabic results (same script): {why}") for n, why in AUTO_RULES["arabic"] if n != "nuqta"]
        return rules + [x for x in _published_order(langs, gpu) if x[0] not in dict(rules)]
    group = next((name for name, known in MEASURED if s <= known), None)
    if group is None:
        return _published_order(langs, gpu)
    if group == "english":
        return AUTO_RULES["english_gpu" if gpu else "english_cpu"]
    return AUTO_RULES[group] if gpu else sorted(AUTO_RULES[group], key=lambda x: x[0] not in _ON_CPU)


__all__ = ["Engine", "ENGINES", "AUTO_RULES", "auto_order", *ENGINES]
