"""Engine packs in their own Python environments, so engines never clash over shared libraries.

Each pack (paddle, easyocr, surya, ...) is installed into HIBR_HOME/packs/<pack>, a virtual environment made from the
Python running Hibr with --system-site-packages: it sees Hibr and its base libraries, and anything the pack installs
(numpy, torch, transformers, ...) shadows them inside that environment only. Installing one pack can therefore never
change the versions another pack uses.

Code that needs a pack's libraries runs in a worker process started from that environment (`python -m hibr.worker`),
one per pack, kept alive so its models stay loaded. The main process talks to it with JSON lines:

    {"op": "open", "id": 1, "engine": "paddle", "langs": ["en"], "device": "auto", "variant": null}
    {"op": "read", "id": 1, "image": <png>, "prompt": null}     -> {"lines": [...], "raw": ...}
    {"op": "call", "func": "hibr.registry.catalog:_paddle_names", "args": [...], "kwargs": {}}  -> {"value": ...}

Engines whose libraries are importable in the main process (Hibr installed with pip, or older app setups) run there
as before; the worker is only used when they are not.
"""
from __future__ import annotations

import base64
import functools
import importlib
import importlib.util
import io
import itertools
import json
import os
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable

from . import config, errors
from .result import Line

READY = ".hibr-pack"  # written into the pack's environment once pip has finished


def pack_dir(pack: str) -> Path:
    return config.home() / "packs" / pack


def pack_python(pack: str) -> Path:
    d = pack_dir(pack)
    return d / "Scripts" / "python.exe" if os.name == "nt" else d / "bin" / "python"


def ready(pack: str | None) -> bool:
    """Is this pack installed in its own environment?"""
    return bool(pack) and (pack_dir(pack) / READY).exists() and pack_python(pack).exists()


def local(module: str) -> bool:
    """Can the running Python import this module itself?"""
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def pack_for_engine(engine: str) -> str | None:
    """The pack that brings an engine's libraries: paddle-vl runs on the paddle pack."""
    from .packs import PACKS

    base = engine.split("-")[0]
    return base if base in PACKS else None


# ------------------------------------------------------------------ values that cross the process boundary


