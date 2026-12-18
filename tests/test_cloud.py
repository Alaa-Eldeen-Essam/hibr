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
    for var in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "MISTRAL_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY",
                "OPENROUTER_API_KEY", "HIBR_SERVER_KEY", "HIBR_SERVER_URL", "GROQ_API_KEY", "GOOGLE_VISION_API_KEY",
                "OCR_SPACE_API_KEY"):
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


def _chat_reply(sent):
    def fake_post(url, body, headers, provider):
        sent.update(url=url, body=body, headers=headers, provider=provider)
        return {"choices": [{"message": {"content": '```json\n{"lines": [{"text": "Invoice No. 2025-117", '
                                                    '"box_2d": [100, 0, 300, 500], "label": "Title"}]}\n```'}}]}
    return fake_post


@pytest.mark.parametrize("engine,url,model", [
    ("openai", "https://api.openai.com/v1/chat/completions", "gpt-6.1-terra"),
    ("openrouter:x-ai/grok-4.7", "https://openrouter.ai/api/v1/chat/completions", "x-ai/grok-4.7"),
    ("groq", "https://api.groq.com/openai/v1/chat/completions", "qwen/qwen3.8-27b"),
])
def test_openai_compatible_cloud(home, monkeypatch, engine, url, model):
    keys.set_key(engine.split(":")[0], "key-1234567890")
    sent = {}
    monkeypatch.setattr(cloud, "post_json", _chat_reply(sent))
    r = OCR(engine, langs="en", keep_raw=True).read(IMG)
    assert sent["url"] == url and sent["body"]["model"] == model
    assert sent["headers"]["Authorization"] == "Bearer key-1234567890"
    image = sent["body"]["messages"][0]["content"][1]
    assert image["type"] == "image_url" and image["image_url"]["url"].startswith("data:image/png;base64,")
    line = r.pages[0].lines[0]
    assert (line.text, line.label) == ("Invoice No. 2025-117", "Title") and line.bbox is not None
    assert r.pages[0].raw["choices"]  # keep_raw keeps the provider's reply


def test_raw_is_off_by_default(home, monkeypatch):
    keys.set_key("openai", "key-1234567890")
    monkeypatch.setattr(cloud, "post_json", _chat_reply({}))
    assert OCR("openai", langs="en").read(IMG).pages[0].raw is None


def test_server_needs_no_key_and_uses_the_configured_url(home, monkeypatch):
    with pytest.raises(EngineNotInstalled, match="server:<model>"):
        OCR("server", langs="en")
    monkeypatch.setenv("HIBR_SERVER_URL", "http://127.0.0.1:1234/v1/")
    sent = {}
    monkeypatch.setattr(cloud, "post_json", _chat_reply(sent))
    OCR("server:qwen3-vl:8b", langs="en").read(IMG)
    assert sent["url"] == "http://127.0.0.1:1234/v1/chat/completions"
    assert sent["body"]["model"] == "qwen3-vl:8b" and "Authorization" not in sent["headers"]


def test_claude_sdk_request_and_pixel_boxes(home, monkeypatch):
    anthropic = pytest.importorskip("anthropic")
    httpx2 = pytest.importorskip("httpx2")
    keys.set_key("claude", "sk-ant-test-1234567890")
    seen = {}

    def handler(request):
        seen.update(url=str(request.url), headers=dict(request.headers), body=json.loads(request.content))
        return httpx2.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
            "stop_reason": "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 10},
            "content": [{"type": "text", "text": '{"lines": [{"text": "Nile Paper Co.", "bbox": [0, 0, 450, 110], '
                                                 '"label": "Title"}]}'}]})

    monkeypatch.setattr(cloud, "_claude_client", lambda key: anthropic.Anthropic(
        api_key=key, http_client=httpx2.Client(transport=httpx2.MockTransport(handler))))
    r = OCR("claude", langs="ar,en", keep_raw=True).read(IMG)
    body = seen["body"]
    assert seen["url"].endswith("/v1/messages?beta=true") or seen["url"].endswith("/v1/messages")
    assert body["model"] == "claude-opus-5-5" and body["fallbacks"] == "default"
    assert "server-side-fallback-2026-07-01" in seen["headers"].get("anthropic-beta", "")
    image = body["messages"][0]["content"][0]
    assert image["type"] == "image" and image["source"]["media_type"] == "image/png"
    page = r.pages[0]
    w, h = cloud.claude_image_size(page.width, page.height, 2576, 4784)
    assert page.lines[0].text == "Nile Paper Co."
    assert page.lines[0].bbox == pytest.approx((0, 0, 450 * page.width / w, 110 * page.height / h))
    assert page.raw["stop_reason"] == "end_turn"


