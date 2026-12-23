"""Hibr's local REST API (`hibr serve`). One stable API in front of every engine.

    GET    /api/version                     version and model folder
    GET    /api/engines                     engines and whether their Python package is installed
    GET    /api/catalog                     what can be pulled
    GET    /api/models                      installed models
    GET    /api/pull/plan?name=nuqta        files, sizes and sources, without downloading
    POST   /api/pull       {"name": ...}    download; streams NDJSON progress lines
    DELETE /api/models/{name}               delete a model
    POST   /api/ocr        multipart        OCR one image/PDF -> JSON (text, markdown, lines) or searchable PDF
    POST   /api/compare    multipart        several engines on the same file

Engines stay loaded between requests (the llama.cpp server too), so only the first call per engine is slow.
Interactive docs: http://127.0.0.1:8765/docs
"""
from __future__ import annotations

import os
import json
import queue
import threading
import time
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from . import __version__, config
from .errors import EngineNotInstalled, HibrError, ModelNotInstalled, NoEngine, UnsupportedLanguage
from .inputs import change_pages, open_pages, parse_pages
from .result import Line, Page, Result
from .ocr import OCR, list_engines

DEFAULT_HOST, DEFAULT_PORT = "127.0.0.1", 8765
MAX_UPLOAD = 200 * 1024 * 1024

app = FastAPI(title="Hibr", version=__version__,
              description="Pull, run and compare OCR models locally, in every language.")
# The desktop app (Tauri) and local web pages call the API from the browser.
app.add_middleware(CORSMiddleware, allow_origin_regex=r"^(tauri://localhost|https?://(tauri\.)?localhost(:\d+)?"
                   r"|https?://127\.0\.0\.1(:\d+)?)$", allow_methods=["*"], allow_headers=["*"])

# ---------------------------------------------------------------- engine pool

_pool: dict[tuple, tuple[OCR, threading.Lock]] = {}
_pool_lock = threading.Lock()
MAX_LOADED = 8  # engines kept loaded; the one used longest ago goes first


def _engine(name: str, langs: str, device: str) -> tuple[OCR, threading.Lock]:
    """One loaded OCR per (engine, languages, device). Engines are not thread-safe: each has its own lock."""
    key = (name.strip(), langs.lower().replace(" ", ""), device)
    old = []
    with _pool_lock:
        if key in _pool:
            _pool[key] = _pool.pop(key)  # the last one is the one used last
        else:
            _pool[key] = (OCR(name, langs=langs, device=device), threading.Lock())
            for k in list(_pool)[:-MAX_LOADED]:  # every engine and language set keeps its models in memory
                if not _pool[k][1].locked():
                    old.append(_pool.pop(k)[0].engine)
        found = _pool[key]
    for engine in old:
        if hasattr(engine, "close"):  # it lives in its pack's worker, which may be busy: don't wait for it
            threading.Thread(target=engine.close, daemon=True).start()
    return found


def _forget(*names: str) -> None:
    """Build these engines again at their next use: their key, model or default changed."""
    with _pool_lock:
        for k in [k for k in _pool if k[0].split(":")[0].lower() in names]:
            del _pool[k]


def _prepare(reader: OCR, refine_numbers: bool = False, fix_digits: bool = True, layout: bool = False, raw: bool = False,
             prompt: Optional[str] = None, cache: bool = True) -> OCR:
    """Set every option for this request: a loaded reader still has those of the request before."""
    reader.refine_numbers, reader.fix_digits, reader.layout = refine_numbers, fix_digits, layout
    reader.keep_raw, reader._prompt, reader.cache = raw, prompt or None, cache
    return reader


def _attachment(name: str) -> dict:
    """The header that names a download; names in any script (RFC 6266), which plain headers can't hold."""
    from urllib.parse import quote

    plain = "".join(c if " " <= c < "\x7f" and c not in '"\\' else "_" for c in name)
    return {"Content-Disposition": f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(name, safe='')}"}


def _http_error(e: Exception) -> HTTPException:
    if isinstance(e, NoEngine):  # nothing reads these languages yet: the app asks GET /api/recommend what to get
        return HTTPException(424, {"message": str(e), "no_engine": True, "langs": e.langs})
    if isinstance(e, (ModelNotInstalled, EngineNotInstalled)):
        return HTTPException(424, str(e))  # a model or engine must be installed first
    if isinstance(e, UnsupportedLanguage):
        return HTTPException(422, str(e))
    if isinstance(e, (HibrError, FileNotFoundError)):
        return HTTPException(400, str(e))
    return HTTPException(500, f"{type(e).__name__}: {e}")


def _cleaned(images, clean: Optional[str]):
    if not clean:
        return images
    from .preprocess import get as pipeline

    return change_pages(images, pipeline(clean))


