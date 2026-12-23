"""hibr: the command line.

    hibr catalog                 what can be pulled
    hibr pull nuqta              download a model (shows files + sizes, asks first)
    hibr list                    installed models
    hibr rm nuqta:4b             delete a model
    hibr engines                 engines and whether they are ready
    hibr languages paddle        the languages one engine reads
    hibr run scan.pdf -l ar,en   OCR a file
    hibr compare scan.png -m surya,tesseract -l ar
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.markup import escape
from rich.progress import BarColumn, DownloadColumn, Progress, TextColumn, TimeRemainingColumn, TransferSpeedColumn
from rich.table import Table

for stream in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252 and crash on Arabic
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8")

HELP = dict(help_option_names=["-h", "--help"])
app = typer.Typer(add_completion=False, no_args_is_help=True, rich_markup_mode="rich", context_settings=HELP,
                  help="[bold]Hibr OCR[/]: like Ollama, but for OCR. Pull, run and compare OCR engines and models locally, in every language.",
                  epilog="Start: [cyan]hibr engines[/] · [cyan]hibr catalog[/] · [cyan]hibr pull nuqta[/] · "
                         "[cyan]hibr run scan.pdf -l ar,en[/]. Help for one command: [cyan]hibr run -h[/]. "
                         "Guide: https://github.com/Alaa-Eldeen-Essam/hibr#readme")
console = Console(highlight=False)
err = Console(stderr=True, highlight=False)


def _gb(n: int | None) -> str:
    if n is None:
        return "?"
    return f"{n / 1e9:.2f} GB" if n >= 1e9 else f"{n / 1e6:.1f} MB"


def _fail(msg: str, code: int = 1):
    err.print(f"[red]Error:[/] {escape(msg)}")
    raise typer.Exit(code)


@app.command()
def catalog():
    """Models you can pull."""
    from .registry.catalog import CATALOG

    t = Table("name", "what", "size", box=None, header_style="bold")
    for name, what, size in CATALOG:
        t.add_row(f"[cyan]{name}[/]", what, size)
    console.print(t)
    console.print("\nLanguages use ISO 639-1 codes: ar, en, fr, de, ru, hi, zh, ja, ... "
                  "Example: [cyan]hibr pull tesseract:ar+fr[/]")


@app.command()
def pull(name: str = typer.Argument(..., help="e.g. nuqta, surya, paddle:ar, easyocr:ar,en, tesseract:fr"),
         yes: bool = typer.Option(False, "--yes", "-y", help="Do not ask before downloading.")):
    """Download a model. Shows every file and its size first."""
    _pull(name, yes)


def _pull(name: str, yes: bool = False):
    from .errors import HibrError
    from .registry.catalog import resolve
    from .registry.download import fetch

    try:
        pkg = resolve(name)
        with console.status(f"Looking up {pkg.name} ..."):
            specs = pkg.specs()
    except HibrError as e:
        _fail(str(e))
    except Exception as e:  # network
        _fail(f"Could not reach the model source: {e}")

    todo = [s for s in specs if not s.exists()]
    if not todo:
        console.print(f"[green]✓[/] {pkg.name} is already installed ({_gb(pkg.disk_size())})")
        return

    reuse = [s for s in todo if s.local_source()]
    download = [s for s in todo if not s.local_source()]
    t = Table("file", "size", "source", box=None, header_style="bold")
    for s in todo:
        src = s.local_source()
        t.add_row(s.dest.name, _gb(s.size), f"[green]local copy[/] {src}" if src else s.url.split("?")[0])
    console.print(f"[bold]{pkg.name}[/]: {pkg.description}")
    if pkg.licence:
        console.print(f"Licence: {pkg.licence}")
    console.print(t)
    total = sum(s.size or 0 for s in download)
    if download and not yes and not typer.confirm(f"Download {_gb(total)}?", default=True):
        raise typer.Exit(1)
    if not download:
        console.print("Every file already exists locally: nothing to download.")

    with Progress(TextColumn("{task.description}"), BarColumn(), DownloadColumn(), TransferSpeedColumn(),
                  TimeRemainingColumn(), console=console) as progress:
        for s in todo:
            task = progress.add_task(s.dest.name, total=s.size)
            try:
                how = fetch(s, lambda done, tot, task=task: progress.update(task, completed=done, total=tot))
            except Exception as e:
                _fail(f"{s.dest.name}: {e}")
            progress.update(task, completed=s.size or 1, total=s.size or 1, description=f"{s.dest.name} ({how})")
    pkg.post_install()
    console.print(f"[green]✓[/] {pkg.name} installed ({_gb(pkg.disk_size())}) in {getattr(pkg, 'dir', pkg.paths()[0].parent)}")


def _ocr(model: str, **kw):
    """OCR(model, **kw); when "auto" finds no engine, offer the recommended download (asks first), then retry."""
    from .errors import NoEngine
    from .ocr import OCR

    try:
        with err.status("Loading engine ..."):
            return OCR(model, **kw)
    except NoEngine as e:
        _offer_download(e.langs)
        with err.status("Loading engine ..."):
            return OCR(model, **kw)


def _offer_download(langs: list[str]):
    from .recommend import download_sizes, recommend
    from .support import name

    rec = recommend(langs)
    if rec is None:
        _fail(f"No engine reads {', '.join(map(name, langs))}. See: hibr engines")
    err.print(f"No engine for [bold]{', '.join(map(name, langs))}[/] is ready yet.")
    err.print(f"Recommended: [cyan]{rec['engine']}[/]: {rec['reason']}")
    err.print(f"Runs on: {rec['hardware'] or 'CPU'} · Licence: {rec['licence']}")
    if rec["pip"]:
        err.print(f"It needs its Python package first: [cyan]pip install \"hibr\\[{rec['pip']}]\"[/]"
                  + (f", then [cyan]hibr pull {rec['models'][0]}[/]" if rec["models"] else ""))
    if rec["system"]:
        err.print(f"It also needs the program {rec['system']}")
    if rec["pip"] or rec["system"]:
        raise typer.Exit(1)
    try:
        with err.status("Checking download sizes ..."):
            sizes = download_sizes(rec["models"])
    except Exception as e:  # network
        _fail(f"Could not reach the model source: {e}")
    total = sum(s["bytes"] for s in sizes)
    err.print("Downloads: " + ", ".join(f"{s['name']} {_gb(s['bytes'])}" for s in sizes) + f" (total {_gb(total)})")
    if not sys.stdin.isatty():
        _fail("Download it first: " + " && ".join(f"hibr pull {m}" for m in rec["models"]))
    try:
        agreed = typer.confirm(f"Download {_gb(total)} now and continue?", default=True)
    except (typer.Abort, EOFError):  # no answer possible (input closed): say what to run instead
        agreed = False
        err.print("")
    if not agreed:
        _fail("Nothing downloaded. To get it: " + " && ".join(f"hibr pull {m}" for m in rec["models"]))
    for m in rec["models"]:
        _pull(m, yes=True)


@app.command("list")
def list_cmd():
    """Installed models."""
    from . import config
    from .registry.catalog import installed_packages

    pkgs = installed_packages()
    if not pkgs:
        console.print(f"No models in {config.home()}. Try: [cyan]hibr catalog[/]")
        return
    t = Table("name", "engine", "size", box=None, header_style="bold")
    for p in pkgs:
        t.add_row(f"[cyan]{p.name}[/]", p.engine, _gb(p.disk_size()))
    console.print(t)
    console.print(f"\n{config.home()}  ·  {_gb(sum(p.disk_size() for p in pkgs))} in total")


@app.command()
def rm(name: str, yes: bool = typer.Option(False, "--yes", "-y")):
    """Delete a model."""
    from .errors import HibrError
    from .registry.catalog import resolve

    try:
        pkg = resolve(name)
    except HibrError as e:
        _fail(str(e))
    if not pkg.installed():
        _fail(f"{pkg.name} is not installed")
    if not yes and not typer.confirm(f"Delete {pkg.name} ({_gb(pkg.disk_size())})?"):
        raise typer.Exit(1)
    pkg.remove()
    console.print(f"[green]✓[/] removed {pkg.name}")


@app.command()
def engines():
    """Engines and whether their Python package is installed."""
    from .ocr import list_engines

    t = Table("engine", "ready", "languages", "licence", "about", box=None, header_style="bold")
    for e in list_engines():
        langs = e["languages"]
        langs = "many" if isinstance(langs, str) else ",".join(langs) if len(langs) <= 4 else f"{len(langs)}"
        missing = f"hibr key set {e['name']}" if e["cloud"] else f"pip install hibr[{e['name'].split('-')[0]}]"
        t.add_row(f"[cyan]{e['name']}[/]" + (" [yellow]cloud[/]" if e["cloud"] else ""),
                  "[green]yes[/]" if e["installed"] else f"[dim]{escape(missing)}[/]",
                  langs, e["licence"], e["description"])
    console.print(t)
    console.print("\nA number means: see the list with [cyan]hibr languages <engine>[/]. "
                  "many = reads most languages and detects them itself.")


@app.command()
def languages(engine: str = typer.Argument(..., help="e.g. paddle, easyocr, tesseract, doctr")):
    """The languages one engine reads, with the codes to use in -l and hibr pull."""
    from .engines import ENGINES
    from .support import ENGINE_LANGUAGES, name

    base = engine.split(":")[0]
    if base not in ENGINES:
        _fail(f"Unknown engine '{engine}'. See: hibr engines")
    codes = ENGINE_LANGUAGES.get(base) or (sorted(ENGINES[base].languages) if ENGINES[base].languages else None)
    if not codes:
        console.print(f"[cyan]{base}[/] reads most languages and detects them itself.")
        return
    t = Table("code", "language", box=None, header_style="bold")
    for code in sorted(codes, key=name):
        t.add_row(f"[cyan]{code}[/]", name(code))
    console.print(t)
    pack = {"paddle": "paddle:hi", "easyocr": "easyocr:ar,en", "tesseract": "tesseract:ar+fr"}.get(base)
    console.print(f"\n{len(codes)} languages." + (f" Download one with e.g. [cyan]hibr pull {pack}[/]" if pack else ""))


@app.command("prompt")
def prompt_cmd(engine: str = typer.Argument(..., help="e.g. lighton-ocr, nuqta, gemini, hf:<org>/<repo>"),
               text: Optional[str] = typer.Argument(None, help="Your own prompt; leave out to show the current one"),
               reset: bool = typer.Option(False, "--reset", help="Go back to the default prompt")):
    """Show or change the prompt a vision-language model reads with (saved for the CLI, the API and the app)."""
    from . import prompts
    from .engines import ENGINES

    base, _, variant = engine.partition(":")
    cls = ENGINES.get(base.lower())
    if cls is None:
        _fail(f"Unknown engine '{engine}'. See: hibr engines")
    if not isinstance(cls.prompt, str):
        _fail(f"{base} does not read with a prompt (classic OCR engines have none)")
    name = prompts.key(base.lower(), variant or None)
    if reset or text is not None:
        prompts.save(name, None if reset else text)
        console.print(f"[green]✓[/] {name}: " + ("back to the default prompt" if reset else "prompt saved"))
    saved = prompts.saved(name)
    console.print(f"[bold]{name}[/] reads with {'your' if saved else 'the default'} prompt:", highlight=False)
    sys.stdout.write((saved or cls.prompt or "(none: the model reads the image alone)") + "\n")
    if saved:
        console.print("[dim]Back to the default: hibr prompt " + name + " --reset[/]")
    if getattr(cls, "answer_format", None):
        console.print("[dim]Hibr adds the answer format (JSON lines with boxes) to your prompt, unless it asks for boxes itself.[/]")


def _no_cache(on: bool) -> None:
    if on:
        os.environ["HIBR_NO_CACHE"] = "1"


cache_app = typer.Typer(help="The result cache: pages read again with the same engine and settings come back at once.",
                        no_args_is_help=False, invoke_without_command=True)
app.add_typer(cache_app, name="cache")


@cache_app.callback()
def cache_cmd(ctx: typer.Context):
    """How many results are cached and how much space they use."""
    if ctx.invoked_subcommand:
        return
    from . import cache

    st = cache.stats()
    console.print(f"{st['entries']} cached page(s), {st['bytes'] / 1e6:.1f} MB in {st['folder']}"
                  + ("" if st["enabled"] else "  [yellow](off: HIBR_NO_CACHE is set)[/]"))


@cache_app.command("clear")
def cache_clear_cmd():
    """Delete every cached result (your files and models are not touched)."""
    from . import cache

    console.print(f"[green]✓[/] removed {cache.clear()} cached page(s)")


corrections_app = typer.Typer(help="Lines you correct in the app, kept on this computer as training data (off by default).",
                              no_args_is_help=False, invoke_without_command=True)
app.add_typer(corrections_app, name="corrections")


@corrections_app.callback()
def corrections_cmd(ctx: typer.Context):
    """Are corrected lines kept, and how many there are."""
    if ctx.invoked_subcommand:
        return
    from . import corrections

    st = corrections.status()
    console.print(f"Keeping corrected lines is {'on' if st['enabled'] else 'off'}. {st['count']} kept in {escape(st['folder'])}", highlight=False)


@corrections_app.command("on")
def corrections_on():
    """Keep every line you correct from now on: its picture and its right text."""
    from . import corrections

    corrections.enable(True)
    console.print("[green]✓[/] corrected lines are kept on this computer")


@corrections_app.command("off")
def corrections_off():
    """Stop keeping them. What is there stays."""
    from . import corrections

    corrections.enable(False)
    console.print("[green]✓[/] corrected lines are no longer kept")


@corrections_app.command("export")
def corrections_export(out: Path = typer.Argument(..., help="The zip to write, e.g. lines.zip")):
    """Save them as a zip for training: images, metadata.jsonl (Hugging Face) and rec_gt.txt (PaddleOCR)."""
    from . import corrections
    from .errors import HibrError

    try:
        out.write_bytes(corrections.export())
    except HibrError as e:
        _fail(str(e))
    console.print(f"[green]✓[/] {escape(str(out))}: {len(corrections.entries())} line(s)", highlight=False)


@corrections_app.command("clear")
def corrections_clear(yes: bool = typer.Option(False, "--yes", "-y")):
    """Delete every kept line."""
    from . import corrections

    n = len(corrections.entries())
    if n and not yes and not typer.confirm(f"Delete {n} corrected line(s)?"):
        raise typer.Exit(1)
    console.print(f"[green]✓[/] removed {corrections.clear()} line(s)")


@app.command()
def run(file: Path = typer.Argument(..., exists=True, help="Image or PDF"),
        model: str = typer.Option("auto", "--model", "-m", help="Engine, e.g. surya, nuqta:4b, paddle"),
        lang: str = typer.Option("en", "--lang", "-l", help="Languages, e.g. ar,en"),
        fmt: str = typer.Option("text", "--format", "-f", help="text | md | json | pdf (searchable, needs -o) | hocr | alto | page (PAGE XML)"),
        out: Optional[Path] = typer.Option(None, "--out", "-o", help="Write to a file instead of the screen"),
        pages: Optional[str] = typer.Option(None, "--pages", "-p", help="PDF pages, e.g. 1-3,5"),
        refine_numbers: bool = typer.Option(False, "--refine-numbers", help="Re-read lines with numbers (slower)"),
        layout: bool = typer.Option(False, "--layout", help="Label lines and fix reading order (needs paddle-layout)"),
        device: str = typer.Option("auto", "--device", help="auto | cpu | cuda"),
        raw: bool = typer.Option(False, "--raw", help="With -f json: keep each provider's own response"),
        prompt: Optional[str] = typer.Option(None, "--prompt", help="For models that read with a prompt: use this "
                                             "one for this run (see: hibr prompt <engine>)"),
        no_cache: bool = typer.Option(False, "--no-cache", help="Read again even if this page was read before with the same settings"),
        clean: Optional[str] = typer.Option(None, "--clean", help="Clean pages up first: basic (straighten and contrast)"),
        fallback: Optional[bool] = typer.Option(None, "--fallback/--no-fallback", help="If the engine fails on a page, read it with the next suitable one (default: on for auto)")):
    """OCR an image or PDF."""
    _no_cache(no_cache)
    from .errors import HibrError
    from .ocr import OCR

    if fmt == "pdf" and not out:
        _fail("--format pdf needs --out file.pdf")
    try:
        ocr = _ocr(model, langs=lang, refine_numbers=refine_numbers, layout=layout, device=device, keep_raw=raw, clean=clean,
                   fallback=fallback,
                   prompt=prompt)
        if ocr.auto_reason:
            err.print(f"[dim]auto → {ocr.name}: {ocr.auto_reason}[/]")
        with err.status(f"Reading with {ocr.name} ..."):
            from .inputs import open_pages, parse_pages

            images = _cleaned(open_pages(file, parse_pages(pages)), _take_clean(ocr))
            result = ocr.read_images(images)
    except HibrError as e:
        _fail(str(e))
    except typer.Exit:
        raise
    except Exception as e:  # an engine crashed: one readable line, not a traceback
        _fail(f"{model} failed: {type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}")
    if fmt == "pdf":
        if not out:
            _fail("--format pdf needs --out file.pdf")
        from .pdf import searchable_pdf

        try:
            out.write_bytes(searchable_pdf(result, images))
        except HibrError as e:
            _fail(str(e))
        err.print(f"[green]✓[/] {out}  [dim]{ocr.name} · {len(result.pages)} page(s) · {result.seconds:.1f}s[/]")
        return
    if fmt == "page" and len(result.pages) > 1:
        if not out:
            _fail("PAGE XML holds one page: give -o page.xml (one file per page) or --pages N")
        for i, p in enumerate(result.pages):
            target = out.with_name(f"{out.stem}.p{p.index + 1}{out.suffix or '.xml'}")
            target.write_text(result.to_page_xml(i, file.name), encoding="utf-8")
            err.print(f"[green]✓[/] {target}")
        return
    from .batch import render

    text = render(result, fmt, file.name)
    if text is None:
        _fail("--format must be text, md, json, pdf, hocr, alto or page")
    if out:
        out.write_text(text, encoding="utf-8")
        err.print(f"[green]✓[/] {out}")
    else:  # unchanged bytes: Rich would wrap long lines and break JSON piped to a file or another program
        sys.stdout.write(text if text.endswith("\n") else text + "\n")
        sys.stdout.flush()
    err.print(f"[dim]{ocr.name} · {len(result.pages)} page(s) · {result.seconds:.1f}s[/]")
    _fallback_note(result)


def _take_clean(ocr):
    """Clean the pages in the CLI instead of inside OCR, so a searchable PDF puts the boxes on the same (cleaned)
    pages they were found on. Returns the pipeline, or None."""
    if not getattr(ocr, "clean", None):
        return None
    from .preprocess import get as pipeline

    clean, ocr.clean = pipeline(ocr.clean), None
    return clean


def _cleaned(images: list, clean) -> list:
    from .inputs import change_pages

    return change_pages(images, clean) if clean else images


def _fallback_note(result) -> None:
    for p in result.pages:
        if p.fallback:
            err.print(f"[yellow]page {p.index + 1}:[/] read by {escape(p.fallback)}")


@app.command("fields")
def fields_cmd(file: Path = typer.Argument(..., exists=True, help="Image or PDF"),
               names: Optional[list[str]] = typer.Argument(None, help='The fields to find, e.g. date total "invoice number"'),
               lang: str = typer.Option("en", "--lang", "-l", help="Languages in the document, e.g. en or fr,en"),
               model: str = typer.Option("auto", "--model", "-m", help="auto (glm-ocr), hf:<org>/<repo>, server:<model>, "
                                                                       "or a cloud chat model such as gemini"),
               pages: Optional[str] = typer.Option(None, "--pages", "-p", help="e.g. 1 or 1,3-5 (default: all)"),
               full: bool = typer.Option(False, "--full", help="Also the page, the box and whether each value was found"),
               field_list: Optional[str] = typer.Option(None, "--list", help="A field list added by an installed package"),
               clean: Optional[str] = typer.Option(None, "--clean", help="Clean pages up first: basic"),
               no_cache: bool = typer.Option(False, "--no-cache", help="Ask again even if this page was asked before")):
    """Pick named fields out of a document as JSON: hibr fields invoice.pdf "invoice number" date total"""
    import json

    from .errors import HibrError
    from .fields import extract, finisher, named_list
    from .inputs import parse_pages

    _no_cache(no_cache)
    try:
        names, check = list(names or []), None
        if field_list:
            more, check = named_list(field_list)
            names += more
        with err.status("Looking for the fields ..."):
            r = extract(file, names, langs=lang, engine=model, pages=parse_pages(pages), clean=clean, check=check,
                        finish=finisher(field_list) if field_list else None)
    except HibrError as e:
        _fail(str(e))
    except Exception as e:
        _fail(f"{model} failed: {type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}")
    text = r.to_json(indent=2) if full else json.dumps(r.values, ensure_ascii=False, indent=2)
    sys.stdout.write(text + "\n")
    sys.stdout.flush()
    for n, v in r.fields.items():
        if v.problem or v.found is False:
            why = v.problem or "an OCR read of the page did not find this text"
            err.print(f"[yellow]check {escape(n)}:[/] {escape(why)}")
    if r.note:
        err.print(f"[yellow]{r.note}[/]")
    err.print(f"[dim]{r.engine}[/]")


@app.command()
def batch(folder: Path = typer.Argument(..., exists=True, file_okay=False, help="Folder of images and PDFs"),
          out: Optional[Path] = typer.Option(None, "--out", "-o", help="Output folder (default: <folder>/hibr-out)"),
          model: str = typer.Option("auto", "--model", "-m", help="Engine, e.g. surya, nuqta, gemini"),
          lang: str = typer.Option("en", "--lang", "-l", help="Languages, e.g. ar,en"),
          fmt: str = typer.Option("md", "--format", "-f", help="md | text | json | pdf (searchable) | hocr | alto | page"),
          recursive: bool = typer.Option(False, "--recursive", "-r", help="Include sub-folders"),
          overwrite: bool = typer.Option(False, "--overwrite", help="Read files again even if their output exists"),
          layout: bool = typer.Option(False, "--layout", help="Label lines and fix reading order (needs paddle-layout)"),
          device: str = typer.Option("auto", "--device", help="auto | cpu | cuda"),
          no_cache: bool = typer.Option(False, "--no-cache", help="Read again even if this page was read before with the same settings"),
        clean: Optional[str] = typer.Option(None, "--clean", help="Clean pages up first: basic (straighten and contrast)"),
        fallback: Optional[bool] = typer.Option(None, "--fallback/--no-fallback", help="If the engine fails on a page, read it with the next suitable one (default: on for auto)")):
    """OCR every image and PDF in a folder. Outputs mirror the folder; files already done are skipped."""
    _no_cache(no_cache)
    from rich.progress import BarColumn, MofNCompleteColumn, Progress, TextColumn, TimeRemainingColumn

    from .errors import HibrError
    from .inputs import open_pages
    from .ocr import OCR

    from .batch import OUT_SUFFIX, inputs, is_done, target_for, write

    if fmt not in OUT_SUFFIX:
        _fail(f"--format must be one of {', '.join(OUT_SUFFIX)}")
    out = out or folder / "hibr-out"
    files = inputs(folder, out, recursive)
    if not files:
        _fail(f"No images or PDFs in {folder}")
    try:
        ocr = _ocr(model, langs=lang, layout=layout, device=device, clean=clean, fallback=fallback)
    except HibrError as e:
        _fail(str(e))
    if ocr.auto_reason:
        err.print(f"[dim]auto → {ocr.name}: {ocr.auto_reason}[/]")
    done = skipped = 0
    failed: list[tuple[Path, str]] = []
    clean = _take_clean(ocr)
    with Progress(TextColumn("{task.description}"), BarColumn(), MofNCompleteColumn(), TimeRemainingColumn(),
                  console=err) as bar:
        task = bar.add_task(f"Reading with {ocr.name}", total=len(files))
        for f in files:
            target = target_for(f, folder, out, fmt)
            if is_done(target, fmt) and not overwrite:
                skipped += 1
                bar.advance(task)
                continue
            try:
                images = _cleaned(open_pages(f), clean)
                result = ocr.read_images(images)
                if any(p.fallback for p in result.pages):
                    bar.console.print(f"[yellow]{escape(str(f.relative_to(folder)))}:[/] " + "; ".join(
                        f"page {p.index + 1} read by {escape(p.fallback)}" for p in result.pages if p.fallback))
                write(result, images, target, fmt, f.name)
                done += 1
            except Exception as e:  # one bad file must not stop the batch
                failed.append((f, f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}"))
            bar.advance(task)
    err.print(f"[green]✓[/] {done} read, {skipped} already done, {len(failed)} failed  [dim]→ {out}[/]")
    for f, why in failed:
        err.print(f"[red]✗[/] {escape(str(f.relative_to(folder)))}: {escape(why)}")
    if failed:
        raise typer.Exit(1)


@app.command()
def watch(folder: Path = typer.Argument(..., exists=True, file_okay=False, help="Folder to watch for images and PDFs"),
          out: Optional[Path] = typer.Option(None, "--out", "-o", help="Output folder (default: <folder>/hibr-out)"),
          model: str = typer.Option("auto", "--model", "-m", help="Engine, e.g. surya, glm-ocr, gemini"),
          lang: str = typer.Option("en", "--lang", "-l", help="Languages, e.g. fr,en"),
          fmt: str = typer.Option("md", "--format", "-f", help="md | text | json | pdf (searchable) | hocr | alto | page"),
          recursive: bool = typer.Option(False, "--recursive", "-r", help="Include sub-folders"),
          layout: bool = typer.Option(False, "--layout", help="Label lines and fix reading order (needs paddle-layout)"),
          clean: Optional[str] = typer.Option(None, "--clean", help="Clean pages up first: basic (straighten and contrast)")):
    """Read every image and PDF that arrives in a folder, until you press Ctrl+C. Files already read are skipped."""
    from .batch import OUT_SUFFIX, Watch, target_for
    from .errors import HibrError
    from .inputs import open_pages

    if fmt not in OUT_SUFFIX:
        _fail(f"--format must be one of {', '.join(OUT_SUFFIX)}")
    out = out or folder / "hibr-out"
    try:
        ocr = _ocr(model, langs=lang, layout=layout, clean=clean)
    except HibrError as e:
        _fail(str(e))
    pipeline = _take_clean(ocr)

    def read(f: Path):
        images = _cleaned(open_pages(f), pipeline)
        return ocr.read_images(images), images

    def on(f: Path, error: Optional[str]):
        if error:
            err.print(f"[red]✗[/] {escape(str(f.relative_to(folder)))}: {escape(error)}", highlight=False)
        else:
            err.print(f"[green]✓[/] {escape(str(f.relative_to(folder)))}  [dim]→ {escape(str(target_for(f, folder, out, fmt)))}[/]", highlight=False)

    err.print(f"Watching {folder} with {ocr.name}. Results go to {out}. Press Ctrl+C to stop.")
    try:
        Watch(folder, out, read, fmt, recursive, on).run()
    except KeyboardInterrupt:
        err.print("Stopped.")


@app.command("usage")
def usage_cmd(month: Optional[str] = typer.Argument(None, help="e.g. 2026-12 (default: this month)"),
              start: Optional[str] = typer.Option(None, "--from", help="Start of a range, e.g. 2026-12-01 or 2026-12-22T14:30"),
              end: Optional[str] = typer.Option(None, "--to", help="End of a range, included (default: now)"),
              clear: bool = typer.Option(False, "--clear", help="Delete every count, of all months")):
    """Pages read per engine, cache hits, and what the cloud reads cost (an estimate)."""
    from rich.table import Table

    from . import usage
    from .errors import HibrError

    if clear:
        console.print(f"[green]✓[/] removed the counts of {usage.clear()} month(s)")
        return
    try:
        u = usage.summary(month, start, end)
    except HibrError as e:
        _fail(str(e))
    when = f"in {u['month']}" if u["month"] else f"from {u['start'][:16]} to {u['end'][:16]}".replace("T", " ")
    if not u["engines"]:
        console.print(f"Nothing read in {u['month']} yet." if u["month"] else f"Nothing read {when}.")
    else:
        t = Table(title=f"Usage {when}")
        for col in ("Engine", "Pages", "From cache", "Fields", "Seconds a page", "Tokens in / out", "Cost"):
            t.add_column(col, justify="left" if col == "Engine" else "right")
        for r in u["engines"]:
            money = "" if not r["cloud"] else "unknown" if r["cost"] is None else f"${r['cost']:.4f}" + ("+" if r["unpriced"] else "")
            t.add_row(r["engine"] + (f":{r['model']}" if r["model"] else ""), str(r["pages"]), str(r["cached"]), str(r["fields"]),
                      "" if r["seconds"] is None else f"{r['seconds']:.1f}",
                      f"{r['input_tokens']:,} / {r['output_tokens']:,}" if r["cloud"] else "", money)
        console.print(t)
        for i in u["insights"]:
            console.print(f"• {i['text']}", highlight=False)
    limit = "no limit set (hibr cloud limit 5)" if u["limit"] is None else f"limit ${u['limit']:.2f} a month"
    console.print(f"Cloud: about ${u['spent']:.4f}, {limit}")
    if u["unpriced"]:
        console.print(f"[yellow]{u['unpriced']} cloud request(s) are not in this sum: their price is unknown (hibr cloud price -h)[/]")


@app.command()
def compare(file: Path = typer.Argument(..., exists=True),
            models: str = typer.Option(..., "--models", "-m", help="Comma-separated, e.g. surya,nuqta,tesseract"),
            lang: str = typer.Option("en", "--lang", "-l"),
            pages: Optional[str] = typer.Option("1", "--pages", "-p"),
            fields: Optional[str] = typer.Option(None, "--fields", "-f", help='Compare these fields instead of the whole text, '
                                                 'e.g. "invoice number, date, total"; disagreements come first'),
            as_json: bool = typer.Option(False, "--json", help="With --fields: print JSON"),
            no_cache: bool = typer.Option(False, "--no-cache", help="Read again even if this page was read before with the same settings"),
        clean: Optional[str] = typer.Option(None, "--clean", help="Clean pages up first: basic (straighten and contrast)")):
    """Run several engines on the same file and show the results side by side."""
    _no_cache(no_cache)
    from .inputs import parse_pages
    from .ocr import OCR

    if fields:
        _compare_fields(file, fields, models, lang, pages, clean, as_json)
        return
    t = Table("engine", "seconds", "text", show_lines=True, header_style="bold")
    for name in [m.strip() for m in models.split(",") if m.strip()]:
        try:
            with err.status(f"{name} ..."):
                r = OCR(name, langs=lang, clean=clean).read(file, parse_pages(pages))
            t.add_row(f"[cyan]{name}[/]", f"{r.seconds:.1f}", escape(r.text))
        except Exception as e:
            t.add_row(f"[cyan]{name}[/]", "-", f"[red]{escape(str(e))}[/]")
    console.print(t)


def _compare_fields(file: Path, fields: str, models: str, lang: str, pages: Optional[str], clean: Optional[str], as_json: bool):
    import json

    from .compare import compare_fields
    from .errors import HibrError
    from .inputs import parse_pages

    try:
        with err.status("Asking every engine ..."):
            c = compare_fields(file, fields.split(","), models.split(","), lang, parse_pages(pages), clean=clean)
    except HibrError as e:
        _fail(str(e))
    if as_json:
        sys.stdout.write(json.dumps(c.to_dict(), ensure_ascii=False, indent=2) + "\n")
    else:
        show = [e for e in c.engines if e not in c.errors]
        t = Table("field", "", *map(escape, show), show_lines=True, header_style="bold")
        words = {"number": "[red]numbers differ[/]", "missing": "[yellow]not in all[/]", "text": "[yellow]text differs[/]", "same": "[green]same[/]"}
        for r in c.rows:
            t.add_row(escape(r.name), words[r.verdict] if any(v.value for v in r.values.values()) else "not found", *(escape(r.values[e].value or "-") for e in show))
        console.print(t)
    for e, why in c.errors.items():
        err.print(f"[red]{escape(e)}:[/] {escape(why)}")


key_app = typer.Typer(help="API keys for the optional cloud engines (gemini, mistral, claude, openai, openrouter) "
                           "and your own model server.", no_args_is_help=True)
app.add_typer(key_app, name="key")
cloud_app = typer.Typer(help="Which model each cloud provider uses (gemini, mistral, claude, openai, openrouter, "
                               "groq).", no_args_is_help=True, context_settings=HELP)
app.add_typer(cloud_app, name="cloud")


@cloud_app.command("limit")
def cloud_limit_cmd(usd: Optional[str] = typer.Argument(None, help="USD a month, e.g. 5; 'off' removes the limit")):
    """Show or set a monthly limit for cloud reads. Hibr stops before the next page once its estimate reaches it."""
    from . import usage
    from .errors import HibrError

    if usd is not None:
        try:
            usage.set_limit(None if usd.lower() == "off" else float(usd.lstrip("$")))
        except ValueError:
            _fail("Give an amount in USD, e.g. 5, or 'off'")
        except HibrError as e:
            _fail(str(e))
    top = usage.limit()
    console.print("No cloud limit." if top is None else f"Cloud limit: ${top:.2f} a month, about ${usage.spent():.4f} spent this month")


@cloud_app.command("price")
def cloud_price_cmd(name: str = typer.Argument(..., help="provider:model, e.g. mistral:mistral-ocr-latest"),
                    input: Optional[float] = typer.Option(None, "--input", help="USD per million input tokens"),
                    output: Optional[float] = typer.Option(None, "--output", help="USD per million output tokens"),
                    page: Optional[float] = typer.Option(None, "--page", help="USD per page"),
                    reset: bool = typer.Option(False, "--reset", help="Back to the price Hibr knows")):
    """Show the price Hibr counts with, or give your own (your plan's, or a model Hibr has no price for)."""
    from . import usage
    from .errors import HibrError

    try:
        if reset or any(v is not None for v in (input, output, page)):
            usage.set_price(name, input, output, page)
    except HibrError as e:
        _fail(str(e))
    p = usage.price(*name.split(":", 1)) if ":" in name else None
    if name.startswith("openrouter:"):
        console.print("OpenRouter reports the exact cost with every reply.")
    elif p is None:
        console.print(f"Hibr has no price for {name}: give one with --input and --output, or --page")
    else:
        parts = [f"${p[k]:g} {what}" for k, what in (("input", "per million input tokens"), ("output", "per million output tokens"),
                                                     ("page", "a page")) if k in p]
        console.print(f"{name}: {', '.join(parts)}")


@cloud_app.command("models")
def cloud_models_cmd(provider: str = typer.Argument(..., help="gemini, mistral, claude, openai, openrouter or groq")):
    """The models the provider offers (from its own list, with your key); * marks the one Hibr uses."""
    from . import cloud_models

    if provider not in cloud_models.PROVIDERS:
        _fail(f"No model list for {provider}. Providers: {', '.join(cloud_models.PROVIDERS)}")
    info = cloud_models.list_models(provider)
    if info["error"]:
        err.print(f"[yellow]{info['error']}[/]")
    for m in info["models"]:
        mark = "*" if m["id"] == info["model"] else " "
        console.print(f"{mark} {m['id']}" + (f"  [dim]{m['name']}[/]" if m["name"] != m["id"] else ""), highlight=False)
    console.print(f"\nUsing [cyan]{info['model']}[/]" + (" (your choice)" if info["saved"] else " (Hibr's default)")
                  + f". Change it: hibr cloud use {provider} <model>", highlight=False)


@cloud_app.command("use")
def cloud_use_cmd(provider: str = typer.Argument(..., help="gemini, mistral, claude, openai, openrouter or groq"),
                  model: str = typer.Argument(..., help="Any model name the provider accepts; 'default' for Hibr's")):
    """Use this model for the provider from now on (the app and the API too). -m provider:<model> still overrides."""
    from . import cloud_models

    if provider not in cloud_models.PROVIDERS:
        _fail(f"Unknown provider {provider}. Providers: {', '.join(cloud_models.PROVIDERS)}")
    cloud_models.save(provider, None if model == "default" else model)
    now = cloud_models.saved(provider) or cloud_models.engine_class(provider).default_variant
    console.print(f"[green]✓[/] {provider} now uses {now}", highlight=False)


server_app = typer.Typer(help="Your own OpenAI-compatible model server (Ollama, LM Studio, vLLM) for the `server` engine.",
                         no_args_is_help=True)
app.add_typer(server_app, name="server")


@server_app.command("url")
def server_url_cmd(url: Optional[str] = typer.Argument(None, help="e.g. http://localhost:1234/v1 (LM Studio); 'default' resets"),):
    """Show or set the server's address. Saved in HIBR_HOME, shared with the API and the app."""
    from . import config
    from .engines.cloud import server_models

    if url:
        if url != "default" and not url.startswith(("http://", "https://")):
            _fail("The address must start with http:// or https://")
        config.set_setting("server_url", None if url == "default" else url.rstrip("/"))
    info = server_models()
    console.print(f"{info['url']}  [dim]({info['source']})[/]")
    console.print(f"[green]✓[/] answers, {len(info['models'])} model(s)" if info["reachable"] else f"[yellow]![/] {info['error']}")


@server_app.command("models")
def server_models_cmd():
    """List the models your server has; read with one of them: hibr run scan.png -m server:<model>."""
    from .engines.cloud import server_models

    info = server_models()
    if not info["reachable"]:
        _fail(f"{info['error']}. Start the server, or set its address: hibr server url <address>")
    for m in info["models"]:
        reads = info.get("vision", {}).get(m)
        note = "" if reads is None else ("  (reads images)" if reads else "  (text only: can't read a page)")
        console.print(f"server:{m}{note}", markup=False)
    if not info["models"]:
        err.print("[dim]The server has no models yet. Ollama: hibr server pull glm-ocr[/]")


@server_app.command("pull")
def server_pull_cmd(model: str = typer.Argument(..., help="An Ollama model, e.g. glm-ocr, qwen3-vl:8b, deepseek-ocr")):
    """Download a vision model into your Ollama (Ollama shows its size as the download starts)."""
    from .engines.cloud import pull_server_model
    from .errors import HibrError

    last = ""
    try:
        for e in pull_server_model(model):
            total, done = e.get("total"), e.get("completed")
            line = e.get("status", "")
            if total:
                line += f"  {(done or 0) / 1e6:,.0f} / {total / 1e6:,.0f} MB"
            if line != last:
                err.print(line, markup=False)
                last = line
    except HibrError as e:
        _fail(str(e))
    console.print(f"[green]✓[/] read with it: hibr run scan.png -m server:{model}")


@key_app.command("list")
def key_list():
    """Which cloud keys are set (masked)."""
    from . import keys

    t = Table("provider", "key", "from", box=None, header_style="bold")
    for k in keys.status():
        t.add_row(k["provider"], k["masked"] or "[dim]not set[/]", k["source"] or f"[dim]get one: {k['get_key_url']}[/]")
    console.print(t)


@key_app.command("set")
def key_set(provider: str = typer.Argument(..., help="gemini, mistral, claude, openai, openrouter or server")):
    """Save an API key in HIBR_HOME/keys.json (typed without echo)."""
    from . import keys

    if provider not in keys.PROVIDERS:
        _fail(f"Unknown provider '{provider}'. Use: {', '.join(keys.PROVIDERS)}")
    value = typer.prompt(f"{keys.PROVIDERS[provider]['name']} API key", hide_input=True).strip()
    if not value:
        _fail("No key given")
    keys.set_key(provider, value)
    console.print(f"[green]✓[/] saved {keys.mask(value)} for {provider}. Pages read with this engine are sent to "
                  f"{keys.PROVIDERS[provider]['name']}.")


@key_app.command("rm")
def key_rm(provider: str):
    """Delete a saved key (environment variables are not touched)."""
    from . import keys

    console.print("[green]✓[/] removed" if keys.remove(provider) else f"No saved key for {provider}")


@app.command()
def mcp(allow_cloud: bool = typer.Option(False, "--allow-cloud", help="Let the agent use cloud engines (they upload the page)"),
        root: Optional[list[Path]] = typer.Option(None, "--root", help="Only read files inside this folder (repeatable)")):
    """Run Hibr as an MCP server (stdio) so AI assistants and agents can read documents on this computer.

    Add it to your MCP client as the command `hibr mcp`. Tools: read_document, find_text, extract_fields,
    list_engines."""
    from .errors import HibrError
    from .mcp_server import build

    try:
        server = build(allow_cloud=allow_cloud, roots=root)
    except HibrError as e:
        _fail(str(e))
    server.run()  # stdio: the protocol owns stdout from here


@app.command()
def serve(host: str = typer.Option("127.0.0.1", "--host", help="Use 0.0.0.0 to allow other machines (no auth!)"),
          port: int = typer.Option(8765, "--port"),
          parent_pid: Optional[int] = typer.Option(None, "--parent-pid", envvar="HIBR_PARENT_PID",
                                                   help="Stop when this process ends (the desktop app sets "
                                                        "HIBR_PARENT_PID to its own)")):
    """Start the local REST API. Docs at http://127.0.0.1:8765/docs"""
    if parent_pid:
        from .server import exit_with

        exit_with(parent_pid)
    try:
        from .server import run as run_server
    except ImportError:
        _fail("The API needs: pip install hibr[server]")
    if host not in ("127.0.0.1", "localhost"):
        err.print("[yellow]Warning:[/] the API has no authentication; anyone who can reach this port can use it.")
    console.print(f"Hibr API on [cyan]http://{host}:{port}[/]  ·  docs: http://{host}:{port}/docs  ·  models: {__import__('hibr').config.home()}")
    run_server(host, port)


def main():
    from . import addons

    addons.add_commands(app)
    app()


if __name__ == "__main__":
    main()
