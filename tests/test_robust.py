"""Odd files, names and answers that once gave a wrong or empty result, or an error nobody could act on."""

import io
import json
import os
import sys
import threading
import urllib.error
import urllib.request
import xml.dom.minidom
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from hibr import OCR, HibrError, keys, server
from hibr.batch import Watch, target_for
from hibr.engines import ENGINES, cloud
from hibr.engines.base import Engine
from hibr.inputs import open_pages, parse_pages
from hibr.postprocess.digits import normalize_line
from hibr.result import Line, Page, Result

IMG = Path(__file__).parent / "data" / "invoice_ar_en.png"


def data(im, fmt="PNG", **kw) -> bytes:
    buf = io.BytesIO()
    im.save(buf, fmt, **kw)
    return buf.getvalue()


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    for p in keys.PROVIDERS.values():
        for var in p["env"]:
            monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(server, "_pool", {})
    return tmp_path


@pytest.fixture
def seen(home, monkeypatch):
    """An engine that needs nothing, as `tesseract`, `gemini` and `server`; every read is noted."""
    seen = []

    class Fake(Engine):
        name, prompt = "tesseract", "default"

        def read_image(self, image):
            seen.append(self)
            self.asked = self.prompt
            return [Line("text", (0, 0, 50, 20))]

    class Server(Fake):
        name = "server"

    class Gemini(cloud.Gemini):
        read_image = Fake.read_image

    for cls in (Fake, Server, Gemini):
        monkeypatch.setitem(ENGINES, cls.name, cls)
    return seen


# ---------------------------------------------------------------- files


def test_a_phone_photo_is_read_upright():
    exif = Image.Exif()
    exif[0x112] = 6  # turned a quarter
    assert open_pages(data(Image.new("RGB", (200, 100)), "JPEG", exif=exif))[0].size == (100, 200)


def test_a_see_through_page_is_white_not_black():
    im = Image.new("RGBA", (50, 50), (0, 0, 0, 0))
    ImageDraw.Draw(im).rectangle((10, 10, 20, 20), fill="black")
    page = open_pages(data(im))[0]
    assert page.getpixel((0, 0)) == (255, 255, 255) and page.getpixel((15, 15)) == (0, 0, 0)


def test_a_16_bit_scan_keeps_its_greys():
    page = open_pages(data(Image.fromarray(np.array([[0, 40000, 65535]], dtype=np.uint16))))[0]
    assert [page.getpixel((x, 0))[0] for x in range(3)] == [0, 155, 255]


def test_unreadable_files_say_what_is_wrong():
    with pytest.raises(HibrError, match="not a PDF or an image"):
        open_pages(b"hello")
    with pytest.raises(HibrError, match="damaged"):
        open_pages(b"%PDF-1.4 cut")


def test_page_lists():
    assert parse_pages("1-3, 5,2") == [0, 1, 2, 4] and parse_pages("") is None
    for bad in ("abc", "0", "3-1", "1-", "1,,2"):
        with pytest.raises(HibrError, match="1-3,5"):
            parse_pages(bad)


@pytest.mark.parametrize("text", ["你好世界 发票", "こんにちは 東京", "한국어 문서", "नमस्ते दुनिया", "สวัสดีครับ", "𠮷野家 😀", "Привет Ελλάδα"])
def test_a_searchable_pdf_can_be_searched_in_every_script(text):
    pdfium = pytest.importorskip("pypdfium2")
    from hibr.pdf import searchable_pdf

    pdf = searchable_pdf(Result("x", ["en"], [Page(0, 600, 200, [Line(text, (10, 10, 400, 50))])]), [Image.new("RGB", (600, 200), "white")])
    assert pdfium.PdfDocument(pdf)[0].get_textpage().get_text_range() == text


def test_control_characters_do_not_break_the_xml():
    r = Result("x", ["en"], [Page(0, 100, 100, [Line("a\x0cb \x00c & d", (0, 0, 50, 10))])])
    for body in (r.to_hocr(), r.to_alto(), r.to_page_xml()):
        xml.dom.minidom.parseString(body.encode())


