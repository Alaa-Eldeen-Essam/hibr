"""Build Hibr's logo files into assets/logo/: SVGs with text as outlines, PNGs, and a Windows .ico.

Fonts (SIL Open Font License): Inter Bold, Noto Kufi Arabic Bold. Text is converted to paths, so the
files do not depend on installed fonts. Needs: fonttools, uharfbuzz, Pillow, and Chrome for PNG rendering.

    python scripts/build_logo.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from PIL import Image

OUT = Path(__file__).resolve().parent.parent / "assets" / "logo"
FONTS = Path(os.environ.get("HIBR_FONT_DIR", "C:/Windows/Fonts"))
INTER = FONTS / "Inter-Bold-slnt=0.ttf"
KUFI = FONTS / "NotoKufiArabic-Bold.ttf"
CHROME = os.environ.get("CHROME", "C:/Program Files/Google/Chrome/Application/chrome.exe")

INK_DARK = "#141b44"
CYAN = "#22d3ee"
CYAN_DEEP = "#0891b2"

# ---------------------------------------------------------------- text -> SVG path


def shape(text: str, font_path: Path, size: float, tracking: float = 0.0):
    """Return (svg path d at origin baseline 0, width, (ymin, ymax)) for shaped text."""
    face = hb.Face(hb.Blob.from_file_path(str(font_path)))
    font = hb.Font(face)
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, {"kern": True, "liga": True})
    tt = TTFont(str(font_path))
    glyphs, order = tt.getGlyphSet(), tt.getGlyphOrder()
    k = size / face.upem
    svg = SVGPathPen(glyphs)
    bounds = BoundsPen(glyphs)
    x = 0.0
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        name = order[info.codepoint]
        m = (k, 0, 0, -k, x + pos.x_offset * k, -pos.y_offset * k)  # font units are y-up, SVG is y-down
        glyphs[name].draw(TransformPen(svg, m))
        glyphs[name].draw(TransformPen(bounds, m))
        x += pos.x_advance * k + tracking
    x -= tracking
    xmin, ymin, xmax, ymax = bounds.bounds
    return svg.getCommands(), max(x, xmax), (ymin, ymax)  # outlines can reach past the last advance


# ---------------------------------------------------------------- the mark

DROP = "M256 70 C302 140 392 216 392 314 A136 136 0 0 1 120 314 C120 216 210 140 256 70Z"
# Word lines below the scan beam; a short word on the left of some lines gives an Arabic (RTL) rhythm.
LINES = [(304, [(110, 150), (274, 130)]), (340, [(110, 70), (194, 210)]),
         (376, [(110, 180), (304, 100)]), (412, [(110, 120), (244, 160)])]


def defs(uid: str, light: bool) -> str:
    bg = ('<linearGradient id="bg{u}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#1a2456"/>'
          '<stop offset="1" stop-color="#090d1f"/></linearGradient>')
    return (f'<defs>{bg.format(u=uid)}'
            f'<linearGradient id="ink{uid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/>'
            f'<stop offset="1" stop-color="#dfe5ff"/></linearGradient>'
            f'<linearGradient id="beam{uid}" x1="0" y1="0" x2="1" y2="0">'
            f'<stop offset="0" stop-color="{CYAN}" stop-opacity="0"/><stop offset=".18" stop-color="{CYAN}"/>'
            f'<stop offset=".82" stop-color="{CYAN}"/><stop offset="1" stop-color="{CYAN}" stop-opacity="0"/>'
            f'</linearGradient><clipPath id="drop{uid}"><path d="{DROP}"/></clipPath>'
            f'<filter id="glow{uid}" x="-20%" y="-200%" width="140%" height="500%">'
            f'<feGaussianBlur stdDeviation="7"/></filter></defs>')


def mark(uid: str = "", variant: str = "app") -> str:
    """Inner SVG for a 512x512 box. variant: app (dark tile), bare (app without its tile, to sit on a dark one),
    plain (no tile, for light pages), small (favicon)."""
    if variant == "small":  # 16-32 px: bigger shapes, two lines, no glow
        return (f'{defs(uid, False)}<rect width="512" height="512" rx="114" fill="url(#bg{uid})"/>'
                f'<g clip-path="url(#drop{uid})"><rect x="100" y="50" width="312" height="230" fill="#fff"/>'
                f'<rect x="100" y="312" width="312" height="44" rx="22" fill="#fff"/>'
                f'<rect x="100" y="384" width="312" height="44" rx="22" fill="#fff"/></g>'
                f'<rect x="70" y="278" width="372" height="18" rx="9" fill="{CYAN}"/>')
    ink = INK_DARK if variant == "plain" else f"url(#ink{uid})"
    lines_fill = INK_DARK if variant == "plain" else "#ffffff"
    tile = "" if variant in ("plain", "bare") else f'<rect width="512" height="512" rx="114" fill="url(#bg{uid})"/>'
    glow = "" if variant == "plain" else (f'<rect x="78" y="280" width="356" height="12" rx="6" fill="{CYAN}" '
                                         f'filter="url(#glow{uid})" opacity=".85"/>')
    bars = "".join(f'<rect x="{x}" y="{y}" width="{w}" height="20" rx="10"/>' for y, words in LINES for x, w in words)
    return (f'{defs(uid, variant == "plain")}{tile}<g clip-path="url(#drop{uid})">'
            f'<rect x="100" y="50" width="312" height="236" fill="{ink}"/><g fill="{lines_fill}">{bars}</g></g>'
            f'{glow}<rect x="78" y="282" width="356" height="8" rx="4" fill="url(#beam{uid})"/>')


def icon_svg(variant: str = "app") -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">{mark("", variant)}</svg>\n'


def wordmark_svg(theme: str) -> str:
    """Icon + 'hibr' + divider + 'حبر'. theme: dark (for dark backgrounds), light, or tile (brings its own
    dark background, so it reads on any page)."""
    latin_color = INK_DARK if theme == "light" else "#ffffff"
    arabic_color = CYAN_DEEP if theme == "light" else CYAN
    divider = {"dark": "#2a3566", "light": "#cfd5ea", "tile": "#46549a"}[theme]
    icon = 150
    latin, lw, (l_top, _) = shape("hibr", INTER, 124, tracking=-4)  # SVG y-down: ymin is the top
    arabic, aw, (a_top, _) = shape("حبر", KUFI, 92)
    baseline = 118
    # The top of حبر lines up with the top of the 'h', so both scripts share one visual band.
    a_baseline = baseline + (l_top - a_top)
    x_latin = icon + 34
    x_div = x_latin + lw + 34
    x_arabic = x_div + 34
    width = x_arabic + aw + (34 if theme == "tile" else 8)
    # The outline keeps the tile's edge visible on dark pages.
    tile = (f'<rect x="1" y="1" width="{width - 2:.0f}" height="{icon - 2}" rx="33" fill="url(#bgw)" '
            f'stroke="#46549a" stroke-width="2"/>') if theme == "tile" else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {icon}">{tile}'
            f'<svg x="0" y="0" width="{icon}" height="{icon}" viewBox="0 0 512 512">{mark("w", "bare" if theme == "tile" else "app")}</svg>'
            f'<path transform="translate({x_latin:.1f},{baseline})" d="{latin}" fill="{latin_color}"/>'
            f'<rect x="{x_div:.1f}" y="34" width="3" height="84" rx="1.5" fill="{divider}"/>'
            f'<path transform="translate({x_arabic:.1f},{a_baseline:.1f})" d="{arabic}" fill="{arabic_color}"/>'
            f'</svg>\n')


def social_png_html() -> str:
    """GitHub social preview, 1280x640: the group is centred, the tagline sits under the words."""
    latin, lw, (l_top, _) = shape("hibr", INTER, 150, tracking=-5)
    arabic, aw, (a_top, _) = shape("حبر", KUFI, 112)
    tag, tw, _ = shape("Pull, run and compare OCR models locally.", INTER, 30)
    tag2, tw2, _ = shape("Every language. One tool.", INTER, 30)
    icon, gap = 250, 56
    words_w = lw + 40 + 4 + 44 + aw
    x0 = (1280 - (icon + gap + words_w)) / 2
    xw = x0 + icon + gap
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="640" viewBox="0 0 1280 640">'
            f'<defs><linearGradient id="sb" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#1a2456"/>'
            f'<stop offset="1" stop-color="#070a18"/></linearGradient></defs>'
            f'<rect width="1280" height="640" fill="url(#sb)"/>'
            f'<svg x="{x0:.0f}" y="195" width="{icon}" height="{icon}" viewBox="0 0 512 512">{mark("s", "app")}</svg>'
            f'<path transform="translate({xw:.0f},330)" d="{latin}" fill="#fff"/>'
            f'<rect x="{xw + lw + 40:.0f}" y="215" width="4" height="115" rx="2" fill="#2a3566"/>'
            f'<path transform="translate({xw + lw + 88:.0f},{330 + l_top - a_top:.0f})" d="{arabic}" fill="{CYAN}"/>'
            f'<path transform="translate({xw + 4:.0f},398)" d="{tag}" fill="#aab4dc"/>'
            f'<path transform="translate({xw + 4:.0f},442)" d="{tag2}" fill="#aab4dc"/></svg>')


# ---------------------------------------------------------------- rendering


def render(svg: str, png: Path, width: int, height: int):
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "p.html"
        page.write_text(f'<html><body style="margin:0;background:transparent">'
                        f'<img src="data:image/svg+xml;base64,{__import__("base64").b64encode(svg.encode()).decode()}"'
                        f' width="{width}" height="{height}"></body></html>', encoding="utf-8")
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                        "--default-background-color=00000000", f"--window-size={width},{height}",
                        f"--screenshot={png}", page.as_uri()], check=True, capture_output=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    files = {
        "hibr-icon.svg": icon_svg("app"),
        "hibr-icon-plain.svg": icon_svg("plain"),
        "hibr-icon-small.svg": icon_svg("small"),
        "hibr-wordmark-dark.svg": wordmark_svg("dark"),
        "hibr-wordmark-light.svg": wordmark_svg("light"),
        "hibr-wordmark.svg": wordmark_svg("tile"),
        "hibr-social.svg": social_png_html(),
    }
    for name, svg in files.items():
        (OUT / name).write_text(svg, encoding="utf-8")

    if not Path(CHROME).exists():
        sys.exit(f"SVGs written to {OUT}; Chrome not found at {CHROME}, so no PNGs")
    png = OUT / "png"
    png.mkdir(exist_ok=True)
    for size in (1024, 512, 256, 128, 64):
        render(files["hibr-icon.svg"], png / f"hibr-icon-{size}.png", size, size)
    for size in (48, 32, 16):
        render(files["hibr-icon-small.svg"], png / f"hibr-icon-{size}.png", size, size)
    for name in ("hibr-wordmark-dark", "hibr-wordmark-light", "hibr-wordmark"):
        svg = files[f"{name}.svg"]
        vb_w = float(svg.split('viewBox="0 0 ')[1].split(" ")[0])
        render(svg, png / f"{name}.png", int(vb_w * 4), 600)
    render(files["hibr-social.svg"], png / "hibr-social.png", 1280, 640)

    ico_sizes = [16, 32, 48, 64, 128, 256]
    images = [Image.open(png / f"hibr-icon-{s}.png").convert("RGBA") for s in ico_sizes]
    images[-1].save(OUT / "hibr.ico", sizes=[(s, s) for s in ico_sizes], append_images=images[:-1])
    print("\n".join(sorted(str(p.relative_to(OUT)) for p in OUT.rglob("*") if p.is_file() and not p.name.startswith("_"))))


if __name__ == "__main__":
    main()
