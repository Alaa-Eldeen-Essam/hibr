"""What Hibr read, with which engine, and what the cloud reads cost: counted on this computer, sent nowhere.

One line per page or request in HIBR_HOME/usage/<year>-<month>.jsonl: time, engine, model, seconds, tokens, estimated
cost. Never a file name or any text. HIBR_NO_USAGE=1 keeps no record.

Costs are estimates from the providers' published prices (PRICES, checked 22 Dec 2026) and the tokens each reply
reports; OpenRouter's replies carry the exact cost. Free tiers and discounts are not known here, so the bill can be
lower. A monthly limit (`hibr cloud limit 5`) stops cloud reads once the estimate reaches it.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path

from .config import get_setting, home, set_setting
from .errors import HibrError

#: provider -> model -> (USD per million input tokens, USD per million output tokens), from each provider's price page.
PRICES: dict[str, dict[str, tuple[float, float]]] = {
    "gemini": {  # aistudio.google.com/docs/pricing; the 3.6 and 3.8 Flash prices are those from 1 Jan 2027
        "gemini-4-carbon": (4, 20), "gemini-4-neon": (3, 15), "gemini-4-hydrogen": (1.5, 7.5), "gemini-helium": (1.5, 7.5),
        "gemini-3.8-flash": (1.5, 7.5), "gemini-3.6-flash": (1.5, 7.5), "gemini-3.5-flash-lite": (0.3, 2.5),
        "gemini-3.1-pro-preview": (2, 12), "gemini-3.1-flash-lite": (0.25, 1.5), "gemini-3-flash-preview": (0.5, 3),
        "gemini-2.5-flash-lite": (0.1, 0.4)},
    "openai": {  # developers.openai.com/api/docs/pricing
        "gpt-6.3-astra": (8, 40), "gpt-6.2-astra": (8, 40), "gpt-6-astra": (10, 50), "gpt-6.2-sol": (2, 10),
        "gpt-6.1-sol": (2, 10), "gpt-6-sol": (2, 10), "gpt-6.1-terra": (1, 5), "gpt-6-luna": (0.1, 0.5),
        "gpt-5.6-sol": (5, 30), "gpt-5.6-terra": (2, 12), "gpt-5.6-luna": (0.2, 1.2), "gpt-5.5": (5, 30),
        "gpt-5.4": (2.5, 15), "gpt-5.4-mini": (0.75, 4.5), "gpt-5.4-nano": (0.2, 1.25), "gpt-5.2": (1.75, 14),
        "gpt-5.1": (1.25, 10), "gpt-4.1": (2, 8), "gpt-4.1-mini": (0.4, 1.6), "gpt-4o": (2.5, 10), "gpt-4o-mini": (0.15, 0.6)},
    "claude": {  # platform.claude.com/docs/en/about-claude/pricing
        "claude-opus-5-6": (4, 20), "claude-sonnet-5-6": (2, 10),
        "claude-fable-5-2": (8, 40), "claude-fable-5-1": (10, 50), "claude-fable-5": (10, 50), "claude-opus-5-5": (4, 20),
        "claude-opus-5": (5, 25), "claude-opus-4-8": (5, 25), "claude-opus-4-7": (5, 25), "claude-opus-4-6": (5, 25),
        "claude-sonnet-5-5": (2, 10), "claude-sonnet-5": (2, 10), "claude-sonnet-4-6": (3, 15),
        "claude-haiku-5-5": (0.1, 0.5), "claude-haiku-4-5": (1, 5)},
    "groq": {"qwen/qwen3.8-27b": (0.8, 4)},  # console.groq.com/docs/models
}
GOOGLE_VISION_FREE, GOOGLE_VISION_PAGE = 1000, 0.0015  # cloud.google.com/vision/pricing: pages free a month, then each

_lock = threading.Lock()


class SpendingLimit(HibrError):
    """The month's cloud limit is reached, or can't be kept because the model's price is unknown."""


def enabled() -> bool:
    return os.environ.get("HIBR_NO_USAGE", "").strip().lower() not in ("1", "true", "yes")


def folder() -> Path:
    return home() / "usage"


def this_month() -> str:
    return datetime.now().strftime("%Y-%m")


