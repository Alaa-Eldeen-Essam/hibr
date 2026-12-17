"""Cloud engines with the network mocked (response shapes from the providers' docs). No key or money needed."""
import json
from pathlib import Path

import pytest

import hibr.engines.cloud as cloud
from hibr import OCR, HibrError, keys
from hibr.errors import EngineNotInstalled

IMG = Path(__file__).parent / "data" / "invoice_ar_en.png"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    for var in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "MISTRAL_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    return tmp_path


def test_no_key_explains_how_to_add_one(home):
    with pytest.raises(EngineNotInstalled, match="hibr key set gemini"):
        OCR("gemini", langs="ar,en")


def test_keys_are_stored_and_masked(home, monkeypatch):
    keys.set_key("mistral", "sk-abcdefghijklmnop")
    key, source = keys.get("mistral")
    assert key == "sk-abcdefghijklmnop" and source.endswith("keys.json")
    assert keys.status()[1]["masked"] == "sk-a…mnop"
    monkeypatch.setenv("MISTRAL_API_KEY", "env-key-0000000000")
    assert keys.get("mistral")[1] == "environment variable MISTRAL_API_KEY"  # env wins over the file


def test_auto_never_picks_a_cloud_engine(home, monkeypatch):
    keys.set_key("gemini", "g-key-1234567890")
    try:
        engine = OCR("auto", langs="ar").name
    except HibrError:
        return  # no local engine installed in this temp home: fine, still not cloud
    assert engine not in ("gemini", "mistral")


def test_mistral_markdown_becomes_lines_and_tables(home, monkeypatch):
    keys.set_key("mistral", "m-key-1234567890")
    sent = {}

    def fake_post(url, body, headers, provider):
        sent.update(url=url, body=body, headers=headers)
        return {"pages": [{"index": 0, "markdown": "# Nile Paper Co.\n\nInvoice No. 2025-117\n\n"
                           "| Item | Qty |\n|---|---|\n| Stapler | 5 |\n\nفاتورة رقم ١١٧",
                           "dimensions": {"width": 900, "height": 220}}]}

    monkeypatch.setattr(cloud, "post_json", fake_post)
    r = OCR("mistral", langs="ar,en").read(IMG)
    lines = r.pages[0].lines
    assert sent["url"] == "https://api.mistral.ai/v1/ocr"
    assert sent["headers"]["Authorization"] == "Bearer m-key-1234567890"
    assert sent["body"]["model"] == "mistral-ocr-latest"
    assert sent["body"]["document"]["image_url"].startswith("data:image/png;base64,")
    assert (lines[0].text, lines[0].label) == ("Nile Paper Co.", "Title")
    assert lines[2].label == "Table" and lines[2].text.startswith("| Item | Qty |")
    assert lines[3].text == "فاتورة رقم ١١٧"


def test_mistral_separate_tables_are_put_back(home, monkeypatch):
    keys.set_key("mistral", "m-key-1234567890")
    monkeypatch.setattr(cloud, "post_json", lambda *a: {"pages": [{
        "index": 0, "markdown": "Invoice\n\n[tbl-0.md](tbl-0.md)\n\nThanks",
        "tables": [{"id": "tbl-0.md", "content": "| Item | Qty |\n|---|---|\n| Stapler | 5 |", "format": "markdown"}]}]})
    lines = OCR("mistral", langs="en").read(IMG).pages[0].lines
    assert any(l.label == "Table" for l in lines)
    assert not any("tbl-0" in l.text for l in lines)
    assert any(l.text.startswith("| Item | Qty |") for l in lines)


def test_mistral_chat_model_reads_json_lines(home, monkeypatch):
    keys.set_key("mistral", "m-key-1234567890")
    sent = {}

    def fake_post(url, body, headers, provider):
        sent.update(url=url, body=body)
        return {"choices": [{"message": {"content": '{"lines": [{"text": "Nile Paper Co.", "label": "Title", '
                                                    '"box_2d": [0, 0, 500, 1000]}, {"text": "فاتورة"}]}'}}]}

    monkeypatch.setattr(cloud, "post_json", fake_post)
    lines = OCR("mistral:mistral-medium-latest", langs="ar,en").read(IMG).pages[0].lines
    assert sent["url"] == "https://api.mistral.ai/v1/chat/completions"
    assert sent["body"]["model"] == "mistral-medium-latest"
    image_part = sent["body"]["messages"][0]["content"][1]
    assert image_part["type"] == "image_url" and image_part["image_url"].startswith("data:image/png;base64,")
    assert [(l.text, l.label) for l in lines] == [("Nile Paper Co.", "Title"), ("فاتورة", None)]
    assert lines[0].bbox is not None


def test_gemini_json_with_boxes(home, monkeypatch):
    keys.set_key("gemini", "g-key-1234567890")
    sent = {}
    reply = [{"text": "Invoice No. 2025-117", "box_2d": [100, 20, 300, 450], "label": "Text"},
             {"text": "فاتورة رقم ١١٧", "box_2d": [500, 20, 700, 600], "label": "Text"}]

    def fake_post(url, body, headers, provider):
        sent.update(url=url, body=body, headers=headers)
        return {"candidates": [{"content": {"parts": [{"text": "```json\n" + json.dumps(reply) + "\n```"}]}}]}

    monkeypatch.setattr(cloud, "post_json", fake_post)
    r = OCR("gemini:gemini-4-carbon", langs="ar,en").read(IMG)
    assert sent["url"].endswith("/models/gemini-4-carbon:generateContent")
    assert sent["headers"]["x-goog-api-key"] == "g-key-1234567890"
    page = r.pages[0]
    assert [l.text for l in page.lines] == ["Invoice No. 2025-117", "فاتورة رقم ١١٧"]
    x1, y1, x2, y2 = page.lines[0].bbox  # 0-1000 boxes scaled to pixels
    assert round(x1) == round(0.02 * page.width) and round(y2) == round(0.3 * page.height)


def test_gemini_plain_text_fallback_and_block(home, monkeypatch):
    keys.set_key("gemini", "g-key-1234567890")
    monkeypatch.setattr(cloud, "post_json", lambda *a: {"candidates": [{"content": {"parts": [{"text": "line one\nline two"}]}}]})
    assert OCR("gemini", langs="en").read(IMG).text == "line one\nline two"
    monkeypatch.setattr(cloud, "post_json", lambda *a: {"promptFeedback": {"blockReason": "SAFETY"}})
    with pytest.raises(HibrError, match="SAFETY"):
        OCR("gemini", langs="en").read(IMG)
