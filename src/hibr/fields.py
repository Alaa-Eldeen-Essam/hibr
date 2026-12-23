"""Named fields from a document as JSON: an invoice number, a date, a total, whatever you name.

    hibr.extract_fields("invoice.pdf", ["invoice number", "date", "total"], langs="en").values
    # {"invoice number": "2025-204", "date": "March 21, 2025", "total": "$534.60"}

A vision model that follows instructions fills in the fields (GLM-OCR by default, on this computer; any hf: model, your
own model server, or a cloud chat model by name). Every value is then looked up in a separate OCR read of the page:
that gives its box, and `found` says whether the text is really printed there. A field that is not on the page is None.
Models can still pick the wrong text (another date, say), so check values that matter.

Other installed packages can add named field lists through the "hibr.fields" entry point group: each entry is a list of
field names, or an object with `fields` and, optionally, `check(values) -> {field: problem}` and
`finish(fields, read)`, which gets the Fields and the OCR read of the pages and may complete or normalise them.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from importlib.metadata import entry_points

from .errors import HibrError, ModelNotInstalled
from .result import BBox, Page, Result

DEFAULT = "glm-ocr"
MAX_FIELDS = 40
PROMPT = ("Extract these fields from the document image. Copy each value exactly as it is printed. "
          "Use null for a field that is not in the document. Answer with this JSON object only, filled in:\n")
GLM_PROMPT = "请按下列JSON格式输出图中信息:\n"  # GLM-OCR's published prompt for information extraction
_BLANK = {"", "none", "null", "na", "notfound", "notavailable", "notprovided", "notspecified"}


@dataclass
class FieldValue:
    value: str | None = None
    page: int | None = None  # counted from 0, like Page.index
    box: BBox | None = None  # where the value is printed, in page pixels
    found: bool | None = None  # True: an OCR read of the page has this text too. None: not looked up
    problem: str | None = None  # what an add-on field list found wrong with the value
    normal: str | None = None  # the value in a machine form (2025-03-21, 1250.00), when a field list gives one
    items: list[str] | None = None  # a field with several values ("prices"): each one; `value` has them joined with "; "


@dataclass
class Fields:
    engine: str
    fields: dict[str, FieldValue] = field(default_factory=dict)
    note: str | None = None

    @property
    def values(self) -> dict[str, str | None]:
        return {k: v.value for k, v in self.fields.items()}

    def to_dict(self) -> dict:
        return {"engine": self.engine, "values": self.values, "fields": {k: asdict(v) for k, v in self.fields.items()},
                "note": self.note}

    def to_json(self, **kw) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, **kw)


def clean_names(names) -> list[str]:
    out = list(dict.fromkeys(" ".join(str(n).split()) for n in names if str(n).strip()))
    if not out:
        raise HibrError("Name at least one field, e.g. date total")
    if len(out) > MAX_FIELDS:
        raise HibrError(f"At most {MAX_FIELDS} fields at a time, not {len(out)}")
    return out


def named_list(name: str) -> tuple[list[str], object]:
    """(field names, check function or None) of a list an installed package added."""
    found = lists()
    if name not in found:
        raise HibrError(f"No field list called '{name}'. " + (f"Installed: {', '.join(sorted(found))}" if found
                                                              else "No installed package adds one"))
    entry = found[name]
    return (list(entry), None) if isinstance(entry, (list, tuple)) else (list(entry.fields), getattr(entry, "check", None))


def finisher(name: str):
    """The `finish` function of a named list, or None."""
    return getattr(lists().get(name), "finish", None)


def lists() -> dict[str, object]:
    """Named field lists added by installed packages."""
    found = {}
    for ep in entry_points(group="hibr.fields"):
        try:
            found[ep.name] = ep.load()
        except Exception:  # a broken add-on must not break Hibr
            continue
    return found


# ---------------------------------------------------------------- asking the model


def _schema(names: list[str]) -> dict:
    return {"type": "object", "properties": {n: {"type": ["string", "null"]} for n in names}, "required": names,
            "additionalProperties": False}


def _reply_text(raw) -> str:
    """The text of a cloud or server engine's own response (Gemini, OpenAI-style, Claude)."""
    if not isinstance(raw, dict):
        return ""
    if raw.get("candidates"):
        return "".join(p.get("text", "") for p in raw["candidates"][0].get("content", {}).get("parts", []))
    if raw.get("choices"):
        from .engines.cloud import chat_text

        return chat_text(raw, "the model")
    return "".join(b.get("text") or "" for b in raw.get("content") or [] if isinstance(b, dict))


