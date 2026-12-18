"""Editable prompts: defaults per engine, a saved prompt shared by the library, CLI and API, and a per-read override."""
import pytest
from fastapi.testclient import TestClient

from hibr import prompts
from hibr.engines import ENGINES


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    return tmp_path


def test_prompt_engines_and_classic_ones():
    editable = prompts.editable()
    assert editable["deepseek-ocr"] == "OCR markdown" and editable["lighton-ocr"] == ""
    assert "gemini" in editable and "claude" in editable and "groq" in editable and "nuqta" in editable
    assert "tesseract" not in editable and "google-vision" not in editable and "ocr-space" not in editable


def test_saved_prompt_then_override_then_default(home, monkeypatch):
    from hibr.ocr import OCR

    seen = []
    cls = ENGINES["glm-ocr"]
    monkeypatch.setattr(cls, "check", lambda self: None)
    monkeypatch.setattr(cls, "read_image", lambda self, image: seen.append(self.prompt) or [])
    from PIL import Image

    img = [Image.new("RGB", (10, 10), "white")]
    reader = OCR("glm-ocr", langs="en")
    reader.read_images(img)
    prompts.save("glm-ocr", "Read the table only.")
    reader.read_images(img)  # an already-loaded engine picks up the saved prompt
    OCR("glm-ocr", langs="en", prompt="One run only.").read_images(img)
    prompts.save("glm-ocr", None)
    reader.read_images(img)
    assert seen == ["Text Recognition:", "Read the table only.", "One run only.", "Text Recognition:"]


def test_hf_models_keep_their_own_prompt(home):
    prompts.save(prompts.key("hf", "Org/Model-GGUF"), "Custom")
    assert prompts.saved("hf:Org/Model-GGUF") == "Custom" and prompts.saved("hf") is None


def test_api_get_put_and_reset(home):
    from hibr.server import app

    c = TestClient(app)
    r = c.get("/api/prompts", params={"engine": "deepseek-ocr"}).json()
    assert r == {"engine": "deepseek-ocr", "default": "OCR markdown", "saved": None, "prompt": "OCR markdown"}
    r = c.put("/api/prompts", params={"engine": "deepseek-ocr"}, json={"prompt": "OCR"}).json()
    assert r["saved"] == "OCR" and r["prompt"] == "OCR"
    r = c.put("/api/prompts", params={"engine": "deepseek-ocr"}, json={"prompt": None}).json()
    assert r["saved"] is None and r["prompt"] == "OCR markdown"
    assert c.get("/api/prompts", params={"engine": "tesseract"}).status_code == 404
    assert any(e["name"] == "gemini" and e["prompt"] for e in c.get("/api/engines").json())


def test_cli_prompt_command(home):
    from typer.testing import CliRunner

    from hibr.cli import app

    r = CliRunner()
    assert "Text Recognition:" in r.invoke(app, ["prompt", "glm-ocr"]).output
    assert r.invoke(app, ["prompt", "glm-ocr", "Only numbers"]).exit_code == 0
    assert prompts.saved("glm-ocr") == "Only numbers"
    assert r.invoke(app, ["prompt", "glm-ocr", "--reset"]).exit_code == 0 and prompts.saved("glm-ocr") is None
    assert r.invoke(app, ["prompt", "tesseract"]).exit_code == 1