def _result_from_json(text: str) -> Result:
    """A result the app sends back (perhaps edited), as /api/ocr returned it."""
    try:
        r = json.loads(text)
        pages = [Page(index=int(p["index"]), width=int(p["width"]), height=int(p["height"]),
                      lines=[Line(text=str(l.get("text", "")), bbox=tuple(l["bbox"]) if l.get("bbox") else None,
                                  confidence=l.get("confidence"), label=l.get("label")) for l in p.get("lines", [])])
                 for p in r["pages"]]
        return Result(engine=str(r.get("engine", "")), languages=list(r.get("languages", [])), pages=pages)
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise HTTPException(422, f"result is not a Hibr result: {e}")


async def _upload_bytes(file: UploadFile) -> bytes:
    return _checked(await file.read())


def _upload_now(file: UploadFile) -> bytes:
    """The same, for the endpoints that run in a thread: the API answers other requests (the next page image) while
    a long document is read."""
    return _checked(file.file.read())


def _checked(data: bytes) -> bytes:
    if not data:
        raise HTTPException(400, "empty file")
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, f"file larger than {MAX_UPLOAD // 1024 // 1024} MB")
    return data


# ---------------------------------------------------------------- info


@app.get("/api/version")
def version():
    return {"version": __version__, "home": str(config.home())}


@app.get("/api/addons")
def get_addons():
    """Installed add-ons: their pages in the app, the ways to clean up a page, and named field lists."""
    from . import addons

    return addons.describe()


@app.get("/api/engines")
def engines():
    return list_engines()


@app.get("/api/setup")
def setup_options(langs: str = "en"):
    """For the first-launch setup: the GPU found, and every local engine for these languages, ranked, with what it
    downloads (sizes for the one-click ones; asks the model sources, so it needs the network)."""
    from . import config, languages
    from .recommend import download_sizes, options

    found = options(languages.normalize(langs))
    for o in found:
        if o["pip"] or o["system"]:
            o["downloads"] = [{"name": m, "bytes": None} for m in o["models"]]
            continue
        try:
            o["downloads"] = download_sizes(o["models"])
        except Exception:  # offline: the names are still useful
            o["downloads"] = [{"name": m, "bytes": None} for m in o["models"]]
    return {"gpu": config.gpu_info(), "options": found}


@app.get("/api/recommend")
def recommend_download(langs: str = "en"):
    """What to download so "auto" can read these languages: engine, why, models with sizes, and anything else it
    needs (a pip package, another program). Asks the model sources for sizes, so it needs the network."""
    from . import languages
    from .recommend import download_sizes, recommend

    rec = recommend(languages.normalize(langs))
    if rec is None:
        raise HTTPException(404, "No engine reads these languages")
    try:  # sizes need the engine's Python package for some models (paddle, easyocr): only when it is installed
        rec["downloads"] = download_sizes(rec["models"]) if not rec["pip"] else \
            [{"name": m, "bytes": None} for m in rec["models"]]
    except Exception as e:  # offline: still say what to get
        rec["downloads"], rec["error"] = [{"name": m, "bytes": None} for m in rec["models"]], str(e)
    return rec


class CloudModelBody(BaseModel):
    model: Optional[str] = None  # null or "" goes back to Hibr's default


@app.get("/api/cloud-models")
def get_cloud_models(provider: str):
    """The models a cloud provider offers (from its own model-list API, with your key) and the one Hibr uses:
    {provider, default, saved, model, models: [{id, name, vision}], error}."""
    from . import cloud_models

    if provider not in cloud_models.PROVIDERS:
        raise HTTPException(404, f"no model list for {provider}")
    return cloud_models.list_models(provider)


@app.put("/api/cloud-models")
def put_cloud_model(provider: str, body: CloudModelBody):
    """Use this model for the provider from now on (any name the provider accepts, listed or not)."""
    from . import cloud_models

    if provider not in cloud_models.PROVIDERS:
        raise HTTPException(404, f"no model list for {provider}")
    cloud_models.save(provider, body.model)
    _forget(provider)
    s = cloud_models.saved(provider)
    return {"provider": provider, "saved": s, "model": s or cloud_models.engine_class(provider).default_variant}


class PromptBody(BaseModel):
    prompt: Optional[str] = None  # null or "" goes back to the default


@app.get("/api/prompts")
def get_prompt(engine: str):
    """The prompt an engine reads with: {engine, default, saved (or null), prompt (the one in use)}.
    engine: a name from /api/engines, or hf:<org>/<repo>."""
    from . import prompts
    from .engines import ENGINES

    base, _, variant = engine.partition(":")
    cls = ENGINES.get(base.lower())
    if cls is None or not isinstance(cls.prompt, str):
        raise HTTPException(404, f"{engine} does not read with a prompt")
    name = prompts.key(base.lower(), variant or None)
    saved = prompts.saved(name)
    return {"engine": name, "default": cls.prompt, "saved": saved, "prompt": saved or cls.prompt}


