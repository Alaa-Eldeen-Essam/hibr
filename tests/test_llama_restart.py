"""A llama-server that dies while reading (another program took the GPU's memory) is started again once."""

import http.server
import threading
from types import SimpleNamespace

import pytest

from hibr.errors import HibrError
from hibr.runtime.llama import LlamaServer


def server(monkeypatch, dies: int, alive=False):
    """A LlamaServer whose process is a small local web server that drops the first `dies` requests."""
    s = LlamaServer.__new__(LlamaServer)
    s.model, s.starts, left = SimpleNamespace(name="glm-ocr"), 0, [dies]

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            if left[0]:
                left[0] -= 1
                self.connection.close()
                return
            self.send_response(200), self.end_headers()
            self.wfile.write(b'{"ok": 1}')

        def log_message(self, *a):
            pass

        def finish(self):
            try:
                super().finish()
            except (OSError, ValueError):
                pass

    def start():
        web = http.server.HTTPServer(("127.0.0.1", 0), H)
        web.handle_error = lambda *a: None
        threading.Thread(target=web.serve_forever, daemon=True).start()
        s.starts += 1
        s.url = f"http://127.0.0.1:{web.server_port}"
        s.proc = SimpleNamespace(poll=lambda: None if alive or not left[0] and s.starts > dies else 1, wait=lambda t: None)

    s._start = start
    start()
    return s


def test_one_crash_is_not_noticed(monkeypatch):
    s = server(monkeypatch, 1)
    assert s._post({}) == {"ok": 1} and s.starts == 2


def test_two_crashes_say_what_to_do(monkeypatch):
    s = server(monkeypatch, 2)
    with pytest.raises(HibrError, match="graphics card may be out of memory"):
        s._post({})
    assert s.starts == 2


def test_a_running_server_is_not_restarted(monkeypatch):
    s = server(monkeypatch, 1, alive=True)
    with pytest.raises(OSError):
        s._post({})
    assert s.starts == 1
