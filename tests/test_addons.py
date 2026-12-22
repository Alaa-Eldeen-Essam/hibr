"""Add-ons from other packages: found by entry point, shown to the app, and never able to stop Hibr."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from hibr import addons, fields, preprocess
from hibr.result import Line, Page, Result


class EP:
    def __init__(self, name, thing):
        self.name, self.thing = name, thing

    def load(self):
        if isinstance(self.thing, Exception):
            raise self.thing
        return self.thing


@pytest.fixture
def install(monkeypatch):
    def put(**groups):
        def find(group):
            return groups.get(group.split(".")[1], [])
        for m in (addons, fields, preprocess):
            monkeypatch.setattr(m, "entry_points", find)
        addons.installed.cache_clear()
    yield put
    addons.installed.cache_clear()


def test_without_add_ons_the_app_gets_hibrs_own_clean_up(install):
    install()
    d = addons.describe()
    assert d["pages"] == [] and d["fields"] == [] and [c["name"] for c in d["clean"]] == ["basic"]


def test_pages_routes_clean_ups_and_lists_are_offered(install):
    class Demo:
        version = "1.0"
        pages = [{"title": "Demo", "path": "/addons/demo/"}, {"title": "Elsewhere", "path": "https://example.com"}]

        @staticmethod
        def register(app):
            app.get("/addons/demo/")(lambda: "hi")

    class Letter:
        label, hint, fields = "Letter", "Sender and date", ["sender", "date"]

    def flat(image):
        return image

    install(addons=[EP("demo", Demo), EP("broken", RuntimeError("no"))], clean=[EP("flat_page", flat)], fields=[EP("letter", Letter)])
    d = addons.describe()
    assert d["pages"] == [{"title": "Demo", "path": "/addons/demo/", "addon": "demo"}]  # only pages of this computer
    assert d["addons"] == [{"name": "demo", "version": "1.0"}]
    assert d["clean"][1] == {"name": "flat_page", "label": "Flat page", "hint": None}
    assert d["fields"] == [{"name": "letter", "label": "Letter", "hint": "Sender and date", "fields": ["sender", "date"]}]
    app = FastAPI()
    addons.register(app)
    assert TestClient(app).get("/addons/demo/").json() == "hi"


def test_an_add_on_that_fails_to_register_is_skipped(install, capsys):
    class Bad:
        @staticmethod
        def register(app):
            raise ValueError("boom")

    install(addons=[EP("bad", Bad)])
    addons.register(FastAPI())
    assert "'bad' could not start: ValueError: boom" in capsys.readouterr().err


def test_a_list_can_finish_the_fields_from_the_pages_text(monkeypatch, tmp_path):
    from PIL import Image

    class Fake:
        name, variant = "fake", None

    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    monkeypatch.setattr(fields, "_engine", lambda *a: Fake())
    monkeypatch.setattr(fields, "_ask", lambda e, i, names: {n: None for n in names})
    read = Result("r", ["en"], [Page(0, 9, 9, [Line("Total 12.50", (1, 1, 5, 5))])])

    def finish(out, read):
        out.fields["total"] = fields.FieldValue("12.50", 0, read.pages[0].lines[0].bbox, True, normal="12.50")

    r = fields.extract(Image.new("RGB", (9, 9)), ["total"], read=read, finish=finish)
    assert r.to_dict()["fields"]["total"]["normal"] == "12.50" and r.values == {"total": "12.50"}
