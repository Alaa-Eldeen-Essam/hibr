"""The worker that runs inside an engine pack's environment: `python -m hibr.worker` (see hibr.isolation).

Reads one JSON request per line on stdin and writes one JSON reply per line. Engines and their libraries may print
to stdout (PaddleOCR does, even from C code), so the reply channel is a private copy of the original stdout and
file descriptor 1 is pointed at stderr before anything is imported. The worker exits when stdin closes, which also
happens when Hibr itself stops.
"""
from __future__ import annotations

import json
import os
import sys
import traceback


def serve() -> None:
    replies = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
    os.dup2(2, 1)  # anything printed from now on goes to stderr, not into the replies
    sys.stdout = sys.stderr

    from . import isolation
    from .engines import ENGINES
    from .errors import HibrError

    engines: dict[int, object] = {}
    for line in sys.stdin:
        if not line.strip():
            continue
        request = json.loads(line)
        try:
            value = _handle(request, engines, ENGINES, isolation)
            reply = {"value": isolation.encode(value)}
        except HibrError as e:
            attrs = {k: v for k, v in vars(e).items() if isinstance(v, (str, int, float, bool, list, type(None)))}
            reply = {"error": {"type": type(e).__name__, "message": str(e), "attrs": attrs}}
        except Exception as e:
            traceback.print_exc()
            reply = {"error": {"type": type(e).__name__, "message": str(e)}}
        replies.write(json.dumps(reply, ensure_ascii=False) + "\n")


def _handle(request: dict, engines: dict, registry: dict, isolation):
    op = request["op"]
    if op == "open":
        cls = registry[request["engine"]]
        engine = cls(request["langs"], request.get("device", "auto"), request.get("variant"))
        engines[request["id"]] = engine
        return {"variant": engine.variant}
    if op == "read":
        engine = engines[request["id"]]
        if request.get("prompt") is not None:
            engine.prompt = request["prompt"]
        if request.get("llama_url"):
            engine.llama_url = request["llama_url"]
        engine.last_raw = None
        lines = engine.read_image(isolation.decode(request["image"]))
        return {"lines": lines, "raw": engine.last_raw}
    if op == "close":
        engines.pop(request["id"], None)
        return None
    if op == "call":
        module, _, name = request["func"].partition(":")
        fn = __import__(module, fromlist=["_"])
        for part in name.split("."):
            fn = getattr(fn, part)
        fn = getattr(fn, "__wrapped__", fn)  # run the function itself, not its in_pack wrapper
        return fn(*isolation.decode(request.get("args") or []), **isolation.decode(request.get("kwargs") or {}))
    if op == "ping":
        return {"python": sys.executable}
    raise ValueError(f"unknown op {op}")


if __name__ == "__main__":
    serve()
