"""What each engine and catalog model reads, for the app's model cards and language menus.

The lists are Hibr language codes (ISO 639-1 where one exists, otherwise the engine's own code). They are kept here
so the app can show them before an engine is installed; tests/test_support.py checks them against the libraries.
"""
from __future__ import annotations

from .languages import TESSERACT

PADDLE = (
    "abq ady af ang ar ava az ba bal be bg bgc bh bho bs bua ca che cs cv cy da dar de el en es et eu fa fi fr ga gl "
    "gom hi hr hu id inh is it ja ka kaa kbd kk ko ku kv ky la lb lbe lez lt lv mah mai mhr mi mk mn mo mr ms mt ne "
    "new nl no oc os pi pl ps pt qu rm ro rs_latin ru sa sah sck sd sk sl sq sr sv sw ta tab te tg th tl tr tt tyv "
    "udm ug uk ur uz vi xal zh zh-tw").split()
PADDLE_V3 = [c for c in PADDLE if c not in ("el", "th")]
EASYOCR = (
    "abq ady af ang ar as ava az be bg bgc bh bho bn bs che cs cy da dar de en es et fa fr ga gom hi hr hu id inh is "
    "it ja kbd kn ko ku la lbe lez lt lv mah mai mi mn mni mr ms mt ne new nl no oc pi pl pt ro rs_latin ru sa sck sk "
    "sl sq sr sv sw ta tab te th tjk tl tr ug uk ur uz vi zh zh-tw").split()
TESSERACT_LANGS = sorted(TESSERACT)
DOCTR = ["en", "fr", "de", "es", "it", "pt", "nl", "da", "fi", "no", "sv", "pl", "cs", "ro"]

#: Languages per engine; None = reads most languages and detects them itself (no list to pick from).
ENGINE_LANGUAGES: dict[str, list[str] | None] = {
    "tesseract": TESSERACT_LANGS, "paddle": PADDLE, "easyocr": EASYOCR, "doctr": DOCTR,
    "rapidocr": ["en", "zh"], "nuqta": ["ar", "en"],
    "glm-ocr": ["zh", "en", "fr", "es", "ru", "de", "ja", "ko"],
    "lighton-ocr": ["en", "fr", "de", "es", "it", "nl", "pt", "sv", "da", "zh", "ja"],
    "minicpm-ocr": ["zh", "en"], "typhoon-ocr": ["th", "en"],
}

# Facts shown on each catalog card. langs: a list, or a short text when the model detects the language itself.
# pick: "one" / "many" when the model name needs languages (paddle:<lang>), else None.
_SURYA = dict(langs="90+ languages, detected automatically", boxes=True, layout=True, hardware="GPU recommended")
_NUQTA = dict(langs=["ar", "en"], boxes=False, layout=False, hardware="GPU recommended")
_HELPER = dict(langs=None, boxes=False, layout=False, hardware="CPU")
CARD_INFO: dict[str, dict] = {
    "surya": _SURYA, "surya:2.5-f16": _SURYA,
    "nuqta": _NUQTA, "nuqta:0.8b-q8": _NUQTA, "nuqta:4b": dict(_NUQTA, hardware="GPU with ~5 GB memory"),
    "llama.cpp": dict(_HELPER, note="Runs Surya and Nuqta"),
    "paddle:<lang>": dict(langs=PADDLE, pick="one", boxes=True, layout=False, hardware="CPU"),
    "easyocr:<langs>": dict(langs=EASYOCR, pick="many", boxes=True, layout=False, hardware="CPU, faster on GPU"),
    "tesseract:<langs>": dict(langs=TESSERACT_LANGS, pick="many", boxes=True, layout=False, hardware="CPU"),
    "paddle-server": dict(langs=["zh", "zh-tw", "en", "ja"], boxes=True, layout=False, hardware="CPU (slow)"),
    "paddle-fix": dict(_HELPER, note="Helper: straightens photos for every engine"),
    "paddle-layout": dict(_HELPER, note="Helper: layout and reading order for every engine"),
    "paddle-vl": dict(langs="100+ languages, detected automatically", boxes=True, layout=True,
                      hardware="GPU recommended"),
    "paddle-v3:<lang>": dict(langs=PADDLE_V3, pick="one", boxes=True, layout=False, hardware="CPU"),
    "doctr": dict(langs=DOCTR, boxes=True, layout=False, hardware="CPU"),
    "glm-ocr": dict(langs=["zh", "en", "fr", "es", "ru", "de", "ja", "ko"], boxes=False, layout=False,
                    hardware="GPU recommended"),
    "lighton-ocr": dict(langs=["en", "fr", "de", "es", "it", "nl", "pt", "sv", "da", "zh", "ja"], boxes=False,
                        layout=False, hardware="GPU recommended"),
    "minicpm-ocr": dict(langs=["zh", "en"], boxes=False, layout=False, hardware="GPU recommended"),
    "typhoon-ocr": dict(langs=["th", "en"], boxes=False, layout=True, hardware="GPU recommended"),
    "dots-ocr": dict(langs="Many languages, detected automatically", boxes=False, layout=False,
                     hardware="GPU recommended"),
    "deepseek-ocr": dict(langs="Many languages, detected automatically", boxes=False, layout=False,
                         hardware="GPU recommended"),
    "qianfan-ocr": dict(langs="Many languages, detected automatically", boxes=False, layout=False,
                        hardware="GPU recommended"),
}