def encode(value: Any) -> Any:
    """JSON-safe form of arguments and results: PIL images as PNG, tuples as lists, Lines as dicts."""
    from PIL import Image

    if isinstance(value, Image.Image):
        buf = io.BytesIO()
        value.save(buf, "PNG")
        return {"__image__": base64.b64encode(buf.getvalue()).decode()}
    if isinstance(value, Line):
        return {"__line__": {"text": value.text, "bbox": list(value.bbox) if value.bbox else None,
                             "confidence": value.confidence, "label": value.label}}
    if isinstance(value, dict):
        return {k: encode(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [encode(v) for v in value]
    return value


def decode(value: Any) -> Any:
    if isinstance(value, dict):
        if "__image__" in value:
            from PIL import Image

            return Image.open(io.BytesIO(base64.b64decode(value["__image__"]))).copy()
        if "__line__" in value:
            d = value["__line__"]
            return Line(d["text"], tuple(d["bbox"]) if d["bbox"] else None, d["confidence"], d["label"])
        return {k: decode(v) for k, v in value.items()}
    if isinstance(value, list):
        return [decode(v) for v in value]
    return value


def raise_error(err: dict) -> None:
    """Re-raise a worker's error as the same Hibr error type, so the app shows the same message and status."""
    cls = getattr(errors, err.get("type", ""), None)
    message = err.get("message", "the engine's worker failed")
    if isinstance(cls, type) and issubclass(cls, errors.HibrError):
        e = cls.__new__(cls)
        Exception.__init__(e, message)
        for k, v in (err.get("attrs") or {}).items():
            setattr(e, k, v)
        raise e
    raise errors.HibrError(f"{err.get('type', 'Error')}: {message}")


# ------------------------------------------------------------------ workers


class Worker:
    """One `python -m hibr.worker` process for one pack. Calls are serialised: one page at a time per pack."""

    def __init__(self, pack: str):
        self.pack = pack
        self.lock = threading.Lock()
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self.proc = subprocess.Popen([str(pack_python(pack)), "-m", "hibr.worker"], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=None, text=True, encoding="utf-8",
                                     bufsize=1, creationflags=flags,
                                     env={**os.environ, "PYTHONIOENCODING": "utf-8", "HIBR_WORKER": pack})

    def alive(self) -> bool:
        return self.proc.poll() is None

    def ask(self, message: dict) -> Any:
        with self.lock:
            if not self.alive():
                raise errors.HibrError(f"The {self.pack} engine pack stopped (exit {self.proc.returncode}); try again")
            assert self.proc.stdin and self.proc.stdout
            try:
                self.proc.stdin.write(json.dumps(message) + "\n")
                self.proc.stdin.flush()
                line = self.proc.stdout.readline()
            except (OSError, ValueError):  # it ended while we wrote
                line = ""
        if not line:
            raise errors.HibrError(f"The {self.pack} engine pack stopped while working (exit {self.proc.poll()})")
        reply = json.loads(line)
        if "error" in reply:
            raise_error(reply["error"])
        return decode(reply.get("value"))

    def close(self) -> None:
        try:
            if self.alive():
                assert self.proc.stdin
                self.proc.stdin.close()
                self.proc.wait(timeout=10)
        except Exception:
            self.proc.kill()


_workers: dict[str, Worker] = {}
_workers_lock = threading.Lock()


def worker(pack: str) -> Worker:
    with _workers_lock:
        w = _workers.get(pack)
        if w is None or not w.alive():
            w = _workers[pack] = Worker(pack)
        return w


def stop_workers(pack: str | None = None) -> None:
    """Stop workers (all, or one pack's): before deleting models they hold open, or reinstalling a pack."""
    with _workers_lock:
        for name in [p for p in _workers if pack in (None, p)]:
            _workers.pop(name).close()


def call(pack: str, func: str, *args, **kwargs) -> Any:
    """Run `module:function` inside the pack's worker and return its result."""
    return worker(pack).ask({"op": "call", "func": func, "args": encode(list(args)), "kwargs": encode(kwargs)})


def in_pack(pack: str, module: str) -> Callable:
    """Decorator: run the function here when `module` imports here, else in the pack's worker."""
    def wrap(fn: Callable) -> Callable:
        name = f"{fn.__module__}:{fn.__qualname__}"

        @functools.wraps(fn)
        def run(*args, **kwargs):
            if os.environ.get("HIBR_WORKER") or local(module) or not ready(pack):
                return fn(*args, **kwargs)  # inside a worker, or no pack env: run here (raises if missing)
            return call(pack, name, *args, **kwargs)
        return run
    return wrap


_ids = itertools.count(1)


class RemoteEngine:
    """Stands in for an engine whose libraries live in its pack's environment. Same surface the OCR class uses:
    name, variant, prompt, layout_aware, last_raw, read_image()."""

    def __init__(self, cls, langs: list[str], device: str = "auto", variant: str | None = None):
        self.cls = cls
        self.name, self.layout_aware, self.cloud = cls.name, cls.layout_aware, cls.cloud
        self.langs, self.device = langs, device
        self.prompt = cls.prompt
        self.last_raw = None
        self.pack = pack_for_engine(cls.name)
        self.id = next(_ids)
        self.variant = variant
        self._open()

    def _open(self) -> Worker:
        """The pack's worker with this engine in it. A worker that stopped (out of memory, a crash) is replaced by a new
        one, which does not know the engine yet."""
        w = worker(self.pack)
        if getattr(self, "_worker", None) is not w:
            info = w.ask({"op": "open", "id": self.id, "engine": self.name, "langs": self.langs, "device": self.device,
                          "variant": self.variant})
            self.variant, self._worker = (info or {}).get("variant", self.variant), w
        return w

    def close(self) -> None:
        """Let the worker forget this engine, and its models with it."""
        w = getattr(self, "_worker", None)
        self._worker = None  # opened again if it is still used
        if w is not None and w.alive():
            w.ask({"op": "close", "id": self.id})

    def read_image(self, image) -> list[Line]:
        message = {"op": "read", "id": self.id, "image": encode(image),
                   "prompt": self.prompt if isinstance(self.prompt, str) else None}
        if hasattr(self.cls, "llama_url"):  # its model runs on llama.cpp: here, so one process manages the graphics card
            from .engines.vlm import _package
            from .runtime.llama import using

            with using(_package(self)) as srv:
                reply = self._open().ask({**message, "llama_url": srv.url})
        else:
            reply = self._open().ask(message)
        self.last_raw = reply.get("raw")
        return reply["lines"]


def make_engine(cls, langs: list[str], device: str = "auto", variant: str | None = None):
    """The engine, in this process when its libraries import here, else in its pack's worker."""
    importable = getattr(cls, "importable", None)
    if importable is not None and not importable() and ready(pack_for_engine(cls.name)):
        return RemoteEngine(cls, langs, device, variant)
    return cls(langs, device, variant)

