"""Optional cloud engines with the user's own API key. They upload the page image to the provider.

Never chosen by "auto". Variants pick the provider's model: gemini:gemini-3-flash-preview, mistral:mistral-ocr-2512.
Mistral variants that are not OCR models (mistral:mistral-medium-latest, mistral:ministral-8b-latest) read the page
through the chat API with a vision model, like the Gemini engine.

claude (Anthropic SDK, `pip install hibr[claude]`), openai and openrouter work the same way. `server` sends the page to
any OpenAI-compatible server you run yourself (Ollama, LM Studio, vLLM, llama.cpp): set HIBR_SERVER_URL.
"""
from __future__ import annotations

import base64
import http.client
import io
import json
import math
import os
import re
import urllib.error
import urllib.request
from typing import ClassVar

from PIL import Image

from .. import keys
from ..errors import EngineNotInstalled, HibrError
from ..result import Line
from .base import Engine

TIMEOUT = 180


def _png_b64(image: Image.Image, max_side: int = 3000) -> str:
    img = image.convert("RGB")
    if max(img.size) > max_side:  # keep requests well under the providers' ~20 MB inline limit
        img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


def post_json(url: str, body: dict, headers: dict, provider: str) -> dict:
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        if e.code in (401, 403):
            raise HibrError(f"{provider} rejected the API key ({e.code}). Check it with `hibr key set {provider}`.") from e
        if e.code == 402 and provider == "mistral":
            raise HibrError("mistral: this account has no API budget (402). Turn on API pay-as-you-go at "
                            "https://admin.mistral.ai/subscription; the free plan no longer includes the API.") from e
        if e.code == 429:
            raise HibrError(f"{provider}: rate limit or quota reached (429). Try again later.") from e
        raise HibrError(f"{provider} error {e.code}: {detail}") from e
    except urllib.error.URLError as e:
        raise HibrError(f"Could not reach {provider}: {e.reason}") from e
    except TimeoutError as e:
        raise HibrError(f"{provider} did not answer within {TIMEOUT // 60} minutes") from e
    except (OSError, http.client.HTTPException) as e:
        raise HibrError(f"The connection to {provider} broke: {e or type(e).__name__}") from e
    except ValueError as e:
        raise HibrError(f"{provider} did not answer with JSON; is the address right?") from e


class CloudEngine(Engine):
    cloud: ClassVar[bool] = True
    #: How the model must answer, so every line has its box. Added to a user's own prompt that does not say it.
    answer_format: ClassVar[str | None] = None

    @classmethod
    def finish_prompt(cls, own: str) -> str:
        """The user's own prompt, plus the answer format when it asks for no boxes itself."""
        if not cls.answer_format or re.search(r"box_2d|bbox", own):
            return own
        return f"{own.rstrip()}\n\n{cls.answer_format}"

    provider: ClassVar[str]

    def __init__(self, langs, device: str = "auto", variant: str | None = None):
        if not variant:  # no model named: the one chosen in Settings / `hibr cloud use`, else Hibr's default
            from .. import cloud_models

            variant = cloud_models.saved(self.provider) if self.provider in cloud_models.PROVIDERS else None
        super().__init__(langs, device, variant)

    def check(self):
        self.key, _ = keys.get(self.provider)
        if not self.key:
            info = keys.PROVIDERS[self.provider]
            raise EngineNotInstalled(self.name, f"Add your {info['name']} API key: hibr key set {self.provider} "
                                                f"(get one at {info['url']})")


# ---------------------------------------------------------------- Mistral OCR


def plain_lines(text: str) -> list[Line]:
    """A reply that is not the JSON we asked for (small models often answer in Markdown or HTML): keep tables whole."""
    from .vlm import html_to_text

    text = re.sub(r"(?is)<table.*?</table>", lambda m: "\n" + html_to_text(m.group(0)) + "\n", text)
    return markdown_to_lines(text)


