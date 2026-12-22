"""The watch folder: files are read once they stop changing, one bad file does not stop it, and only from this computer."""

import time

from fastapi.testclient import TestClient
from PIL import Image

from hibr.batch import Watch
from hibr.result import Line, Page, Result


def reader(seen):
    def read(f):
        if "bad" in f.name:
            raise ValueError("not an image")
        seen.append(f.name)
        return Result("e", ["en"], [Page(0, 10, 10, [Line(f"text of {f.name}")])]), [None]
    return read


def test_files_are_read_when_steady_once_and_again_when_replaced(tmp_path):
    seen, notes = [], []
    w = Watch(tmp_path, tmp_path / "out", reader(seen), "text", on=lambda f, e: notes.append((f.name, e)))
    (tmp_path / "a.png").write_bytes(b"part")
    assert w.look() == 0  # new: wait and see
    (tmp_path / "a.png").write_bytes(b"part and more")
    assert w.look() == 0  # still growing
    assert w.look() == 1 and w.look() == 0
    assert (tmp_path / "out" / "a.txt").read_text(encoding="utf-8") == "text of a.png"
    (tmp_path / "a.png").write_bytes(b"a newer scan, longer")
    w.look()
    assert w.look() == 1 and seen == ["a.png", "a.png"]
    (tmp_path / "bad.pdf").write_bytes(b"x")
    (tmp_path / "notes.docx").write_bytes(b"x")
    w.look()
    assert w.look() == 1 and w.look() == 0  # reported once, not retried for ever
    assert notes[-1] == ("bad.pdf", "ValueError: not an image")


def test_results_from_before_are_kept(tmp_path):
    seen = []
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "old.md").write_text("mine")
    (tmp_path / "old.png").write_bytes(b"x")
    w = Watch(tmp_path, tmp_path / "out", reader(seen))
    w.look(), w.look()
    assert seen == [] and (tmp_path / "out" / "old.md").read_text() == "mine"


def test_api_watches_a_folder(tmp_path, monkeypatch):
    import threading

    import hibr.server as srv

    class Reader:
        name = "fake"

        def read_images(self, images):
            return Result("fake", ["en"], [Page(0, 10, 10, [Line("found it")])])

    one = (Reader(), threading.Lock())
    monkeypatch.setattr(srv, "_engine", lambda *a: one)
    monkeypatch.setattr("hibr.batch.Watch.__init__.__defaults__", (*Watch.__init__.__defaults__[:-1], 0.05))
    c = TestClient(srv.app)
    assert c.post("/api/watch", json={"folder": str(tmp_path / "nope")}).status_code == 422
    assert c.post("/api/watch", json={"folder": str(tmp_path), "out": str(tmp_path)}).status_code == 422
    assert c.post("/api/watch", json={"folder": str(tmp_path)}).json()["running"] is True
    Image.new("RGB", (30, 30), "white").save(tmp_path / "scan.png")
    for _ in range(100):
        if files := c.get("/api/watch").json()["files"]:
            break
        time.sleep(0.05)
    assert files[0]["name"] == "scan.png" and files[0]["error"] is None
    assert (tmp_path / "hibr-out" / "scan.md").read_text(encoding="utf-8").strip() == "found it"
    assert c.delete("/api/watch").json()["running"] is False
    far = TestClient(srv.app, client=("192.168.1.9", 5000))
    assert far.get("/api/watch").status_code == 403 and far.post("/api/watch", json={"folder": str(tmp_path)}).status_code == 403
