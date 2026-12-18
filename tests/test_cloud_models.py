"""Choosing each cloud provider's model: the provider's own list (mocked), a saved default, explicit -m wins."""
import pytest
from fastapi.testclient import TestClient

from hibr import cloud_models, keys
from hibr.engines import ENGINES


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    for var in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "MISTRAL_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY",
                "GROQ_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    return tmp_path


def test_saved_model_is_the_default_and_explicit_wins(home):
    keys.set_key("gemini", "k" * 20)
    assert ENGINES["gemini"](["en"]).variant == "gemini-3.1-flash-lite"
    cloud_models.save("gemini", "gemini-3-flash-preview")
    assert ENGINES["gemini"](["en"]).variant == "gemini-3-flash-preview"
    assert ENGINES["gemini"](["en"], "auto", "gemini-4-hydrogen").variant == "gemini-4-hydrogen"
    cloud_models.save("gemini", None)
    assert ENGINES["gemini"](["en"]).variant == "gemini-3.1-flash-lite"


@pytest.mark.parametrize("provider,reply,ids,url_part", [
    ("openrouter", {"data": [{"id": "a/vision", "name": "A", "architecture": {"input_modalities": ["text", "image"]}},
                             {"id": "b/text", "architecture": {"input_modalities": ["text"]}}]},
     ["a/vision"], "openrouter.ai/api/v1/models?input_modalities=image"),
    ("mistral", {"data": [{"id": "pixtral", "capabilities": {"vision": True}},
                          {"id": "mistral-ocr-latest", "capabilities": {"ocr": True}},
                          {"id": "codestral", "capabilities": {"vision": False}}]},
     ["mistral-ocr-latest", "pixtral"], "api.mistral.ai/v1/models"),
    ("gemini", {"models": [{"name": "models/gemini-x", "displayName": "X", "supportedGenerationMethods": ["generateContent"]},
                           {"name": "models/embed", "supportedGenerationMethods": ["embedContent"]}]},
     ["gemini-x"], "generativelanguage.googleapis.com/v1beta/models"),
    ("groq", {"data": [{"id": "qwen/qwen3.8-27b"}]}, ["qwen/qwen3.8-27b"], "api.groq.com/openai/v1/models"),
])
def test_model_lists_from_each_provider(home, monkeypatch, provider, reply, ids, url_part):
    if provider != "openrouter":
        keys.set_key(provider, "k" * 20)
    seen = {}

    def fake_get(url, headers):
        seen.update(url=url, headers=headers)
        return reply

    monkeypatch.setattr(cloud_models, "_get", fake_get)
    info = cloud_models.list_models(provider)
    assert info["error"] is None and [m["id"] for m in info["models"]] == ids and url_part in seen["url"]
    if provider == "openrouter":
        assert seen["headers"] == {}  # public list: no key needed


def test_no_key_is_reported_not_raised(home):
    info = cloud_models.list_models("openai")
    assert info["error"] == "Add the API key first" and info["model"] == "gpt-6.1-terra"


def test_api_get_and_put(home, monkeypatch):
    from hibr.server import app

    monkeypatch.setattr(cloud_models, "_get", lambda url, headers: {"data": [{"id": "x/y", "architecture": {"input_modalities": ["image"]}}]})
    c = TestClient(app)
    assert c.get("/api/cloud-models", params={"provider": "openrouter"}).json()["models"][0]["id"] == "x/y"
    r = c.put("/api/cloud-models", params={"provider": "openrouter"}, json={"model": "my/typed-model"}).json()
    assert r == {"provider": "openrouter", "saved": "my/typed-model", "model": "my/typed-model"}
    r = c.put("/api/cloud-models", params={"provider": "openrouter"}, json={"model": None}).json()
    assert r["saved"] is None and r["model"] == "qwen/qwen3.8-flash"
    assert c.get("/api/cloud-models", params={"provider": "tesseract"}).status_code == 404