def markdown_to_lines(md: str) -> list[Line]:
    """Mistral returns Markdown: keep tables as one block, turn #-headings into labels."""
    lines: list[Line] = []
    table: list[str] = []
    for raw in md.splitlines() + [""]:
        s = raw.strip()
        if s.startswith("|"):
            table.append(s)
            continue
        if table:
            lines.append(Line("\n".join(table), label="Table"))
            table = []
        if not s or s.startswith("![") or s == "---":
            continue
        s = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m.group(1) or m.group(2), s)  # **bold** markers
        m = re.match(r"^(#{1,6})\s+(.*)", s)
        if m:
            lines.append(Line(m.group(2).strip(), label="Title" if len(m.group(1)) == 1 else "SectionHeader"))
        else:
            lines.append(Line(s))
    return lines


class MistralOCR(CloudEngine):
    name = "mistral"
    provider = "mistral"
    description = ("Mistral OCR (cloud, your API key): Markdown with tables; or any Mistral vision chat model "
                   "with mistral:<model>; sends the page to Mistral")
    licence = "Mistral API terms"
    default_variant = "mistral-ocr-latest"

    def read_image(self, image):
        if "ocr" not in self.variant:
            return self._chat(image)
        body = {"model": self.variant, "include_image_base64": False, "include_blocks": True,
                "document": {"type": "image_url", "image_url": f"data:image/png;base64,{_png_b64(image)}"}}
        if not re.search(r"25\d\d$|ocr-[23]\b", self.variant):  # blocks and their confidence came with OCR 4
            body["confidence_scores_granularity"] = "block"
        out = post_json("https://api.mistral.ai/v1/ocr", body, {"Authorization": f"Bearer {self.key}"}, "mistral")
        self.last_raw = out
        pages = out.get("pages") or []
        return [ln for p in pages for ln in
                mistral_blocks(p, image.width, image.height) or markdown_to_lines(_inline_tables(p))]

    def _chat(self, image):
        """Vision chat model (Mistral Medium, Small, Ministral): same prompt and JSON lines as Gemini."""
        body = {"model": self.variant, "temperature": 0, "response_format": {"type": "json_object"},
                "messages": [{"role": "user", "content": [
                    {"type": "text", "text": self.prompt},
                    {"type": "image_url", "image_url": f"data:image/png;base64,{_png_b64(image)}"}]}]}
        out = post_json("https://api.mistral.ai/v1/chat/completions", body,
                        {"Authorization": f"Bearer {self.key}"}, "mistral")
        self.last_raw = out
        return gemini_lines(chat_text(out, "mistral"), image.width, image.height)


_MISTRAL_LABEL = {"title": "Title", "table": "Table", "equation": "Formula", "caption": "Caption", "code": "Code",
                  "header": "PageHeader", "footer": "PageFooter", "signature": "Signature"}


def mistral_blocks(page: dict, width: int, height: int) -> list[Line]:
    """OCR 4's blocks (paragraphs, titles, tables, ...) in reading order, with their boxes on our page and their average
    confidence. Older models give none. A block of several lines shares its height evenly between them."""
    size = page.get("dimensions") or {}
    sx, sy = width / (size.get("width") or width), height / (size.get("height") or height)
    tables = {t.get("id"): t.get("content", "") for t in page.get("tables") or []}
    lines: list[Line] = []
    for b in page.get("blocks") or []:
        content = tables.get(b.get("table_id")) or b.get("content") or ""
        parts = plain_lines(content)
        try:
            x1, y1, x2, y2 = (float(b[k]) for k in ("top_left_x", "top_left_y", "bottom_right_x", "bottom_right_y"))
            box = (x1 * sx, y1 * sy, x2 * sx, y2 * sy)
        except (KeyError, TypeError, ValueError):
            box = None
        sure = (b.get("confidence_scores") or {}).get("average_content_confidence_score")
        for i, ln in enumerate(parts):
            if box:
                h = (box[3] - box[1]) / len(parts)
                ln.bbox = (box[0], box[1] + i * h, box[2], box[1] + (i + 1) * h)
            ln.confidence = sure
            ln.label = ln.label or _MISTRAL_LABEL.get(b.get("type", ""))
            lines.append(ln)
    return lines


