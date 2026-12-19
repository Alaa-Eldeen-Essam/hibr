"""Which model each cloud provider uses, and the models it offers (from the provider's own model-list API).

The chosen model is saved in HIBR_HOME/settings.json under "cloud_models" and shared by the app, the CLI and the
API; `-m gemini:<model>` still picks one for a single read. Without a choice each provider uses Hibr's default.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

from . import config, keys
from .isolation import in_pack

PROVIDERS = ("gemini", "mistral", "claude", "openai", "openrouter", "groq")


def engine_class(provider: str):
    from .engines import ENGINES

    return next(c for c in ENGINES.values() if getattr(c, "provider", None) == provider and c.cloud)


def saved(provider: str) -> str | None:
    return (config.get_setting("cloud_models") or {}).get(provider)


def save(provider: str, model: str | None) -> None:
    """Make `model` this provider's default (None or empty: back to Hibr's default)."""
    if provider not in PROVIDERS:
        raise ValueError(f"unknown provider {provider}")
    models = dict(config.get_setting("cloud_models") or {})
    if model and model.strip():
        models[provider] = model.strip()
    else:
        models.pop(provider, None)
    config.set_setting("cloud_models", models or None)


def _get(url: str, headers: dict) -> dict:
    from .registry.download import USER_AGENT

    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **headers})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def _fetch(provider: str, key: str) -> list[dict]:
    """[{id, name, vision}] from the provider's official model list. vision: True/False where the list says so."""
    if provider == "openrouter":  # architecture.input_modalities; ?input_modalities=image filters on the server
        data = _get("https://openrouter.ai/api/v1/models?input_modalities=image",
                    {"Authorization": f"Bearer {key}"} if key else {})  # the list is public
        return [{"id": m["id"], "name": m.get("name") or m["id"], "vision": True} for m in data.get("data", [])
                if "image" in ((m.get("architecture") or {}).get("input_modalities") or ["image"])]
    if provider == "mistral":  # capabilities.vision / capabilities.ocr (official SDK model)
        data = _get("https://api.mistral.ai/v1/models", {"Authorization": f"Bearer {key}"})
        out = []
        for m in data.get("data", []):
            caps = m.get("capabilities") or {}
            if caps.get("vision") or caps.get("ocr"):
                out.append({"id": m["id"], "name": m.get("name") or m["id"], "vision": True})
        return out
    if provider == "gemini":  # models that can generateContent (every current Gemini model reads images)
        out, token = [], ""
        for _ in range(10):
            data = _get("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000"
                        + (f"&pageToken={token}" if token else ""), {"x-goog-api-key": key})
            for m in data.get("models", []):
                if "generateContent" in (m.get("supportedGenerationMethods") or []):
                    out.append({"id": m["name"].removeprefix("models/"), "name": m.get("displayName") or m["name"],
                                "vision": None})
            token = data.get("nextPageToken")
            if not token:
                break
        return out
    if provider in ("openai", "groq"):  # no capability flags in these lists: every model is shown
        base = {"openai": "https://api.openai.com/v1", "groq": "https://api.groq.com/openai/v1"}[provider]
        data = _get(f"{base}/models", {"Authorization": f"Bearer {key}"})
        return [{"id": m["id"], "name": m["id"], "vision": None} for m in data.get("data", [])]
    if provider == "claude":  # the Anthropic SDK (pip install hibr[claude]); every current Claude model reads images
        return _claude_models(key)
    return []


@in_pack("claude", "anthropic")
def _claude_models(key: str) -> list[dict]:
    import anthropic

    return [{"id": m.id, "name": getattr(m, "display_name", None) or m.id, "vision": True}
            for m in anthropic.Anthropic(api_key=key).models.list(limit=1000)]


def list_models(provider: str) -> dict:
    """{provider, default (Hibr's), saved, model (in use), models, error}. Never raises: errors are reported."""
    if provider not in PROVIDERS:
        raise ValueError(f"unknown provider {provider}")
    default = engine_class(provider).default_variant
    out = {"provider": provider, "default": default, "saved": saved(provider), "models": [], "error": None}
    out["model"] = out["saved"] or default
    key, _ = keys.get(provider)
    if not key and provider != "openrouter":  # OpenRouter's model list is public
        out["error"] = "Add the API key first"
        return out
    try:
        out["models"] = sorted(_fetch(provider, key), key=lambda m: m["id"])
    except urllib.error.HTTPError as e:
        out["error"] = f"{provider} answered {e.code}" + (": check the key" if e.code in (401, 403) else "")
    except ImportError:
        out["error"] = "The model list needs the Anthropic package: pip install hibr[claude]"
    except Exception as e:  # offline, timeout, unexpected shape
        out["error"] = f"Could not get the model list: {type(e).__name__}"
    return out
