"""Editable prompts for engines that read with a prompt (the vision-language models, local and cloud).

Each such engine has a default prompt (its `prompt` class attribute: the model card's, or Hibr's own for the cloud
chat engines). A user's own version is saved in HIBR_HOME/settings.json under "prompts" and shared by the app,
the CLI and the API; a prompt passed to OCR(prompt=...) overrides both for that reader only.
"""
from __future__ import annotations

from . import config


def key(engine: str, variant: str | None = None) -> str:
    """Saved prompts are per engine; `hf:` models are each their own engine."""
    return f"hf:{variant}" if engine == "hf" and variant else engine


def default(engine_cls) -> str | None:
    return getattr(engine_cls, "prompt", None)


def saved(name: str) -> str | None:
    return (config.get_setting("prompts") or {}).get(name)


def save(name: str, text: str | None) -> None:
    """Save a prompt (None or empty: back to the default)."""
    prompts = dict(config.get_setting("prompts") or {})
    if text and text.strip():
        prompts[name] = text
    else:
        prompts.pop(name, None)
    config.set_setting("prompts", prompts or None)


def editable() -> dict[str, str]:
    """{engine: default prompt} for every engine that reads with a prompt."""
    from .engines import ENGINES

    return {n: c.prompt for n, c in ENGINES.items() if isinstance(getattr(c, "prompt", None), str)}
