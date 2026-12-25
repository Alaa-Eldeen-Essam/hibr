import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_site_is_built_from_the_readme(tmp_path):
    spec = importlib.util.spec_from_file_location("build_site", ROOT / "scripts/build_site.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.build(tmp_path)
    index = (tmp_path / "index.html").read_text(encoding="utf-8")
    faq = [json.loads(m) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', index, re.S)][-1]
    assert faq["@type"] == "FAQPage" and len(faq["mainEntity"]) >= 5
    assert all(f"<h3>{q['name']}</h3>" in index for q in faq["mainEntity"])
    engines = (tmp_path / "ocr-engines.html").read_text(encoding="utf-8")
    assert "<code>tesseract</code>" in engines and "<code>gemini</code>" in engines and "**" not in engines
    assert "](" not in engines and "llms-full.txt" in (tmp_path / "llms.txt").read_text(encoding="utf-8")
    compare = (tmp_path / "compare-ocr-engines.html").read_text(encoding="utf-8")
    assert "<td>English forms</td><td><code>minicpm-ocr</code>" in compare and "gemini</code> (" not in compare
    mcp = (tmp_path / "ocr-mcp-server.html").read_text(encoding="utf-8")
    assert all(f"<code>{t}</code>" in mcp for t in ("read_document", "find_text", "extract_fields", "list_engines"))
    sitemap = (tmp_path / "sitemap.xml").read_text(encoding="utf-8")
    for name in ("ocr-engines", "compare-ocr-engines", "ocr-mcp-server"):
        page = (tmp_path / f"{name}.html").read_text(encoding="utf-8")
        assert f"{name}.html</loc>" in sitemap and page.count("<h1") == 1 and "**" not in page and "](" not in page


def test_registry_listing_matches_the_package():
    listing = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    version = re.search(r'^version = "(.+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)[1]
    assert listing["version"] == listing["packages"][0]["version"] == version
    assert f"<!-- mcp-name: {listing['name']} -->" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert len(listing["description"]) <= 100