# How a multi-language model name joins its languages.
JOIN = {"easyocr:<langs>": ",", "tesseract:<langs>": "+"}

#: English names for the codes above (for `hibr languages` and the API).
NAMES = {
    "abq": "Abaza", "ady": "Adyghe", "af": "Afrikaans", "am": "Amharic", "ang": "Old English", "ar": "Arabic",
    "as": "Assamese", "ava": "Avar", "az": "Azerbaijani", "ba": "Bashkir", "bal": "Baluchi", "be": "Belarusian",
    "bg": "Bulgarian", "bgc": "Haryanvi", "bh": "Bihari", "bho": "Bhojpuri", "bn": "Bangla", "bo": "Tibetan",
    "bs": "Bosnian", "bua": "Buriat", "ca": "Catalan", "che": "Chechen", "cs": "Czech", "cv": "Chuvash", "cy":
    "Welsh", "da": "Danish", "dar": "Dargwa", "de": "German", "dv": "Divehi", "el": "Greek", "en": "English",
    "eo": "Esperanto", "es": "Spanish", "et": "Estonian", "eu": "Basque", "fa": "Persian", "fi": "Finnish",
    "fr": "French", "ga": "Irish", "gl": "Galician", "gom": "Konkani", "gu": "Gujarati", "he": "Hebrew", "hi":
    "Hindi", "hr": "Croatian", "ht": "Haitian Creole", "hu": "Hungarian", "hy": "Armenian", "id": "Indonesian",
    "inh": "Ingush", "is": "Icelandic", "it": "Italian", "ja": "Japanese", "jv": "Javanese", "ka": "Georgian",
    "kaa": "Karakalpak", "kbd": "Kabardian", "kk": "Kazakh", "km": "Khmer", "kn": "Kannada", "ko": "Korean",
    "ku": "Kurdish", "kv": "Komi", "ky": "Kyrgyz", "la": "Latin", "lb": "Luxembourgish", "lbe": "Lak", "lez":
    "Lezghian", "lo": "Lao", "lt": "Lithuanian", "lv": "Latvian", "mah": "Magahi", "mai": "Maithili", "mhr":
    "Eastern Mari", "mi": "Māori", "mk": "Macedonian", "ml": "Malayalam", "mn": "Mongolian", "mni": "Manipuri",
    "mo": "Moldovan", "mr": "Marathi", "ms": "Malay", "mt": "Maltese", "my": "Burmese", "ne": "Nepali", "new":
    "Newari", "nl": "Dutch", "no": "Norwegian", "oc": "Occitan", "or": "Odia", "os": "Ossetic", "pa": "Punjabi",
    "pi": "Pali", "pl": "Polish", "ps": "Pashto", "pt": "Portuguese", "qu": "Quechua", "rm": "Romansh", "ro":
    "Romanian", "rs_latin": "Serbian (Latin)", "ru": "Russian", "sa": "Sanskrit", "sah": "Yakut", "sck":
    "Sadri", "sd": "Sindhi", "si": "Sinhala", "sk": "Slovak", "sl": "Slovenian", "sq": "Albanian", "sr":
    "Serbian (Cyrillic)", "sv": "Swedish", "sw": "Swahili", "ta": "Tamil", "tab": "Tabasaran", "te": "Telugu",
    "tg": "Tajik", "th": "Thai", "ti": "Tigrinya", "tjk": "Tajik", "tl": "Filipino", "tr": "Turkish", "tt":
    "Tatar", "tyv": "Tuvinian", "udm": "Udmurt", "ug": "Uyghur", "uk": "Ukrainian", "ur": "Urdu", "uz": "Uzbek",
    "vi": "Vietnamese", "xal": "Kalmyk", "yi": "Yiddish", "yo": "Yoruba", "zh": "Chinese (Simplified)", "zh-tw":
    "Chinese (Traditional)"
}


def name(code: str) -> str:
    return NAMES.get(code, code)