# ---------------------------------------------------------------- numbers


def test_letters_in_words_and_codes_stay():
    for text in ("Model3", "Level2", "H2O and CO2", "ISO9001", "10l of water", "I-95", "O157", "PO12345", "A1O5"):
        assert normalize_line(text) == text
    assert [normalize_line(t) for t in ("2O25", "l5/03/2024", "1OO0", "10O", "3.O5")] == ["2025", "15/03/2024", "1000", "100", "3.05"]


# ---------------------------------------------------------------- batch and watch


def test_files_with_the_same_name_keep_their_own_result(tmp_path):
    for n in ("scan.pdf", "scan.png", "other.png"):
        (tmp_path / n).write_bytes(b"x")
    names = [target_for(tmp_path / n, tmp_path, tmp_path / "out", "md").name for n in ("scan.pdf", "scan.png", "other.png")]
    assert names == ["scan.pdf.md", "scan.png.md", "other.md"]


def test_a_file_another_program_holds_open_is_tried_again(tmp_path):
    tries, notes = [], []

    def read(f):
        tries.append(f)
        if len(tries) < 3:
            raise PermissionError(13, "in use")
        return Result("e", ["en"], [Page(0, 10, 10, [Line("ok")])]), [None]

    (tmp_path / "a.png").write_bytes(b"x")
    w = Watch(tmp_path, tmp_path / "out", read, "text", on=lambda f, e: notes.append(e))
    for _ in range(5):
        w.look()
    assert len(tries) == 3 and notes == [None]


# ---------------------------------------------------------------- the API


def post(path, name="a.png", **form):
    return TestClient(server.app, raise_server_exceptions=False).post(path, files={"file": (name, IMG.read_bytes())}, data=form)


def test_downloads_may_have_any_name(seen):
    r = post("/api/ocr", "发票 März.png", engine="tesseract", format="pdf")
    assert r.status_code == 200 and "filename*=UTF-8''%E5%8F%91%E7%A5%A8" in r.headers["content-disposition"]


def test_wrong_requests_are_refused_before_reading(seen):
    assert post("/api/ocr", engine="tesseract", pages="abc").status_code == 400
    assert post("/api/ocr", engine="tesseract", format="docx").status_code == 422
    assert not seen


def test_a_one_time_prompt_is_not_kept_for_compare(seen):
    post("/api/ocr", engine="tesseract", prompt="ONE TIME", raw="true", refine_numbers="true")
    assert seen[-1].asked == "ONE TIME"
    assert "error" not in post("/api/compare", engines="tesseract").json()[0]
    assert seen[-1].asked == "default"


def test_the_api_answers_while_compare_reads(home, monkeypatch):
    go, reading = threading.Event(), threading.Event()

    class Slow(Engine):
        name = "tesseract"

        def read_image(self, image):
            reading.set()
            assert go.wait(20)
            return []

    monkeypatch.setitem(ENGINES, "tesseract", Slow)
    with TestClient(server.app) as c:
        t = threading.Thread(target=lambda: c.post("/api/compare", files={"file": ("a.png", IMG.read_bytes())}, data={"engines": "tesseract"}))
        t.start()
        assert reading.wait(20)
        answered = threading.Event()
        threading.Thread(target=lambda: (c.get("/api/version"), answered.set()), daemon=True).start()
        ok = answered.wait(5)
        go.set()
        t.join()
    assert ok


def test_a_deleted_key_and_a_new_model_apply_at_once(seen):
    c = TestClient(server.app)
    c.put("/api/keys/gemini", json={"key": "g-key-1234567890"})
    post("/api/ocr", engine="gemini")
    c.put("/api/cloud-models?provider=gemini", json={"model": "gemini-3-flash-preview"})
    post("/api/ocr", engine="gemini")
    assert [e.variant for e in seen] == ["gemini-3.1-flash-lite", "gemini-3-flash-preview"]
    c.delete("/api/keys/gemini")
    assert post("/api/ocr", engine="gemini").status_code == 424 and len(seen) == 2


