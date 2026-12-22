"""Usage counts, cost estimates and the monthly cloud limit. No provider is called."""

import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from typer.testing import CliRunner

from hibr import usage
from hibr.engines import ENGINES
from hibr.engines.base import Engine
from hibr.errors import HibrError
from hibr.ocr import OCR
from hibr.result import Line

PAGE = Image.new("RGB", (40, 20), "white")


class Cloud(Engine):
    name = provider = "gemini"
    description = licence = "test"
    cloud = True
    default_variant = "gemini-3.1-flash-lite"
    reply = {"usageMetadata": {"promptTokenCount": 1_000_000, "candidatesTokenCount": 100_000, "thoughtsTokenCount": 100_000}}
    calls = 0

    def check(self):
        pass

    def read_image(self, image):
        Cloud.calls += 1
        self.last_raw = self.reply
        return [Line("hello")]


class Local(Cloud):
    name = "local"
    cloud = False
    default_variant = None


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    monkeypatch.delenv("HIBR_NO_USAGE")
    for c in (Cloud, Local):
        monkeypatch.setitem(ENGINES, c.name, c)
        monkeypatch.setattr(c, "importable", classmethod(lambda k: True), raising=False)
    Cloud.calls = 0
    return tmp_path


def test_costs_from_each_providers_reply(home):
    assert usage.cost("gemini", "gemini-3.1-flash-lite", Cloud.reply) == pytest.approx(0.25 + 0.2 * 1.5)  # thinking is output
    assert usage.cost("openai", "gpt-6.1-terra", {"usage": {"prompt_tokens": 2000, "completion_tokens": 1000}}) == pytest.approx(0.007)
    assert usage.cost("claude", "claude-opus-5-5", {"usage": {"input_tokens": 1000, "output_tokens": 1000}}) == pytest.approx(0.024)
    assert usage.cost("openrouter", "any/model", {"usage": {"prompt_tokens": 5, "completion_tokens": 5, "cost": 0.0123}}) == 0.0123
    assert usage.cost("google-vision", None, {"responses": []}) == 0  # the free pages of the month
    assert usage.cost("ocr-space", None, {}) == 0
    assert usage.cost("mistral", "mistral-ocr-latest", {"usage_info": {"pages_processed": 2}}) == pytest.approx(0.008)
    assert usage.cost("mistral", "mistral-small-latest", {"usage": {"prompt_tokens": 1000, "completion_tokens": 1000}}) == pytest.approx(0.00075)
    assert usage.cost("mistral", "not-listed", {"usage": {"prompt_tokens": 1000}}) is None
    usage.set_price("mistral:mistral-ocr-latest", page=0.002)
    assert usage.cost("mistral", "mistral-ocr-latest", {"usage_info": {"pages_processed": 3}}) == pytest.approx(0.006)
    usage.set_price("mistral:mistral-ocr-latest")
    assert usage.price("mistral", "mistral-ocr-latest") == {"page": 0.004}


def test_pages_cache_hits_and_costs_are_counted_without_any_content(home, monkeypatch):
    monkeypatch.delenv("HIBR_NO_CACHE")
    for _ in range(3):
        OCR("gemini", langs="en").read_images([PAGE])
    OCR("local", langs="en").read_images([PAGE])
    s = usage.summary()
    cloud, local = s["engines"]
    assert (cloud["engine"], cloud["pages"], cloud["cached"], cloud["cost"]) == ("gemini", 1, 2, 0.55)
    assert (local["pages"], local["cloud"], local["cost"]) == (1, False, None)
    assert s["spent"] == 0.55 and s["pages"] == 2 and Cloud.calls == 2
    assert "hello" not in next((home / "usage").glob("*.jsonl")).read_text(encoding="utf-8")


