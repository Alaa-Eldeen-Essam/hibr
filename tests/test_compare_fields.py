"""The same fields from several engines: how disagreements are judged, and every way to ask."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from hibr import compare
from hibr.compare import amount, compare_fields, read_as, verdict
from hibr.errors import HibrError, ModelNotInstalled
from hibr.fields import Fields, FieldValue
from hibr.result import Line, Page, Result

IMG = Path(__file__).parent / "data" / "invoice_ar_en.png"
PAGE = Page(0, 600, 400, [Line("Invoice No. 1O45", (0, 0, 200, 20)), Line("Total: 1,250.00 USD", (0, 100, 200, 120)),
                          Line("Subtotal: 1,205.00", (0, 60, 200, 80)), Line("Acme Trading Ltd", (0, 200, 200, 220))])


@pytest.fixture
def engines(monkeypatch):
    answers = {"glm-ocr": {"number": "1045", "total": "1,250.00", "seller": "Acme Trading Ltd", "date": None},
               "gemini": {"number": "1045", "total": "1250", "seller": "ACME Trading Ltd.", "date": "5 May"}}

    def extract(source, names, langs, engine, pages, find, **kw):
        if engine not in answers:
            raise ModelNotInstalled(engine)
        return Fields(engine, {n: FieldValue(answers[engine][n], 0) for n in names})

    monkeypatch.setattr(compare, "extract", extract)


def test_amounts():
    for text in ("1,250.00", "1.250,00", "$ 1250", "1 250,00 €", "١٬٢٥٠٫٠٠", "1250 USD", "1,250"):
        assert amount(text) == 1250, text
    assert amount("12.50") == 12.5 and amount("-3,5") == -3.5
    assert [amount(t) for t in ("05/03/2024", "INV-22", "5 May 2024", "", "A4")] == [None] * 5


def test_verdicts():
    assert verdict(["1,250.00", "1250"]) == "same"
    assert verdict(["12.50", "1250"]) == "number"  # the same digits, another amount
    assert verdict(["05/03/2024", "05/08/2024"]) == "number"
    assert verdict(["Acme Ltd", "ACME LTD."]) == "same"
    assert verdict(["Acme Ltd", "Acne Ltd"]) == "text"
    assert verdict(["5 May", None]) == "missing" and verdict([None, None]) == "same"
    assert verdict(["1045", None, "1046"]) == "number"  # the more serious one wins


def test_what_another_engine_read_there():
    assert read_as("1045", PAGE)[0] == "1O45"
    assert read_as("1,250.00", PAGE)[0] == "1,250.00"
    assert read_as("1,250.80", PAGE, box=(0, 100, 200, 120))[0] == "1,250.00"  # the place decides between two alike
    assert read_as("Berlin", PAGE) is None
    assert read_as("5", Page(0, 9, 9, [Line("75 rue", (0, 0, 9, 9))])) is None


def test_disagreements_come_first(engines):
    c = compare_fields("x", ["seller", "total", "date", "number"], ["glm-ocr", "gemini", "tesseract"],
                       read=lambda e: Result(e, ["en"], [PAGE]))
    assert [(r.name, r.verdict) for r in c.rows] == [("number", "number"), ("date", "missing"), ("seller", "same"), ("total", "same")]
    assert c.rows[0].values["tesseract"].value == "1O45" and c.rows[0].values["tesseract"].box == (0, 0, 200, 20)


def test_one_failing_engine_does_not_stop_the_others(engines):
    c = compare_fields("x", ["total"], ["glm-ocr", "hf:a/b", "tesseract"], read=lambda e: 1 / 0)
    assert set(c.errors) == {"hf:a/b", "tesseract"} and list(c.rows[0].values) == ["glm-ocr"]
    with pytest.raises(ModelNotInstalled):
        compare_fields("x", ["total"], ["hf:a/b", "tesseract"], read=lambda e: Result(e, ["en"], [PAGE]))
    with pytest.raises(HibrError, match="two engines"):
        compare_fields("x", ["total"], ["gemini"])


def test_engines_that_only_read_get_a_model_to_find_the_fields(engines):
    c = compare_fields("x", ["total"], ["tesseract", "mistral"], read=lambda e: Result(e, ["en"], [PAGE]))
    assert c.engines == ["glm-ocr", "tesseract", "mistral"] and c.rows[0].verdict == "same"


def test_api_and_cli(engines, monkeypatch):
    from typer.testing import CliRunner

    from hibr import server
    from hibr.cli import app

    r = TestClient(server.app).post("/api/fields/compare", files={"file": ("a.png", IMG.read_bytes())},
                                    data={"fields": "total, date", "engines": "glm-ocr,gemini"})
    assert [x["name"] for x in r.json()["rows"]] == ["date", "total"]
    r = TestClient(server.app).post("/api/fields/compare", files={"file": ("a.png", IMG.read_bytes())}, data={"fields": "total", "engines": "hf:a/b,hf:c/d"})
    assert r.status_code == 424
    out = CliRunner().invoke(app, ["compare", str(IMG), "-m", "glm-ocr,gemini", "--fields", "total,date"])
    assert out.exit_code == 0 and "not in all" in out.output
    out = CliRunner().invoke(app, ["compare", str(IMG), "-m", "glm-ocr,gemini", "--fields", "total", "--json"])
    assert json.loads(out.stdout)["rows"][0]["verdict"] == "same"


TABLE = [("Room 25, Main Street 60", 0), ("12 180 2,160", 100), ("40 25 1,000", 140), ("15 60 900", 180), ("5 95 475", 220)]


def _table(*change):
    return Page(0, 600, 400, [Line(dict(change).get(t, t), (0, y, 300, y + 20)) for t, y in TABLE])


def test_a_field_with_several_values(monkeypatch):
    from hibr import fields

    assert fields.several("[180, 25, 60, 95]") == ["180", "25", "60", "95"]
    assert fields.several('["2,160", "1,000"]') == fields.several("[2,160, 1,000]") == ["2,160", "1,000"]
    assert fields.several("[draft]") is None and fields.several("180, 25") is None
    assert fields.several("12,40,15,5") == ["12", "40", "15", "5"]
    assert fields.several("5,40 €, 3,90 €, 11,50 €") == ["5,40 €", "3,90 €", "11,50 €"]
    assert [fields.several(v) for v in ("March 21, 2025", "Main St 5, 10115, Berlin", "1,250,000", "12,34,567", "5, 6, May", "1,250.00")] == [None] * 6
    assert fields.parse('{"p": [5.10, 7]}', ["p"])["p"] == '["5.10", "7"]'
    assert fields.parse('{"prices": "[list of prices]", "note": "[sic] 5"}', ["prices", "note"]) == {"prices": None, "note": "[sic] 5"}
    boxes = [b[1] for _, b in fields.locate_all(["180", "25", "60", "95"], _table())]
    assert boxes == [100, 140, 180, 220]  # the rows of the table, not the address

    items = ["180", "25", "60", "95"]
    monkeypatch.setattr(compare, "extract", lambda *a, **k: Fields("glm-ocr", {"prices": FieldValue("; ".join(items), 0, items=items)}))
    pages = {"good": _table(), "same": _table(), "wrong": _table(("40 25 1,000", "40 26 1,000")),
             "short": _table(("5 95 475", "5 475")),
             "block": Page(0, 600, 400, [Line("\n".join(f"| {t} |" for t, _ in TABLE), (0, 0, 300, 400))]),
             "badblock": Page(0, 600, 400, [Line("\n".join(f"| {t} |" for t, _ in TABLE).replace(" 60 9", " 66 9"), (0, 0, 300, 400))])}

    def ask(*engines):
        row = compare_fields("x", ["prices"], engines, read=lambda e: Result(e, ["en"], [pages[e]])).rows[0]
        return row.verdict, [row.values[e].value for e in engines]

    assert ask("good", "same") == ("same", ["180; 25; 60; 95"] * 2)
    assert ask("good", "wrong") == ("number", ["180; 25; 60; 95", "180; 26; 60; 95"])
    assert ask("wrong", "good") == ("number", ["180; 26; 60; 95", "180; 25; 60; 95"])
    assert ask("good", "block") == ("same", ["180; 25; 60; 95"] * 2)  # rows of unknown height still match, by their order
    assert ask("good", "badblock") == ("number", ["180; 25; 60; 95", "180; 25; 66; 95"])
    assert ask("good", "short")[1][1].startswith("180; 25; 60; ") and ask("good", "short")[0] != "same"
