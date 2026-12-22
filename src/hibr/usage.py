"""What Hibr read, with which engine, and what the cloud reads cost: counted on this computer, sent nowhere.

One line per page or request in HIBR_HOME/usage/<year>-<month>.jsonl: time, engine, model, seconds, tokens, estimated
cost. Never a file name or any text. HIBR_NO_USAGE=1 keeps no record.

Costs are estimates from the providers' published prices (PRICES, checked 22 Dec 2026) and the tokens each reply
reports; OpenRouter's replies carry the exact cost. Free tiers and discounts are not known here, so the bill can be
lower. A monthly limit (`hibr cloud limit 5`) stops cloud reads once the estimate reaches it.
"""

from __future__ import annotations

import calendar
import json
import math
import os
import re
import statistics
import threading
from datetime import datetime, timedelta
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
    "mistral": {  # mistral.ai/pricing/api; the names are on each model's page at docs.mistral.ai/models
        "mistral-large": (0.7, 2.1), "mistral-large-4-0": (0.7, 2.1), "mistral-small-latest": (0.15, 0.6), "mistral-small-2603": (0.15, 0.6),
        "mistral-5-flash": (0.21, 0.6), "mistral-5-0-flash": (0.21, 0.6), "mistral-5-nano": (0.105, 0.3), "mistral-5-0-nano": (0.105, 0.3),
        "ministral-14b-latest": (0.2, 0.2), "ministral-14b-2512": (0.2, 0.2), "ministral-8b-latest": (0.15, 0.15),
        "ministral-8b-2512": (0.15, 0.15), "ministral-3b-latest": (0.1, 0.1), "ministral-3b-2512": (0.1, 0.1)},
}
#: The same for models billed by the page: USD per page.
PAGE_PRICES: dict[str, dict[str, float]] = {
    "mistral": {"mistral-ocr-latest": 0.004, "mistral-ocr-4-1": 0.004, "mistral-ocr-4": 0.004, "mistral-ocr-2512": 0.002}}
GOOGLE_VISION_FREE, GOOGLE_VISION_PAGE = 1000, 0.0015  # cloud.google.com/vision/pricing: pages free a month, then each

MONTH = r"\d{4}-(0[1-9]|1[0-2])"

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
    if not re.fullmatch(MONTH, month):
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
    if page := PAGE_PRICES.get(provider, {}).get(model or ""):
        return {"page": page}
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


def _moment(text: str, end: bool = False) -> datetime:
    """A local time from "2026-12-22" or "2026-12-22T14:30". A date alone as the end means that whole day."""
    try:
        t = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
        if t.tzinfo:
            t = t.astimezone().replace(tzinfo=None)
    except (ValueError, OverflowError, OSError):
        raise HibrError(f"{text!r} is not a date or time. Write 2026-12-22 or 2026-12-22T14:30") from None
    return t.replace(hour=23, minute=59, second=59) if end and len(text.strip()) == 10 else t


def period(month: str | None = None, start: str | None = None, end: str | None = None) -> tuple[datetime, datetime]:
    """The first and last moment (both included) of a month, or of any range. No start: from the first count; no end: now."""
    if start or end:
        if month:
            raise HibrError("Give a month or a start and end, not both")
        first = _moment(start) if start else datetime.strptime(min([*months(), this_month()]), "%Y-%m")
        last = _moment(end, end=True) if end else datetime.now().replace(microsecond=0)
        if first > last:
            raise HibrError("The start is after the end")
        return first, last
    month = month or this_month()
    if not re.fullmatch(MONTH, month):
        raise HibrError("A month looks like 2026-12")
    y, m = int(month[:4]), int(month[5:])
    return datetime(y, m, 1), datetime(y, m, calendar.monthrange(y, m)[1], 23, 59, 59)


def between(first: datetime, last: datetime) -> list[dict]:
    a, b = first.isoformat(timespec="seconds"), last.isoformat(timespec="seconds")
    return [e for m in reversed(months()) if a[:7] <= m <= b[:7] for e in entries(m) if a <= e["t"] <= b]


def _bars(read: list[dict], first: datetime, last: datetime) -> tuple[str, list[dict]]:
    """Pages for each hour (up to 2 days), day (up to 3 months) or month of a range, empty ones included."""
    span = last - first
    by, size = ("hour", 13) if span <= timedelta(days=2) else ("day", 10) if span <= timedelta(days=93) else ("month", 7)
    if by == "month" and read:  # a range that starts long before the first count: no years of empty bars
        first = max(first, datetime.fromisoformat(read[0]["t"]))
        last = max(first, min(last, datetime.now()))
    at = first.replace(minute=0, second=0, microsecond=0, **({} if by == "hour" else {"hour": 0}), **({"day": 1} if by == "month" else {}))
    bars: dict[str, dict] = {}
    while at <= last and (read or by != "month"):
        t = at.isoformat(timespec="seconds")
        bars[t[:size]] = {"t": t, "pages": 0, "cached": 0}
        at = (at + timedelta(days=32)).replace(day=1) if by == "month" else at + timedelta(**{f"{by}s": 1})
    for e in read:
        if (e.get("cached") or e["kind"] == "page") and (bar := bars.get(e["t"][:size])):
            bar["cached" if e.get("cached") else "pages"] += 1
    return by, list(bars.values())