def test_the_limit_stops_the_next_cloud_page_not_local_ones(home):
    usage.set_limit(1.0)
    OCR("gemini", langs="en").read_images([PAGE, PAGE])  # 0.55, then 1.10: the last page may pass it
    with pytest.raises(usage.SpendingLimit, match=r"about \$1.10 of \$1.00"):
        OCR("gemini", langs="en").read_images([PAGE])
    assert Cloud.calls == 2
    OCR("local", langs="en").read_images([PAGE])
    usage.set_limit(None)
    OCR("gemini", langs="en").read_images([PAGE])


def test_a_limit_needs_a_price(home, monkeypatch):
    usage.set_limit(5)
    with pytest.raises(usage.SpendingLimit, match="hibr cloud price gemini:new-model"):
        OCR("gemini:new-model", langs="en").read_images([PAGE])
    usage.set_price("gemini:new-model", 1, 2)
    OCR("gemini:new-model", langs="en").read_images([PAGE])
    monkeypatch.setenv("HIBR_NO_USAGE", "1")
    with pytest.raises(usage.SpendingLimit, match="can't count"):
        OCR("gemini", langs="en").read_images([PAGE])


def test_a_paid_reply_hibr_cannot_use_is_counted(home, monkeypatch):
    def fail(self, image):
        self.last_raw = self.reply
        raise HibrError("blocked")

    monkeypatch.setattr(Cloud, "read_image", fail)
    with pytest.raises(HibrError, match="blocked"):
        OCR("gemini", langs="en").read_images([PAGE])
    row = usage.summary()["engines"][0]
    assert (row["pages"], row["failed"], row["cost"]) == (0, 1, 0.55)


def test_api_and_cli(home):
    from hibr.cli import app
    from hibr.server import app as api

    c = TestClient(api)
    OCR("gemini:odd", langs="en").read_images([PAGE])
    got = c.get("/api/usage").json()
    assert got["unpriced"] == 1 and got["engines"][0]["cost"] is None and got["limit"] is None
    assert c.put("/api/usage/limit", json={"usd": 3}).json()["limit"] == 3
    assert c.put("/api/usage/limit", json={"usd": -1}).status_code == 400
    assert c.get("/api/usage?month=../x").status_code == 400
    assert c.put("/api/usage/price", json={"name": "gemini:odd", "input": 1, "output": 2}).json()["price"] == {"input": 1, "output": 2}
    run = lambda *a: CliRunner().invoke(app, list(a))  # noqa: E731
    assert "unknown" in run("usage").output
    assert "$3.00 a month" in run("cloud", "limit").output and "No cloud limit" in run("cloud", "limit", "off").output
    assert json.loads((home / "settings.json").read_text()).get("cloud_limit") is None
    assert c.delete("/api/usage").json() == {"months": 1} and usage.summary()["pages"] == 0


def _write(home, month, rows):
    (home / "usage").mkdir(exist_ok=True)
    (home / "usage" / f"{month}.jsonl").write_text("\n".join(json.dumps(
        {"t": f"{month}-{day:02d}T10:00:00", "kind": "page", "engine": e, "model": None, "s": s, **more}) for day, e, s, more in rows))


def test_days_and_insights_of_a_past_month(home):
    paid = {"cloud": True, "in": 1, "out": 1, "cost": 0.01}
    rows = [(1, "surya", 60, {})] + [(2, "surya", 8.0, {})] * 8 + [(3, "doctr", 1.0, {})] * 6 + [(9, "gemini", 4, paid)] * 5 + \
           [(9, "gemini", 0, {"cached": True})] * 10
    _write(home, "2025-02", rows)
    u = usage.summary("2025-02")
    assert u["by"] == "day" and len(u["bars"]) == 28 and u["bars"][8] == {"t": "2025-02-09T00:00:00", "pages": 5, "cached": 10}
    assert next(r for r in u["engines"] if r["engine"] == "surya")["seconds"] == 8.0  # not the page that loaded the model
    assert u["saved_seconds"] == 40 and u["saved_cost"] == pytest.approx(0.1)
    text = {i["kind"]: i["text"] for i in u["insights"]}
    assert text["cache"] == "The cache answered 10 pages and saved you about 40 seconds and $0.10 of cloud reads."
    assert text["speed"].startswith("doctr reads a page in 1.0\u00a0s and surya in 8.0\u00a0s: 8 times faster here.")
    assert text["cost"] == "gemini costs you about $1.00 per 100 pages." and "limit" not in text
    assert text["busy"] == "Your busiest day was Sunday, February 9, with 15 pages."