def parse(text: str, names: list[str]) -> dict[str, str | None]:
    """A model's JSON answer -> {name: value or None}. Blank answers, and the field's own name echoed back, are None."""
    m = re.search(r"\{.*\}", re.sub(r"<think>.*?</think>", "", text, flags=re.S), re.S)
    try:
        got = json.loads(m.group(0), parse_int=str, parse_float=str) if m else None  # 5.10 stays 5.10
    except ValueError:
        got = None
    if not isinstance(got, dict):
        raise HibrError(f"The model did not answer with JSON: {text.strip()[:120]!r}")
    out: dict[str, str | None] = {}
    for n in names:
        v = got.get(n)
        v = json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else "" if v is None else str(v).strip().strip(",;:").strip()
        plain = "".join(_tokens(v))
        filler = re.fullmatch(r"[\[<{(][^\d\"]*[\]>})]", v) and set(_tokens(n)) & set(_tokens(v))  # "[list of prices]"
        out[n] = None if plain in _BLANK or plain == "".join(_tokens(n)) or filler else v
    return out


def several(value: str) -> list[str] | None:
    """The values in a model's answer that is a list, such as "[180, 25, 60]" or '["2,160", "1,000"]'; None if it is not."""
    s = value.strip()
    if not (s.startswith("[") and s.endswith("]")):  # bare numbers: "12,40,15,5", but not 1,250,000 or 12,34,567
        if re.fullmatch(r"\d{1,3}(,\d{2,3})*,\d{3}", s):
            return None
        bare = re.split(r"\s*;\s*|,\s+" if re.search(r";|,\s", s) else ",", s)
        one = r"[^\w\s]{0,2}\s?\d[\d.,]*\s?(?:[^\w\s]|[A-Z]{3})?"  # also "5,40 €, 3,90 €, 4,20 €"
        return bare if len(bare) > 2 and all(re.fullmatch(one, b) for b in bare) else None
    try:
        got = json.loads(s, parse_int=str, parse_float=str) if '"' in s else None
    except ValueError:
        got = None
    if got is None:  # without quotes, "2,160, 1,000" is two numbers: only a comma with a space separates
        got = re.split(r",\s+" if re.search(r",\s", s) else ",", s[1:-1])
    got = [" ".join(str(x) for x in v.values() if x) if isinstance(v, dict) else str(v) for v in got if v is not None]
    got = [v.strip(" \"'") for v in got]
    got = [v for v in got if v]
    return got if len(got) > 1 else None


def _ask(engine, image, names: list[str]) -> dict[str, str | None]:
    import time

    from . import usage
    from .engines.vlm import GGUFOCR

    template = json.dumps({n: "" for n in names}, ensure_ascii=False, indent=1)
    if isinstance(engine, GGUFOCR):
        from .runtime.llama import using

        prompt = (GLM_PROMPT if engine.name == "glm-ocr" else PROMPT) + template
        t = time.perf_counter()
        with using(engine.package) as srv:
            text = srv.chat(image, prompt, 200 + 80 * len(names), engine.text_first, _schema(names))
        usage.record(engine, time.perf_counter() - t, "fields")
    else:
        engine.prompt = PROMPT + template
        usage.metered(engine, image, "fields")
        text = _reply_text(engine.last_raw)
    return parse(text, names)


PICKERS = ("glm-ocr", "hf", "server", "gemini", "openai", "openrouter", "groq", "claude", "mistral")


def picks_fields(name: str) -> bool:
    """Can this engine follow the instruction to pick out fields? The others only transcribe the page."""
    base, _, variant = name.strip().partition(":")
    base = base.lower()
    if base == "mistral":
        from . import cloud_models

        return "ocr" not in (variant or cloud_models.saved("mistral") or "ocr")
    return base in (*PICKERS, "auto")


