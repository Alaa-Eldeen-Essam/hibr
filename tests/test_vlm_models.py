"""The document OCR models run by llama.cpp: catalog entries, prompts from their cards, and parsing their answers."""
import contextlib

from hibr.engines import ENGINES
from hibr.engines.vlm import GGUF_OCR, parse_vlm_answer
from hibr.registry.catalog import CATALOG, GGUF, resolve
from hibr.support import CARD_INFO


def test_every_model_is_an_engine_with_a_catalog_card():
    names = {n for n, _, _ in CATALOG}
    for cls in GGUF_OCR:
        assert ENGINES[cls.name] is cls and cls.name in GGUF and cls.name in names and cls.name in CARD_INFO
        assert cls.licence and cls.description and not cls.cloud
        pkg = resolve(cls.name)
        assert pkg.spec.repo.split("/")[0] in ("ggml-org", "openbmb", "typhoon-ai")  # official sources only


def test_markdown_answer_keeps_tables_and_headings():
    lines = parse_vlm_answer("# Invoice\n\nNo. 2025-117\n\n| Item | Qty |\n|---|---|\n| Paper | 12 |\n")
    assert [(l.text.splitlines()[0], l.label) for l in lines] == [("Invoice", "Title"), ("No. 2025-117", None),
                                                                 ("| Item | Qty |", "Table")]


def test_html_table_and_special_tokens_are_cleaned():
    lines = parse_vlm_answer("<|im_start|>Total<table><tr><td>A</td><td>1</td></tr></table><|im_end|>")
    assert lines[0].text == "Total" and lines[1].label == "Table" and "| A | 1 |" in lines[1].text


def test_layout_json_answer_keeps_categories_and_survives_truncation():
    raw = ('```json\n[{"bbox": [1, 2, 3, 4], "category": "title", "text": "Annual Report"},\n'
           ' {"bbox": [1, 2, 3, 4], "category": "figure", "text": ""},\n'
           ' {"bbox": [1, 2, 3, 4], "category": "text", "text": "The company grew"},\n {"bbox": [1, 2')
    lines = parse_vlm_answer(raw, "layout-json")
    assert [(l.text, l.label) for l in lines] == [("Annual Report", "Title"), ("The company grew", None)]


def test_first_scan_recommends_llama_cpp_with_the_model():
    from hibr.recommend import models_for

    assert models_for("glm-ocr", ["en"]) == ["llama.cpp", "glm-ocr"]


def test_hf_package_picks_files_and_saves_only_after_install(tmp_path, monkeypatch):
    import hibr.registry.catalog as cat

    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    info = {"cardData": {"license": "apache-2.0"}, "siblings": [
        {"rfilename": "M.F16.gguf", "size": 3000}, {"rfilename": "M.Q4_K_M.gguf", "size": 1000,
                                                    "lfs": {"sha256": "ab" * 32, "size": 1000}},
        {"rfilename": "M.mmproj-bf16.gguf", "size": 200}, {"rfilename": "README.md", "size": 1}]}
    monkeypatch.setattr(cat, "http_json", lambda url: info)
    pkg = cat.resolve("hf:Some-Org/Some-OCR-GGUF")  # case kept: Hugging Face ids are case-sensitive
    specs = pkg.specs()
    assert [s.dest.name for s in specs] == ["M.Q4_K_M.gguf", "M.mmproj-bf16.gguf"]
    assert specs[0].url == "https://huggingface.co/Some-Org/Some-OCR-GGUF/resolve/main/M.Q4_K_M.gguf"
    assert pkg.licence == "apache-2.0" and not (pkg.dir / "hibr.json").exists()  # a plan leaves nothing behind
    for s in specs:
        s.dest.parent.mkdir(parents=True, exist_ok=True)
        s.dest.write_bytes(b"x" * s.size)
    pkg.post_install()
    again = cat.resolve("hf:Some-Org/Some-OCR-GGUF")  # offline: the saved choice is enough
    assert again.installed() and again.spec.model_file == "M.Q4_K_M.gguf"
    assert [p.name for p in cat.HFGGUFPackage.installed_ones()] == ["hf:Some-Org/Some-OCR-GGUF"]


def test_hf_repo_without_vision_file_is_refused(tmp_path, monkeypatch):
    import pytest

    import hibr.registry.catalog as cat
    from hibr.errors import HibrError

    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    monkeypatch.setattr(cat, "http_json", lambda url: {"siblings": [{"rfilename": "llm.Q4_K_M.gguf", "size": 1}]})
    with pytest.raises(HibrError, match="not a vision model"):
        cat.resolve("hf:org/text-only-GGUF").specs()


def test_prompts_follow_the_llama_cpp_pull_requests():
    from hibr.engines.vlm import DeepSeekOCR, DotsOCR, QianfanOCR

    assert (DeepSeekOCR.prompt, DeepSeekOCR.text_first) == ("OCR markdown", True)   # llama.cpp#17400
    assert (DotsOCR.prompt, DotsOCR.text_first) == ("OCR", True)                    # llama.cpp#17575
    assert QianfanOCR.prompt == "Parse this document to Markdown."                   # llama.cpp#20847


def test_nuqta_drops_its_image_placeholder(monkeypatch):
    from hibr.engines import vlm

    class Server:
        def chat(self, image, prompt):
            return "<img>image here</img> جمهورية مصر العربية  بطاقة\nالهرم - الجيزة\n<IMG>"
    monkeypatch.setattr(vlm, "using", lambda package: contextlib.nullcontext(Server()))
    eng = vlm.Nuqta.__new__(vlm.Nuqta)
    eng.package = None
    assert [l.text for l in eng.read_image(None)] == ["جمهورية مصر العربية بطاقة", "الهرم - الجيزة"]
