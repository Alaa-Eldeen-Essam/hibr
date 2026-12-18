"""Put a private Python with Hibr into the desktop app, so the installer needs nothing else on the computer.

Downloads a relocatable CPython (python-build-standalone, by Astral; MPL-2.0) for one target, checks its SHA-256
against the release's own checksum list, unpacks it to desktop/src-tauri/python/, and installs Hibr's wheel with the
`server` and `pdf` extras into it. No OCR engines: the app installs those on request.

    python scripts/bundle_python.py --target x86_64-pc-windows-msvc --wheel dist/hibr-0.3.0-py3-none-any.whl

Targets: x86_64-pc-windows-msvc, aarch64-apple-darwin, x86_64-apple-darwin, x86_64-unknown-linux-gnu.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

PYTHON = "3.12"
RELEASE = "20261215"  # python-build-standalone release; bump deliberately and rebuild
API = "https://api.github.com/repos/astral-sh/python-build-standalone/releases/tags/" + RELEASE
OUT = Path(__file__).resolve().parents[1] / "desktop" / "src-tauri" / "python"


def fetch(url: str) -> bytes:
    import os

    headers = {"User-Agent": "hibr-build"}
    if os.environ.get("GITHUB_TOKEN") and url.startswith("https://api.github.com/"):  # CI: no 60-an-hour limit
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", required=True)
    ap.add_argument("--wheel", required=True, help="Hibr wheel to install (build it first: python -m build)")
    args = ap.parse_args()

    release = json.loads(fetch(API))
    suffix = f"-{args.target}-install_only_stripped.tar.gz"
    asset = next((a for a in release["assets"]
                  if a["name"].startswith(f"cpython-{PYTHON}.") and a["name"].endswith(suffix)), None)
    if asset is None:
        print(f"No CPython {PYTHON} build for {args.target} in release {RELEASE}")
        return 1
    sums = next(a for a in release["assets"] if a["name"] == "SHA256SUMS")
    expected = next(line.split()[0] for line in fetch(sums["browser_download_url"]).decode().splitlines()
                    if line.strip().endswith(asset["name"]))
    print(f"{asset['name']} ({asset['size'] / 1e6:.0f} MB)")
    data = fetch(asset["browser_download_url"])
    if hashlib.sha256(data).hexdigest() != expected:
        print("SHA-256 does not match the release's SHA256SUMS: not using it")
        return 1

    shutil.rmtree(OUT, ignore_errors=True)
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / asset["name"]
        archive.write_bytes(data)
        with tarfile.open(archive) as tar:
            tar.extractall(tmp, filter="data")  # the archive holds one folder: python/
        shutil.move(str(Path(tmp) / "python"), OUT)

    py = OUT / ("python.exe" if args.target.endswith("windows-msvc") else "bin/python3")
    wheel = Path(args.wheel).resolve()
    subprocess.run([str(py), "-m", "pip", "install", "--no-cache-dir", "--disable-pip-version-check",
                    "--no-warn-script-location", f"{wheel}[server,pdf]"], check=True)
    for cache in OUT.rglob("__pycache__"):  # rebuilt on first run; keeps the installer smaller
        shutil.rmtree(cache, ignore_errors=True)
    subprocess.run([str(py), "-c", "import hibr, fastapi, uvicorn, reportlab; print('hibr', hibr.__version__, 'ok')"],
                   check=True)
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"Bundled Python with Hibr: {OUT} ({size / 1e6:.0f} MB on disk)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