@app.put("/api/prompts")
def put_prompt(engine: str, body: PromptBody):
    """Save your own prompt for an engine (JSON body, so browsers must ask first: see the CORS note above)."""
    from . import prompts

    get_prompt(engine)  # 404 for engines without a prompt
    base, _, variant = engine.partition(":")
    prompts.save(prompts.key(base.lower(), variant or None), body.prompt)
    return get_prompt(engine)


@app.get("/api/update")
def update_check(force: bool = False):
    """Is a newer Hibr release out? {enabled, current, latest, url, newer, checked}; asks GitHub at most once a day."""
    from . import updates

    return updates.check(force)


class UpdateSetting(BaseModel):
    enabled: bool


@app.put("/api/update")
def update_setting(body: UpdateSetting):
    """Turn the daily release check on or off (a JSON body, so browsers must ask first)."""
    from . import config, updates

    config.set_setting("update_check", None if body.enabled else False)
    return updates.check()


@app.get("/api/catalog")
def catalog():
    from .registry.catalog import CATALOG, resolve
    from .support import CARD_INFO, JOIN

    def licence(name):
        if "<" in name:
            return "Apache-2.0"
        try:
            return resolve(name).licence
        except Exception:
            return ""

    return [{"name": n, "description": d, "size": s, "licence": licence(n), "join": JOIN.get(n, ""),
             "pick": None, "note": "", **CARD_INFO.get(n, {})} for n, d, s in CATALOG]


@app.get("/api/models")
def models():
    from .registry.catalog import installed_packages

    return [{"name": p.name, "engine": p.engine, "size": p.disk_size(), "licence": p.licence}
            for p in installed_packages()]


# ---------------------------------------------------------------- pull / delete


class PullRequest(BaseModel):
    name: str


def _plan(name: str):
    from .registry.catalog import resolve

    pkg = resolve(name)
    specs = pkg.specs()
    return pkg, specs, [{"file": s.dest.name, "size": s.size, "installed": s.exists(),
                         "source": str(s.local_source()) if s.local_source() else s.url.split("?")[0]}
                        for s in specs]


@app.get("/api/pull/plan")
def pull_plan(name: str):
    """What `POST /api/pull` would download. Nothing is fetched."""
    try:
        pkg, specs, files = _plan(name)
    except ImportError as e:  # paddle and easyocr name their model files themselves: their pack comes first
        pack = _missing_pack(name.split(":")[0])
        if not pack:
            raise _http_error(e)
        return {"name": name, "description": f"Needs the {pack} engine pack first: it names this model's files",
                "licence": "", "installed": False, "download_bytes": 0, "files": [], "pack": pack, "pack_first": True}
    except Exception as e:
        raise _http_error(e)
    missing = [s for s in specs if not s.exists() and not s.local_source()]
    return {"name": pkg.name, "description": pkg.description, "licence": pkg.licence,
            "installed": pkg.installed(), "download_bytes": sum(s.size or 0 for s in missing), "files": files,
            "pack": _missing_pack(pkg.engine)}


def _missing_pack(engine: str | None) -> str | None:
    """The engine pack a model's engine still needs (the app installs it right after the model), or None."""
    from . import packs

    pack = (engine or "").split("-")[0]  # paddle-vl and paddle-v3 run on the paddle pack
    try:
        return pack if pack in packs.PACKS and not packs.is_installed(pack) else None
    except Exception:
        return None


@app.post("/api/pull")
def pull(req: PullRequest):
    """Download a model. Streams one JSON object per line: {status, file?, completed?, total?}."""
    from .registry.download import fetch

    try:
        pkg, specs, _ = _plan(req.name)
    except Exception as e:
        raise _http_error(e)

    events: queue.Queue = queue.Queue()

    def work():
        try:
            for s in specs:
                last = [0.0]

                def progress(done, total, name=s.dest.name):
                    if time.time() - last[0] > 0.25:  # at most 4 updates per second
                        last[0] = time.time()
                        events.put({"status": "downloading", "file": name, "completed": done, "total": total})

                how = fetch(s, progress)
                events.put({"status": how, "file": s.dest.name, "completed": s.size, "total": s.size})
            pkg.post_install()
            _forget("auto")  # the new model may be the better choice
            events.put({"status": "success", "name": pkg.name, "size": pkg.disk_size()})
        except Exception as e:
            events.put({"status": "error", "error": f"{type(e).__name__}: {e}"})
        events.put(None)

    threading.Thread(target=work, daemon=True).start()

    def stream():
        while (event := events.get()) is not None:
            yield json.dumps(event, ensure_ascii=False) + "\n"

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@app.get("/api/packs")
def packs_status():
    """Engine packs (the Python packages an engine needs): {bundled, packs: [{pack, what, installed}]}.
    bundled: Hibr runs from the desktop app's own Python, so the app can install packs itself."""
    from . import packs

    return {"bundled": packs.bundled(), "packs": packs.status()}