def test_claude_refusal_is_an_error(home, monkeypatch):
    anthropic = pytest.importorskip("anthropic")
    httpx2 = pytest.importorskip("httpx2")
    keys.set_key("claude", "sk-ant-test-1234567890")
    reply = {"id": "msg_2", "type": "message", "role": "assistant", "model": "claude-haiku-5-5", "stop_reason": "refusal",
             "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 0}, "content": []}
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx2.Response(200, json=reply)

    monkeypatch.setattr(cloud, "_claude_client", lambda key: anthropic.Anthropic(
        api_key=key, http_client=httpx2.Client(transport=httpx2.MockTransport(handler))))
    with pytest.raises(HibrError, match="declined"):
        OCR("claude:claude-haiku-5-5", langs="en").read(IMG)
    assert "fallbacks" not in seen["body"]  # Haiku takes no server-side fallback


def test_claude_image_size_matches_anthropic_examples():
    assert cloud.claude_image_size(1920, 1080, 1568, 1568) == (1456, 819)
    assert cloud.claude_image_size(1075, 1520, 1568, 1568) == (924, 1307)
    assert cloud.claude_image_size(900, 220, 2576, 4784) == (900, 220)


def _gv_word(text, x0, y0, x1, y1, brk=None):
    """One word in the shape of Cloud Vision's fullTextAnnotation (zero coordinates are left out, as Google does)."""
    verts = [{"x": x0, "y": y0}, {"x": x1, "y": y0}, {"x": x1, "y": y1}, {"x": x0, "y": y1}]
    verts = [{k: v for k, v in p.items() if v} for p in verts]
    syms = [{"text": c} for c in text]
    if brk:
        syms[-1]["property"] = {"detectedBreak": {"type": brk}}
    return {"boundingBox": {"vertices": verts}, "symbols": syms, "confidence": 0.9}


def test_google_vision_document_text(home, monkeypatch):
    keys.set_key("google-vision", "test-google-vision-key")
    sent = {}

    def fake_post(url, body, headers, provider):
        sent.update(url=url, body=body, headers=headers)
        para = {"words": [_gv_word("Invoice", 0, 10, 80, 30, "SPACE"), _gv_word("No.", 90, 10, 120, 30, "EOL_SURE_SPACE"),
                          _gv_word("Total", 0, 50, 60, 70, "LINE_BREAK")]}
        return {"responses": [{"fullTextAnnotation": {"pages": [{"blocks": [{"paragraphs": [para]}]}]}}]}

    monkeypatch.setattr(cloud, "post_json", fake_post)
    r = OCR("google-vision", langs="en").read(IMG)
    assert sent["url"] == "https://vision.googleapis.com/v1/images:annotate"
    assert sent["headers"] == {"x-goog-api-key": "test-google-vision-key"}
    req = sent["body"]["requests"][0]
    assert req["features"] == [{"type": "DOCUMENT_TEXT_DETECTION"}] and req["image"]["content"]
    lines = r.pages[0].lines
    assert [l.text for l in lines] == ["Invoice No.", "Total"]
    assert lines[0].bbox == (0, 10, 120, 30) and lines[1].bbox == (0, 50, 60, 70)


def test_google_vision_error_is_reported(home, monkeypatch):
    keys.set_key("google-vision", "test-google-vision-key")
    monkeypatch.setattr(cloud, "post_json", lambda *a: {"responses": [{"error": {"code": 7, "message": "API disabled"}}]})
    with pytest.raises(HibrError, match="API disabled"):
        OCR("google-vision", langs="en").read(IMG)


def test_ocr_space_words_become_lines(home, monkeypatch):
    import io

    keys.set_key("ocr-space", "K000000000000")
    sent = {}
    reply = {"IsErroredOnProcessing": False, "ParsedResults": [{"ParsedText": "Nile Paper Co.", "TextOverlay": {
        "Lines": [{"Words": [{"WordText": "Nile", "Left": 10, "Top": 20, "Width": 40, "Height": 12},
                             {"WordText": "Paper", "Left": 55, "Top": 20, "Width": 50, "Height": 12}]}]}}]}

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=None):
        sent.update(url=req.full_url, headers=dict(req.header_items()), data=req.data)
        return Resp(json.dumps(reply).encode())

    monkeypatch.setattr(cloud.urllib.request, "urlopen", fake_urlopen)
    r = OCR("ocr-space", langs="en").read(IMG)
    assert sent["url"] == "https://api.ocr.space/parse/image" and sent["headers"]["Apikey"] == "K000000000000"
    assert b"OCREngine=2" in sent["data"] and b"isOverlayRequired=true" in sent["data"] and b"language=auto" in sent["data"]
    line = r.pages[0].lines[0]
    assert line.text == "Nile Paper" and line.bbox is not None and line.bbox[2] > line.bbox[0]
