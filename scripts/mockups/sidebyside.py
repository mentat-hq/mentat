#!/usr/bin/env python3
"""Mockup | actual | changed areas picture for one state (fidelity.mjs makes one per state under the gate).

    python3 scripts/mockups/sidebyside.py MOCK.png REAL.png OUT.png

The third panel is the real render as it is, with an ember outline around each area that differs from the mockup.
Only the real render's own pixels are shown, so no text is ever drawn over another. Needs Pillow.
"""
import sys

from PIL import Image, ImageChops, ImageDraw


CELL = 8  # changed pixels are looked for in squares this size
GAP = 16  # changes closer than this belong to one area, so a line of text gets one outline, not one per word
CHANGE = 12  # of 255 in one color: less is edge smoothing
SPECK = 4  # an area no bigger than this is edge smoothing, not a change a person sees
MARGIN, LINE = 4, 2  # the outline: free pixels between it and the change, and its width
EMBER = (212, 107, 46)


def changed_areas(mask: Image.Image) -> list[tuple[int, int, int, int]]:
    """Boxes (left, top, right, bottom) around groups of changed pixels, none overlapping another."""
    boxes = []
    for y in range(0, mask.height, CELL):
        for x in range(0, mask.width, CELL):
            b = mask.crop((x, y, min(x + CELL, mask.width), min(y + CELL, mask.height))).getbbox()
            if b:
                boxes.append((x + b[0], y + b[1], x + b[2], y + b[3]))
    out: list[tuple[int, int, int, int]] = []
    while boxes:
        a = boxes.pop()
        near = [b for b in out if a[0] - GAP <= b[2] and b[0] <= a[2] + GAP and a[1] - GAP <= b[3] and b[1] <= a[3] + GAP]
        if near:  # one bigger box, which may now touch others: look again
            out = [b for b in out if b not in near]
            ls, ts, rs, bs = zip(a, *near)
            boxes.append((min(ls), min(ts), max(rs), max(bs)))
        else:
            out.append(a)
    out = [b for b in out if max(b[2] - b[0], b[3] - b[1]) > SPECK]
    return sorted(out, key=lambda b: (b[1], b[0]))


def main(mock_path: str, real_path: str, out_path: str) -> None:
    mock, real = Image.open(mock_path).convert("RGB"), Image.open(real_path).convert("RGB")
    w, h = max(mock.width, real.width), max(mock.height, real.height)
    pad = lambda im: (lambda c: (c.paste(im, (0, 0)), c)[1])(Image.new("RGB", (w, h), (40, 40, 40)))
    mock, real = pad(mock), pad(real)
    r, g, b = ImageChops.difference(mock, real).split()  # the biggest change of the three: grey hides red and blue ones
    mask = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > CHANGE else 0)
    diff = real.copy()
    for left, t, right, bottom in changed_areas(mask):
        o = MARGIN + LINE
        ImageDraw.Draw(diff).rectangle((max(0, left - o), max(0, t - o), min(w, right + o) - 1, min(h, bottom + o) - 1), outline=EMBER, width=LINE)
    gap, top = 16, 22
    out = Image.new("RGB", (3 * w + 2 * gap, h + top), (24, 24, 24))
    draw = ImageDraw.Draw(out)
    for i, (label, im) in enumerate((("mockup", mock), ("actual", real), ("changed areas", diff))):
        x = i * (w + gap)
        out.paste(im, (x, top))
        draw.text((x + 4, 5), label, fill=(220, 200, 160))
    out.save(out_path)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