@app.get("/api/packs/plan")
def packs_plan(pack: str):
    """What installing a pack downloads (pip's own resolver): packages with sizes, total, and the pip command."""
    from . import packs

    if pack not in packs.PACKS:
        raise HTTPException(404, f"no pack {pack}")
    try:
        return packs.plan(pack)
    except Exception as e:
        raise _http_error(e)


class PackRequest(BaseModel):
    pack: str


@app.post("/api/packs/install")
def packs_install(req: PackRequest):
    """Install a pack into HIBR_HOME/env (desktop app only). Streams JSON lines: {status: "line", line} while pip
    runs, then {status: "success", restart: false} (the pack has its own environment; engines find it at once) or
    {status: "error", error}. A JSON body, so browsers must ask first (see the CORS note above)."""
    from . import packs

    if req.pack not in packs.PACKS:
        raise HTTPException(404, f"no pack {req.pack}")
    if not packs.bundled():
        raise HTTPException(409, f'Hibr was installed with pip: run {packs.plan(req.pack)["command"]} yourself')
    events: queue.Queue = queue.Queue()

    def work():
        try:
            for line in packs.install(req.pack):
                events.put({"status": "line", "line": line[:300]})
            _forget("auto", req.pack, f"{req.pack}-vl")
            events.put({"status": "success", "pack": req.pack, "restart": False})  # its own env: no restart
        except Exception as e:
            events.put({"status": "error", "error": f"{type(e).__name__}: {e}"})
        events.put(None)

    threading.Thread(target=work, daemon=True).start()

    def stream():
        while (event := events.get()) is not None:
            yield json.dumps(event, ensure_ascii=False) + "\n"

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@app.delete("/api/models/{name}")
def delete_model(name: str):
    from .registry.catalog import resolve

    try:
        pkg = resolve(name)
    except Exception as e:
        raise _http_error(e)
    if not pkg.installed():
        raise HTTPException(404, f"{pkg.name} is not installed")
    with _pool_lock:  # forget loaded engines that may hold the files open (also inside pack workers)
        _pool.clear()
    from . import isolation

    isolation.stop_workers()
    from .runtime.llama import stop_all

    stop_all()
    pkg.remove()
    return {"status": "removed", "name": pkg.name}


# ---------------------------------------------------------------- your own model server (engine "server")


class ServerUrl(BaseModel):
    url: Optional[str] = None  # empty or null: back to the default (Ollama)


@app.get("/api/server")
def get_model_server():
    """The OpenAI-compatible model server the `server` engine uses, whether it answers, and its models."""
    from .engines.cloud import server_models

    return server_models()


@app.put("/api/server")
def set_model_server(req: ServerUrl):
    from .engines.cloud import server_models

    url = (req.url or "").strip().rstrip("/")
    if url and not url.startswith(("http://", "https://")):
        raise HTTPException(422, "The address must start with http:// or https://, e.g. http://localhost:11434/v1")
    config.set_setting("server_url", url or None)
    return server_models()


class ServerPull(BaseModel):
    model: str


@app.get("/api/server/suggestions")
def server_suggestions():
    """OCR-capable vision models in the Ollama library, for the app's "Get a model" list."""
    from .engines.cloud import OLLAMA_SUGGESTIONS

    return OLLAMA_SUGGESTIONS


@app.post("/api/server/pull")
def server_pull(req: ServerPull):
    """Pull a model into the user's Ollama. Streams one JSON object per line: {status, completed?, total?}."""
    from .engines.cloud import pull_server_model

    events = pull_server_model(req.model)
    try:
        first = next(events)  # fail as a plain HTTP error (no Ollama, bad name) before streaming starts
    except StopIteration:
        first = {"status": "success"}
    except Exception as e:
        raise _http_error(e)

    def stream():
        try:
            yield json.dumps(first) + "\n"
            for event in events:
                yield json.dumps(event) + "\n"
        except Exception as e:
            yield json.dumps({"status": "error", "error": str(e)}) + "\n"
        finally:
            events.close()  # the app cancelled: stop reading from Ollama

    return StreamingResponse(stream(), media_type="application/x-ndjson")


# ---------------------------------------------------------------- usage and the cloud limit


class Limit(BaseModel):
    usd: Optional[float] = None  # null: no limit


class Price(BaseModel):
    name: str  # provider:model
    input: Optional[float] = None  # USD per million tokens
    output: Optional[float] = None
    page: Optional[float] = None  # USD per page; all null: back to the price Hibr knows