def _engine(name: str, langs):
    """An engine that can follow instructions, or a clear error."""
    from .ocr import OCR

    name = (name or "auto").strip()
    if name.lower() == "auto":
        name = DEFAULT
        from .registry.catalog import GGUFPackage

        if not GGUFPackage(DEFAULT).installed():
            raise ModelNotInstalled(DEFAULT)
    base, _, variant = name.partition(":")
    base = base.lower()
    if base not in PICKERS:
        raise HibrError(f"{name} only transcribes pages; it can't pick out fields. Use glm-ocr (the default), an hf: or "
                        "server: vision model, or a cloud chat model such as gemini")
    engine = OCR(name, langs=langs).engine
    if base == "mistral" and "ocr" in (engine.variant or ""):
        raise HibrError("Mistral OCR only transcribes pages. For fields, name a Mistral vision model: mistral:<model>")
    return engine


# ---------------------------------------------------------------- finding the value on the page


def _tokens(s: str) -> list[str]:
    """Words and numbers, ready to compare: any script's digits as 0-9, no case, no punctuation."""
    s = "".join(str(unicodedata.digit(c)) if c.isdigit() else c for c in unicodedata.normalize("NFKC", s)).casefold()
    return re.findall(r"[^\W_]+(?:[\u0300-\u036f\u0900-\u0dff]+[^\W_]*)*", s)


def _rows(page: Page) -> list[tuple[str, BBox | None]]:
    """The page's lines; a table that came as one block is split into its rows, sharing its height evenly."""
    out: list[tuple[str, BBox | None]] = []
    for ln in page.lines:
        rows = [r for r in ln.text.splitlines() if r.strip() and not re.fullmatch(r"[|\s:-]+", r)]
        for i, r in enumerate(rows):
            box = ln.bbox
            if box and len(rows) > 1:
                h = (box[3] - box[1]) / len(rows)
                box = (box[0], box[1] + i * h, box[2], box[1] + (i + 1) * h)
            out.append((r, box))
    return out


def _has(tokens: list[str], want: list[str]) -> bool:
    n = len(want)
    if any(tokens[i:i + n] == want for i in range(len(tokens) - n + 1)):
        return True
    joined = "".join(want)  # scripts without spaces, or an engine that split or joined words
    return len(joined) >= 4 and joined in "".join(tokens)


def locate(value: str, name: str, page: Page) -> tuple[bool, BBox | None]:
    """(is this text on the page, its box). Of several places, the one whose line also has a word of the field's name."""
    want, label = _tokens(value), set(_tokens(name))
    if not want:
        return False, None
    rows = _rows(page)
    tokens = [_tokens(t) for t, _ in rows]
    for span in (1, 2, 3):  # a value may run over the next lines (an address)
        hits = []
        for i in range(len(rows) - span + 1):
            joined = [t for part in tokens[i:i + span] for t in part]
            if _has(joined, want):
                boxes = [b for _, b in rows[i:i + span] if b]
                box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes),
                       max(b[3] for b in boxes)) if boxes else None
                hits.append((len(label & set(joined)), -i, box))
        if hits:
            return True, max(hits, key=lambda h: h[:2])[2]
    return False, None


def locate_all(items: list[str], page: Page) -> list[tuple[bool, BBox | None]]:
    """(is it on the page, its line's box) for each of several values."""
    rows = _rows(page)
    return [(i is not None, rows[i][1] if i is not None else None) for i in rows_of(items, rows)]


def rows_of(items: list[str], rows: list[tuple[str, BBox | None]]) -> list[int | None]:
    """The row each of several values is in. They are looked for in reading order, one after the other, and as close
    together as possible: a "25" in the price column, not the one in the address."""
    words = [(t, i) for i, (text, _) in enumerate(rows) for t in _tokens(text)]
    want = [_tokens(v) for v in items]
    spots = [[k for k in range(len(words) - len(w) + 1) if w and [t for t, _ in words[k:k + len(w)]] == w
              and words[k][1] == words[k + len(w) - 1][1]] for w in want]
    best: list[int | None] = [None] * len(items)
    rank = (0, 0)
    for first in {k for s in spots for k in s}:
        picked: list[int | None] = []
        at = first
        for w, s in zip(want, spots):
            k = next((k for k in s if k >= at), None)
            picked.append(k)
            at = at if k is None else k + len(w)
        hit = [k for k in picked if k is not None]
        if hit and (len(hit), hit[0] - hit[-1]) > (rank if any(b is not None for b in best) else (0, 0)):
            best, rank = picked, (len(hit), hit[0] - hit[-1])
    return [words[k][1] if k is not None else None for k in best]