def test_few_pages_give_no_insights_and_the_limit_does(home, monkeypatch):
    _write(home, "2025-02", [(1, "surya", 8, {}), (2, "doctr", 1, {})])
    assert usage.summary("2025-02")["insights"] == []

    class Day(usage.datetime):
        @classmethod
        def now(cls):
            return cls(2025, 3, 10, 12)

    monkeypatch.setattr(usage, "datetime", Day)
    _write(home, "2025-03", [(5, "gemini", 4, {"cloud": True, "cost": 1.0})])
    usage.set_limit(2)
    assert usage.summary()["insights"][0]["text"] == "At this pace you reach your $2.00 cloud limit around March 20."
    usage.set_limit(1)
    assert "is reached" in usage.summary()["insights"][0]["text"]
    usage.set_limit(50)
    assert usage.summary()["insights"] == []


def test_any_range_down_to_the_minute(home):
    _write(home, "2025-02", [(27, "surya", 8, {}), (28, "surya", 8, {})])
    _write(home, "2025-03", [(1, "surya", 8, {}), (2, "gemini", 4, {"cloud": True, "cost": 0.5})])
    u = usage.summary(start="2025-02-28", end="2025-03-02")  # across two files; a date alone as the end is the whole day
    assert (u["month"], u["by"], u["pages"], u["spent"], u["spent_this_month"]) == (None, "day", 3, 0.5, 0)
    assert [b["pages"] for b in u["bars"]] == [1, 1, 1]
    u = usage.summary(start="2025-02-28T09:30", end="2025-02-28T10:00")  # both ends included
    assert u["by"] == "hour" and [(b["t"][11:16], b["pages"]) for b in u["bars"]] == [("09:00", 0), ("10:00", 1)]
    assert usage.summary(start="2025-02-28T10:01", end="2025-02-28T12:00")["pages"] == 0
    u = usage.summary(start="1999-01-01", end="2025-12-31")
    assert u["by"] == "month" and u["bars"][0] == {"t": "2025-02-01T00:00:00", "pages": 2, "cached": 0} and u["bars"][1]["pages"] == 2
    assert usage.summary(end="2025-02-27")["pages"] == 1
    assert usage.summary(start="1999-01-01", end="2001-01-01")["bars"] == []


def test_a_wrong_range_says_what_is_wrong(home):
    from hibr.cli import app
    from hibr.server import app as api

    for bad, why in (({"start": "soon"}, "2026-12-22T14:30"), ({"start": "2025-03-02", "end": "2025-03-01"}, "after the end"),
                     ({"month": "2025-03", "start": "2025-03-01"}, "not both")):
        with pytest.raises(HibrError, match=why):
            usage.summary(**bad)
        assert TestClient(api).get("/api/usage", params=bad).status_code == 400
    _write(home, "2025-02", [(27, "surya", 8, {})])
    out = CliRunner().invoke(app, ["usage", "--from", "2025-02-27T09:00", "--to", "2025-02-27"]).output
    assert "2025-02-27 09:00" in out and "surya" in out


def test_the_limit_is_about_this_month_whatever_the_range(home):
    OCR("gemini", langs="en").read_images([PAGE])
    usage.set_limit(0.5)
    now = usage.datetime.now()
    assert "is reached" in usage.summary(start=(now - usage.timedelta(hours=1)).isoformat())["insights"][0]["text"]
    past = usage.summary(start="2025-01-01", end="2025-01-31")
    assert past["insights"] == [] and past["spent"] == 0 and past["spent_this_month"] == 0.55