@app.get("/api/usage")
def get_usage(month: Optional[str] = None, start: Optional[str] = None, end: Optional[str] = None):
    """Pages, cache hits, tokens and estimated cloud cost per engine for a month (2026-12) or from start to end
    (2026-12-22 or 2026-12-22T14:30, local time, both included), and the monthly limit."""
    from . import usage

    try:
        return usage.summary(month, start, end)
    except HibrError as e:
        raise _http_error(e)


@app.put("/api/usage/limit")
def put_limit(req: Limit):
    """Set the monthly cloud limit in USD: cloud reads stop once the estimate reaches it."""
    from . import usage

    try:
        usage.set_limit(req.usd)
    except HibrError as e:
        raise _http_error(e)
    return usage.summary()


@app.put("/api/usage/price")
def put_price(req: Price):
    """Your own price for a cloud model. Counts already made keep the cost they had."""
    from . import usage

    try:
        usage.set_price(req.name, req.input, req.output, req.page)
    except HibrError as e:
        raise _http_error(e)
    return {"name": req.name, "price": usage.price(*req.name.split(":", 1))}


@app.delete("/api/usage")
def clear_usage():
    """Delete every count."""
    from . import usage

    return {"months": usage.clear()}


# ---------------------------------------------------------------- watch folder


class WatchRequest(BaseModel):
    folder: str
    out: Optional[str] = None  # default: <folder>/hibr-out
    engine: str = "auto"
    langs: str = "en"
    format: str = "md"
    clean: Optional[str] = None


_watch: dict = {"job": None, "thread": None, "info": None, "files": []}
_watch_lock = threading.Lock()


def _this_computer(request: Request) -> None:
    """Folders are read and written by path, so only programs on this computer may ask (also with --host 0.0.0.0)."""
    if request.client and request.client.host not in ("127.0.0.1", "::1", "testclient"):
        raise HTTPException(403, "The watch folder can only be used on the computer Hibr runs on")


def _watch_state() -> dict:
    running = bool(_watch["thread"] and _watch["thread"].is_alive() and not _watch["job"].stop.is_set())
    return {"running": running, **(_watch["info"] or {}), "files": _watch["files"][-50:][::-1]}


@app.get("/api/watch")
def get_watch(request: Request):
    """The watched folder, if any, and the last files read (newest first)."""
    _this_computer(request)
    return _watch_state()


@app.post("/api/watch")
def start_watch(req: WatchRequest, request: Request):
    """Watch one folder: every image or PDF that arrives is read and its result saved. Runs until DELETE /api/watch or
    until Hibr stops. Starting again replaces the folder watched before."""
    from pathlib import Path

    from .batch import OUT_SUFFIX, Watch, target_for

    _this_computer(request)
    folder = Path(req.folder).expanduser()
    if not folder.is_dir():
        raise HTTPException(422, f"No folder at {folder}")
    if req.format not in OUT_SUFFIX:
        raise HTTPException(422, f"format must be one of {', '.join(OUT_SUFFIX)}")
    out = Path(req.out).expanduser() if req.out else folder / "hibr-out"
    if out == folder:
        raise HTTPException(422, "Save the results in another folder than the one watched")
    try:
        _cleaned([], req.clean)
        name = _engine(req.engine, req.langs, "auto")[0].name  # a missing engine or model fails here, not per file
    except Exception as e:
        raise _http_error(e)
    files: list[dict] = []

    def read(f):
        images = _cleaned(open_pages(f), req.clean)
        reader, lock = _engine(req.engine, req.langs, "auto")
        with lock:
            return _prepare(reader).read_images(images), images

    def on(f, error):
        files.append({"name": str(f.relative_to(folder)), "error": error, "time": time.time(),
                      "saved": None if error else str(target_for(f, folder, out, req.format))})
        del files[:-500]

    with _watch_lock:
        if _watch["job"]:
            _watch["job"].stop.set()
        job = Watch(folder, out, read, req.format, on=on)
        thread = threading.Thread(target=job.run, daemon=True)
        _watch.update(job=job, thread=thread, files=files, info={
            "folder": str(folder), "out": str(out), "engine": name, "langs": req.langs, "format": req.format})
        thread.start()
        return _watch_state()


@app.delete("/api/watch")
def stop_watch(request: Request):
    """Stop watching. The file being read is finished first."""
    _this_computer(request)
    with _watch_lock:
        if _watch["job"]:
            _watch["job"].stop.set()
        return _watch_state()


# ---------------------------------------------------------------- result cache


@app.get("/api/cache")
def cache_stats():
    """How many pages are cached and how much space they use."""
    from . import cache

    return cache.stats()


@app.delete("/api/cache")
def cache_clear():
    """Delete every cached result."""
    from . import cache

    return {"removed": cache.clear()}


