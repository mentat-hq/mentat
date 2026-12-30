"""Draws the README header, mentat's logo, wordmark and line in one row, for dark and light pages: python3 docs/header/draw.py

The letters are paths, so the picture needs no font. Drawing needs fonttools and the Inter font files (FONTS below).
Spice comes from src/mentat/page/media/palette.css, the greys from the app's text. The logo is icon.svg, in the amber of the app icon.
"""
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont


HERE = Path(__file__).resolve().parent
FONTS = Path("/usr/share/fonts/opentype/inter")
H, GAP, AMBER = 64, 32, "#e8913a"


def run(text, font, size, track, x, y):
    f = TTFont(FONTS / font)
    gs, cm, k = f.getGlyphSet(), f.getBestCmap(), size / f["head"].unitsPerEm
    pen = SVGPathPen(gs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
    for ch in text:
        g = gs[cm[ord(ch)]]
        g.draw(TransformPen(pen, (k, 0, 0, -k, x, y)))
        x += g.width * k + track
    return pen.getCommands(), x - track


def row(ink, quiet, spice):
    """The logo, the wordmark and the line side by side, as on mentat's new chat (panel.css .welcome) at twice its size."""
    logo = (HERE / "icon.svg").read_text(encoding="utf-8").split(">", 1)[1].rsplit("</svg>", 1)[0].strip()
    parts, x = [], 56 + GAP
    for text, colour, font, size, track, y in (
            ("mentat", ink, "InterDisplay-Light.otf", 52, 7.3, 49),
            ("I compute. ", quiet, "Inter-Regular.otf", 25, 0, 48),
            ("You command.", spice, "Inter-Regular.otf", 25, 0, 48)):
        d, end = run(text, font, size, track, x, y)
        parts.append(f'  <path fill="{colour}" d="{d}"/>')
        x = end + (GAP if text == "mentat" else 0)
    stroke = f'fill="none" stroke="{AMBER}" stroke-width="2.6"'
    return round(x), f'  <g transform="translate(0 4) scale({56 / 24:.4f})" {stroke}>{" ".join(logo.split())}</g>\n' + "\n".join(parts)


for theme, ink, quiet, spice in (("dark", "#c5c5c5", "#9198a1", AMBER), ("light", "#424242", "#59636e", "#b0500c")):
    w, drawn = row(ink, quiet, spice)
    (HERE / f"header-{theme}.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {H}" role="img" aria-label="mentat. I compute. You command.">\n'
                                             + drawn + "\n</svg>\n", encoding="utf-8")
    print(theme, w, H)
