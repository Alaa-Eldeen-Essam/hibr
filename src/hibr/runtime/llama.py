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

from PIL import Image

from .. import config
from ..errors import EngineNotInstalled, ModelNotInstalled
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
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self.model = model
        self.proc = subprocess.Popen(
            [binary, "-m", model_path, "--mmproj", mmproj_path, "-ngl", str(gpu_layers), "-c", str(ctx),
             "--port", str(self.port), "--alias", model.spec.alias, *model.spec.extra_args],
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


_servers: dict[str, LlamaServer] = {}
_lock = threading.Lock()


def get_server(model: GGUFPackage) -> LlamaServer:
    with _lock:
        srv = _servers.get(model.name)
        if srv is None or srv.proc.poll() is not None:
            srv = _servers[model.name] = LlamaServer(model)
        return srv


@atexit.register
def stop_all():
    for srv in list(_servers.values()):
        srv.stop()
    _servers.clear()