def _inline_tables(page: dict) -> str:
    """Put tables Mistral returns separately back where their [tbl-0.md](tbl-0.md) placeholder is."""
    md = page.get("markdown", "")
    for table in page.get("tables") or []:
        tid, content = table.get("id"), table.get("content", "")
        if tid:
            md = md.replace(f"[{tid}]({tid})", content)
    return md


# ---------------------------------------------------------------- Gemini

LINES_FORMAT = (
    "Return a JSON array; one item per line with: \"text\" (the line), \"box_2d\" ([ymin, xmin, ymax, xmax] "
    "normalised to 0-1000) and \"label\" (one of Title, SectionHeader, Text, Table, PageHeader, PageFooter, Caption). "
    "For a table, return one item whose text is the whole table in Markdown (| a | b |) and label Table."
)
GEMINI_PROMPT = (
    "Transcribe every line of text in this document image exactly as written, in reading order "
    "(right to left for Arabic, Persian, Hebrew and Urdu). Do not translate or correct anything. " + LINES_FORMAT)


def _items(text: str) -> list[dict] | None:
    """The line items of a JSON reply: a list, or {"lines": [...]}. A reply cut off at the model's length limit, or with
    words around the JSON, still gives every complete item. None when there is no JSON in it."""
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        got = json.loads(raw)
        if isinstance(got, dict):
            got = got["lines"] if isinstance(got.get("lines"), list) else [got] if "text" in got else []
        return [it for it in got if isinstance(it, dict)] if isinstance(got, list) else None
    except ValueError:
        pass
    found, at, decoder = [], raw.find("{"), json.JSONDecoder()
    while at >= 0:
        try:
            it, end = decoder.raw_decode(raw, at)
        except ValueError:
            end = at + 1
        else:
            if isinstance(it.get("lines"), list):
                return [x for x in it["lines"] if isinstance(x, dict)]
            if "text" in it:
                found.append(it)
        at = raw.find("{", end)
    return found or None


def _numbers(it: dict, *names: str) -> list[float] | None:
    """The first of these keys that holds a box of four numbers."""
    return next((it[n] for n in names if isinstance(it.get(n), list) and len(it[n]) == 4
                 and all(isinstance(v, (int, float)) for v in it[n])), None)


def gemini_lines(text: str, width: int, height: int) -> list[Line]:
    """Parse a JSON lines reply (a list, or {"lines": [...]}); fall back to plain lines if it is not JSON."""
    items = _items(text)
    if items is None:
        return plain_lines(text)
    lines = []
    for it in items:
        if not str(it.get("text") or "").strip():
            continue
        bbox = None
        if box := _numbers(it, "box_2d"):
            ymin, xmin, ymax, xmax = box
            bbox = (xmin / 1000 * width, ymin / 1000 * height, xmax / 1000 * width, ymax / 1000 * height)
        lines.append(Line(str(it["text"]).strip(), bbox, None, it.get("label") or None))
    return lines


