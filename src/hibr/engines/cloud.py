"""Optional cloud engines with the user's own API key. They upload the page image to the provider.

Never chosen by "auto". Variants pick the provider's model: gemini:gemini-3-flash-preview, mistral:mistral-ocr-2512.
Mistral variants that are not OCR models (mistral:mistral-medium-latest, mistral:ministral-8b-latest) read the page
through the chat API with a vision model, like the Gemini engine.
"""
from __future__ import annotations

import base64
import io
import json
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


class CloudEngine(Engine):
    cloud: ClassVar[bool] = True
    provider: ClassVar[str]

    def check(self):
        self.key, _ = keys.get(self.provider)
        if not self.key:
            info = keys.PROVIDERS[self.provider]
            raise EngineNotInstalled(self.name, f"Add your {info['name']} API key: hibr key set {self.provider} "
                                                f"(get one at {info['url']})")


# ---------------------------------------------------------------- Mistral OCR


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
        body = {"model": self.variant, "include_image_base64": False,
                "document": {"type": "image_url", "image_url": f"data:image/png;base64,{_png_b64(image)}"}}
        out = post_json("https://api.mistral.ai/v1/ocr", body, {"Authorization": f"Bearer {self.key}"}, "mistral")
        pages = out.get("pages") or []
        return markdown_to_lines("\n\n".join(_inline_tables(p) for p in pages))

    def _chat(self, image):
        """Vision chat model (Mistral Medium, Small, Ministral): same prompt and JSON lines as Gemini."""
        body = {"model": self.variant, "temperature": 0, "response_format": {"type": "json_object"},
                "messages": [{"role": "user", "content": [
                    {"type": "text", "text": GEMINI_PROMPT + ' Wrap the array in a JSON object: {"lines": [...]}.'},
                    {"type": "image_url", "image_url": f"data:image/png;base64,{_png_b64(image)}"}]}]}
        out = post_json("https://api.mistral.ai/v1/chat/completions", body,
                        {"Authorization": f"Bearer {self.key}"}, "mistral")
        choices = out.get("choices") or []
        if not choices:
            raise HibrError("mistral returned no answer")
        content = choices[0].get("message", {}).get("content") or ""
        if isinstance(content, list):  # content chunks
            content = "".join(c.get("text", "") for c in content if isinstance(c, dict))
        return gemini_lines(content, image.width, image.height)


def _inline_tables(page: dict) -> str:
    """Put tables Mistral returns separately back where their [tbl-0.md](tbl-0.md) placeholder is."""
    md = page.get("markdown", "")
    for table in page.get("tables") or []:
        tid, content = table.get("id"), table.get("content", "")
        if tid:
            md = md.replace(f"[{tid}]({tid})", content)
    return md


# ---------------------------------------------------------------- Gemini

GEMINI_PROMPT = (
    "Transcribe every line of text in this document image exactly as written, in reading order "
    "(right to left for Arabic, Persian, Hebrew and Urdu). Do not translate or correct anything. "
    "Return a JSON array; one item per line with: \"text\" (the line), \"box_2d\" ([ymin, xmin, ymax, xmax] "
    "normalised to 0-1000) and \"label\" (one of Title, SectionHeader, Text, Table, PageHeader, PageFooter, Caption). "
    "For a table, return one item whose text is the whole table in Markdown (| a | b |) and label Table."
)


def gemini_lines(text: str, width: int, height: int) -> list[Line]:
    """Parse a JSON lines reply (a list, or {"lines": [...]}); fall back to plain lines if it is not JSON."""
    raw = text.strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
    try:
        items = json.loads(raw)
    except ValueError:
        return [Line(l.strip()) for l in text.splitlines() if l.strip()]
    if isinstance(items, dict):
        items = items.get("lines", [])
    lines = []
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict) or not str(it.get("text", "")).strip():
            continue
        box = it.get("box_2d")
        bbox = None
        if isinstance(box, list) and len(box) == 4 and all(isinstance(v, (int, float)) for v in box):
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

    def read_image(self, image):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.variant}:generateContent"
        body = {"contents": [{"role": "user", "parts": [
                    {"text": GEMINI_PROMPT},
                    {"inlineData": {"mimeType": "image/png", "data": _png_b64(image)}}]}],
                "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}
        out = post_json(url, body, {"x-goog-api-key": self.key}, "gemini")
        if not out.get("candidates"):
            reason = (out.get("promptFeedback") or {}).get("blockReason", "no answer")
            raise HibrError(f"gemini returned no text ({reason})")
        parts = out["candidates"][0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts)
        return gemini_lines(text, image.width, image.height)
