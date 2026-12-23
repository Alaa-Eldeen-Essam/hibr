"""The same named fields from several engines, side by side, with the disagreements first.

    from hibr.compare import compare_fields
    c = compare_fields("invoice.pdf", ["invoice number", "total"], ["glm-ocr", "gemini", "tesseract"])
    for row in c.rows: print(row.name, row.verdict, {e: v.value for e, v in row.values.items()})

Vision models pick the fields out themselves. An engine that only transcribes (tesseract, paddle, surya, ...) joins with
what it read at that place: the words on its page closest to the value the vision models found.

A row's verdict, most serious first: "number" (the digits or an amount differ), "missing" (some engines have no value),
"text" (only letters differ), "same" (spacing, case, punctuation and digit script don't count).
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
from typing import Callable

from .errors import HibrError
from .fields import FieldValue, _rows, _tokens, clean_names, extract, locate_all, picks_fields, rows_of
from .result import Page, Result

ORDER = ("number", "missing", "text", "same")
UNREAD = "?"  # one of several values that an engine did not read
CLOSE = 0.6  # how alike a line's words must be to count as the same value read differently


@dataclass
class Row:
    name: str
    verdict: str
    values: dict[str, FieldValue] = field(default_factory=dict)


@dataclass
class FieldComparison:
    engines: list[str]
    rows: list[Row] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)  # engines that failed, and why

    def to_dict(self) -> dict:
        return asdict(self)


def amount(value: str) -> float | None:
    """A lone number as a number: "1.250,00", "1,250.00" and "$ 1250" are 1250; dates and codes are None."""
    s = "".join(_ascii(c) for c in value)
    m = re.fullmatch(r"[^\w.,-]*(?:[A-Za-z]{2,3}\.?\s+)?(-?\d[\d.,' \u00a0\u066b\u066c]*?)\s*(?:[^\W\d]{1,4}\.?|[^\w.,]*)", s.strip())
    if not m:
        return None
    n = re.sub(r"[' \u00a0\u066c]", "", m.group(1).replace("\u066b", ".")).rstrip(".,")
    cut = max(n.rfind("."), n.rfind(","))
    decimal = cut >= 0 and (len(n) - cut - 1 != 3 or n.count(".") * n.count(",") > 0)
    whole = re.sub(r"[.,]", "", n[:cut] if decimal else n)
    try:
        return float(whole + ("." + n[cut + 1:] if decimal else ""))
    except ValueError:
        return None


def _ascii(c: str) -> str:
    import unicodedata

    return str(unicodedata.digit(c)) if c.isdigit() else c


def verdict(values: list[str | None]) -> str:
    """How far these values of one field agree (see ORDER)."""
    got = [v for v in values if v]
    plain = {"".join(_tokens(v)) for v in got}
    sums = [amount(v) for v in got]
    if all(s is not None for s in sums):  # 12.50 and 1250 have the same digits, 1.250,00 and 1250 are the same amount
        if len(set(sums)) > 1:
            return "number"
        plain = {""} if got else plain
    elif len({re.sub(r"\D", "", p) for p in plain}) > 1:
        return "number"
    if len(got) < len(values) and got:
        return "missing"
    return "text" if len(plain) > 1 else "same"


def _overlap(a, b) -> float:
    if not a or not b:
        return 0.0
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    return max(0.0, w) * max(0.0, h) / max(1.0, min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])))


def read_as(value: str, page: Page, box=None) -> tuple[str, tuple | None] | None:
    """What an engine read where `value` is printed: (its words, their line's box), or None. `box` is where another engine
    saw the value, to choose between places that look alike."""
    want, count = "".join(_tokens(value)), len(value.split())
    if not want:
        return None
    best, score = None, CLOSE
    for text, where in _rows(page):
        near = 0.2 * _overlap(box, where)
        words = [w for w in text.split() if w.strip("|")]
        for n in range(max(1, count - 1), count + 2):
            for i in range(len(words) - n + 1):
                got = "".join(_tokens(" ".join(words[i:i + n])))
                if len(want) < 4 and len(got) != len(want):  # a 5 is not a misread 75 from somewhere else
                    continue
                if not got or 2 * min(len(got), len(want)) < CLOSE * (len(got) + len(want)):
                    continue
                s = SequenceMatcher(None, want, got, autojunk=False).ratio()
                if s >= CLOSE and s + near > score:
                    best, score = (" ".join(words[i:i + n]).strip(" |:;,"), where), s + near
    return best


def read_items(items: list[str], page: Page, others: list[Page]) -> list[str | None]:
    """What an engine read where each of several values is printed. The place comes from this engine's own page or from
    another engine's (`others`), so a number it misread is shown as it read it, not found somewhere else."""
    rows = _rows(page)
    own = rows_of(items, rows)
    block = len(rows) > len(page.lines)  # a table read as one block: its rows' places are a guess, so go by their order
    maps = [locate_all(items, p) for p in others if len(_rows(p)) == len(p.lines)]
    out: list[str | None] = []
    for i, item in enumerate(items):
        box = next((m[i][1] for m in maps if m[i][1]), None)
        if block:
            before = next((r for r in reversed(own[:i]) if r is not None), None)
            after = next((r for r in own[i + 1:] if r is not None), None)
            here = [] if before is None and after is None else rows[
                before + 1 if before is not None else max(0, after - 2):after if after is not None else before + 3]
        else:
            here = [ln for ln in rows if _overlap(box, ln[1]) > 0.5] if box else []
        if own[i] is not None and (block or not here or _overlap(box, rows[own[i]][1]) > 0.5):
            out.append(item)
            continue
        want, best = "".join(_tokens(item)), (0.49, None)
        count = len(item.split())
        for text, _ in here:
            words = [w for w in text.split() if w.strip("|")]
            for n in range(max(1, count - 1), count + 2):
                for k in range(len(words) - n + 1):
                    said = " ".join(words[k:k + n]).strip(" |:;,")
                    got = "".join(_tokens(said))
                    s = SequenceMatcher(None, want, got, autojunk=False).ratio()
                    if s > best[0] and (len(want) > 3 or abs(len(got) - len(want)) < 2):  # not the next column too
                        best = (s, said)
        out.append(best[1])
    return out


def _judge(values: list[FieldValue]) -> str:
    """The verdict on a row. Several values are compared one by one, and the most serious verdict counts."""
    if not any(v.items for v in values):
        return verdict([v.value for v in values])
    lists = [v.items or (re.split(r"[;,]\s+|\s*\n\s*", v.value) if v.value else []) for v in values]
    each = [verdict([None if i >= len(x) or x[i] == UNREAD else x[i] for x in lists]) for i in range(max(map(len, lists)))]
    return min(each, key=ORDER.index)


def compare_fields(source, names, engines, langs="en", pages=None, *, clean: str | None = None, use_cache: bool = True,
                   read: Callable[[str], Result] | None = None) -> FieldComparison:
    """Ask every engine for the same fields. One engine that fails does not stop the others: see `errors`.

    read: how to read the document with an engine that only transcribes (default: OCR(engine).read)."""
    names = clean_names(names)
    engines = list(dict.fromkeys(e.strip() for e in engines if e.strip()))
    askers = [e for e in engines if picks_fields(e)]
    readers = [e for e in engines if e not in askers]
    if not askers:  # someone must find the fields first
        askers = ["glm-ocr"]
    if len(askers) + len(readers) < 2:
        raise HibrError("Name at least two engines to compare")
    pages = list(pages) if pages is not None else None

    def default_read(engine: str) -> Result:
        from .ocr import OCR

        return OCR(engine, langs=langs, clean=clean, cache=use_cache, fallback=False).read(source, pages)

    out = FieldComparison(engines=askers + readers)
    texts: dict[str, Result] = {}
    for e in readers:
        try:
            texts[e] = (read or default_read)(e)
        except Exception as error:
            out.errors[e] = str(error) if isinstance(error, HibrError) else f"{type(error).__name__}: {error}"
    first = next(iter(texts.values()), None)
    found: dict[str, dict[str, FieldValue]] = {}
    failure: Exception | None = None
    for e in askers:
        try:
            found[e] = extract(source, names, langs, e, pages, clean=clean, use_cache=use_cache, find=first is not None, read=first).fields
        except Exception as error:
            failure = error
            out.errors[e] = str(error) if isinstance(error, HibrError) else f"{type(error).__name__}: {error}"
    if not found and failure:  # nothing to compare
        raise failure
    for n in names:
        values = {e: f[n] for e, f in found.items()}
        seen = [v for v in values.values() if v.value]
        for e, result in texts.items():
            values[e] = FieldValue()
            for v in seen:
                page = next((p for p in result.pages if p.index == v.page), None)
                box = v.box or next((o.box for o in seen if o.box and o.page == v.page), None)
                if page and v.items:
                    others = [p for r in texts.values() if r is not result for p in r.pages if p.index == v.page]
                    got = read_items(v.items, page, others)
                    if any(got):
                        items = [g or UNREAD for g in got]
                        values[e] = FieldValue(value="; ".join(items), page=v.page, items=items)
                        if [_tokens(g) for g in items] == [_tokens(g) for g in v.items]:
                            break
                elif page and (got := read_as(v.value, page, box)):
                    values[e] = FieldValue(value=got[0], page=v.page, box=got[1])
                    if "".join(_tokens(got[0])) == "".join(_tokens(v.value)):
                        break  # it agrees with this model; else see whether it agrees with another
        out.rows.append(Row(n, _judge(list(values.values())), values))
    out.rows.sort(key=lambda r: ORDER.index(r.verdict))
    return out