def months() -> list[str]:
    return sorted((p.stem for p in folder().glob("????-??.jsonl")), reverse=True) if folder().exists() else []


def entries(month: str | None = None) -> list[dict]:
    month = month or this_month()
    if len(month) != 7 or not month.replace("-", "").isdigit():
        raise HibrError("A month looks like 2026-12")
    out = []
    try:
        for line in (folder() / f"{month}.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:  # a line cut off by a crash
                continue
    except OSError:
        pass
    return out


# ---------------------------------------------------------------- prices


def price(provider: str, model: str | None) -> dict | None:
    """{"input", "output"} in USD per million tokens and/or {"page"} in USD, or None when unknown. Yours come first."""
    own = (get_setting("prices") or {}).get(f"{provider}:{model}")
    if own:
        return own
    if provider == "ocr-space":
        return {"page": 0.0}  # Hibr uses its free plan
    if provider == "google-vision":
        return {"page": GOOGLE_VISION_PAGE}
    known = PRICES.get(provider, {}).get(model or "")
    return {"input": known[0], "output": known[1]} if known else None


def set_price(name: str, input: float | None = None, output: float | None = None, page: float | None = None) -> None:
    """Your own price for provider:model (USD per million tokens, or per page). All None: back to Hibr's."""
    if ":" not in name:
        raise HibrError("Name the provider and the model, e.g. mistral:mistral-ocr-latest")
    new = {k: float(v) for k, v in (("input", input), ("output", output), ("page", page)) if v is not None}
    if any(not 0 <= v < 1e6 for v in new.values()):
        raise HibrError("A price is 0 or more, in USD")
    prices = dict(get_setting("prices") or {})
    prices.pop(name, None)
    if new:
        prices[name] = new
    set_setting("prices", prices or None)


def tokens(raw) -> tuple[int, int, int, float | None]:
    """(input tokens, output tokens, pages billed, exact cost if the reply says so) from a provider's own response."""
    if not isinstance(raw, dict):
        return 0, 0, 1, None
    n = lambda d, *names: sum(int(d.get(k) or 0) for k in names)  # noqa: E731
    if u := raw.get("usageMetadata"):  # Gemini: thinking is billed as output
        return n(u, "promptTokenCount"), n(u, "candidatesTokenCount", "thoughtsTokenCount"), 1, None
    if u := raw.get("usage_info"):  # Mistral OCR
        return 0, 0, int(u.get("pages_processed") or 1), None
    u = raw.get("usage") or {}
    if "input_tokens" in u:  # Claude
        return n(u, "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"), n(u, "output_tokens"), 1, None
    exact = u.get("cost")
    return n(u, "prompt_tokens"), n(u, "completion_tokens"), 1, float(exact) if isinstance(exact, (int, float)) else None


def cost(provider: str, model: str | None, raw) -> float | None:
    """The estimated USD cost of one reply, or None when the price is unknown."""
    tin, tout, pages, exact = tokens(raw)
    if exact is not None:
        return exact
    p = price(provider, model)
    if p is None:
        return None
    if provider == "google-vision" and p == {"page": GOOGLE_VISION_PAGE} and \
            sum(e["engine"] == "google-vision" and not e.get("cached") for e in entries()) < GOOGLE_VISION_FREE:
        return 0.0
    return p.get("page", 0) * pages + (p.get("input", 0) * tin + p.get("output", 0) * tout) / 1e6


# ---------------------------------------------------------------- the limit


def limit() -> float | None:
    v = get_setting("cloud_limit")
    return float(v) if isinstance(v, (int, float)) else None


def set_limit(usd: float | None) -> None:
    if usd is not None and not 0 <= usd < 1e6:
        raise HibrError("The limit is 0 or more, in USD")
    set_setting("cloud_limit", usd)


def spent(month: str | None = None) -> float:
    return sum(e.get("cost") or 0 for e in entries(month))


def check(engine) -> None:
    """Before a cloud request: raise SpendingLimit when the month's limit is reached or can't be kept."""
    top = limit()
    if not getattr(engine, "cloud", False) or top is None:
        return
    provider = _provider(engine)
    if (now := spent()) >= top:
        raise SpendingLimit(f"This month's cloud limit is reached: about ${now:.2f} of ${top:.2f}. Raise it with "
                            f"`hibr cloud limit <usd>` or in the app's Usage page, or use a local engine")
    if provider != "openrouter" and price(provider, engine.variant) is None:
        name = f"{provider}:{engine.variant}"
        raise SpendingLimit(f"You set a cloud limit, but Hibr doesn't know the price of {name}. Give it with "
                            f"`hibr cloud price {name} --input <usd> --output <usd>` (per million tokens) or `--page <usd>`")
    if not enabled():
        raise SpendingLimit("You set a cloud limit, but HIBR_NO_USAGE is on, so Hibr can't count what is spent")


# ---------------------------------------------------------------- counting


def _provider(engine) -> str:
    return getattr(engine, "provider", None) or getattr(getattr(engine, "cls", None), "provider", None) or engine.name


def record(engine, seconds: float = 0.0, kind: str = "page", raw=None, cached: bool = False) -> None:
    """Count one page read ("page") or an extra request ("fields", "refine"). Never raises."""
    if not enabled():
        return
    e = {"t": datetime.now().isoformat(timespec="seconds"), "kind": kind, "engine": engine.name,
         "model": getattr(engine, "variant", None), "s": round(seconds, 2)}
    try:
        if cached:
            e["cached"] = True
        elif getattr(engine, "cloud", False):
            tin, tout, _, _ = tokens(raw)
            e.update({"cloud": True, "in": tin, "out": tout, "cost": cost(_provider(engine), engine.variant, raw)})
        with _lock:
            folder().mkdir(parents=True, exist_ok=True)
            with open(folder() / f"{this_month()}.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
    except (OSError, ValueError, TypeError):  # counting must never break a read
        pass


def metered(engine, image, kind: str = "page"):
    """engine.read_image(image), with the limit checked first and the request counted. A cloud reply that Hibr could
    not use was still paid for, so it is counted too."""
    import time

    check(engine)
    engine.last_raw = None
    t = time.perf_counter()
    try:
        lines = engine.read_image(image)
    except Exception:
        if getattr(engine, "cloud", False) and engine.last_raw is not None:
            record(engine, time.perf_counter() - t, "failed", engine.last_raw)
        raise
    record(engine, time.perf_counter() - t, kind, engine.last_raw)
    return lines


def summary(month: str | None = None) -> dict:
    """Totals per engine and model for a month, for the CLI, the API and the app's Usage page."""
    month = month or this_month()
    rows: dict[tuple, dict] = {}
    for e in entries(month):
        r = rows.setdefault((e["engine"], e.get("model")), {
            "engine": e["engine"], "model": e.get("model"), "cloud": False, "pages": 0, "cached": 0, "fields": 0,
            "failed": 0, "seconds": 0.0, "input_tokens": 0, "output_tokens": 0, "cost": None, "unpriced": 0})
        if e.get("cached"):
            r["cached"] += 1
            continue
        if e["kind"] == "page":
            r["pages"] += 1
            r["seconds"] += e.get("s", 0)
        elif e["kind"] in ("fields", "failed"):
            r[e["kind"]] += 1
        if e.get("cloud"):
            r["cloud"] = True
            r["input_tokens"] += e.get("in", 0)
            r["output_tokens"] += e.get("out", 0)
            if e.get("cost") is None:
                r["unpriced"] += 1
            else:
                r["cost"] = (r["cost"] or 0) + e["cost"]
    out = sorted(rows.values(), key=lambda r: (-(r["cost"] or 0), -r["pages"] - r["cached"]))
    for r in out:
        r["seconds"] = round(r["seconds"] / r["pages"], 2) if r["pages"] else None  # the average per page
        r["cost"] = None if r["cost"] is None else round(r["cost"], 6)
    return {"month": month, "months": sorted({*months(), this_month()}, reverse=True), "limit": limit(),
            "spent": round(sum(r["cost"] or 0 for r in out), 6), "unpriced": sum(r["unpriced"] for r in out),
            "pages": sum(r["pages"] for r in out), "cached": sum(r["cached"] for r in out), "engines": out,
            "enabled": enabled()}


def clear() -> int:
    n = 0
    for m in months():
        (folder() / f"{m}.jsonl").unlink(missing_ok=True)
        n += 1
    return n
