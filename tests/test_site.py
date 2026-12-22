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
