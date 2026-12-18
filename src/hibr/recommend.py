"""What to download when no installed engine reads the chosen languages.

`recommend()` follows the same order as "auto" and picks the first engine that only needs model downloads (its
Python package is already installed), so the app can fetch it in one click. When every engine needs a package,
it returns the best one with the pip command to run first.
"""
from __future__ import annotations

from . import config
from .engines import ENGINES, auto_order
from .support import CARD_INFO, ENGINE_LANGUAGES


def models_for(engine: str, langs: list[str]) -> list[str]:
    """The catalog names an engine needs for these languages, in download order."""
    from .registry.catalog import GGUF

    others = [l for l in langs if l != "en"]
    if engine in GGUF and engine not in ("surya", "nuqta"):  # the document OCR models run on llama.cpp
        return ["llama.cpp", engine]
    return {
        "nuqta": ["llama.cpp", "nuqta"],
        "surya": ["llama.cpp", "surya"],
        "paddle": [f"paddle:{others[0] if others else 'en'}"],
        "easyocr": ["easyocr:" + ",".join(langs)],
        "tesseract": ["tesseract:" + "+".join(langs)],
        "doctr": ["doctr"],
    }.get(engine, [])


def _card(engine: str) -> dict:
    return CARD_INFO.get({"paddle": "paddle:<lang>", "easyocr": "easyocr:<langs>",
                          "tesseract": "tesseract:<langs>"}.get(engine, engine), {})


def _installed(resolve, name: str) -> bool:
    try:
        return resolve(name).installed()
    except Exception:  # a package that cannot even describe its files is not installed
        return False


def options(langs: list[str], gpu: bool | None = None) -> list[dict]:
    """Every local engine that reads these languages, ranked: first those that only need downloads (in the app,
    one click), then those that also need a Python package or another program; within each, the "auto" order.
    Each: {engine, reason, models (still to download), pip, system, hardware, licence, ready (nothing missing)}."""
    from .registry.catalog import resolve

    gpu = config.has_gpu() if gpu is None else gpu
    out = []
    for name, why in auto_order(langs, gpu):
        cls = ENGINES[name]
        known = ENGINE_LANGUAGES.get(name)
        if cls.cloud or not all(cls.supports(l) and (known is None or l in known) for l in langs):
            continue
        if name == "paddle" and len([l for l in langs if l != "en"]) > 1:
            continue  # one script per Paddle pack
        if cls.available():
            missing = [m for m in models_for(name, langs) if not _installed(resolve, m)]
        else:  # without its Python package Hibr cannot name the files (paddle, easyocr): all of them are needed
            missing = models_for(name, langs)
        system = None
        if name == "tesseract" and not config.tesseract_binary():
            system = "Tesseract 5 (https://github.com/UB-Mannheim/tesseract/wiki, brew install tesseract, " \
                     "or apt install tesseract-ocr)"
        pip = None if cls.available() else name
        out.append(dict(engine=name, reason=why, models=missing, pip=pip, system=system,
                        hardware=_card(name).get("hardware", "CPU"), licence=cls.licence,
                        ready=not missing and not pip and not system))
    return [o for o in out if not o["pip"] and not o["system"]] + [o for o in out if o["pip"] or o["system"]]


def recommend(langs: list[str], gpu: bool | None = None) -> dict | None:
    """The first of options(): what to download so "auto" can read these languages (None if nothing reads them)."""
    found = options(langs, gpu)
    return found[0] if found else None


def download_sizes(models: list[str]) -> list[dict]:
    """[{name, bytes}] still to download for each model (asks the model sources: needs the network)."""
    from .registry.catalog import resolve

    out = []
    for name in models:
        specs = resolve(name).specs()
        out.append({"name": name, "bytes": sum(s.size or 0 for s in specs if not s.exists() and not s.local_source())})
    return out
