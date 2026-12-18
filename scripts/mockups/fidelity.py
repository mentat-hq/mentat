"""UI fidelity: how close each real VS Code state is to its approved mockup, 0 to 100. Gate: 90.

    python3 scripts/mockups/fidelity.py MOCK_DIR REAL_DIR [--out scores.json] [--md summary.md] [--gate 90]

MOCK_DIR has <state>.png + <state>.regions.json from scripts/uicheck/run.mjs --regions (the approved mockup);
REAL_DIR has <state>.panel.png + <state>.regions.json from scripts/vscode-real-check.mjs --regions.
<state> is <recipe>-<theme>-<shot>. docs/mockups.md explains the method; in short, regions are paired by
name and

    match = 35 structure + 30 layout + 20 style + 15 perceptual
    cap   = 100 - 5 x defects
    score = floor(min(match, cap))

structure   region instances found on both sides / (mockup instances + app-only instances)
layout      per pair, worst edge offset; full marks up to max(2 px, 2% of the region), zero 10 px past that
style       per pair, the largest OKLab colour difference of background, text and border (x100);
            full marks up to 2, zero at 12
perceptual  SSIM of the two panel pictures (grey, 8 px blocks); full marks at 0.98, zero at 0.80
defects     one per distinct region name with: missing in the app, only in the app, layout score under 0.5,
            style score under 0.5, clipped text, or text below WCAG AA contrast (4.5:1; 3:1 at 18 px+ or
            14 px+ bold). Each costs 5, so three broken regions fail a state whatever the averages say.

Stdlib only (PNG decoding from scripts/uicheck/pngdiff.py).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "uicheck"))
from pngdiff import read_png  # noqa: E402

WEIGHTS = {"structure": 35, "layout": 30, "style": 20, "perceptual": 15}
PENALTY = 5
GATE = 90


def lin(v: float, full: float, none: float) -> float:
    """1 at or below `full`, 0 at or beyond `none`, straight line between."""
    if none == full:
        return 1.0 if v <= full else 0.0
    return max(0.0, min(1.0, 1 - (v - full) / (none - full)))


def oklab(rgb) -> tuple[float, float, float]:
    def f(c: float) -> float:
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (f(float(x)) for x in rgb[:3])
    l_ = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m_ = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s_ = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = (math.copysign(abs(v) ** (1 / 3), v) for v in (l_, m_, s_))
    return (0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
            1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
            0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_)


def delta_e(a, b) -> float:
    """OKLab distance x100 (about 2 is the smallest difference a person notices)."""
    return 100 * math.dist(oklab(a), oklab(b))


def luminance(rgb) -> float:
    def f(c: float) -> float:
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (f(float(x)) for x in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b) -> float:
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def grey(path: Path) -> tuple[int, int, list[float]]:
    w, h, raw = read_png(path)
    ch = len(raw) // (w * h)
    px = [0.299 * raw[i] + 0.587 * raw[i + 1] + 0.114 * raw[i + 2] if ch >= 3 else float(raw[i])
          for i in range(0, w * h * ch, ch)]
    return w, h, px


def ssim(a: Path, b: Path, block: int = 8) -> float | None:
    """Mean SSIM over non-overlapping blocks of grey pixels; None if the sizes differ."""
    wa, ha, pa = grey(a)
    wb, hb, pb = grey(b)
    if (wa, ha) != (wb, hb):
        return None
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    total, n = 0.0, 0
    for y0 in range(0, ha - block + 1, block):
        for x0 in range(0, wa - block + 1, block):
            xs = [pa[y * wa + x] for y in range(y0, y0 + block) for x in range(x0, x0 + block)]
            ys = [pb[y * wa + x] for y in range(y0, y0 + block) for x in range(x0, x0 + block)]
            k = len(xs)
            mx, my = sum(xs) / k, sum(ys) / k
            vx = sum((v - mx) ** 2 for v in xs) / k
            vy = sum((v - my) ** 2 for v in ys) / k
            cov = sum((xs[i] - mx) * (ys[i] - my) for i in range(k)) / k
            total += ((2 * mx * my + c1) * (2 * cov + c2)) / ((mx * mx + my * my + c1) * (vx + vy + c2))
            n += 1
    return total / n if n else None


def pair_regions(mock: list[dict], app: list[dict]) -> tuple[list[tuple[dict, dict]], list[dict], list[dict]]:
    """Pair by name; when a name repeats, the nearest unused box. Returns pairs, missing, app-only."""
    used: set[int] = set()
    pairs, missing = [], []
    for r in mock:
        best = None
        for i, x in enumerate(app):
            if i in used or x["name"] != r["name"]:
                continue
            d = abs(x["x"] - r["x"]) + abs(x["y"] - r["y"])
            if best is None or d < best[0]:
                best = (d, i)
        if best is None:
            missing.append(r)
        else:
            used.add(best[1])
            pairs.append((r, app[best[1]]))
    extra = [x for i, x in enumerate(app) if i not in used]
    return pairs, missing, extra


def quality_defects(app: list[dict]) -> list[dict]:
    """Design flaws in the real render alone, so a flaw the mockup shares still costs points."""
    out = []
    for r in app:
        if r.get("clip"):
            out.append({"kind": "clipped text", "name": r["name"], "text": r.get("text", "")[:30]})
        if r.get("own") and r.get("text"):
            big = r.get("size", 0) >= 18 or (r.get("size", 0) >= 14 and r.get("weight", 400) >= 700)
            need = 3.0 if big else 4.5
            ratio = contrast(r["fg"], r["bg"])
            if ratio < need:
                out.append({"kind": "low contrast", "name": r["name"], "text": r.get("text", "")[:30],
                            "ratio": round(ratio, 2), "need": need})
    return out


def score_state(mock: dict, app: dict, mock_png: Path | None, app_png: Path | None) -> dict:
    pairs, missing, extra = pair_regions(mock["regions"], app["regions"])
    structure = len(pairs) / max(1, len(mock["regions"]) + len(extra))
    lay, sty, worst = [], [], []
    defects: list[dict] = []
    for m, a in pairs:
        d = max(abs(m["x"] - a["x"]), abs(m["y"] - a["y"]), abs(m["w"] - a["w"]), abs(m["h"] - a["h"]))
        full = max(2.0, 0.02 * max(m["w"], m["h"]))
        ls = lin(d, full, full + 10)
        de = delta_e(m["bg"], a["bg"])
        if m.get("text") or a.get("text"):
            de = max(de, delta_e(m["fg"], a["fg"]))
        if m.get("bw", 0) > 0 and a.get("bw", 0) > 0 and m["border"][3:4] != [0] and a["border"][3:4] != [0]:
            de = max(de, delta_e(m["border"], a["border"]))
        ss = lin(de, 2, 12)
        lay.append(ls)
        sty.append(ss)
        if ls < 0.5:
            defects.append({"kind": "moved", "name": m["name"], "off_px": round(d), "mock": [round(m[k]) for k in "xywh"],
                            "app": [round(a[k]) for k in "xywh"]})
        if ss < 0.5:
            defects.append({"kind": "colour", "name": m["name"], "dE": round(de, 1), "mock": [m["bg"], m["fg"]], "app": [a["bg"], a["fg"]]})
        if ls < 1 or ss < 1:
            worst.append({"name": m["name"], "off_px": round(d, 1), "dE": round(de, 1)})
    for r in missing:
        defects.append({"kind": "missing", "name": r["name"], "text": r.get("text", "")[:30]})
    for r in extra:
        defects.append({"kind": "app-only", "name": r["name"], "text": r.get("text", "")[:30]})
    defects += quality_defects(app["regions"])
    layout = sum(lay) / len(lay) if lay else 0.0
    style = sum(sty) / len(sty) if sty else 0.0
    sim = ssim(mock_png, app_png) if mock_png and app_png and mock_png.exists() and app_png.exists() else None
    perceptual = lin(1 - sim, 0.02, 0.20) if sim is not None else 0.0
    if sim is None:
        defects.append({"kind": "picture", "name": "panel", "why": "panel sizes differ or a picture is missing"})
    distinct = {(d["kind"], d["name"]) for d in defects}
    match = (WEIGHTS["structure"] * structure + WEIGHTS["layout"] * layout + WEIGHTS["style"] * style
             + WEIGHTS["perceptual"] * perceptual)
    cap = 100 - PENALTY * len(distinct)
    worst.sort(key=lambda w: (-w["off_px"], -w["dE"]))
    return {"score": max(0, math.floor(min(match, cap))), "match": round(match, 1), "cap": cap,
            "structure": round(100 * structure), "layout": round(100 * layout), "style": round(100 * style),
            "perceptual": round(100 * perceptual), "ssim": round(sim, 4) if sim is not None else None,
            "defects": defects, "worst": worst[:8], "pairs": len(pairs)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mock_dir")
    ap.add_argument("real_dir")
    ap.add_argument("--out", default="")
    ap.add_argument("--md", default="")
    ap.add_argument("--gate", type=int, default=GATE)
    ap.add_argument("--states", default="", help="comma list of states that must be scored (others in REAL_DIR too)")
    args = ap.parse_args()
    mock_dir, real_dir = Path(args.mock_dir), Path(args.real_dir)
    states = sorted(p.name[: -len(".regions.json")] for p in real_dir.glob("*.regions.json"))
    for s in filter(None, args.states.split(",")):
        if s not in states:
            states.append(s)
    rows = []
    for st in states:
        mj, aj = mock_dir / f"{st}.regions.json", real_dir / f"{st}.regions.json"
        if not mj.exists() or not aj.exists():
            rows.append({"state": st, "score": 0, "error": "no mockup" if not mj.exists() else "no real render"})
            continue
        r = score_state(json.loads(mj.read_text()), json.loads(aj.read_text()), mock_dir / f"{st}.png", real_dir / f"{st}.panel.png")
        rows.append({"state": st, **r})
    bad = [r for r in rows if r["score"] < args.gate]
    lines = [f"| State | Score | Structure | Layout | Style | Perceptual | Defects |", "|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: (r["score"], r["state"])):
        if "error" in r:
            lines.append(f"| {r['state']} | **0** | | | | | {r['error']} |")
            continue
        ds = sorted({f"{d['kind']} {d['name']}" for d in r["defects"]})
        mark = f"**{r['score']}**" if r["score"] < args.gate else str(r["score"])
        lines.append(f"| {r['state']} | {mark} | {r['structure']} | {r['layout']} | {r['style']} | {r['perceptual']} | "
                     f"{', '.join(ds[:4]) + (f' +{len(ds) - 4}' if len(ds) > 4 else '')} |")
    head = (f"UI fidelity vs approved mockups: {len(rows) - len(bad)}/{len(rows)} states at {args.gate}+"
            + (f", lowest {min(r['score'] for r in rows)}" if rows else ""))
    md = head + "\n\n" + "\n".join(lines) + "\n"
    print(md)
    if args.md:
        Path(args.md).write_text(md)
    if args.out:
        Path(args.out).write_text(json.dumps({"gate": args.gate, "states": rows}, indent=1))
    return 1 if bad or not rows else 0


if __name__ == "__main__":
    sys.exit(main())
