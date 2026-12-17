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


def apply_env() -> None:
    """Point engines that read env vars at Hibr's model folders (unless the user set them already)."""
    os.environ.setdefault("PADDLE_PDX_CACHE_HOME", str(home() / "paddle"))
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")  # no network probe at import
    os.environ.setdefault("DOCTR_CACHE_DIR", str(home() / "doctr"))


def tesseract_binary() -> str | None:
    found = shutil.which("tesseract")
    if found:
        return found
    win = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    return str(win) if win.exists() else None


_gpu: bool | None = None


def has_gpu() -> bool:
    """A GPU the local VLM engines can use: CUDA (torch or nvidia-smi) or Apple silicon (Metal). Cached."""
    global _gpu
    if _gpu is None:
        import platform
        import shutil

        _gpu = platform.system() == "Darwin" and platform.machine() == "arm64"
        if not _gpu and shutil.which("nvidia-smi"):
            _gpu = True
        if not _gpu:
            try:
                import torch

                _gpu = bool(torch.cuda.is_available())
            except Exception:
                _gpu = False
    return _gpu
