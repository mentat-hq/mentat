"""Stdlib-only PNG pixel diff for uicheck baselines (no Pillow/npm needed).

Usage: python3 pngdiff.py BASELINE.png ACTUAL.png [--threshold 1.0]
Prints JSON: {"diff_pct": float, "changed": int, "total": int, "size_match": bool, "ok": bool}
Exit code 0 if ok, 1 if diff_pct > threshold or dimensions differ.
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
import zlib
from pathlib import Path


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)


def read_png(path: Path) -> tuple[int, int, bytes]:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Not a PNG: {path}")
    pos = 8
    w = h = bit_depth = color_type = 0
    idat = bytearray()
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        ctype = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            w, h, bit_depth, color_type = struct.unpack(">IIBB", chunk[:10])
        elif ctype == b"IDAT":
            idat.extend(chunk)
        elif ctype == b"IEND":
            break
    if bit_depth != 8 or color_type not in (2, 6):
        raise ValueError(f"Unsupported PNG format: depth={bit_depth} color={color_type}")
    bpp = 3 if color_type == 2 else 4
    raw = zlib.decompress(bytes(idat))
    stride = w * bpp
    out = bytearray(h * stride)
    prev = bytes(stride)
    for y in range(h):
        off = y * (stride + 1)
        filt = raw[off]
        row = bytearray(raw[off + 1:off + 1 + stride])
        if filt == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif filt == 2:
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 0xFF
        elif filt == 3:
            for i in range(stride):
                a = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif filt == 4:
            for i in range(stride):
                a = row[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + _paeth(a, b, c)) & 0xFF
        out[y * stride:(y + 1) * stride] = row
        prev = bytes(row)
    return w, h, bytes(out)


def diff_pngs(base: Path, actual: Path, threshold: float = 1.0, channel_tol: int = 8) -> dict:
    w1, h1, b1 = read_png(base)
    w2, h2, b2 = read_png(actual)
    if (w1, h1) != (w2, h2) or len(b1) != len(b2):
        return {"diff_pct": 100.0, "changed": w2 * h2, "total": w2 * h2, "size_match": False, "ok": False}
    bpp = len(b1) // (w1 * h1)
    total = w1 * h1
    changed = 0
    for i in range(0, len(b1), bpp):
        if (abs(b1[i] - b2[i]) > channel_tol or
                abs(b1[i + 1] - b2[i + 1]) > channel_tol or
                abs(b1[i + 2] - b2[i + 2]) > channel_tol):
            changed += 1
    pct = round((changed / total) * 100.0, 3) if total else 0.0
    return {"diff_pct": pct, "changed": changed, "total": total, "size_match": True, "ok": pct <= threshold}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("baseline")
    ap.add_argument("actual")
    ap.add_argument("--threshold", type=float, default=1.0)
    a = ap.parse_args()
    res = diff_pngs(Path(a.baseline), Path(a.actual), threshold=a.threshold)
    print(json.dumps(res))
    sys.exit(0 if res["ok"] else 1)


if __name__ == "__main__":
    main()