# ---------------------------------------------------------------- corrected lines, as training data


class KeepCorrections(BaseModel):
    enabled: bool


@app.get("/api/corrections")
def get_corrections():
    """Are corrected lines kept, how many there are, and where: {enabled, count, folder}."""
    from . import corrections

    return corrections.status()


@app.put("/api/corrections")
def put_corrections(req: KeepCorrections):
    """Start or stop keeping corrected lines. What is there stays."""
    from . import corrections

    corrections.enable(req.enabled)
    return corrections.status()


@app.post("/api/corrections")
def add_correction(file: UploadFile = File(...), page: int = Form(1), box: str = Form(...), text: str = Form(...), was: str = Form(""),
                   engine: str = Form(""), langs: str = Form(""), clean: Optional[str] = Form(None)):
    """Keep one corrected line as a picture and its right text, when this is switched on. box: "x1,y1,x2,y2" in page
    pixels, as in the result; clean: the clean-up the page was read with."""
    from . import corrections

    if not corrections.enabled():
        raise HTTPException(409, "Keeping corrections is off. Switch it on in Settings or with `hibr corrections on`")
    try:
        corners = [float(v) for v in box.split(",")]
        if len(corners) != 4:
            raise ValueError
    except ValueError:
        raise HTTPException(422, "box needs x1,y1,x2,y2")
    try:
        image = _cleaned(open_pages(_upload_now(file), [page - 1]), clean)[0]
        kept = corrections.save(image, corners, text, was, engine, [x for x in langs.split(",") if x])
    except Exception as e:
        raise _http_error(e)
    return {"kept": bool(kept), **corrections.status()}


@app.get("/api/corrections/export")
def export_corrections():
    """Every kept line as a zip: images, metadata.jsonl (Hugging Face imagefolder) and rec_gt.txt (PaddleOCR)."""
    from . import corrections

    try:
        return Response(corrections.export(), media_type="application/zip", headers=_attachment("hibr-corrections.zip"))
    except HibrError as e:
        raise _http_error(e)


@app.delete("/api/corrections")
def clear_corrections():
    """Delete every kept line."""
    from . import corrections

    return {"removed": corrections.clear()}


# ---------------------------------------------------------------- cloud keys


class KeyRequest(BaseModel):
    key: str


@app.get("/api/keys")
def get_keys():
    """Which cloud keys are set. Keys are only ever returned masked."""
    from . import keys

    return keys.status()


@app.put("/api/keys/{provider}")
def put_key(provider: str, req: KeyRequest):
    from . import keys

    if provider not in keys.PROVIDERS:
        raise HTTPException(404, f"unknown provider {provider}")
    if not req.key.strip():
        raise HTTPException(422, "empty key")
    keys.set_key(provider, req.key)
    _forget(provider)  # an engine keeps the key it was made with
    return {"provider": provider, "masked": keys.mask(req.key.strip())}


@app.delete("/api/keys/{provider}")
def delete_key(provider: str):
    from . import keys

    removed = keys.remove(provider)
    _forget(provider)  # an engine already loaded would go on using the deleted key
    return {"removed": removed}


# ---------------------------------------------------------------- OCR


FORMATS = ("json", "text", "md", "pdf", "hocr", "alto", "page")