class Gemini(CloudEngine):
    name = "gemini"
    provider = "gemini"
    description = "Google Gemini (cloud, your API key): lines with boxes and labels; sends the page to Google"
    licence = "Gemini API terms"
    default_variant = "gemini-3.1-flash-lite"  # 5 s a page; gemini-4-hydrogen thinks for minutes
    prompt = None  # set below, after GEMINI_PROMPT

    def read_image(self, image):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.variant}:generateContent"
        body = {"contents": [{"role": "user", "parts": [
                    {"text": self.prompt},
                    {"inlineData": {"mimeType": "image/png", "data": _png_b64(image)}}]}],
                "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}
        out = post_json(url, body, {"x-goog-api-key": self.key}, "gemini")
        self.last_raw = out
        if not out.get("candidates"):
            reason = (out.get("promptFeedback") or {}).get("blockReason", "no answer")
            raise HibrError(f"gemini returned no text ({reason})")
        parts = out["candidates"][0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts)
        why = out["candidates"][0].get("finishReason") or "STOP"
        if not text.strip() and why != "STOP":  # a blank page gives an empty list; this is no answer at all
            raise HibrError(f"gemini gave no text for this page ({why})")
        return gemini_lines(text, image.width, image.height)


# ---------------------------------------------------------------- OpenAI-compatible chat APIs

_IN_OBJECT = ' Wrap the array in a JSON object: {"lines": [...]}.'
JSON_OBJECT_PROMPT = GEMINI_PROMPT + _IN_OBJECT


def chat_text(out: dict, provider: str) -> str:
    """The reply text of an OpenAI-style chat completion (content may be a string or a list of chunks)."""
    choices = out.get("choices") or []
    if not choices:
        raise HibrError(f"{provider} returned no answer")
    content = choices[0].get("message", {}).get("content") or ""
    if isinstance(content, list):
        content = "".join(c.get("text", "") for c in content if isinstance(c, dict))
    if not content.strip():
        why = choices[0].get("message", {}).get("refusal") or {"length": "it reached its length limit first", "content_filter":
              "its content filter stopped it"}.get(choices[0].get("finish_reason"))
        if why:
            raise HibrError(f"{provider} gave no text for this page: {why}")
    return content


class OpenAICompatible(CloudEngine):
    """Any /chat/completions API that takes images. Subclasses set the URL, key provider and default model."""

    base_url: ClassVar[str] = ""

    def url(self) -> str:
        return self.base_url.rstrip("/") + "/chat/completions"

    def headers(self) -> dict:
        return {"Authorization": f"Bearer {self.key}"} if self.key else {}

    def read_image(self, image):
        body = {"model": self.variant, "messages": [{"role": "user", "content": [
            {"type": "text", "text": self.prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{_png_b64(image)}"}}]}]}
        out = post_json(self.url(), body, self.headers(), self.name)
        self.last_raw = out
        return gemini_lines(chat_text(out, self.name), image.width, image.height)


class OpenAI(OpenAICompatible):
    name = "openai"
    provider = "openai"
    description = "OpenAI (cloud, your API key): any GPT vision model with openai:<model>; sends the page to OpenAI"
    licence = "OpenAI API terms"
    default_variant = "gpt-6.1-terra"
    base_url = "https://api.openai.com/v1"


class OpenRouter(OpenAICompatible):
    name = "openrouter"
    provider = "openrouter"
    description = ("OpenRouter (cloud, your API key): hundreds of vision models from one key, e.g. "
                   "openrouter:x-ai/grok-4.7 or openrouter:qwen/qwen4-max; sends the page to OpenRouter")
    licence = "OpenRouter and model provider terms"
    default_variant = "qwen/qwen3.8-flash"
    base_url = "https://openrouter.ai/api/v1"


class Server(OpenAICompatible):
    """A vision model on an OpenAI-compatible server the user runs: Ollama, LM Studio, vLLM, llama.cpp."""

    name = "server"
    provider = "server"
    cloud = False  # the user chose the URL; by default it is this computer
    description = ("Your own OpenAI-compatible server (Ollama, LM Studio, vLLM): server:<model>, e.g. server:qwen3-vl:8b; "
                   "set its address with `hibr server url` (default Ollama, http://localhost:11434/v1)")
    licence = "the model's licence"

    def url(self) -> str:
        from ..config import server_url

        return server_url()[0] + "/chat/completions"

    def check(self):
        self.key, _ = keys.get("server")  # optional
        if not self.variant:
            raise EngineNotInstalled(self.name, "Name the model your server runs: server:<model>, "
                                                "e.g. server:qwen3-vl:8b (Ollama) or server:qwen3-vl-8b (LM Studio)")


# ---------------------------------------------------------------- Anthropic Claude

CLAUDE_FORMAT = (
    "The image is {w} x {h} pixels. Return only a JSON object {\"lines\": [...]}; one item per line with: "
    "\"text\" (the line), \"bbox\" ([x1, y1, x2, y2] in pixels of this image, origin top left) and \"label\" "
    "(one of Title, SectionHeader, Text, Table, PageHeader, PageFooter, Caption). "
    "For a table, return one item whose text is the whole table in Markdown (| a | b |) and label Table."
)
CLAUDE_PROMPT = (
    "Transcribe every line of text in this document image exactly as written, in reading order "
    "(right to left for Arabic, Persian, Hebrew and Urdu). Do not translate or correct anything. " + CLAUDE_FORMAT)
#: Models that accept the server-side refusal fallback; others do not take the parameter.
CLAUDE_FALLBACK_MODELS = ("claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5")
#: Claude 4.7 and later process images up to 2576 px / 4784 visual tokens; older models up to 1568 / 1568.
_CLAUDE_OLD_VISION = ("claude-opus-4-6", "claude-sonnet-4-6", "claude-haiku-4-5", "claude-opus-4-5", "claude-sonnet-4-5")


def claude_image_size(width: int, height: int, max_edge: int, max_tokens: int) -> tuple[int, int]:
    """The size Claude resizes an image to (from Anthropic's vision-coordinates guide). Sending exactly this size
    means the pixel boxes Claude returns need only one scale back to the original page."""
    def fits(w, h):
        return (math.ceil(w / 28) * 28 <= max_edge and math.ceil(h / 28) * 28 <= max_edge
                and math.ceil(w / 28) * math.ceil(h / 28) <= max_tokens)
    if fits(width, height):
        return width, height
    if height > width:
        h, w = claude_image_size(height, width, max_edge, max_tokens)
        return w, h
    aspect = width / height
    lo, hi = 1, width
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if fits(mid, max(round(mid / aspect), 1)):
            lo = mid
        else:
            hi = mid
    return lo, max(round(lo / aspect), 1)


def pixel_lines(text: str, scale_x: float, scale_y: float) -> list[Line]:
    """Parse {"lines": [{"text", "bbox": [x1, y1, x2, y2], "label"}]} and scale the boxes to the original page."""
    items = _items(text)
    if items is None:
        return plain_lines(text)
    lines = []
    for it in items:
        if not str(it.get("text") or "").strip():
            continue
        bbox = None
        if box := _numbers(it, "bbox"):
            x1, y1, x2, y2 = box
            bbox = (x1 * scale_x, y1 * scale_y, x2 * scale_x, y2 * scale_y)
        lines.append(Line(str(it["text"]).strip(), bbox, None, it.get("label") or None))
    return lines


def _claude_client(key: str):
    import anthropic

    return anthropic.Anthropic(api_key=key, timeout=TIMEOUT)


class Claude(CloudEngine):
    name = "claude"
    provider = "claude"
    modules = ("anthropic",)
    description = ("Anthropic Claude (cloud, your API key; pip install hibr[claude]): lines with pixel boxes and labels; "
                   "any model with claude:<model>; sends the page to Anthropic")
    licence = "Anthropic API terms"
    default_variant = "claude-opus-5-5"

    def check(self):
        if not self.importable():
            raise EngineNotInstalled(self.name, "Install the Anthropic SDK: pip install hibr[claude]")
        super().check()

    def read_image(self, image):
        import anthropic

        old = self.variant.startswith(_CLAUDE_OLD_VISION)
        w, h = claude_image_size(image.width, image.height, 1568 if old else 2576, 1568 if old else 4784)
        sent = image if (w, h) == image.size else image.convert("RGB").resize((w, h), Image.LANCZOS)
        media, data = "image/png", _png_b64(sent, 10_000)
        if len(data) > 4_900_000:  # Anthropic takes images up to 5 MB; photos can pass that as PNG
            buf = io.BytesIO()
            sent.convert("RGB").save(buf, format="JPEG", quality=90)
            media, data = "image/jpeg", base64.b64encode(buf.getvalue()).decode()
        request = dict(model=self.variant, max_tokens=16000, messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": media, "data": data}},
            {"type": "text", "text": self.prompt.replace("{w}", str(w)).replace("{h}", str(h))}]}])
        if self.variant in CLAUDE_FALLBACK_MODELS:  # on a safety decline, the API retries on a fallback model
            request.update(betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        try:
            resp = _claude_client(self.key).beta.messages.create(**request)
        except anthropic.AuthenticationError as e:
            raise HibrError("claude rejected the API key (401). Check it with `hibr key set claude`.") from e
        except anthropic.PermissionDeniedError as e:
            raise HibrError(f"claude: this key cannot use {self.variant} (403).") from e
        except anthropic.NotFoundError as e:
            raise HibrError(f"claude: unknown model '{self.variant}' (404).") from e
        except anthropic.RateLimitError as e:
            raise HibrError("claude: rate limit or quota reached (429). Try again later.") from e
        except anthropic.APIStatusError as e:
            raise HibrError(f"claude error {e.status_code}: {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise HibrError(f"Could not reach Anthropic: {e}") from e
        self.last_raw = resp.model_dump(mode="json")
        if resp.stop_reason == "refusal":
            raise HibrError("claude declined to read this page")
        text = "".join(b.text for b in resp.content if b.type == "text")
        return pixel_lines(text, image.width / w, image.height / h)


def server_models(timeout: float = 4.0) -> dict:
    """Ask the user's model server which models it has (GET /models). Never raises: reports the error instead."""
    from ..config import server_url

    url, source = server_url()
    key, _ = keys.get("server")
    req = urllib.request.Request(url + "/models", headers={"Authorization": f"Bearer {key}"} if key else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.load(r)
        models = sorted({m.get("id") for m in data.get("data") or [] if isinstance(m, dict) and m.get("id")})  # Ollama without models: null
        ollama = _ollama_base(url)
        vision = {m: _ollama_vision(ollama, m) for m in models} if ollama else {}
        return {"url": url, "source": source, "reachable": True, "models": models, "error": None, "key_set": bool(key),
                "ollama": bool(ollama), "vision": {m: v for m, v in vision.items() if v is not None}}
    except urllib.error.HTTPError as e:
        why = f"the server answered {e.code}" + (" (it wants an API key: hibr key set server)" if e.code in (401, 403) else "")
    except (urllib.error.URLError, OSError) as e:
        why = f"no server answers at {url} ({getattr(e, 'reason', e)})"
    except ValueError:
        why = "the server's answer is not an OpenAI-compatible model list"
    return {"url": url, "source": source, "reachable": False, "models": [], "error": why, "key_set": bool(key),
            "ollama": False, "vision": {}}


# Ollama's own API (next to its OpenAI-compatible /v1): which models read images, and pulling one.
# Docs: https://github.com/ollama/ollama/blob/main/docs/api.md (POST /api/show -> "capabilities"; POST /api/pull).
_VISION_CACHE: dict[tuple[str, str], bool] = {}


def _ollama_base(url: str) -> str | None:
    """The Ollama address for a /v1 server URL, or None when the server is not Ollama (no /api/version)."""
    base = url[:-3] if url.endswith("/v1") else url
    try:
        with urllib.request.urlopen(base + "/api/version", timeout=2) as r:
            return base if "version" in json.load(r) else None
    except (OSError, ValueError):
        return None


def _ollama_vision(base: str, model: str) -> bool | None:
    """True when Ollama says the model reads images ("vision" in its capabilities); None if it can't tell."""
    if (base, model) in _VISION_CACHE:
        return _VISION_CACHE[(base, model)]
    req = urllib.request.Request(base + "/api/show", data=json.dumps({"model": model}).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=4) as r:
            caps = json.load(r).get("capabilities")
    except (OSError, ValueError):
        return None
    if not isinstance(caps, list):
        return None
    _VISION_CACHE[(base, model)] = "vision" in caps
    return _VISION_CACHE[(base, model)]


# OCR-capable vision models in the Ollama library, suggested in the app (checked on ollama.com/library, Dec 2026).
OLLAMA_SUGGESTIONS = [
    {"model": "glm-ocr:q8_0", "note": "OCR model, about 1.8 GB"},
    {"model": "qwen3-vl:2b", "note": "small general vision model"},
    {"model": "deepseek-ocr", "note": "OCR model, about 6.7 GB"},
]


def pull_server_model(model: str):
    """Pull a model into the user's Ollama, yielding Ollama's progress events ({status, completed?, total?}).

    Raises HibrError when the model server is not Ollama (other servers have no pull API)."""
    from ..config import server_url
    from ..errors import HibrError

    model = model.strip()
    if not model or any(c.isspace() for c in model):
        raise HibrError("Give one model name, e.g. glm-ocr or qwen3-vl:8b")
    url, _ = server_url()
    base = _ollama_base(url)
    if not base:
        raise HibrError(f"No Ollama answers at {url}. Start Ollama, or pull the model with your server's "
                                    "own tools (LM Studio and vLLM have no pull API).")
    req = urllib.request.Request(base + "/api/pull", data=json.dumps({"model": model, "stream": True}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        for line in r:
            if not line.strip():
                continue
            event = json.loads(line)
            if why := event.get("error"):
                if "newer version of Ollama" in why:
                    raise HibrError(f"{model} needs a newer Ollama than yours. Update Ollama from ollama.com/download, then try again.")
                raise HibrError(f"Ollama: {' '.join(why.split())}")
            yield {k: event[k] for k in ("status", "completed", "total") if k in event}
    _VISION_CACHE.pop((base, model), None)


class Groq(OpenAICompatible):
    name = "groq"
    provider = "groq"
    description = "Groq (cloud, your API key): fast vision models, groq:<model>; sends the page to Groq"
    licence = "Groq API terms"
    default_variant = "qwen/qwen3.8-27b"
    base_url = "https://api.groq.com/openai/v1"


# ---------------------------------------------------------------- Google Cloud Vision


def _poly_box(poly: dict) -> tuple[int, int, int, int] | None:
    pts = poly.get("vertices") or []
    if not pts:
        return None
    xs, ys = [p.get("x", 0) for p in pts], [p.get("y", 0) for p in pts]  # Google omits zero coordinates
    return min(xs), min(ys), max(xs), max(ys)


def google_vision_lines(response: dict) -> list[Line]:
    """fullTextAnnotation -> lines: words joined by their detected breaks, one Line per LINE_BREAK/EOL."""
    lines: list[Line] = []
    for page in (response.get("fullTextAnnotation") or {}).get("pages", []):
        for block in page.get("blocks", []):
            for para in block.get("paragraphs", []):
                text, boxes, confs = "", [], []
                for word in para.get("words", []):
                    row = text.count("\n")  # the line this word starts on
                    for sym in word.get("symbols", []):
                        text += sym.get("text", "")
                        brk = ((sym.get("property") or {}).get("detectedBreak") or {}).get("type")
                        if brk in ("SPACE", "SURE_SPACE"):
                            text += " "
                        elif brk in ("EOL_SURE_SPACE", "LINE_BREAK", "HYPHEN"):
                            text += "-" if brk == "HYPHEN" else ""
                            text += "\n"
                    box = _poly_box(word.get("boundingBox") or {})
                    if box:
                        boxes.append((box, row))
                    confs.append(word.get("confidence", 1.0))
                for i, part in enumerate(text.split("\n")):
                    part = part.strip()
                    if not part:
                        continue
                    mine = [b for b, row in boxes if row == i] or [b for b, _ in boxes]
                    bbox = (min(b[0] for b in mine), min(b[1] for b in mine), max(b[2] for b in mine),
                            max(b[3] for b in mine)) if mine else None
                    lines.append(Line(part, bbox, sum(confs) / len(confs) if confs else None))
    return lines


class GoogleVision(CloudEngine):
    name = "google-vision"
    provider = "google-vision"
    description = "Google Cloud Vision (cloud, your API key): document OCR with word boxes, 200+ languages"
    licence = "Google Cloud terms"

    def read_image(self, image):
        body = {"requests": [{"image": {"content": _png_b64(image, 4000)},
                              "features": [{"type": "DOCUMENT_TEXT_DETECTION"}]}]}
        out = post_json("https://vision.googleapis.com/v1/images:annotate", body, {"x-goog-api-key": self.key},
                        self.provider)
        self.last_raw = out
        response = (out.get("responses") or [{}])[0]
        if response.get("error"):
            raise HibrError(f"google-vision: {response['error'].get('message', response['error'])}")
        return google_vision_lines(response)


# ---------------------------------------------------------------- OCR.space


class OCRSpace(CloudEngine):
    name = "ocr-space"
    provider = "ocr-space"
    description = ("OCR.space (cloud, free API key): word boxes, many languages; free tier 1 MB per image, "
                   "500 requests a day")
    licence = "OCR.space terms"

    def read_image(self, image):
        import urllib.parse

        img = image.convert("RGB")
        quality, side = 85, 2400
        while True:  # stay under the free tier's 1 MB limit
            small = img.copy()
            small.thumbnail((side, side))
            buf = io.BytesIO()
            small.save(buf, format="JPEG", quality=quality)
            if buf.tell() < 990_000 or side < 800:
                break
            side, quality = int(side * 0.8), max(60, quality - 5)
        scale = img.width / small.width
        # Engine 2 detects the language itself ("auto"); its docs mark per-language codes as deprecated.
        form = {"base64Image": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode(),
                "language": "auto", "isOverlayRequired": "true", "OCREngine": "2"}
        req = urllib.request.Request("https://api.ocr.space/parse/image", urllib.parse.urlencode(form).encode(),
                                     {"apikey": self.key, "Content-Type": "application/x-www-form-urlencoded"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                out = json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise HibrError(f"ocr-space rejected the API key ({e.code}). Check it with `hibr key set ocr-space`.") from e
            raise HibrError(f"ocr-space error {e.code}: {e.read().decode('utf-8', 'replace')[:300]}") from e
        except urllib.error.URLError as e:
            raise HibrError(f"Could not reach ocr-space: {e.reason}") from e
        self.last_raw = out
        if out.get("IsErroredOnProcessing"):
            msg = out.get("ErrorMessage")
            raise HibrError(f"ocr-space: {' '.join(msg) if isinstance(msg, list) else msg}")
        return ocrspace_lines(out, scale)


def ocrspace_lines(out: dict, scale: float = 1.0) -> list[Line]:
    lines = []
    for result in out.get("ParsedResults") or []:
        overlay = (result.get("TextOverlay") or {}).get("Lines") or []
        if not overlay:
            lines += [Line(t.strip()) for t in (result.get("ParsedText") or "").splitlines() if t.strip()]
            continue
        for ln in overlay:
            words = ln.get("Words") or []
            text = " ".join(w.get("WordText", "") for w in words).strip() or ln.get("LineText", "").strip()
            if not text:
                continue
            bbox = None
            if words:
                x0 = min(w["Left"] for w in words)
                y0 = min(w["Top"] for w in words)
                x1 = max(w["Left"] + w["Width"] for w in words)
                y1 = max(w["Top"] + w["Height"] for w in words)
                bbox = tuple(int(round(v * scale)) for v in (x0, y0, x1, y1))
            lines.append(Line(text, bbox))
    return lines


# Default prompts of the cloud chat engines (editable, see hibr.prompts). They ask for JSON lines with boxes, and an
# edited prompt gets that format added (not for your own server: a small OCR model may need its own short prompt). An
# answer in another format is still read, as plain lines without boxes.
Gemini.answer_format = LINES_FORMAT
MistralOCR.answer_format = OpenAICompatible.answer_format = LINES_FORMAT + _IN_OBJECT
Server.answer_format = None
Claude.answer_format = CLAUDE_FORMAT
Gemini.prompt = GEMINI_PROMPT
MistralOCR.prompt = JSON_OBJECT_PROMPT  # used by the chat variants (mistral:<chat-model>); the OCR model has none
OpenAICompatible.prompt = JSON_OBJECT_PROMPT
Claude.prompt = CLAUDE_PROMPT
