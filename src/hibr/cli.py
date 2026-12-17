"""hibr: the command line.

    hibr catalog                 what can be pulled
    hibr pull nuqta              download a model (shows files + sizes, asks first)
    hibr list                    installed models
    hibr rm nuqta:4b             delete a model
    hibr engines                 engines and whether they are ready
    hibr run scan.pdf -l ar,en   OCR a file
    hibr compare scan.png -m surya,tesseract -l ar
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.progress import BarColumn, DownloadColumn, Progress, TextColumn, TimeRemainingColumn, TransferSpeedColumn
from rich.table import Table

for stream in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252 and crash on Arabic
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8")

app = typer.Typer(add_completion=False, no_args_is_help=True, rich_markup_mode="rich",
                  help="[bold]Hibr (حبر)[/]: pull, run and compare OCR models locally.")
console = Console(highlight=False)
err = Console(stderr=True, highlight=False)


def _gb(n: int | None) -> str:
    if n is None:
        return "?"
    return f"{n / 1e9:.2f} GB" if n >= 1e9 else f"{n / 1e6:.1f} MB"


def _fail(msg: str, code: int = 1):
    err.print(f"[red]Error:[/] {msg}")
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
        langs = e["languages"] if isinstance(e["languages"], str) else ",".join(e["languages"])
        missing = f"hibr key set {e['name']}" if e["cloud"] else f"pip install hibr[{e['name']}]"
        t.add_row(f"[cyan]{e['name']}[/]" + (" [yellow]cloud[/]" if e["cloud"] else ""),
                  "[green]yes[/]" if e["installed"] else f"[dim]{missing}[/]",
                  langs, e["licence"], e["description"])
    console.print(t)


def _parse_pages(pages: Optional[str]):
    if not pages:
        return None
    out = []
    for part in pages.split(","):
        a, _, b = part.partition("-")
        out.extend(range(int(a) - 1, int(b or a)))
    return out


@app.command()
def run(file: Path = typer.Argument(..., exists=True, help="Image or PDF"),
        model: str = typer.Option("auto", "--model", "-m", help="Engine, e.g. surya, nuqta:4b, paddle"),
        lang: str = typer.Option("en", "--lang", "-l", help="Languages, e.g. ar,en"),
        fmt: str = typer.Option("text", "--format", "-f", help="text | md | json | pdf (searchable, needs -o)"),
        out: Optional[Path] = typer.Option(None, "--out", "-o", help="Write to a file instead of the screen"),
        pages: Optional[str] = typer.Option(None, "--pages", "-p", help="PDF pages, e.g. 1-3,5"),
        refine_numbers: bool = typer.Option(False, "--refine-numbers", help="Re-read lines with numbers (slower)"),
        layout: bool = typer.Option(False, "--layout", help="Label lines and fix reading order (needs paddle-layout)"),
        device: str = typer.Option("auto", "--device", help="auto | cpu | cuda")):
    """OCR an image or PDF."""
    from .errors import HibrError
    from .ocr import OCR

    if fmt == "pdf" and not out:
        _fail("--format pdf needs --out file.pdf")
    try:
        with err.status("Loading engine ..."):
            ocr = OCR(model, langs=lang, refine_numbers=refine_numbers, layout=layout, device=device)
        with err.status(f"Reading with {ocr.name} ..."):
            from .inputs import load_pages

            images = load_pages(file, _parse_pages(pages))
            result = ocr.read_images(images)
    except HibrError as e:
        _fail(str(e))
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
    text = {"text": result.text, "md": result.to_markdown(), "json": result.to_json(indent=2)}.get(fmt)
    if text is None:
        _fail("--format must be text, md or json")
    if out:
        out.write_text(text, encoding="utf-8")
        err.print(f"[green]✓[/] {out}")
    else:
        console.print(text, markup=False)
    err.print(f"[dim]{ocr.name} · {len(result.pages)} page(s) · {result.seconds:.1f}s[/]")


@app.command()
def compare(file: Path = typer.Argument(..., exists=True),
            models: str = typer.Option(..., "--models", "-m", help="Comma-separated, e.g. surya,nuqta,tesseract"),
            lang: str = typer.Option("en", "--lang", "-l"),
            pages: Optional[str] = typer.Option("1", "--pages", "-p")):
    """Run several engines on the same file and show the results side by side."""
    from .errors import HibrError
    from .ocr import OCR

    t = Table("engine", "seconds", "text", show_lines=True, header_style="bold")
    for name in [m.strip() for m in models.split(",") if m.strip()]:
        try:
            with err.status(f"{name} ..."):
                r = OCR(name, langs=lang).read(file, _parse_pages(pages))
            t.add_row(f"[cyan]{name}[/]", f"{r.seconds:.1f}", r.text)
        except Exception as e:
            t.add_row(f"[cyan]{name}[/]", "-", f"[red]{e}[/]")
    console.print(t)


key_app = typer.Typer(help="API keys for the optional cloud engines (gemini, mistral).", no_args_is_help=True)
app.add_typer(key_app, name="key")


@key_app.command("list")
def key_list():
    """Which cloud keys are set (masked)."""
    from . import keys

    t = Table("provider", "key", "from", box=None, header_style="bold")
    for k in keys.status():
        t.add_row(k["provider"], k["masked"] or "[dim]not set[/]", k["source"] or f"[dim]get one: {k['get_key_url']}[/]")
    console.print(t)


@key_app.command("set")
def key_set(provider: str = typer.Argument(..., help="gemini or mistral")):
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
def serve(host: str = typer.Option("127.0.0.1", "--host", help="Use 0.0.0.0 to allow other machines (no auth!)"),
          port: int = typer.Option(8765, "--port")):
    """Start the local REST API. Docs at http://127.0.0.1:8765/docs"""
    try:
        from .server import run as run_server
    except ImportError:
        _fail("The API needs: pip install hibr[server]")
    if host not in ("127.0.0.1", "localhost"):
        err.print("[yellow]Warning:[/] the API has no authentication; anyone who can reach this port can use it.")
    console.print(f"Hibr API on [cyan]http://{host}:{port}[/]  ·  docs: http://{host}:{port}/docs  ·  models: {__import__('hibr').config.home()}")
    run_server(host, port)


def main():
    app()


if __name__ == "__main__":
    main()
