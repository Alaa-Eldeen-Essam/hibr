"""Can an engine read a page right now? Its libraries, its model files and, for cloud engines, its key.

`list_engines()["installed"]` only says that an engine's Python package is there. This also looks for the model, by its
files on disk, without loading any engine."""
from __future__ import annotations

from pathlib import Path

from . import config, keys
from .engines import ENGINES


def missing(name: str) -> str | None:
    """What the user still has to do before engine `name` can read; None when it is ready."""
    cls = ENGINES[name]
    if not cls.available():
        return f"pip install hibr[{name.split('-')[0]}]"
    if cls.cloud:
        return None if keys.get(cls.provider)[0] else f"hibr key set {cls.provider}"
    if name == "server":
        return _server()
    from .registry.catalog import GGUF, PADDLE_SETS, DocTRPackage, HFGGUFPackage, PaddleModels

    if name == "hf" or name in GGUF:
        need = _hf(HFGGUFPackage) if name == "hf" else _gguf(name)
        return need or (None if config.llama_server_binary() else "hibr pull llama.cpp")
    if name == "tesseract":
        return _tesseract()
    if name == "paddle":
        sets = {m for models, _ in PADDLE_SETS.values() for m in models}
        found = any("_rec" in p.parent.name and "_PP-OCRv3_" not in p.parent.name and p.parent.name not in sets
                    for p in (config.home() / "paddle" / "official_models").glob("*/inference.yml"))
        return None if found else "hibr pull paddle:<lang>"
    if name == "paddle-vl":
        return None if PaddleModels(name, *PADDLE_SETS[name]).installed() else "hibr pull paddle-vl"
    if name == "easyocr":
        files = {p.name for p in (config.home() / "easyocr").glob("*.pth")}
        return None if "craft_mlt_25k.pth" in files and len(files) > 1 else "hibr pull easyocr:<langs>"
    if name == "doctr":
        return None if DocTRPackage().installed() else "hibr pull doctr"
    return None  # rapidocr: its models come with its package


def _gguf(name: str) -> str | None:
    from .registry.catalog import GGUF, GGUFPackage

    if GGUFPackage(name).installed():
        return None
    other = [n for n in GGUF if n.startswith(name + ":") and GGUFPackage(n).installed()]
    return f"use engine {other[0]} (downloaded), or hibr pull {name}" if other else f"hibr pull {name}"


def _hf(package) -> str | None:
    return None if package.installed_ones() else "hibr pull hf:<org>/<repo>"


def _tesseract() -> str | None:
    binary = config.tesseract_binary()
    if not binary:
        return "install Tesseract 5 (https://tesseract-ocr.github.io/tessdoc/Installation.html)"
    dirs = (config.home() / "tesseract" / "tessdata", Path(binary).parent / "tessdata")
    return None if any(p.stem != "osd" for d in dirs for p in d.glob("*.traineddata")) else "hibr pull tesseract:<lang>"


def _server() -> str | None:
    from .engines.cloud import server_models

    info = server_models(timeout=1.5)
    if not info["reachable"]:
        return f"{info['error']}; start it, or set its address with: hibr server url <address>"
    return None if info["models"] else "add a vision model to your server, e.g. hibr server pull glm-ocr"