def summary(month: str | None = None, start: str | None = None, end: str | None = None) -> dict:
    """Totals per engine and model for a month or any range, for the CLI, the API and the app's Usage page."""
    first, last = period(month, start, end)
    read = between(first, last)
    by, bars = _bars(read, first, last)
    rows: dict[tuple, dict] = {}
    for e in read:
        r = rows.setdefault((e["engine"], e.get("model")), {
            "engine": e["engine"], "model": e.get("model"), "cloud": False, "pages": 0, "cached": 0, "fields": 0,
            "failed": 0, "seconds": [], "input_tokens": 0, "output_tokens": 0, "cost": None, "unpriced": 0})
        if e.get("cached"):
            r["cached"] += 1
            continue
        if e["kind"] == "page":
            r["pages"] += 1
            r["seconds"].append(e.get("s", 0))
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
        # the typical page: the first one also loads the model, which would distort an average
        r["seconds"] = round(statistics.median(r["seconds"]), 2) if r["seconds"] else None
        r["cost"] = None if r["cost"] is None else round(r["cost"], 6)
    u = {"month": None if start or end else first.strftime("%Y-%m"), "start": first.isoformat(timespec="seconds"),
            "end": last.isoformat(timespec="seconds"), "spent_this_month": round(spent(), 6), "months": sorted({*months(), this_month()}, reverse=True), "limit": limit(),
            "spent": round(sum(r["cost"] or 0 for r in out), 6), "unpriced": sum(r["unpriced"] for r in out),
            "pages": sum(r["pages"] for r in out), "cached": sum(r["cached"] for r in out), "engines": out,
            "by": by, "bars": bars, "saved_seconds": round(sum(r["cached"] * (r["seconds"] or 0) for r in out), 1),
            "saved_cost": round(sum(r["cached"] * r["cost"] / (r["pages"] + r["fields"] + r["failed"]) for r in out
                                    if r["cost"] and r["pages"]), 6), "enabled": enabled()}
    u["insights"] = insights(u)
    return u


def _duration(seconds: float) -> str:
    if seconds < 90:
        return f"{seconds:.0f} seconds"
    return f"{seconds / 60:.0f} minutes" if seconds < 5400 else f"{seconds / 3600:.1f} hours"


def _money(usd: float) -> str:
    return f"${usd:.4f}" if 0 < usd < 0.01 else f"${usd:.2f}"


def insights(u: dict) -> list[dict]:
    """What stands out in the numbers of a period, most useful first: [{"kind", "text"}]. Each needs enough pages to mean
    something; a period with few pages gives none. The limit is about this month, so only a period up to now has it."""
    out = []
    now = datetime.now()
    current = u["start"] <= now.isoformat(timespec="seconds") and u["end"] >= (now - timedelta(minutes=1)).isoformat(timespec="seconds")
    used = u["spent_this_month"]
    if current and u["limit"] and used >= u["limit"]:
        out.append({"kind": "limit", "text": f"Your cloud limit of {_money(u['limit'])} is reached, so cloud reads are paused "
                                             "until next month or a higher limit."})
    elif current and u["limit"] and used and now.day >= 3:
        day = math.ceil(u["limit"] / (used / now.day))
        if day <= calendar.monthrange(now.year, now.month)[1]:
            out.append({"kind": "limit", "text": f"At this pace you reach your {_money(u['limit'])} cloud limit around "
                                                 f"{now.replace(day=day):%B} {day}."})
    if u["cached"] >= 5:
        gain = [f"about {_duration(u['saved_seconds'])}"] if u["saved_seconds"] >= 5 else []
        if u["saved_cost"] >= 0.01:
            gain.append(f"{_money(u['saved_cost'])} of cloud reads")
        out.append({"kind": "cache", "text": f"The cache answered {u['cached']:,} pages" + (f" and saved you {' and '.join(gain)}." if gain else ".")})
    timed = sorted((r for r in u["engines"] if r["pages"] >= 5 and r["seconds"]), key=lambda r: r["seconds"])
    if len(timed) > 1 and (times := timed[-1]["seconds"] / timed[0]["seconds"]) >= 1.5:
        fast, slow = timed[0], timed[-1]
        out.append({"kind": "speed", "text": f"{fast['engine']} reads a page in {fast['seconds']:.1f}\u00a0s and {slow['engine']} in "
                                             f"{slow['seconds']:.1f}\u00a0s: {times:.0f} times faster here. Compare them on one of your "
                                             "pages to see if it reads as well."})
    paid = [r for r in u["engines"] if r["cost"] and r["pages"] >= 5]
    if paid:
        top = max(paid, key=lambda r: r["cost"] / r["pages"])
        out.append({"kind": "cost", "text": f"{top['engine']} costs you about {_money(100 * top['cost'] / top['pages'])} per 100 pages."})
    busy = max(u["bars"], key=lambda b: b["pages"] + b["cached"], default=None)
    if busy and u["pages"] + u["cached"] >= 20 and sum(bool(b["pages"] + b["cached"]) for b in u["bars"]) > 2:
        t = datetime.fromisoformat(busy["t"])
        when = {"hour": f"{t:%A} {t:%H}:00 to {t + timedelta(hours=1):%H}:00", "day": f"{t:%A}, {t:%B} {t.day}", "month": f"{t:%B %Y}"}[u["by"]]
        out.append({"kind": "busy", "text": f"Your busiest {u['by']} was {when}, with {busy['pages'] + busy['cached']:,} pages."})
    return out[:4]


def clear() -> int:
    n = 0
    for m in months():
        (folder() / f"{m}.jsonl").unlink(missing_ok=True)
        n += 1
    return n
