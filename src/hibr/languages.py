"""Language codes. Hibr speaks ISO 639-1 ('ar', 'en', 'fr'); each engine maps to its own codes."""
from __future__ import annotations

import re

# ISO 639-1 -> Tesseract (ISO 639-2/T plus script variants). Unknown codes pass through unchanged,
# so any installed traineddata works with its own name too (e.g. 'ara', 'chi_sim').
TESSERACT = {
    "af": "afr", "am": "amh", "ar": "ara", "as": "asm", "az": "aze", "be": "bel", "bg": "bul", "bn": "ben",
    "bo": "bod", "bs": "bos", "ca": "cat", "cs": "ces", "cy": "cym", "da": "dan", "de": "deu", "dv": "div",
    "el": "ell", "en": "eng", "eo": "epo", "es": "spa", "et": "est", "eu": "eus", "fa": "fas", "fi": "fin",
    "fr": "fra", "ga": "gle", "gl": "glg", "gu": "guj", "he": "heb", "hi": "hin", "hr": "hrv", "ht": "hat",
    "hu": "hun", "hy": "hye", "id": "ind", "is": "isl", "it": "ita", "ja": "jpn", "jv": "jav", "ka": "kat",
    "kk": "kaz", "km": "khm", "kn": "kan", "ko": "kor", "ku": "kmr", "ky": "kir", "la": "lat", "lo": "lao",
    "lt": "lit", "lv": "lav", "mk": "mkd", "ml": "mal", "mn": "mon", "mr": "mar", "ms": "msa", "mt": "mlt",
    "my": "mya", "ne": "nep", "nl": "nld", "no": "nor", "or": "ori", "pa": "pan", "pl": "pol", "ps": "pus",
    "pt": "por", "ro": "ron", "ru": "rus", "sa": "san", "sd": "snd", "si": "sin", "sk": "slk", "sl": "slv",
    "sq": "sqi", "sr": "srp", "sv": "swe", "sw": "swa", "ta": "tam", "te": "tel", "tg": "tgk", "th": "tha",
    "ti": "tir", "tl": "tgl", "tr": "tur", "ug": "uig", "uk": "ukr", "ur": "urd", "uz": "uzb", "vi": "vie",
    "yi": "yid", "yo": "yor", "zh": "chi_sim", "zh-tw": "chi_tra",
}

# Scripts written right to left.
RTL_LANGS = {"ar", "fa", "he", "ur", "ps", "sd", "ug", "yi", "dv", "ku"}
_RTL_CHARS = re.compile("[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufeff]")
_LTR_CHARS = re.compile("[A-Za-z\u00c0-\u024f\u0400-\u04ff]")


def normalize(langs) -> list[str]:
    """'ar,en' / ['ar', 'EN'] / None -> ['ar', 'en']."""
    if not langs:
        return ["en"]
    if isinstance(langs, str):
        langs = langs.split(",")
    return [lang.strip().lower() for lang in langs if lang.strip()]


def to_tesseract(langs: list[str]) -> str:
    return "+".join(TESSERACT.get(lang, lang) for lang in langs)


def is_rtl_text(text: str) -> bool:
    return len(_RTL_CHARS.findall(text)) > len(_LTR_CHARS.findall(text))


ARABIC_SCRIPT = {"ar", "fa", "ur", "ps", "sd", "ug", "ku"}
CJK = {"zh", "ja", "ko"}
LATIN = {"en", "fr", "de", "es", "it", "pt", "nl", "da", "fi", "no", "sv", "pl", "cs", "ro", "hu", "tr", "id", "ms",
         "vi", "tl", "sw", "ca", "hr", "sk", "sl", "et", "lv", "lt", "ga", "is", "af", "sq", "eu", "gl", "cy", "mt"}


def script_group(langs: list[str]) -> str:
    """The script family that decides which engine reads a page best: arabic, chinese, cjk, latin or other."""
    s = set(langs)
    if s & ARABIC_SCRIPT:
        return "arabic"
    if "zh" in s and s <= LATIN | {"zh"}:
        return "chinese"
    if s & CJK:
        return "cjk"
    if s <= LATIN:
        return "latin"
    return "other"
