"""Engine packs: the Python packages an OCR engine needs (paddle, easyocr, surya, doctr, ...), installed on request.

The desktop app ships a private Python with Hibr but no engines. Each pack goes into its own environment in the
models folder (HIBR_HOME/packs/<pack>, made with --system-site-packages on top of the app's Python), so the app
folder is never changed, an app update keeps them, and one pack can never change the library versions another pack
uses. The engine runs in a worker started from its pack's environment (hibr.isolation).

Older app versions put every pack into one shared environment (HIBR_HOME/env) and ran Hibr from it; engines found
there keep working.

When Hibr was installed with pip by the user, Hibr does not change their environment: it only gives the command.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from importlib import metadata
from pathlib import Path
from typing import Callable, Iterator

from . import config

#: Engines whose packages Hibr can install, with what they bring (shown before installing).
PACKS = {
    "paddle": "PaddleOCR and PaddlePaddle (CPU)",
    "easyocr": "EasyOCR with PyTorch",
    "rapidocr": "RapidOCR with ONNX Runtime",
    "doctr": "docTR with PyTorch",
    "surya": "Surya's Python package (its model runs on llama.cpp)",
    "tesseract": "the Python link to Tesseract (Tesseract itself is a separate program)",
    "claude": "the Anthropic package for the claude cloud engine",
}


def bundled() -> bool:
    """True when Hibr runs from the desktop app's own Python (the app sets HIBR_BUNDLED) or from its packs env."""
    return os.environ.get("HIBR_BUNDLED") == "1"


def env_dir() -> Path:
    return config.home() / "env"


def env_python() -> Path:
    d = env_dir()
    return d / "Scripts" / "python.exe" if os.name == "nt" else d / "bin" / "python"


def requirements(pack: str) -> list[str]:
    """The pip requirements of Hibr's extra `pack`, read from Hibr's own metadata (pyproject.toml)."""
    out = []
    for req in metadata.requires("hibr") or []:
        spec, _, marker = req.partition(";")
        if f'extra == "{pack}"' in marker.replace("'", '"'):
            out.append(spec.strip())
    return out


def _python(pack: str | None = None) -> str:
    """The Python a pack is resolved for: its own environment when it exists, else the one running (the pack's
    environment is made from it and sees its packages, so pip resolves the same way)."""
    from . import isolation

    py = isolation.pack_python(pack) if pack else None
    return str(py) if py and py.exists() else sys.executable


def ensure_env() -> Path:
    """Create HIBR_HOME/env on top of the running (bundled) Python, sharing its packages."""
    py = env_python()
    if not py.exists():
        subprocess.run([sys.executable, "-m", "venv", "--system-site-packages", str(env_dir())], check=True)
    return py


def plan(pack: str) -> dict:
    """What installing `pack` would download: {pack, what, requirements, packages: [{name, version, bytes}],
    download_bytes, bundled, command}. Uses pip's own resolver (--dry-run --report), so it needs the network."""
    if pack not in PACKS:
        raise ValueError(f"unknown pack {pack}")
    reqs = requirements(pack)
    command = f'pip install "hibr[{pack}]"'
    out = {"pack": pack, "what": PACKS[pack], "requirements": reqs, "bundled": bundled(), "command": command,
           "packages": [], "download_bytes": None, "installed": _installed(pack)}
    if not reqs or out["installed"]:
        return out
    run = subprocess.run([_python(pack), "-m", "pip", "install", "--dry-run", "--quiet", "--report", "-",
                          "--disable-pip-version-check", *reqs], capture_output=True, text=True, timeout=300,
                         encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    if run.returncode != 0:
        out["error"] = (run.stderr.strip().splitlines() or ["pip could not resolve the packages"])[-1]
        return out
    report = json.loads(run.stdout or "{}")
    from .registry.download import head_size

    total = 0
    for item in report.get("install", []):
        meta = item.get("metadata", {})
        url = (item.get("download_info") or {}).get("url", "")
        size = head_size(url) if url.startswith("http") else None
        total += size or 0
        out["packages"].append({"name": meta.get("name"), "version": meta.get("version"), "bytes": size})
    out["download_bytes"] = total
    return out


def is_installed(pack: str) -> bool:
    """Can the engine(s) this pack is for run in the running Python?"""
    return _installed(pack)


def _installed(pack: str) -> bool:
    from .engines import ENGINES

    cls = ENGINES.get(pack)
    if cls is not None:
        return cls.available()
    return all(_importable(r) for r in requirements(pack))


def _importable(req: str) -> bool:
    import re

    name = re.split(r"[<>=!\[ ;]", req, 1)[0]
    try:
        metadata.version(name)
        return True
    except metadata.PackageNotFoundError:
        return False


def install(pack: str, on_line: Callable[[str], None] | None = None) -> Iterator[str]:
    """Install `pack` into its own environment (HIBR_HOME/packs/<pack>); yields pip's output lines. Only for the
    bundled app. The environment is marked ready only when pip succeeds, so a failed install is never used."""
    from . import isolation

    if pack not in PACKS:
        raise ValueError(f"unknown pack {pack}")
    if not bundled():
        raise PermissionError(f'Hibr was installed with pip: run {plan(pack)["command"]} yourself')
    isolation.stop_workers(pack)
    target = isolation.pack_dir(pack)
    (target / isolation.READY).unlink(missing_ok=True)
    py = isolation.pack_python(pack)
    if not py.exists():
        yield f"Creating the {pack} environment in {target}"
        base = getattr(sys, "_base_executable", None) or sys.executable  # not a venv's own python: its base
        subprocess.run([base, "-m", "venv", "--system-site-packages", str(target)], check=True,
                       capture_output=True)
    proc = subprocess.Popen([str(py), "-m", "pip", "install", "--disable-pip-version-check", "--progress-bar", "off",
                             "--no-warn-script-location", *requirements(pack)],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
                            encoding="utf-8", errors="replace",
                            env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.rstrip()
        if line:
            yield line
    if proc.wait() != 0:
        raise RuntimeError(f"pip failed for {pack} (exit {proc.returncode})")
    (target / isolation.READY).write_text(json.dumps({"pack": pack, "requirements": requirements(pack)}))


def remove(pack: str) -> None:
    """Delete a pack's environment (its models stay)."""
    import shutil

    from . import isolation

    isolation.stop_workers(pack)
    shutil.rmtree(isolation.pack_dir(pack), ignore_errors=True)


def status() -> list[dict]:
    """[{pack, what, installed}] for the Models view."""
    return [{"pack": p, "what": w, "installed": _installed(p)} for p, w in PACKS.items()]