@app.post("/api/ocr")
def ocr(file: UploadFile = File(...),
        engine: str = Form("auto"),
        langs: str = Form("en"),
        format: str = Form("json"),
        pages: Optional[str] = Form(None),
        refine_numbers: bool = Form(False),
        fix_digits: bool = Form(True),
        layout: bool = Form(False),
        device: str = Form("auto"),
        raw: bool = Form(False),
        region: Optional[str] = Form(None),
        prompt: Optional[str] = Form(None),
        cache: bool = Form(True),
        clean: Optional[str] = Form(None)):
    """OCR an image or PDF. format: json (text + markdown + lines with boxes) | text | md | pdf (searchable).
    raw: also return each provider's own response in pages[].raw (cloud and server engines).
    region: "x1,y1,x2,y2" in page pixels (as in the boxes) to re-read one area of one page (pages=N).
    prompt: for engines that read with a prompt, use this one for this request (else the saved one, else the
    default; see /api/prompts).
    cache: false reads again even when this page was read before with the same engine and settings.
    clean: clean each page up first ("basic": straighten and contrast); boxes are then in the cleaned page."""
    if format not in FORMATS:  # before the reading, which may take minutes
        raise HTTPException(422, f"format must be one of {', '.join(FORMATS)}")
    data = _upload_now(file)
    try:
        images = open_pages(data, parse_pages(pages))
        if format == "page" and len(images) != 1:
            raise HTTPException(422, "PAGE XML holds one page: ask for one with pages=N")
        images = _cleaned(images, clean)  # here, so a searchable PDF and a region re-read use the pages the boxes are on
        reader, lock = _engine(engine, langs, device)
        with lock:
            _prepare(reader, refine_numbers, fix_digits, layout, raw, prompt, cache)
            if region:
                box = [float(v) for v in region.split(",")]
                if len(box) != 4 or len(images) != 1:
                    raise HTTPException(422, "region needs x1,y1,x2,y2 and exactly one page (pages=N)")
                page = reader.read_region(images[0], box)
                page.index = (parse_pages(pages) or [0])[0]
                result = Result(engine=reader.name, languages=reader.langs, pages=[page])
            else:
                result = reader.read_images(images)
        if format == "pdf":
            from .pdf import searchable_pdf

            stem = (file.filename or "document").rsplit(".", 1)[0]
            return Response(searchable_pdf(result, images), media_type="application/pdf",
                            headers=_attachment(f"{stem}.ocr.pdf"))
    except HTTPException:
        raise
    except Exception as e:
        raise _http_error(e)
    if format == "text":
        return Response(result.text, media_type="text/plain; charset=utf-8")
    if format == "md":
        return Response(result.to_markdown(), media_type="text/markdown; charset=utf-8")
    if format in ("hocr", "alto"):
        body = result.to_hocr() if format == "hocr" else result.to_alto()
        return Response(body, media_type="text/html; charset=utf-8" if format == "hocr" else "application/xml")
    if format == "page":
        return Response(result.to_page_xml(0, file.filename or "page.png"), media_type="application/xml")
    return {**result.to_dict(), "text": result.text, "markdown": result.to_markdown(), "seconds": result.seconds,
            "auto_reason": reader.auto_reason}


@app.post("/api/pdf")
def pdf_from_result(file: UploadFile = File(...), result: str = Form(...), clean: Optional[str] = Form(None)):
    """A searchable PDF from a result you already have (for example after editing lines in the app): the text
    layer is your text, the pages are the uploaded file. Nothing is read again.
    clean: the clean-up the result was read with, so the pages match its boxes."""
    data = _upload_now(file)
    res = _result_from_json(result)
    try:
        from .pdf import searchable_pdf

        body = searchable_pdf(res, _cleaned(open_pages(data, [p.index for p in res.pages]), clean))
    except Exception as e:
        raise _http_error(e)
    stem = (file.filename or "document").rsplit(".", 1)[0]
    return Response(body, media_type="application/pdf",
                    headers=_attachment(f"{stem}.ocr.pdf"))


def _field_names(text: str) -> list[str]:
    """A JSON list, or names separated by commas or new lines."""
    try:
        got = json.loads(text)
        if isinstance(got, list):
            return [str(n) for n in got]
    except ValueError:
        pass
    return text.replace("\n", ",").split(",")


@app.post("/api/fields")
async def fields(file: UploadFile = File(...), fields: str = Form(""), langs: str = Form("en"),
                 engine: str = Form("auto"), pages: Optional[str] = Form(None), clean: Optional[str] = Form(None),
                 result: Optional[str] = Form(None), cache: bool = Form(True), list: Optional[str] = Form(None)):
    """Named fields as JSON: {values: {name: value or null}, fields: {name: {value, page, box, found, problem}}}.
    fields: a JSON list, or names separated by commas. engine: auto (glm-ocr), hf:, server: or a cloud chat model.
    result: a result of this file you already have, to look the values up in (else the page is read by OCR once).
    list: a field list added by an installed package, on top of `fields`."""
    from starlette.concurrency import run_in_threadpool

    from .fields import extract, finisher, named_list

    data = await _upload_bytes(file)
    read = _result_from_json(result) if result else None
    try:
        names, check = _field_names(fields), None
        if list:
            more, check = named_list(list)
            names += more
        r = await run_in_threadpool(extract, data, names, langs, engine, parse_pages(pages), clean=clean, read=read,
                                    use_cache=cache, check=check, finish=finisher(list) if list else None)
    except Exception as e:
        raise _http_error(e)
    return r.to_dict()


@app.post("/api/fields/compare")
def fields_compare(file: UploadFile = File(...), fields: str = Form(""), engines: str = Form(...), langs: str = Form("en"),
                   pages: Optional[str] = Form(None), clean: Optional[str] = Form(None), cache: bool = Form(True)):
    """The same named fields from several engines, disagreements first: {engines, rows: [{name, verdict, values: {engine:
    {value, page, box, ...}}}], errors: {engine: why}}. verdict: number (digits differ), missing, text or same.
    Engines that only transcribe join with what they read where the value is printed."""
    from .compare import compare_fields

    data = _upload_now(file)

    def read(name: str) -> Result:
        reader, lock = _engine(name, langs, "auto")
        with lock:
            return _prepare(reader, cache=cache).read_images(_cleaned(open_pages(data, parse_pages(pages)), clean))

    try:
        return compare_fields(data, _field_names(fields), engines.split(","), langs, parse_pages(pages), clean=clean,
                              use_cache=cache, read=read).to_dict()
    except Exception as e:
        raise _http_error(e)


