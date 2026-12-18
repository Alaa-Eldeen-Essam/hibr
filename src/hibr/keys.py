"""API keys for the optional cloud engines. The user's own keys; Hibr never ships or proxies any.

Lookup order: environment variable, then HIBR_HOME/keys.json (written by `hibr key set`).
Keys are only ever shown masked.
"""
from __future__ import annotations

import json
import os

from . import config

PROVIDERS = {
    "gemini": {"env": ("GEMINI_API_KEY", "GOOGLE_API_KEY"), "name": "Google Gemini",
               "url": "https://aistudio.google.com/apikey"},
    "mistral": {"env": ("MISTRAL_API_KEY",), "name": "Mistral", "url": "https://console.mistral.ai/api-keys"},
    "claude": {"env": ("ANTHROPIC_API_KEY",), "name": "Anthropic Claude",
               "url": "https://platform.claude.com/settings/keys"},
    "openai": {"env": ("OPENAI_API_KEY",), "name": "OpenAI", "url": "https://platform.openai.com/api-keys"},
    "openrouter": {"env": ("OPENROUTER_API_KEY",), "name": "OpenRouter", "url": "https://openrouter.ai/settings/keys"},
    "groq": {"env": ("GROQ_API_KEY",), "name": "Groq", "url": "https://console.groq.com/keys"},
    "google-vision": {"env": ("GOOGLE_VISION_API_KEY",), "name": "Google Cloud Vision",
                      "url": "https://console.cloud.google.com/apis/credentials (enable the Cloud Vision API)"},
    "ocr-space": {"env": ("OCR_SPACE_API_KEY",), "name": "OCR.space", "url": "https://ocr.space/ocrapi/freekey"},
    "server": {"env": ("HIBR_SERVER_KEY",), "name": "your own OpenAI-compatible server",
               "url": "only needed if your server asks for one"},
}


def _file():
    return config.home() / "keys.json"


def _stored() -> dict:
    try:
        return json.loads(_file().read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def get(provider: str) -> tuple[str | None, str | None]:
    """(key, where it came from) or (None, None)."""
    for var in PROVIDERS[provider]["env"]:
        if os.environ.get(var):
            return os.environ[var].strip(), f"environment variable {var}"
    key = _stored().get(provider)
    return (key, str(_file())) if key else (None, None)


def set_key(provider: str, key: str) -> None:
    if provider not in PROVIDERS:
        raise KeyError(provider)
    data = _stored()
    data[provider] = key.strip()
    _file().parent.mkdir(parents=True, exist_ok=True)
    _file().write_text(json.dumps(data, indent=2), encoding="utf-8")
    try:
        os.chmod(_file(), 0o600)  # owner only, where the OS supports it
    except OSError:
        pass


def remove(provider: str) -> bool:
    data = _stored()
    if provider not in data:
        return False
    del data[provider]
    _file().write_text(json.dumps(data, indent=2), encoding="utf-8")
    return True


def mask(key: str | None) -> str | None:
    return None if not key else (key[:4] + "…" + key[-4:] if len(key) > 12 else "…")


def status() -> list[dict]:
    out = []
    for p, info in PROVIDERS.items():
        key, source = get(p)
        out.append({"provider": p, "name": info["name"], "set": bool(key), "masked": mask(key),
                    "source": source, "get_key_url": info["url"]})
    return out