def test_only_so_many_engines_stay_loaded(seen, monkeypatch):
    monkeypatch.setattr(server, "MAX_LOADED", 2)
    for langs in ("en", "fr", "en", "de"):
        post("/api/ocr", engine="tesseract", langs=langs)
    assert [k[1] for k in server._pool] == ["en", "de"]


def test_model_names_on_your_server_keep_their_case(seen):
    post("/api/ocr", engine="server:Qwen/Qwen3-VL-8B")
    assert seen[-1].variant == "Qwen/Qwen3-VL-8B"
    assert OCR("TESSERACT:Fix", langs="en").engine.variant == "fix"


def test_other_host_names_are_refused(monkeypatch):
    import uvicorn
    from fastapi import FastAPI

    app = FastAPI()
    app.get("/x")(lambda: 1)
    monkeypatch.setattr(server, "app", app)
    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: None)
    server.run("127.0.0.1", 1)
    c = TestClient(app)
    assert c.get("/x", headers={"host": "127.0.0.1:8765"}).status_code == 200
    assert c.get("/x", headers={"host": "evil.example"}).status_code == 400


# ---------------------------------------------------------------- cloud answers


def test_a_cut_off_or_wrapped_answer_keeps_its_complete_lines():
    cut = '[{"text":"Invoice 12","box_2d":[10,10,20,500],"label":"Title"},{"text":"Total 5","box_2d":[30,10,40'
    assert [(ln.text, ln.bbox) for ln in cloud.gemini_lines(cut, 1000, 1000)] == [("Invoice 12", (10, 10, 500, 20))]
    talk = 'Here it is:\n```json\n{"lines": [{"text": "A {b}", "bbox": [1, 2, 3, 4]}]}\n```\nDone.'
    assert [(ln.text, ln.bbox) for ln in cloud.pixel_lines(talk, 2, 2)] == [("A {b}", (2, 4, 6, 8))]
    assert [ln.text for ln in cloud.gemini_lines("Just {some} text", 10, 10)] == ["Just {some} text"]
    assert cloud.gemini_lines('{"lines": []}', 10, 10) == []


def test_an_empty_answer_is_an_error_not_a_blank_page(home, monkeypatch):
    keys.set_key("gemini", "k" * 20)
    keys.set_key("openai", "k" * 20)
    monkeypatch.setattr(cloud, "post_json", lambda *a: {"candidates": [{"finishReason": "RECITATION"}]})
    with pytest.raises(HibrError, match="RECITATION"):
        OCR("gemini", langs="en").read(IMG)
    monkeypatch.setattr(cloud, "post_json", lambda *a: {"choices": [{"finish_reason": "length", "message": {"content": None}}]})
    with pytest.raises(HibrError, match="length limit"):
        OCR("openai", langs="en").read(IMG)


def test_your_own_prompt_keeps_the_boxes(home, monkeypatch):
    sent = []
    keys.set_key("gemini", "k" * 20)

    def post_json(url, body, headers, provider):
        sent.append(json.dumps(body))
        return {"candidates": [{"content": {"parts": [{"text": '[{"text": "A", "box_2d": [0, 0, 500, 500]}]'}]}}]}

    monkeypatch.setattr(cloud, "post_json", post_json)
    line = OCR("gemini", langs="en", prompt="Read only the handwriting.").read(IMG).pages[0].lines[0]
    assert line.bbox and "Read only the handwriting." in sent[-1] and "box_2d" in sent[-1]
    assert cloud.Gemini.finish_prompt("Give box_2d and text") == "Give box_2d and text"
    assert "{w} x {h}" in cloud.Claude.finish_prompt("Mine") and cloud.Server.finish_prompt("OCR:") == "OCR:"


