#!/usr/bin/env python3
"""Mockup | actual | diff picture for one state (fidelity.mjs makes one per state under the gate).

    python3 scripts/mockups/sidebyside.py MOCK.png REAL.png OUT.png

The diff panel is the real render dimmed, with every pixel that differs from the mockup painted ember,
so a moved or recoloured region stands out. Needs Pillow.
"""
import sys

from PIL import Image, ImageChops, ImageDraw


def main(mock_path: str, real_path: str, out_path: str) -> None:
    mock, real = Image.open(mock_path).convert("RGB"), Image.open(real_path).convert("RGB")
    w, h = max(mock.width, real.width), max(mock.height, real.height)
    pad = lambda im: (lambda c: (c.paste(im, (0, 0)), c)[1])(Image.new("RGB", (w, h), (40, 40, 40)))
    mock, real = pad(mock), pad(real)
    mask = ImageChops.difference(mock, real).convert("L").point(lambda v: 255 if v > 24 else 0)
    diff = Image.blend(real, Image.new("RGB", (w, h), (0, 0, 0)), 0.6)
    diff.paste(Image.new("RGB", (w, h), (212, 107, 46)), (0, 0), mask)
    gap, top = 16, 22
    out = Image.new("RGB", (3 * w + 2 * gap, h + top), (24, 24, 24))
    draw = ImageDraw.Draw(out)
    for i, (label, im) in enumerate((("mockup", mock), ("actual", real), ("diff", diff))):
        x = i * (w + gap)
        out.paste(im, (x, top))
        draw.text((x + 4, 5), label, fill=(220, 200, 160))
    out.save(out_path)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
