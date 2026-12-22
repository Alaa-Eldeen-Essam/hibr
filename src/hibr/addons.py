"""Add-ons: other installed packages that extend Hibr. Hibr finds them by their entry points; nothing else is needed.

    hibr.clean    a function (PIL image) -> PIL image: one more way to clean up a page (see preprocess.py)
    hibr.fields   a list of field names, or an object with `fields` and optional `check` / `finish` (see fields.py)
    hibr.addons   an object with, all optional:
                    name, version
                    pages           [{"title": "...", "path": "/addons/<name>/..."}]: shown in the app's sidebar
                    register(app)   add routes to the local API (a FastAPI app); keep them under /addons/<name>/
                    cli             a Typer app, added as `hibr <name>`

A function or object may carry `label` and `hint`, the words the app shows for it. A broken add-on is skipped with a
message; it never stops Hibr.
"""

from __future__ import annotations

import sys
from functools import lru_cache
from importlib.metadata import entry_points


@lru_cache(maxsize=1)
def installed() -> dict[str, object]:
    found = {}
    for ep in entry_points(group="hibr.addons"):
        try:
            found[ep.name] = ep.load()
        except Exception as e:
            print(f"Hibr add-on '{ep.name}' could not start: {type(e).__name__}: {e}", file=sys.stderr)
    return found


def register(app) -> None:
    """Let every add-on add its routes to the API."""
    for name, addon in installed().items():
        try:
            if hasattr(addon, "register"):
                addon.register(app)
        except Exception as e:
            print(f"Hibr add-on '{name}' could not start: {type(e).__name__}: {e}", file=sys.stderr)


def add_commands(cli) -> None:
    for name, addon in installed().items():
        if getattr(addon, "cli", None) is not None:
            cli.add_typer(addon.cli, name=name)


def _words(name: str, thing) -> dict:
    label = getattr(thing, "label", None) or name.replace("_", " ").replace("-", " ").capitalize()
    return {"name": name, "label": label, "hint": getattr(thing, "hint", None)}


def describe() -> dict:
    """What the app offers: add-on pages, the ways to clean a page up, and the field lists."""
    from . import fields, preprocess

    lists = []
    for name, entry in sorted(fields.lists().items()):
        try:
            lists.append({**_words(name, entry), "fields": fields.named_list(name)[0]})
        except Exception:
            continue
    pages = [{"title": str(p["title"]), "path": str(p["path"]), "addon": name}
             for name, a in installed().items() for p in getattr(a, "pages", None) or [] if str(p["path"]).startswith("/")]
    return {"addons": [{"name": n, "version": getattr(a, "version", None)} for n, a in installed().items()], "pages": pages,
            "clean": [_words(n, f) for n, f in preprocess.pipelines().items() if n not in ("straighten", "contrast")],
            "fields": lists}