@app.post("/api/export")
def export_result(result: str = Form(...), format: str = Form(...), name: str = Form("page.png")):
    """A result you already have (edits included) as hocr, alto or page (PAGE XML). PAGE XML holds one page per
    file, so several pages come as a zip. name: the document's file name, written into PAGE XML."""
    import io
    import zipfile

    res = _result_from_json(result)
    if not res.pages:
        raise HTTPException(422, "the result has no pages")
    if format == "hocr":
        return Response(res.to_hocr(), media_type="text/html; charset=utf-8")
    if format == "alto":
        return Response(res.to_alto(), media_type="application/xml")
    if format != "page":
        raise HTTPException(422, "format must be hocr, alto or page")
    if len(res.pages) == 1:
        return Response(res.to_page_xml(0, name), media_type="application/xml")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for i, p in enumerate(res.pages):
            z.writestr(f"page_{p.index + 1:04d}.xml", res.to_page_xml(i, name))
    return Response(buf.getvalue(), media_type="application/zip")


@app.post("/api/preview")
def preview(file: UploadFile = File(...), max_pages: int = Form(20), width: int = Form(1200),
            clean: Optional[str] = Form(None), pages: Optional[str] = Form(None)):
    """Page images for display (PNG, base64). OCR boxes are in the pixel space of `ocr_width` x `ocr_height`.
    pages: which ones, e.g. "21-24" (default: the first `max_pages`). page_count is always the whole document's.
    clean: show the pages as that clean-up leaves them (the boxes of a read with `clean` are on those)."""
    import base64
    import io

    data = _upload_now(file)
    try:
        images = open_pages(data, parse_pages(pages))
        shown = _cleaned(images[:max_pages], clean)
    except Exception as e:
        raise _http_error(e)
    out = []
    for n, img in zip(shown.numbers, shown):
        small = img.copy()
        small.thumbnail((width, width * 4))
        buf = io.BytesIO()
        small.save(buf, format="PNG", optimize=True)
        out.append({"index": n, "width": small.width, "height": small.height, "ocr_width": img.width, "ocr_height": img.height,
                    "png": base64.b64encode(buf.getvalue()).decode()})
    return {"page_count": images.count, "pages": out}


@app.post("/api/compare")
def compare(file: UploadFile = File(...),
            engines: str = Form(..., description="Comma-separated, e.g. surya,nuqta,tesseract"),
            langs: str = Form("en"),
            pages: Optional[str] = Form("1"),
            device: str = Form("auto")):
    data = _upload_now(file)
    try:
        images = open_pages(data, parse_pages(pages))
    except Exception as e:
        raise _http_error(e)
    out = []
    for name in [n.strip() for n in engines.split(",") if n.strip()]:
        try:
            reader, lock = _engine(name, langs, device)
            with lock:
                result = _prepare(reader).read_images(images)
            out.append({"engine": name, "text": result.text, "seconds": result.seconds,
                        "pages": result.to_dict()["pages"]})
        except Exception as e:
            out.append({"engine": name, "error": str(e)})
    return out


def _alive(pid: int) -> bool:
    if os.name == "nt":
        import ctypes

        k32 = ctypes.windll.kernel32
        handle = k32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return False
        try:
            return k32.WaitForSingleObject(handle, 0) == 0x102  # WAIT_TIMEOUT: still running
        finally:
            k32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def exit_with(pid: int, every: float = 2.0) -> None:
    """Stop this API (and the llama.cpp servers it started) when process `pid` ends: the desktop app passes its own
    id, so a crashed or force-closed app does not leave the engine running and holding the port."""
    import threading
    import time

    def watch():
        while _alive(pid):
            time.sleep(every)
        from .runtime.llama import stop_all

        stop_all()
        os._exit(0)

    threading.Thread(target=watch, name="hibr-exit-with-parent", daemon=True).start()


def run(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT):
    import uvicorn

    from . import addons

    addons.register(app)
    if host in ("127.0.0.1", "localhost"):
        # A web page can point its own domain at 127.0.0.1 and would then pass for this computer. Its Host header is
        # still that domain, so only these names are answered. HIBR_ALLOWED_HOSTS adds more, e.g. behind a proxy.
        from starlette.middleware.trustedhost import TrustedHostMiddleware

        more = [h.strip() for h in os.environ.get("HIBR_ALLOWED_HOSTS", "").split(",") if h.strip()]
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "host.docker.internal", *more])
    uvicorn.run(app, host=host, port=port, log_level="info")