# ---------------------------------------------------------------- the whole thing


def extract(source, names, langs="en", engine: str = "auto", pages=None, *, clean: str | None = None,
            find: bool = True, read: Result | None = None, use_cache: bool = True, check=None, finish=None) -> Fields:
    """Fill in the named fields from an image or PDF. Pages are asked in order until every field has a value.

    find: look every value up in an OCR read of its page (`read`, or a new one with the best installed engine)."""
    from . import __version__, cache, languages
    from .inputs import change_pages, open_pages

    names = clean_names(names)
    pages = list(pages) if pages is not None else None
    images = open_pages(source, pages)
    if clean:
        from .preprocess import get as pipeline

        images = change_pages(images, pipeline(clean))
    model = _engine(engine, langs)
    full = model.name + (f":{model.variant}" if model.variant else "")
    out = Fields(engine=full, fields={n: FieldValue() for n in names})
    if model.name == "glm-ocr" and (odd := [l for l in languages.normalize(langs) if not type(model).supports(l)]):
        out.note = f"GLM-OCR is not trained on {', '.join(odd)}: check these values, or use another model"
    reader = None
    keep = use_cache and cache.enabled()
    for i, image in enumerate(images):
        missing = [n for n in names if out.fields[n].value is None]
        if not missing:
            break
        index = pages[i] if pages is not None else i
        if finish and find:  # it looks for what the model missed, so it needs every page's text
            read, reader, find = _read_page(read, reader, image, index, langs)
        k = cache.key(image, {"fields": missing, "form": 2, "engine": full, "hibr": __version__, "server": _server(model)}) if keep else None
        got = cache.get_json(k) if k else None
        if got is None:
            got = _ask(model, image, missing)
            if k:
                cache.put_json(k, got)
        for n in missing:
            if got.get(n) is None:
                continue
            items = several(got[n])
            fv = out.fields[n] = FieldValue(value="; ".join(items) if items else got[n], page=index, items=items)
            if not find:
                continue
            read, reader, find = _read_page(read, reader, image, index, langs)
            if find:
                on = next(p for p in read.pages if p.index == index)
                if not items and "\n" in fv.value and not locate(fv.value, n, on)[0]:  # not an address printed in one place
                    items = fv.items = [ln.strip() for ln in fv.value.splitlines() if ln.strip()]
                    fv.value = "; ".join(items)
                if items:
                    places = locate_all(items, on)
                    fv.found, boxes = all(ok for ok, _ in places), [b for _, b in places if b]
                    fv.box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes),
                              max(b[3] for b in boxes)) if boxes else None
                else:
                    fv.found, fv.box = locate(fv.value, n, on)
    if finish:
        finish(out, read)
    if check:
        for n, problem in (check(out.values) or {}).items():
            if n in out.fields:
                out.fields[n].problem = problem
    return out


def _read_page(read: Result | None, reader, image, index: int, langs):
    """The OCR read with this page in it: (read, reader, True), or find=False when no engine is installed to check with."""
    from .errors import NoEngine
    from .ocr import OCR

    if read and any(p.index == index for p in read.pages):
        return read, reader, True
    try:
        reader = reader or OCR("auto", langs=langs)
        page = reader.read_images([image]).pages[0]
    except NoEngine:  # the values still stand, unchecked
        return read, reader, False
    pages = [*(read.pages if read else []), Page(index, page.width, page.height, page.lines)]
    return Result(reader.name, reader.langs, pages), reader, True


def _server(engine) -> str | None:
    if engine.name != "server":
        return None
    from .config import server_url

    return server_url()[0]
