"""Put one state's screenshots (one per panel width) side by side in a single WebP for the gallery.

    python3 scripts/mockups/compose.py OUT.webp A.png B.png ... [--bg 20,17,13] [--label "main 1ee44ee"]

Top-aligned, 24 px apart. --label writes the build the pictures come from in a strip under them. Needs Pillow.
"""

import sys

from PIL import Image, ImageDraw, ImageFont


def main() -> int:
    args = sys.argv[1:]
    bg = (20, 17, 13)
    if "--bg" in args:
        i = args.index("--bg")
        bg = tuple(int(x) for x in args[i + 1].split(","))
        del args[i:i + 2]
    label = ""
    if "--label" in args:
        i = args.index("--label")
        label = args[i + 1]
        del args[i:i + 2]
    out, files = args[0], args[1:]
    ims = [Image.open(f).convert("RGB") for f in files]
    gap = 24
    w = sum(i.width for i in ims) + gap * (len(ims) - 1)
    h = max(i.height for i in ims)
    canvas = Image.new("RGB", (w, h + (26 if label else 0)), bg)
    if label:
        ink = (190, 180, 165) if sum(bg) < 380 else (90, 80, 65)
        ImageDraw.Draw(canvas).text((8, h + 6), label, fill=ink, font=ImageFont.load_default(13))
    x = 0
    for im in ims:
        canvas.paste(im, (x, 0))
        x += im.width + gap
    canvas.save(out, "WEBP", quality=88, method=5)
    return 0


if __name__ == "__main__":
    sys.exit(main())
