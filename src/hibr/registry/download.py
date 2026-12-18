"""Fetch one file: reuse a local copy if one exists, else download with resume, then verify."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

try:
    from importlib.metadata import version as _version

    _VERSION = _version("hibr")
except Exception:  # running from a source tree without an install
    _VERSION = "dev"
USER_AGENT = f"hibr/{_VERSION} (+https://github.com/Alaa-Eldeen-Essam/hibr)"
CHUNK = 1 << 20


@dataclass
class FileSpec:
    dest: Path
    url: str
    size: int | None = None
    sha256: str | None = None
    md5: str | None = None  # checked on the extracted file when `unzip_member` is set
    sha256_prefix: str | None = None  # docTR names files <name>-<first 8 of sha256>.pt
    unzip_member: str | None = None  # the URL is a zip; keep only this member as `dest`
    local_sources: list[Path] = field(default_factory=list)  # existing copies to reuse instead of downloading

    def exists(self) -> bool:
        return self.dest.exists() and (self.size is None or self.unzip_member or self.dest.stat().st_size == self.size)

    def local_source(self) -> Path | None:
        for src in self.local_sources:
            if src.exists() and src.is_file() and (self.size is None or self.unzip_member or src.stat().st_size == self.size):
                return src
        return None


def http_json(url: str):
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):  # optional: lifts GitHub's 60 requests/hour limit
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def head_size(url: str) -> int | None:
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            n = r.headers.get("Content-Length")
            return int(n) if n else None
    except Exception:
        return None


def fetch(spec: FileSpec, progress: Callable[[int, int | None], None] | None = None) -> str:
    """Make spec.dest exist and verified. Returns 'present', 'linked', 'copied' or 'downloaded'."""
    if spec.exists():
        return "present"
    spec.dest.parent.mkdir(parents=True, exist_ok=True)
    src = spec.local_source()
    if src is not None:
        how = _link_or_copy(src, spec.dest)
        _verify(spec, spec.dest)
        return how

    part = spec.dest.with_name(spec.dest.name + ".part")
    done = part.stat().st_size if part.exists() else 0
    headers = {"User-Agent": USER_AGENT}
    if done:
        headers["Range"] = f"bytes={done}-"
    req = urllib.request.Request(spec.url, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:
        if done and r.status != 206:  # server ignored Range: start over
            done = 0
        total = spec.size or (int(r.headers["Content-Length"]) + done if r.headers.get("Content-Length") else None)
        with open(part, "ab" if done else "wb") as f:
            while chunk := r.read(CHUNK):
                f.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)

    if spec.unzip_member:
        import zipfile

        with zipfile.ZipFile(part) as z, z.open(spec.unzip_member) as src_f, open(spec.dest, "wb") as out:
            shutil.copyfileobj(src_f, out, CHUNK)
        part.unlink()
    else:
        if spec.size is not None and part.stat().st_size != spec.size:
            raise IOError(f"{spec.dest.name}: got {part.stat().st_size} bytes, expected {spec.size}")
        os.replace(part, spec.dest)
    _verify(spec, spec.dest)
    return "downloaded"


def _link_or_copy(src: Path, dest: Path) -> str:
    try:
        os.link(src, dest)  # same drive: no extra space
        return "linked"
    except OSError:
        shutil.copy2(src, dest)
        return "copied"


def _verify(spec: FileSpec, path: Path):
    if not (spec.sha256 or spec.md5 or spec.sha256_prefix):
        return
    h_sha, h_md5 = hashlib.sha256(), hashlib.md5()
    with open(path, "rb") as f:
        while chunk := f.read(CHUNK):
            h_sha.update(chunk)
            h_md5.update(chunk)
    bad = ((spec.sha256 and h_sha.hexdigest() != spec.sha256)
           or (spec.md5 and h_md5.hexdigest() != spec.md5)
           or (spec.sha256_prefix and not h_sha.hexdigest().startswith(spec.sha256_prefix)))
    if bad:
        path.unlink()
        raise IOError(f"{path.name}: checksum mismatch, file removed")
