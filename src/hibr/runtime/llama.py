"""One llama-server per GGUF vision model, started by Hibr and reused until the process exits.

Surya 2.5 and Nuqta both run here. Hibr owns the server because Surya 0.24.1's own launcher
crashes on Windows (os.WNOHANG), and because `hibr serve` must keep models warm between requests.
"""
from __future__ import annotations

import atexit
import base64
import io
import json
import socket
import subprocess
import threading
import time
import urllib.request
from dataclasses import dataclass

from PIL import Image

from .. import config
from ..errors import EngineNotInstalled, ModelNotInstalled


@dataclass(frozen=True)
class GGUFModel:
    repo: str
    model_file: str
    mmproj_file: str
    alias: str
    extra_args: tuple[str, ...] = ()

    def paths(self) -> tuple[str, str]:
        """Local file paths; never downloads (that is `hibr pull`)."""
        from huggingface_hub import hf_hub_download
        from huggingface_hub.errors import LocalEntryNotFoundError

        try:
            return tuple(hf_hub_download(self.repo, f, cache_dir=config.hf_cache(), local_files_only=True)
                         for f in (self.model_file, self.mmproj_file))
        except LocalEntryNotFoundError as e:
            raise ModelNotInstalled(self.alias, self.repo) from e


class LlamaServer:
    def __init__(self, model: GGUFModel, gpu_layers: int = 99, ctx: int = 16384):
        binary = config.llama_server_binary()
        if not binary:
            raise EngineNotInstalled("llama.cpp", "llama-server not found; run `hibr pull llama.cpp`")
        model_path, mmproj_path = model.paths()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self.model = model
        self.proc = subprocess.Popen(
            [binary, "-m", model_path, "--mmproj", mmproj_path, "-ngl", str(gpu_layers), "-c", str(ctx),
             "--port", str(self.port), "--alias", model.alias, *model.extra_args],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._wait_ready()

    def _wait_ready(self, timeout: float = 300):
        end = time.time() + timeout
        while time.time() < end:
            if self.proc.poll() is not None:
                raise RuntimeError(f"llama-server exited with code {self.proc.returncode}")
            try:
                if urllib.request.urlopen(f"{self.url}/health", timeout=2).status == 200:
                    return
            except Exception:
                time.sleep(0.5)
        self.stop()
        raise TimeoutError("llama-server did not become ready")

    def chat(self, image: Image.Image, prompt: str, max_tokens: int = 4096) -> str:
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue()).decode()
        body = {"model": self.model.alias, "temperature": 0, "max_tokens": max_tokens, "messages": [
            {"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                {"type": "text", "text": prompt}]}]}
        req = urllib.request.Request(f"{self.url}/v1/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=900) as r:
            return json.load(r)["choices"][0]["message"]["content"]

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(30)
            except subprocess.TimeoutExpired:
                self.proc.kill()


_servers: dict[GGUFModel, LlamaServer] = {}
_lock = threading.Lock()


def get_server(model: GGUFModel) -> LlamaServer:
    with _lock:
        srv = _servers.get(model)
        if srv is None or srv.proc.poll() is not None:
            srv = _servers[model] = LlamaServer(model)
        return srv


@atexit.register
def stop_all():
    for srv in list(_servers.values()):
        srv.stop()
    _servers.clear()
