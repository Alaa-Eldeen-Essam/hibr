"""Where Hibr keeps models and binaries.

HIBR_HOME (env) overrides the default ~/.hibr. Layout:
    <home>/hf/hub        Hugging Face cache (GGUF models)
    <home>/easyocr       EasyOCR weights
    <home>/llama.cpp     llama-server binary
"""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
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


def gpu_info() -> dict:
    """{"kind": "nvidia" | "apple" | None, "name": str | None, "memory_mb": int | None} for the setup screen."""
    import platform
    import shutil
    import subprocess

    if platform.system() == "Darwin" and platform.machine() == "arm64":
        return {"kind": "apple", "name": "Apple silicon", "memory_mb": None}
    smi = shutil.which("nvidia-smi")
    if smi:
        try:
            out = subprocess.run([smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=10).stdout.strip().splitlines()
            name, mem = (p.strip() for p in out[0].split(",", 1))
            return {"kind": "nvidia", "name": name, "memory_mb": int(float(mem))}
        except Exception:
            return {"kind": "nvidia", "name": "NVIDIA GPU", "memory_mb": None}
    return {"kind": None, "name": None, "memory_mb": None}


# ---------------------------------------------------------------- settings shared by the CLI, API and app

DEFAULT_SERVER_URL = "http://localhost:11434/v1"  # Ollama's OpenAI-compatible API


def _settings_file() -> Path:
    return home() / "settings.json"


def get_setting(name: str, default=None):
    try:
        return json.loads(_settings_file().read_text(encoding="utf-8")).get(name, default)
    except (FileNotFoundError, ValueError):
        return default


_writing = threading.Lock()


def write_whole(path: Path, text: str) -> None:
    """Write a file so that it is never seen, or left by a crash, half written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    for last in (False,) * 5 + (True,):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:  # Windows: another program is reading it this very moment
            if last:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(0.05)


def set_setting(name: str, value) -> None:
    with _writing:  # the app changes several settings at once
        try:
            data = json.loads(_settings_file().read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            data = {}
        if value is None:
            data.pop(name, None)
        else:
            data[name] = value
        write_whole(_settings_file(), json.dumps(data, indent=2))


def server_url() -> tuple[str, str]:
    """(URL of the user's OpenAI-compatible model server, where it came from): HIBR_SERVER_URL, then the saved
    setting (hibr server url / the app's Settings), then Ollama's default address."""
    if os.environ.get("HIBR_SERVER_URL"):
        return os.environ["HIBR_SERVER_URL"].rstrip("/"), "environment variable HIBR_SERVER_URL"
    saved = get_setting("server_url")
    if saved:
        return str(saved).rstrip("/"), str(_settings_file())
    return DEFAULT_SERVER_URL, "default (Ollama)"
