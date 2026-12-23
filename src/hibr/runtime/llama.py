"""One llama-server per GGUF vision model, started by Hibr and reused until the process exits.

Surya 2.5 and Nuqta both run here. Hibr owns the server because Surya 0.24.1's own launcher
crashes on Windows (os.WNOHANG), and because `hibr serve` must keep models warm between requests.

Several models rarely fit on one graphics card. Before a model is loaded, the ones used longest ago are unloaded until
there is room; one that is reading is never touched, the new one waits for it. A model nobody used for a while is
unloaded too (HIBR_KEEP_ALIVE, minutes; default 10, 0 keeps models loaded).
"""
from __future__ import annotations

import atexit
import base64
import contextlib
import http.client
import io
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request

from PIL import Image

from .. import config
from ..errors import EngineNotInstalled, HibrError, ModelNotInstalled
from ..registry.catalog import GGUFPackage


def model_paths(pkg: GGUFPackage) -> tuple[str, str]:
    """Local file paths; never downloads (that is `hibr pull`)."""
    if not pkg.installed():
        raise ModelNotInstalled(pkg.name)
    model, mmproj = pkg.paths()[:2]
    return str(model), str(mmproj)


class LlamaServer:
    def __init__(self, model: GGUFPackage, gpu_layers: int = 99, ctx: int = 16384):
        binary = config.llama_server_binary()
        if not binary:
            raise EngineNotInstalled("llama.cpp", "llama-server not found; run `hibr pull llama.cpp`")
        model_path, mmproj_path = model_paths(model)
        self.model = model
        self.busy, self.used = 0, time.perf_counter()
        self.log = config.home() / "logs" / f"llama-{re.sub(r'[^A-Za-z0-9.-]+', '_', model.name)}.log"
        self.command = [binary, "-m", model_path, "--mmproj", mmproj_path, "-ngl", str(gpu_layers), "-c", str(ctx),
                        "--alias", model.spec.alias, *model.spec.extra_args]
        self._start()

    def _start(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self.log.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log, "wb") as log:  # only this start: it says why a model did not load
            self.proc = subprocess.Popen([*self.command, "--port", str(self.port)], stdout=log, stderr=log)
        _end_with_us(self.proc)
        self._wait_ready()

    def _reason(self) -> str:
        """The last error llama-server wrote, or ""."""
        try:
            lines = self.log.read_text(encoding="utf-8", errors="replace").splitlines()
        except (OSError, AttributeError):
            return ""
        bad = [ln.strip() for ln in lines if re.search(r"error|failed|unable|out of memory", ln, re.I)]
        return bad[-1][:200] if bad else ""

    def _post(self, body: dict) -> dict:
        """Ask the model. If llama-server died (another program can take the GPU's memory), start it again once."""
        for last in (False, True):
            req = urllib.request.Request(f"{self.url}/v1/chat/completions", json.dumps(body).encode(),
                                         {"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=900) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:  # it is running and says no
                why = _error_text(e)
                if e.code >= 500 and not last and unload(self):  # perhaps no memory left: once more with the card to itself
                    self.stop()
                    self._start()
                    continue
                raise HibrError(f"{self.model.name} could not read this page: {why}" + (". The graphics card may be out of "
                                "memory: close other programs that use it, and try again" if e.code >= 500 else "")) from e
            except TimeoutError as e:
                raise HibrError(f"{self.model.name} took longer than 15 minutes on this page, so Hibr stopped waiting") from e
            except (OSError, http.client.HTTPException) as e:
                with contextlib.suppress(subprocess.TimeoutExpired):
                    self.proc.wait(3)  # the connection breaks a moment before the process is gone
                if self.proc.poll() is None:
                    raise
                if last:
                    raise HibrError(f"{self.model.name} stopped twice while reading. The graphics card may be out of memory: "
                                    "close other programs that use it, and try again") from e
                self._start()

    def _wait_ready(self, timeout: float = 300):
        end = time.time() + timeout
        while time.time() < end:
            if self.proc.poll() is not None:
                why = self._reason()
                raise HibrError(f"{self.model.name} could not start (llama-server exit code {self.proc.returncode})"
                                + (f": {why}" if why else "") + f". Its log: {self.log}")
            try:
                if urllib.request.urlopen(f"{self.url}/health", timeout=2).status == 200:
                    return
            except Exception:
                time.sleep(0.5)
        self.stop()
        raise HibrError(f"{self.model.name} did not finish loading within {timeout / 60:.0f} minutes. Its log: {self.log}")

    def chat(self, image: Image.Image, prompt: str, max_tokens: int = 4096, text_first: bool = False,
             schema: dict | None = None) -> str:
        """One image and a prompt. schema: a JSON schema the answer must follow (llama.cpp enforces it)."""
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue()).decode()
        content = [{"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}}]
        if prompt:  # some models (LightOnOCR) take the image alone
            text = {"type": "text", "text": prompt}
            content = [text, *content] if text_first else [*content, text]
        body = {"model": self.model.spec.alias, "temperature": 0, "max_tokens": max_tokens,
                "messages": [{"role": "user", "content": content}]}
        if schema:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema}}
        return self._post(body)["choices"][0]["message"].get("content") or ""

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(30)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def _error_text(e: urllib.error.HTTPError) -> str:
    try:
        body = e.read().decode("utf-8", "replace")
        error = json.loads(body).get("error")
        return str(error.get("message") if isinstance(error, dict) else error or body)[:300]
    except (OSError, ValueError, AttributeError):
        return f"llama-server answered {e.code}"


# ---------------------------------------------------------------- which models are loaded

_servers: dict[str, LlamaServer] = {}
_lock = threading.Condition()  # guards _servers and every server's `busy`; notified when a model stops reading
UNMEASURED = 2  # models kept loaded where free graphics memory can't be measured (Apple, AMD, no graphics card)
MB = 1024 * 1024


def _free_mb() -> int | None:
    """Free memory of the NVIDIA graphics cards together, or None when it can't be measured."""
    smi = shutil.which("nvidia-smi")
    if not smi:
        return None
    try:
        out = subprocess.run([smi, "--query-gpu=memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True,
                             timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        return sum(int(x) for x in out.split()) or None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _need_mb(model: GGUFPackage) -> int:
    """Memory a model takes when loaded: its files, plus about 1.6 GB for its context and working space (measured)."""
    return int(sum(p.stat().st_size for p in model.paths()[:2]) / MB * 1.05) + 1600


def _idle() -> list[LlamaServer]:
    return sorted((s for s in _servers.values() if not s.busy), key=lambda s: s.used)


def _drop(srv: LlamaServer) -> None:
    for name in [n for n, s in _servers.items() if s is srv]:
        del _servers[name]
    srv.stop()


def _make_room(model: GGUFPackage) -> None:
    """Unload models, the one used longest ago first, until this one fits. Called with _lock held; waits for a model that
    is reading, because two that don't fit together both fail or crawl."""
    while _servers:
        free = _free_mb()
        if len(_servers) < UNMEASURED if free is None else free >= _need_mb(model):
            return
        if idle := _idle():
            _drop(idle[0])
            if free is not None:  # the driver gives the memory back a moment after the process ends
                for _ in range(10):
                    if (_free_mb() or 0) > free:
                        break
                    time.sleep(0.2)
        else:
            _lock.wait(5)


def unload(keep: LlamaServer | None = None) -> int:
    """Unload every model that is not reading, except `keep`. Returns how many."""
    with _lock:
        gone = [s for s in _idle() if s is not keep]
        for s in gone:
            _drop(s)
        return len(gone)


def _get(model: GGUFPackage) -> LlamaServer:
    srv = _servers.get(model.name)
    if srv is None or srv.proc.poll() is not None:
        _servers.pop(model.name, None)
        _make_room(model)
        srv = _servers.get(model.name)  # another read may have loaded it while this one waited
        if srv is None or srv.proc.poll() is not None:
            srv = _servers[model.name] = LlamaServer(model)
    return srv


@contextlib.contextmanager
def using(model: GGUFPackage):
    """The model's server, loaded if needed, kept loaded until the block ends."""
    with _lock:
        srv = _get(model)
        srv.busy += 1
    try:
        yield srv
    finally:
        with _lock:
            srv.busy -= 1
            srv.used = time.perf_counter()
            _lock.notify_all()
        _watch_idle()


def keep_alive() -> float:
    """Seconds an unused model stays loaded; 0: until Hibr stops."""
    try:
        return max(0.0, float(os.environ.get("HIBR_KEEP_ALIVE", "10")) * 60)
    except ValueError:
        return 600.0


_timer: threading.Timer | None = None


def _watch_idle() -> None:
    """Unload models nobody used for keep_alive() seconds, so the graphics card is free for other programs."""
    global _timer
    keep = keep_alive()
    if not keep:
        return
    with _lock:
        now = time.perf_counter()
        for srv in _idle():
            if now - srv.used >= keep:
                _drop(srv)
        if _timer:
            _timer.cancel()
            _timer = None
        if _servers:
            wait = min((srv.used + keep - now for srv in _idle()), default=keep)
            _timer = threading.Timer(max(1.0, wait + 0.5), _watch_idle)
            _timer.daemon = True
            _timer.start()


@atexit.register
def stop_all():
    for srv in list(_servers.values()):
        srv.stop()
    _servers.clear()


# ---------------------------------------------------------------- no model outlives Hibr

_job = None


def _end_with_us(proc: subprocess.Popen) -> None:
    """Windows: put llama-server in a job that ends with this process, so a Hibr that is killed leaves no model behind
    holding the graphics card's memory. Elsewhere atexit and `hibr serve --parent-pid` do what they can."""
    global _job
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", wintypes.DWORD),
                    ("min_set", ctypes.c_size_t), ("max_set", ctypes.c_size_t), ("processes", wintypes.DWORD),
                    ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD), ("scheduling", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("process_memory", ctypes.c_size_t),
                    ("job_memory", ctypes.c_size_t), ("peak_process", ctypes.c_size_t), ("peak_job", ctypes.c_size_t)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    if _job is None:
        job = k32.CreateJobObjectW(None, None)
        info = Extended()
        info.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not job or not k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
            return
        _job = job  # never closed: Windows closes it, and so ends the models, when this process ends
    k32.AssignProcessToJobObject(_job, int(proc._handle))