def test_mistral_blocks_have_boxes_and_confidence(home, monkeypatch):
    keys.set_key("mistral", "k" * 20)
    w, h = Image.open(IMG).size
    at = lambda x1, y1, x2, y2: dict(top_left_x=x1, top_left_y=y1, bottom_right_x=x2, bottom_right_y=y2)  # noqa: E731
    page = {"markdown": "# Invoice\n\nA\nB\n\n| a | b |\n|---|---|\n| 1 | 2 |", "dimensions": {"width": w * 2, "height": h * 2, "dpi": 200},
            "blocks": [{"type": "title", "content": "# Invoice", **at(20, 20, 200, 60), "confidence_scores": {"average_content_confidence_score": 0.98}},
                       {"type": "text", "content": "A\nB", **at(20, 100, 200, 200)},
                       {"type": "image", "content": "![x](x)", "image_id": "x", **at(0, 0, 9, 9)},
                       {"type": "table", "content": "| a | b |\n|---|---|\n| 1 | 2 |", **at(20, 300, 200, 400)}]}
    asked = []
    monkeypatch.setattr(cloud, "post_json", lambda url, body, *a: asked.append(body) or {"pages": [page]})
    lines = OCR("mistral", langs="en", fix_digits=False).read(IMG).pages[0].lines
    assert [(ln.text.split("\n")[0], ln.bbox, ln.label, ln.confidence) for ln in lines] == [
        ("Invoice", (10, 10, 100, 30), "Title", 0.98), ("A", (10, 50, 100, 75), None, None), ("B", (10, 75, 100, 100), None, None),
        ("| a | b |", (10, 150, 100, 200), "Table", None)]
    assert asked[-1]["confidence_scores_granularity"] == "block"
    page["blocks"] = []  # OCR 3
    lines = OCR("mistral:mistral-ocr-2512", langs="en").read(IMG).pages[0].lines
    assert [ln.text for ln in lines][:3] == ["Invoice", "A", "B"] and "confidence_scores_granularity" not in asked[-1]


# ---------------------------------------------------------------- downloads, workers, the command line


@pytest.fixture
def web(monkeypatch):
    """A small download server: ranges as real ones, 416 past the end, and optionally a connection that closes early."""
    body, state = b"0123456789" * 1000, {"cut": 0}

    def urlopen(req, timeout=None):
        start = int((req.get_header("Range") or "bytes=0-")[6:-1])
        if start >= len(body):
            raise urllib.error.HTTPError(req.full_url, 416, "Range", {}, io.BytesIO())
        part = io.BytesIO(body[start:start + state["cut"]] if state["cut"] else body[start:])
        part.status, part.headers = 206 if start else 200, {"Content-Length": str(len(body) - start)}
        return part

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return SimpleNamespace(body=body, state=state)


def test_a_download_goes_on_from_any_partial_file(tmp_path, web):
    from hibr.registry.download import FileSpec, fetch

    for size in (len(web.body), None):
        for start in (0, 5000, len(web.body), len(web.body) + 7):
            dest = tmp_path / f"m{size}_{start}.gguf"
            dest.with_name(dest.name + ".part").write_bytes((web.body + b"garbage")[:start])
            fetch(FileSpec(dest, "https://x/y", size=size))
            assert dest.read_bytes() == web.body, (size, start)
    web.state["cut"] = 4000
    spec = FileSpec(tmp_path / "cut.gguf", "https://x/y")
    for _ in range(2):
        with pytest.raises(IOError, match="Try again to continue"):
            fetch(spec)
    fetch(spec)
    assert spec.dest.read_bytes() == web.body


def test_an_engine_survives_its_worker(tmp_path, monkeypatch):
    from hibr import isolation

    class Worker:
        def __init__(self, pack):
            self.known, self.up = set(), True

        def alive(self):
            return self.up

        def ask(self, m):
            if m["op"] == "open":
                self.known.add(m["id"])
                return {"variant": None}
            assert m["id"] in self.known
            return {"lines": [], "raw": None}

    monkeypatch.setattr(isolation, "Worker", Worker)
    monkeypatch.setattr(isolation, "_workers", {})
    e = isolation.RemoteEngine(ENGINES["paddle"], ["en"])
    image = Image.new("RGB", (5, 5))
    assert e.read_image(image) == []
    isolation.worker("paddle").up = False  # it crashed
    assert e.read_image(image) == []


