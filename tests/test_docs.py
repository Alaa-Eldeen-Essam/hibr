"""The examples in docs/pipeline.md give what the guide says, and the files it links to exist."""

import doctest
import re
from pathlib import Path

import pytest

DOCS = Path(__file__).parent.parent / "docs"


def test_the_pipeline_guide_runs_as_written():
    pytest.importorskip("reportlab")
    text = (DOCS / "pipeline.md").read_text(encoding="utf-8")
    code = "\n".join(re.findall(r"```python\n(.*?)```", text, re.S))
    test = doctest.DocTestParser().get_doctest(code, {}, "pipeline.md", "docs/pipeline.md", 0)
    out: list[str] = []
    result = doctest.DocTestRunner(verbose=False).run(test, out=out.append)
    assert result.attempted > 20 and result.failed == 0, "".join(out)


def test_the_pipeline_guide_links_to_real_files():
    text = (DOCS / "pipeline.md").read_text(encoding="utf-8")
    links = re.findall(r"\]\((\.\./[^)#]+)\)", text)
    assert len(links) > 8 and [l for l in links if not (DOCS / l).resolve().exists()] == []
