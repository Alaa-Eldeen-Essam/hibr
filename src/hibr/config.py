"""Where Hibr keeps models and binaries.

HIBR_HOME (env) overrides the default ~/.hibr. Layout:
    <home>/hf/hub        Hugging Face cache (GGUF models)
    <home>/easyocr       EasyOCR weights
    <home>/llama.cpp     llama-server binary
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path


def home() -> Path:
    return Path(os.environ.get("HIBR_HOME") or Path.home() / ".hibr")


def hf_cache() -> Path:
    return home() / "hf" / "hub"


def engine_dir(name: str) -> Path:
    return home() / name


def llama_server_binary() -> str | None:
    """Hibr's own llama-server first, then one on PATH."""
    exe = "llama-server.exe" if os.name == "nt" else "llama-server"
    local = home() / "llama.cpp" / exe
    if local.exists():
        return str(local)
    return shutil.which("llama-server")


def tesseract_binary() -> str | None:
    found = shutil.which("tesseract")
    if found:
        return found
    win = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    return str(win) if win.exists() else None
