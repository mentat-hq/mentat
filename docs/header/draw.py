"""Draws the README header, mentat's wordmark and line, for dark and light pages: python3 docs/header/draw.py

The letters are paths, so the picture needs no font. Drawing needs fonttools and the Inter font files (FONTS below).
Spice comes from src/mentat/page/media/palette.css, the greys from the app's text. The logo is icon.svg, in the amber of the app icon.
"""
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont


HERE = Path(__file__).resolve().parent
FONTS = Path("/usr/share/fonts/opentype/inter")
W, H = 420, 104


def run(text, font, size, track, x, y):
    f = TTFont(FONTS / font)
    gs, cm, k = f.getGlyphSet(), f.getBestCmap(), size / f["head"].unitsPerEm
    pen = SVGPathPen(gs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
    for ch in text:
        g = gs[cm[ord(ch)]]
        g.draw(TransformPen(pen, (k, 0, 0, -k, x, y)))
        x += g.width * k + track
    return pen.getCommands(), x - track


def centred(parts, font, size, track, y):
    end = 0
    for t, _ in parts:
        end = run(t, font, size, track, end, 0)[1] + track
    x, out = (W - (end - track)) / 2, []
    for t, c in parts:
        d, x = run(t, font, size, track, x, y)
        x += track
        out.append(f'  <path fill="{c}" d="{d}"/>')
    return out


for theme, ink, quiet, spice in (("dark", "#c5c5c5", "#9198a1", "#e8913a"), ("light", "#424242", "#59636e", "#b0500c")):
    rows = centred([("mentat", ink)], "InterDisplay-Light.otf", 52, 7.3, 48)
    rows += centred([("I compute. ", quiet), ("You command.", spice)], "Inter-Regular.otf", 19, .6, 90)
    (HERE / f"header-{theme}.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-label="mentat. I compute. You command.">\n'
                                             + "\n".join(rows) + "\n</svg>\n", encoding="utf-8")
