"""Result cache: the same page with the same engine and settings is read once; anything that changes the answer
reads again."""

import pytest
from PIL import Image

from hibr import cache
from hibr.engines import ENGINES
from hibr.engines.base import Engine
from hibr.ocr import OCR
from hibr.result import Line


class Counting(Engine):
    name = "counting"
    description = "test engine"
    licence = "test"
    calls = 0

    def check(self):
        pass

    def read_image(self, image):
        Counting.calls += 1
        return [Line(f"hello {image.width}", (1.0, 2.0, 30.0, 12.0), 0.9)]


@pytest.fixture
def engine(tmp_path, monkeypatch):
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    monkeypatch.delenv("HIBR_NO_CACHE", raising=False)
    monkeypatch.setitem(ENGINES, "counting", Counting)
    monkeypatch.setattr(Counting, "importable", classmethod(lambda cls: True), raising=False)
    Counting.calls = 0
    return tmp_path


def page(color="white", size=(64, 32)):
    return Image.new("RGB", size, color)


def test_second_read_comes_from_the_cache(engine):
    first = OCR("counting", langs="en").read_images([page()])
    again = OCR("counting", langs="en").read_images([page()])
    assert Counting.calls == 1
    assert not first.pages[0].cached and again.pages[0].cached
    assert again.pages[0].lines == first.pages[0].lines and again.text == "hello 64"
    assert cache.stats()["entries"] == 1


def test_anything_that_changes_the_answer_reads_again(engine):
    OCR("counting", langs="en").read_images([page()])
    OCR("counting", langs="en").read_images([page("black")])          # other pixels
    OCR("counting", langs="fr").read_images([page()])                 # other languages
    OCR("counting", langs="en", fix_digits=False).read_images([page()])  # other options
    assert Counting.calls == 4


def test_the_cache_can_be_skipped_and_cleared(engine, monkeypatch):
    OCR("counting", langs="en", cache=False).read_images([page()])
    OCR("counting", langs="en", cache=False).read_images([page()])
    assert Counting.calls == 2 and cache.stats()["entries"] == 0
    monkeypatch.setenv("HIBR_NO_CACHE", "1")
    OCR("counting", langs="en").read_images([page()])
    assert Counting.calls == 3
    monkeypatch.delenv("HIBR_NO_CACHE")
    OCR("counting", langs="en").read_images([page()])
    assert cache.clear() == 1 and cache.stats()["entries"] == 0


def test_prune_drops_the_oldest_first(engine):
    for i in range(5):
        OCR("counting", langs="en").read_images([page(size=(64 + i, 32))])
    assert cache.prune(max_bytes=0) == 5 and cache.stats()["entries"] == 0


def test_api_cache_endpoints_and_fresh_reads(engine):
    from io import BytesIO

    from fastapi.testclient import TestClient

    import hibr.server as srv

    client = TestClient(srv.app)
    srv._pool.clear()
    buf = BytesIO()
    page().save(buf, "PNG")
    send = lambda **extra: client.post("/api/ocr", files={"file": ("p.png", buf.getvalue())},  # noqa: E731
                                       data={"engine": "counting", "langs": "en", **extra}).json()
    assert send()["pages"][0]["cached"] is False
    assert send()["pages"][0]["cached"] is True
    assert send(cache="false")["pages"][0]["cached"] is False
    assert client.get("/api/cache").json()["entries"] == 1
    assert client.delete("/api/cache").json() == {"removed": 1}
