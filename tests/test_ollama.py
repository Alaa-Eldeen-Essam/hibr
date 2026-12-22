"""Ollama extras for the `server` engine: which models read images, and pulling one (fake Ollama, no network)."""

import http.server
import json
import threading

import pytest
from fastapi.testclient import TestClient

from hibr.engines import cloud
from hibr.errors import HibrError

PULLED: list[str] = []


class FakeOllama(http.server.BaseHTTPRequestHandler):
    """Answers like Ollama: /v1/models, /api/version, /api/show (capabilities) and a streaming /api/pull."""

    def log_message(self, *a):
        pass

    def _send(self, body: bytes, kind="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/v1/models":
            self._send(json.dumps({"data": [{"id": "llava:7b"}, {"id": "llama3:8b"}]}).encode())
        elif self.path == "/api/version":
            self._send(b'{"version": "0.30.0"}')
        else:
            self.send_error(404)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/show":
            caps = ["completion", "vision"] if body["model"].startswith("llava") else ["completion"]
            self._send(json.dumps({"capabilities": caps}).encode())
        elif self.path == "/api/pull":
            PULLED.append(body["model"])
            if body["model"] == "nope":
                lines = [{"status": "pulling manifest"}, {"error": "pull model manifest: file does not exist"}]
            else:
                lines = [{"status": "pulling manifest"},
                         {"status": "pulling 1a2b", "digest": "sha256:1a2b", "total": 2000, "completed": 1000},
                         {"status": "pulling 1a2b", "digest": "sha256:1a2b", "total": 2000, "completed": 2000},
                         {"status": "success"}]
            self._send("".join(json.dumps(x) + "\n" for x in lines).encode(), "application/x-ndjson")
        else:
            self.send_error(404)


@pytest.fixture
def ollama(tmp_path, monkeypatch):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    monkeypatch.setenv("HIBR_SERVER_URL", f"http://127.0.0.1:{srv.server_address[1]}/v1")
    cloud._VISION_CACHE.clear()
    PULLED.clear()
    yield srv
    srv.shutdown()


def test_ollama_models_say_which_read_images(ollama):
    info = cloud.server_models()
    assert info["reachable"] and info["ollama"]
    assert info["vision"] == {"llava:7b": True, "llama3:8b": False}


def test_pull_streams_progress_and_reports_errors(ollama):
    events = list(cloud.pull_server_model("glm-ocr"))
    assert PULLED == ["glm-ocr"]
    assert events[1] == {"status": "pulling 1a2b", "completed": 1000, "total": 2000}
    assert events[-1] == {"status": "success"}
    with pytest.raises(HibrError, match="file does not exist"):
        list(cloud.pull_server_model("nope"))
    with pytest.raises(HibrError, match="one model name"):
        list(cloud.pull_server_model("two words"))


def test_pull_api_streams_and_fails_cleanly_without_ollama(ollama, monkeypatch):
    from hibr.server import app

    client = TestClient(app)
    r = client.post("/api/server/pull", json={"model": "glm-ocr"})
    lines = [json.loads(x) for x in r.text.splitlines()]
    assert r.status_code == 200 and lines[-1] == {"status": "success"}
    assert client.get("/api/server/suggestions").json()[0]["model"] == "glm-ocr"

    monkeypatch.setenv("HIBR_SERVER_URL", "http://127.0.0.1:9/v1")  # nothing listens there: not Ollama
    r = client.post("/api/server/pull", json={"model": "glm-ocr"})
    assert r.status_code == 400 and "No Ollama answers" in r.json()["detail"]


def test_other_servers_report_no_vision_info(tmp_path, monkeypatch):
    class LMStudio(FakeOllama):  # OpenAI-compatible only: no /api/version
        def do_GET(self):
            if self.path == "/v1/models":
                return self._send(json.dumps({"data": [{"id": "qwen3-vl-8b"}]}).encode())
            self.send_error(404)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), LMStudio)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    monkeypatch.setenv("HIBR_SERVER_URL", f"http://127.0.0.1:{srv.server_address[1]}/v1")
    try:
        info = cloud.server_models()
        assert info["reachable"] and not info["ollama"] and info["vision"] == {}
    finally:
        srv.shutdown()
