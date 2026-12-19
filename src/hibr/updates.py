"""Is there a newer Hibr release? Asks GitHub's public release list at most once a day.

Only GitHub's API is contacted (no data about the user or their documents is sent). Switch it off with
`hibr` settings (`update_check: false`, the app's Settings) or the HIBR_NO_UPDATE_CHECK environment variable.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.request

from . import __version__, config

RELEASES = "https://api.github.com/repos/Alaa-Eldeen-Essam/hibr/releases?per_page=10"
DAY = 24 * 3600


def enabled() -> bool:
    return not os.environ.get("HIBR_NO_UPDATE_CHECK") and config.get_setting("update_check", True) is not False


def _version(tag: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", tag)[:3])


def _latest() -> dict | None:
    from .registry.download import USER_AGENT

    req = urllib.request.Request(RELEASES, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        releases = json.load(r)
    published = [x for x in releases if not x.get("draft")]
    if not published:
        return None
    best = max(published, key=lambda x: _version(x.get("tag_name", "0")))
    return {"version": best["tag_name"].lstrip("v"), "url": best["html_url"], "published": best.get("published_at")}


def check(force: bool = False) -> dict:
    """{enabled, current, latest, url, newer, checked} - cached for a day in HIBR_HOME/settings.json."""
    out = {"enabled": enabled(), "current": __version__, "latest": None, "url": None, "newer": False, "checked": None}
    if not out["enabled"]:
        return out
    cache = config.get_setting("update_cache") or {}
    if force or time.time() - cache.get("checked", 0) > DAY:
        try:
            latest = _latest()
            cache = {"checked": time.time(), **(latest or {})}
            config.set_setting("update_cache", cache)
        except Exception:  # offline or rate-limited: try again tomorrow, say nothing
            cache = {**cache, "checked": time.time()}
            config.set_setting("update_cache", cache)
    if cache.get("version"):
        out.update(latest=cache["version"], url=cache.get("url"), checked=cache.get("checked"),
                   newer=_version(cache["version"]) > _version(__version__))
    return out
