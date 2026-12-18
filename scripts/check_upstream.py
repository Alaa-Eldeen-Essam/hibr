"""Check that every model Hibr offers can still be found and downloaded, without downloading it.

For each catalog name it asks Hibr for the files (as `hibr pull` would), then sends a HEAD request to each URL and
compares the size. Run weekly in CI (.github/workflows/upstream.yml), so a change upstream (a renamed release
asset, a moved model) is caught before users hit it.

    python scripts/check_upstream.py            # every name below
    python scripts/check_upstream.py nuqta      # just these
"""
from __future__ import annotations

import os
import platform
import sys
import tempfile
import urllib.request

# One example per package type and per download source; the per-language packs share their code paths.
NAMES = ["llama.cpp", "surya", "surya:2.5-f16", "nuqta", "nuqta:0.8b-q8", "nuqta:4b",
         "paddle:en", "paddle:ar", "paddle:zh", "paddle:hi", "paddle-v3:ar", "paddle-server", "paddle-fix",
         "paddle-layout", "paddle-vl", "easyocr:en", "easyocr:ar,en", "easyocr:zh", "tesseract:en", "tesseract:ar+fr",
         "doctr"]
OPTIONAL = {"paddle": "paddleocr", "paddle-v3": "paddleocr", "paddle-server": "paddleocr", "paddle-fix": "paddleocr",
            "paddle-layout": "paddleocr", "paddle-vl": "paddleocr", "easyocr": "easyocr"}


def head(url: str) -> tuple[int, int | None]:
    from hibr.registry.download import USER_AGENT

    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as r:
        n = r.headers.get("Content-Length")
        return r.status, int(n) if n else None


def main(names: list[str]) -> int:
    import importlib.util

    from hibr.registry.catalog import resolve

    os.environ["HIBR_HOME"] = tempfile.mkdtemp(prefix="hibr-upstream-")  # nothing installed, nothing reused
    failures = 0
    print(f"{platform.system()} {platform.machine()}")
    for name in names:
        module = OPTIONAL.get(name.split(":")[0])
        if module and importlib.util.find_spec(module) is None:
            print(f"skip  {name}: needs the {module} package to name its files")
            continue
        try:
            specs = resolve(name).specs()
            for s in specs:
                status, size = head(s.url)
                if s.size and size and abs(size - s.size) > 1024 and not s.unzip_member:
                    raise RuntimeError(f"{s.dest.name}: size {size} != expected {s.size}")
            print(f"ok    {name}: {len(specs)} file(s), {sum(s.size or 0 for s in specs) / 1e6:.1f} MB")
        except Exception as e:
            failures += 1
            print(f"FAIL  {name}: {type(e).__name__}: {e}")
    print(f"\n{failures} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or NAMES))
