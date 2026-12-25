"""Published results by language, for the languages Hibr has not measured itself. "auto" uses them (engines/__init__.py).

Sources, read 25 Dec 2026, for the model versions Hibr runs:
- MDPBench (independent, 17 languages, 0-100): https://github.com/Yuliang-Liu/MultimodalOCR/tree/main/MDPBench
  Typhoon OCR 2 on the Thai pages, run by its makers: https://huggingface.co/typhoon-ai/typhoon-ocr2-2b
- GlotOCR Bench (independent, by script, % of samples with at most 5% wrong characters): https://arxiv.org/abs/2604.12978
- Surya 2.5 (its makers, 91 languages, % of tests passed): https://github.com/datalab-to/surya/blob/master/static/docs/multilingual.md
- PaddleOCR PP-OCRv5 (its makers, by script, % of lines right):
  https://github.com/PaddlePaddle/PaddleOCR/blob/main/docs/version3.x/algorithm/PP-OCRv5/PP-OCRv5_multi_languages.en.md
  and PP-OCRv6 for Chinese and Japanese: https://github.com/PaddlePaddle/PaddleOCR/blob/main/docs/version3.x/algorithm/PP-OCRv6/PP-OCRv6.en.md
The four scales differ, so the order they give is a guide, not a measurement.
"""
from __future__ import annotations

from .languages import LATIN

MDPBENCH = {
    "dots-ocr": dict(de=79.7, es=69.2, fr=67.1, id=82.5, it=87.8, nl=78.8, pt=86.9, vi=79.1, ar=75.9, hi=77.3, ja=70.6,
                     ko=68.5, ru=66.8, th=73.3, zh=79.1, zh_tw=76.2),
    "paddle-vl": dict(de=84.8, es=75.7, fr=78.1, id=83.9, it=85.2, nl=80.6, pt=80.2, vi=78.9, ar=71.3, hi=67.7, ja=69.5,
                      ko=86.0, ru=76.0, th=68.4, zh=84.8, zh_tw=75.7),
    "glm-ocr": dict(de=82.7, es=75.8, fr=76.2, ja=65.5, ko=61.2, ru=64.2, zh=78.5),
    "lighton-ocr": dict(de=72.4, es=65.0, fr=62.1, it=82.9, nl=70.2, pt=83.8, ja=50.5, zh=46.6),
    "deepseek-ocr": dict(de=55.0, es=44.1, fr=43.2, id=60.9, it=69.3, nl=52.4, pt=53.0, vi=54.1, ar=56.9, hi=52.2, ja=49.1,
                         ko=28.2, ru=36.2, th=49.4, zh=59.7, zh_tw=59.2),
    "typhoon-ocr": dict(th=81.3),
}

SCRIPTS = {"latin": "az bs eo ht jv la uz yo", "cyrillic": "be bg kk ky mk mn sr tg uk", "devanagari": "mr ne sa", "arabic": "fa ku ps sd ug ur", "greek": "el",
           "tamil": "ta", "telugu": "te", "georgian": "ka", "gujarati": "gu", "gurmukhi": "pa", "bengali": "bn as",
           "tibetan": "bo", "armenian": "hy", "kannada": "kn", "hebrew": "he yi", "sinhala": "si", "lao": "lo",
           "malayalam": "ml", "ethiopic": "am ti", "thaana": "dv", "oriya": "or", "burmese": "my", "khmer": "km"}
SCRIPT_OF = {lang: script for script, langs in SCRIPTS.items() for lang in langs.split()}

GLOTOCR = {  # a script an engine cannot read at all is left out
    "dots-ocr": dict(latin=91.8, cyrillic=86, devanagari=90.2, arabic=63.2, greek=84, tamil=88, telugu=93, georgian=97, gujarati=95,
                     gurmukhi=89, bengali=73, tibetan=76, armenian=93, kannada=80, hebrew=55, sinhala=89, lao=79,
                     malayalam=35, ethiopic=65, thaana=69, burmese=13, khmer=6),
    "paddle-vl": dict(latin=79.8, cyrillic=78, devanagari=1, arabic=21, greek=68, tamil=98, telugu=81, bengali=29, tibetan=81),
}

SURYA = dict(
    af=94, sq=86.8, am=29, ar=45.4, hy=67.7, **{"as": 46.5}, az=87.4, eu=86.6, be=83.1, bn=55.3, bs=87.4,
    br=95.3, bg=91.5, my=62.4, ca=80.6, zh=75.7, hr=90.6, cs=79.6, da=80.8, nl=84.3, en=90.3, eo=81.2, et=81.2,
    fi=87.7, fr=90.9, gl=90, ka=84.8, de=91.6, el=72.2, gu=58.6, ha=87, he=76.8, hi=67.6, hu=86.8, **{"is": 87.7}, id=88.1, ga=88.3, it=94, ja=80.5, jv=84.3, kn=59, kk=77.7, km=56.1, ko=77.9, ku=77.5, ky=86.9,
    lo=59.6, la=62.6, lv=84.6, lt=84.3, mk=88.4, mg=89.8, ms=90.6, ml=56.6, mr=68, mn=85.8, ne=61.6, no=92.7,
    **{"or": 33.6}, ps=18.9, fa=67.9, pl=91.8, pt=91.1, pa=58.2, ro=59.7, ru=71.7, sa=51.8, gd=79.9, sr=90,
    sd=52.1, si=61.2, sk=88.5, sl=88.6, so=91.2, es=93.7, su=100, sw=96.6, sv=93.8, ta=76.5, te=62.7, th=60.4,
    tr=82.1, uk=88.1, ur=39.3, ug=32.9, uz=87.7, vi=63.6, cy=90.3, fy=91.2, xh=88, yi=36.4)

PADDLE_LINES = dict(latin=84.7, cyrillic=80.27, devanagari=84.96, arabic=81.27, greek=89.28, tamil=94.2, telugu=87.65)
PADDLE_LANGS = {"ko": 88.0, "th": 82.68, "be": 81.6, "ru": 81.6, "uk": 81.6, "hi": 84.96, "ar": 81.27,
                "zh": 91.5, "zh-tw": 78.6, "ja": 90.5}  # these three: PP-OCRv6 medium, the model Hibr uses for them


def published(engine: str, lang: str) -> tuple[float, str] | None:
    """(score out of 100, where it comes from) for this engine in this language; None if nothing is published."""
    script = SCRIPT_OF.get(lang) or ("latin" if lang in LATIN else None)
    score = MDPBENCH.get(engine, {}).get(lang.replace("-", "_"))
    if score is not None:
        return score, "{:.0f} of 100 on MDPBench"
    if engine == "surya" and lang in SURYA:
        return SURYA[lang], "its makers report {:.0f}% of tests passed"
    if engine == "paddle":
        score = PADDLE_LANGS.get(lang, PADDLE_LINES.get(script))
        return None if score is None else (score, "its makers report {:.0f}% of lines right")
    score = GLOTOCR.get(engine, {}).get(script)
    return None if score is None else (score, "{:.0f}% of samples right on GlotOCR Bench")
