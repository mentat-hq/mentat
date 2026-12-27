"""scripts/uicheck/png.mjs: cuts out and enlarges pictures, read back by pngdiff.py."""
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "uicheck"))
from pngdiff import _paeth, read_png  # noqa: E402


def node(code, *args):
    r = subprocess.run(["node", "--input-type=module", "-e", code, str(ROOT), *map(str, args)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return r.stdout


def guess(f, left, up, corner):
    return (0, left, up, (left + up) // 2, _paeth(left, up, corner))[f]


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(rows, filters=(0,), interlace=0):
    """The file of a picture given as rows of color tuples, its rows stored with these filters in turn."""
    bpp, up, raw = len(rows[0][0]), [0] * len(rows[0]) * len(rows[0][0]), b""
    for y, row in enumerate(rows):
        px, f = [v for color in row for v in color], filters[y % len(filters)]
        raw += bytes([f, *((v - guess(f, a, b, c)) % 256 for v, a, b, c in zip(px, [0] * bpp + px, up, [0] * bpp + up))])
        up = px
    head, body = struct.pack(">2I5B", len(rows[0]), len(rows), 8, 2 if bpp == 3 else 6, 0, 0, interlace), zlib.compress(raw)
    parts = b"".join(chunk(b"IDAT", body[i:i + 40]) for i in range(0, len(body), 40))  # several, as Chromium writes them
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"tEXt", b"any\0thing") + parts + chunk(b"IEND", b"")


def noise(w, h, bpp):
    return [[tuple((x * 37 + y * 91 + i * 53 + x * y * 7) % 256 for i in range(bpp)) for x in range(w)] for y in range(h)]


def run(tmp_path, data, what):
    """What png.mjs makes of the file `data`, as rows of colors read back by pngdiff.py."""
    a, b = tmp_path / "a.png", tmp_path / "b.png"
    a.write_bytes(data)
    node(f"""
      import fs from "node:fs";
      const {{ readPng, writePng, crop, enlarge }} = await import(process.argv[1] + "/scripts/uicheck/png.mjs");
      const im = readPng(fs.readFileSync(process.argv[2]));
      fs.writeFileSync(process.argv[3], writePng({what}));
    """, a, b)
    w, h, px = read_png(b)
    bpp = len(px) // (w * h)
    return [[tuple(px[(y * w + x) * bpp:(y * w + x + 1) * bpp]) for x in range(w)] for y in range(h)]


@pytest.mark.parametrize("bpp", [3, 4])
def test_every_way_a_row_is_stored_reads_back_the_same(tmp_path, bpp):
    rows = noise(11, 12, bpp)
    for filters in ((4, 3, 2, 1, 0), (1, 4, 2, 3)):  # the first row too: it has nothing above it
        assert run(tmp_path, png(rows, filters), "im") == rows


def test_crop_and_enlarge(tmp_path):
    rows = noise(10, 8, 3)
    assert run(tmp_path, png(rows), "crop(im, 2, 3, 5, 4)") == [r[2:7] for r in rows[3:7]]
    assert run(tmp_path, png(rows), "enlarge(im, 3)") == [[c for c in r for _ in range(3)] for r in rows for _ in range(3)]


def test_a_crop_past_the_edge_keeps_its_size_and_is_black_there(tmp_path):
    rows, none = noise(6, 5, 3), (0, 0, 0)
    want = [[rows[y][x] if 0 <= x < 6 and 0 <= y < 5 else none for x in range(-2, 8)] for y in range(-1, 7)]
    assert run(tmp_path, png(rows), "crop(im, -2, -1, 10, 8)") == want
    assert run(tmp_path, png(rows), "crop(im, 20, 0, 2, 2)") == [[none] * 2] * 2


@pytest.mark.parametrize("data, why", [
    (b"GIF89a, not a png", "not a PNG"),
    (png([[(1, 2, 3)]]).replace(struct.pack(">2I2B", 1, 1, 8, 2), struct.pack(">2I2B", 1, 1, 16, 2)), "not supported: depth 16"),
    (png([[(1, 2, 3)]], interlace=1), "not supported"),
    (png([[(1, 2, 3)]]).replace(struct.pack(">2I", 1, 1), struct.pack(">2I", 1, 2)), "cut short"),
], ids=["no-png", "16-bit", "interlaced", "short"])
def test_other_files_are_refused_not_read_wrong(tmp_path, data, why):
    (tmp_path / "a.png").write_bytes(data)
    out = node("""
      import fs from "node:fs";
      const { readPng } = await import(process.argv[1] + "/scripts/uicheck/png.mjs");
      try { readPng(fs.readFileSync(process.argv[2])); console.log("read"); } catch (e) { console.log(e.message); }
    """, tmp_path / "a.png")
    assert why in out
