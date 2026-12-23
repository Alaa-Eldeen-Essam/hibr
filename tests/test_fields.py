"""Named fields as JSON: parsing the model's answer, finding each value on the page, and every way to call it."""

import contextlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import hibr
from hibr import cache, fields
from hibr.errors import HibrError
from hibr.result import Line, Page, Result

IMG = Path(__file__).parent / "data" / "invoice_ar_en.png"
READ = Result("rapidocr", ["en"], [Page(0, 800, 600, [
    Line("Invoice No. 2025-117", (10, 20, 300, 44)), Line("Subtotal 1,250.00", (10, 60, 300, 84)),
    Line("Total due 1,250.00", (10, 100, 300, 124)), Line("Bill to: 18 Elm Street,", (10, 140, 300, 164)),
    Line("Portland", (10, 170, 90, 194))])])


def test_parse_keeps_values_and_blanks_the_rest():
    names = ["date", "total", "iban", "phone", "名前"]
    raw = '```json\n{"date": " 5 May ", "total": 12.5, "iban": "N/A", "phone": null, "名前": "名前"}\n```'
    assert fields.parse(raw, names) == {"date": "5 May", "total": "12.5", "iban": None, "phone": None, "名前": None}
    with pytest.raises(HibrError, match="did not answer with JSON"):
        fields.parse("I cannot read this", names)


def test_locate_finds_the_right_line_across_scripts():
    page = READ.pages[0]
    assert fields.locate("2025-117", "invoice number", page) == (True, (10, 20, 300, 44))
    assert fields.locate("$1,250.00", "total due", page)[1] == (10, 100, 300, 124)  # the line named like the field
    assert fields.locate("18 Elm Street, Portland", "address", page) == (True, (10, 140, 300, 194))  # two lines
    assert fields.locate("50", "tax", page) == (False, None)  # not a part of 1,250
    other = Page(0, 100, 100, [Line("発行日：2025年3月18日", (0, 0, 9, 9)), Line("المبلغ ١٬٢٥٠", (0, 10, 9, 19))])
    assert fields.locate("2025年3月18日", "発行日", other)[0] and fields.locate("1,250", "المبلغ", other)[0]


def test_a_table_block_gives_the_row_not_the_whole_table():
    page = Page(0, 100, 100, [Line("| Item | Total |\n|---|---|\n| Pens | 95 |\n| Paper | 256 |", (0, 0, 90, 30))])
    assert fields.locate("256", "Paper", page) == (True, (0, 20.0, 90, 30.0))


@pytest.fixture
def model(monkeypatch, tmp_path):
    """A stand-in for GLM-OCR: answers per page, and counts how often it is asked."""
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    asked = []

    class Fake:
        name, variant = "fake", None

    def ask(engine, image, names):
        asked.append(list(names))
        known = {"date": "5 May"} if len(asked) == 1 else {"total": "1,250.00"}
        return {n: known.get(n) for n in names}

    monkeypatch.setattr(fields, "_engine", lambda name, langs: Fake())
    monkeypatch.setattr(fields, "_ask", ask)
    return asked


def test_later_pages_are_asked_only_for_what_is_missing(model, monkeypatch):
    pages = [Image.new("RGB", (40, 30), c) for c in ("white", "grey", "black")]
    monkeypatch.setattr("hibr.inputs.open_pages", lambda source, want: pages)
    read = Result("x", ["en"], [Page(0, 40, 30, [Line("no date here")]), Page(1, 40, 30, [Line("Total 1,250.00", (1, 2, 3, 4))])])
    r = hibr.extract_fields("doc.pdf", ["date", "total"], read=read)
    assert model == [["date", "total"], ["total"]]  # and the third page not at all
    assert r.values == {"date": "5 May", "total": "1,250.00"}
    assert (r.fields["date"].found, r.fields["date"].box) == (False, None)
    assert (r.fields["total"].page, r.fields["total"].found, r.fields["total"].box) == (1, True, (1, 2, 3, 4))


def test_answers_are_cached(model, monkeypatch):
    monkeypatch.delenv("HIBR_NO_CACHE")
    for _ in range(2):
        hibr.extract_fields(IMG, ["date"], read=READ)
    assert len(model) == 1 and cache.stats()["entries"] == 1
    hibr.extract_fields(IMG, ["date"], read=READ, use_cache=False)
    assert len(model) == 2


def test_bad_requests_say_what_to_do(monkeypatch, tmp_path):
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    with pytest.raises(HibrError, match="at least one field"):
        hibr.extract_fields(IMG, [" "])
    with pytest.raises(HibrError, match="hibr pull glm-ocr"):
        hibr.extract_fields(IMG, ["date"])
    with pytest.raises(HibrError, match="only transcribes"):
        hibr.extract_fields(IMG, ["date"], engine="tesseract")


def test_cloud_and_server_models_answer_through_their_own_response(monkeypatch):
    class Gemini:
        prompt = None

        def read_image(self, image):
            assert '"date"' in self.prompt and "null" in self.prompt
            self.last_raw = {"candidates": [{"content": {"parts": [{"text": '{"date": "5 May"}'}]}}]}

    assert fields._ask(Gemini(), None, ["date"]) == {"date": "5 May"}
    assert fields._reply_text({"choices": [{"message": {"content": "{}"}}]}) == "{}"
    assert fields._reply_text({"content": [{"type": "text", "text": "{}"}]}) == "{}"


def test_the_model_is_asked_with_a_schema(monkeypatch):
    from hibr.engines.vlm import GLMOCR

    seen = {}

    class Server:
        def chat(self, image, prompt, max_tokens, text_first, schema):
            seen.update(prompt=prompt, schema=schema)
            return '{"date": "5 May"}'

    monkeypatch.setattr("hibr.runtime.llama.using", lambda pkg: contextlib.nullcontext(Server()))
    engine = GLMOCR.__new__(GLMOCR)
    engine.package = None
    assert fields._ask(engine, None, ["date"]) == {"date": "5 May"}
    assert seen["prompt"].startswith(fields.GLM_PROMPT) and seen["schema"]["required"] == ["date"]


def test_api_cli_and_added_lists(model, monkeypatch):
    from typer.testing import CliRunner

    from hibr.cli import app
    from hibr.server import app as api

    class Added:
        fields = ["total"]

        @staticmethod
        def check(values):
            return {"date": "not a real date"} if values["date"] == "5 May" else {}

    monkeypatch.setattr(fields, "lists", lambda: {"demo": Added})
    sent = json.dumps({"engine": "e", "languages": ["en"], "pages": [
        {"index": 0, "width": 800, "height": 600, "lines": [{"text": "on 5 May", "bbox": [1, 2, 3, 4]}]}]})
    r = TestClient(api).post("/api/fields", files={"file": IMG.open("rb")},
                             data={"fields": "date, phone", "result": sent, "list": "demo"}).json()
    assert r["values"] == {"date": "5 May", "phone": None, "total": None}
    assert r["fields"]["date"]["box"] == [1, 2, 3, 4] and r["fields"]["date"]["problem"] == "not a real date"
    assert TestClient(api).post("/api/fields", files={"file": IMG.open("rb")}, data={"fields": " , "}).status_code == 400

    model.clear()
    real = fields.extract
    monkeypatch.setattr(fields, "extract", lambda *a, **k: real(*a, **{**k, "read": READ}))
    out = CliRunner().invoke(app, ["fields", str(IMG), "date", "phone"])
    assert out.exit_code == 0 and '"date": "5 May"' in out.stdout and '"phone": null' in out.stdout