def test_brackets_in_messages_are_shown(monkeypatch):
    import typer
    from rich.console import Console

    from hibr import cli

    out = io.StringIO()
    monkeypatch.setattr(cli, "err", Console(file=out, width=200))
    with pytest.raises(typer.Exit):
        cli._fail("The API needs: pip install hibr[server]")
    assert "hibr[server]" in out.getvalue()


def test_settings_changed_at_the_same_time_are_all_kept(home):
    from hibr import config

    ts = [threading.Thread(target=config.set_setting, args=(f"k{i}", i)) for i in range(20)]
    [t.start() for t in ts], [t.join() for t in ts]
    assert [config.get_setting(f"k{i}") for i in range(20)] == list(range(20)) and not list(home.glob("*.tmp"))


# ---------------------------------------------------------------- several models, one graphics card


@pytest.fixture
def card(monkeypatch):
    """A 6000 MB card on which every model takes 2500 MB."""
    from hibr.runtime import llama

    class Srv:
        def __init__(self, model):
            assert llama._free_mb() is None or llama._free_mb() >= 2500, "loaded without room"
            self.model, self.busy, self.used, self.up = model, 0, 0.0, True
            self.proc = SimpleNamespace(poll=lambda: None if self.up else 1)

        def stop(self):
            self.up = False

    monkeypatch.setattr(llama, "_servers", {})
    monkeypatch.setattr(llama, "LlamaServer", Srv)
    monkeypatch.setattr(llama, "_need_mb", lambda m: 2500)
    monkeypatch.setattr(llama, "_free_mb", lambda: 6000 - 2500 * len(llama._servers))
    monkeypatch.setenv("HIBR_KEEP_ALIVE", "0")
    return llama


def model(name):
    return SimpleNamespace(name=name)


def test_the_model_used_longest_ago_makes_room(card):
    for n in ("a", "b", "a", "c"):
        with card.using(model(n)):
            pass
    assert list(card._servers) == ["a", "c"]


def test_a_model_that_reads_is_never_unloaded(card):
    done = []

    def third():
        with card.using(model("c")):
            done.append("c")

    with card.using(model("a")), card.using(model("b")):
        t = threading.Thread(target=third)
        t.start()
        t.join(0.3)
        assert not done and card._servers["a"].up and card._servers["b"].up
    t.join(10)
    assert done == ["c"]


def test_two_models_where_memory_cannot_be_measured(card, monkeypatch):
    monkeypatch.setattr(card, "_free_mb", lambda: None)
    for n in ("a", "b", "c"):
        with card.using(model(n)):
            pass
    assert list(card._servers) == ["b", "c"]


def test_an_unused_model_is_unloaded(card, monkeypatch):
    monkeypatch.setattr(card, "keep_alive", lambda: 0.01)
    with card.using(model("a")):
        pass
    card._timer.join(5)
    assert not card._servers


def test_llama_servers_own_error_is_shown(monkeypatch):
    from hibr.runtime.llama import LlamaServer

    s = LlamaServer.__new__(LlamaServer)
    s.model, s.url = model("glm-ocr"), "http://x"

    def refuse(*a, **k):
        raise urllib.error.HTTPError("x", 400, "Bad", {}, io.BytesIO(b'{"error": {"message": "image is too large"}}'))

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    with pytest.raises(HibrError, match="glm-ocr could not read this page: image is too large"):
        s._post({})


@pytest.mark.skipif(os.name != "nt", reason="Windows job objects")
def test_no_model_outlives_a_killed_hibr():
    import subprocess
    import time

    code = ("import subprocess,sys,time; from hibr.runtime.llama import _end_with_us;"
            "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); _end_with_us(p); print(p.pid, flush=True); time.sleep(60)")
    parent = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    pid = int(parent.stdout.readline())
    assert server._alive(pid)
    parent.kill()
    for _ in range(50):
        if not server._alive(pid):
            return
        time.sleep(0.1)
    raise AssertionError("the model's process is still there")
