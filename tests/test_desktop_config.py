"""The desktop app's Tauri permissions: links must be allowed to open in the browser, local files must not."""
import json
from pathlib import Path

CAPS = Path(__file__).parents[1] / "desktop" / "src-tauri" / "capabilities" / "default.json"


def test_links_can_open_in_the_browser():
    perms = json.loads(CAPS.read_text(encoding="utf-8"))["permissions"]
    # allow-open-url alone has no URL scope: every link is refused ("Not allowed to open url").
    assert "opener:allow-open-url" in perms and "opener:allow-default-urls" in perms
    assert "opener:allow-open-path" not in perms
