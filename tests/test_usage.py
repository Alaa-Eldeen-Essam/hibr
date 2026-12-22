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
    assert usage.cost("mistral", "mistral-ocr-latest", {"usage_info": {"pages_processed": 1}}) is None
    usage.set_price("mistral:mistral-ocr-latest", page=0.002)
    assert usage.cost("mistral", "mistral-ocr-latest", {"usage_info": {"pages_processed": 3}}) == pytest.approx(0.006)
    usage.set_price("mistral:mistral-ocr-latest")
    assert usage.price("mistral", "mistral-ocr-latest") is None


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
