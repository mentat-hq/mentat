"""UI fidelity: how close each real VS Code state is to its approved mockup, 0 to 100. Gate: 90.

    python3 scripts/mockups/fidelity.py MOCK_DIR REAL_DIR [--out scores.json] [--md summary.md] [--gate 90]

MOCK_DIR has <state>.png + <state>.regions.json from scripts/uicheck/run.mjs --regions (the approved mockup);
REAL_DIR has <state>.panel.png + <state>.regions.json from scripts/vscode-real-check.mjs --regions.
<state> is <recipe>-<theme>-<shot>. The formula is jander's (PR 27, docs/FIDELITY.md there), on DOM regions
instead of pixels; docs/mockups.md explains it. In short, regions are paired by name and

    match = 40 structure + 35 layout + 25 style
    cap   = 100 - 5 x (quality issues + missing regions + broken regions)
    score = min(match, cap), gated unrounded at 90

structure   paired regions / (mockup regions + names only the app has)
layout      per pair, the worse axis: x/w offset against the region's width, y/h against its height; full marks
            at min(4, max(1, 10% of size)) px, zero at min(24, max(6, 50% of size)) px
style       per pair, the worst of background, border (ΔE 2 -> 12) and, on one-line leaf regions, text colour
            (ΔE 3 -> 15), OKLab ΔE x100 of the computed colours
broken      a pair whose layout or style mark is 0
quality     clipped text, or text below WCAG AA (4.5:1; 3:1 at 18 px+ or 14 px+ bold), in the real render

SSIM of the two panel pictures is reported, not scored.
Stdlib only (PNG decoding from scripts/uicheck/pngdiff.py).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import repeat
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "uicheck"))
from pngdiff import read_png  # noqa: E402

WEIGHTS = {"structure": 0.40, "layout": 0.35, "style": 0.25}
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


def tolerance(size: float) -> tuple[float, float]:
    """Full-marks and zero-marks offsets (px) along one axis of a region `size` px long: 10% and 50% of it,
    within 1-4 px and 6-24 px (jander PR 27). A 12 px icon 6 px off is broken; a 300 px panel keeps 4 / 24."""
    return min(4.0, max(1.0, 0.1 * size)), min(24.0, max(6.0, 0.5 * size))


def _inside(a: dict, b: dict) -> bool:
    return (a is not b and a["x"] >= b["x"] - 0.5 and a["y"] >= b["y"] - 0.5
            and a["x"] + a["w"] <= b["x"] + b["w"] + 0.5 and a["y"] + a["h"] <= b["y"] + b["h"] + 0.5)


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


def _edge(r: dict) -> list[int] | None:
    """The region's border colour, or None if it has none a person can see."""
    b = r.get("border") or []
    return b[:3] if r.get("bw", 0) > 0 and (len(b) < 4 or b[3] > 0) else None


def score_state(mock: dict, app: dict, mock_png: Path | None, app_png: Path | None) -> dict:
    """The jander PR 27 formula on DOM regions: 40 structure + 35 layout + 25 style, capped at
    100 - 5 x (quality issues + missing regions + broken regions)."""
    m_regs, a_regs = mock["regions"], app["regions"]
    pairs, missing, extra = pair_regions(m_regs, a_regs)
    names_m = {r["name"] for r in m_regs}
    extra_names = sorted({x["name"] for x in extra if x["name"] not in names_m})
    structure = len(pairs) / max(1, len(m_regs) + len(extra_names))
    defects: list[dict] = [{"kind": "missing", "name": r["name"], "text": r.get("text", "")[:30]} for r in missing]
    lay, sty, worst = [], [], []
    for m, a in pairs:
        dx = max(abs(m["x"] - a["x"]), abs(m["w"] - a["w"]))
        dy = max(abs(m["y"] - a["y"]), abs(m["h"] - a["h"]))
        ls = min(lin(dx, *tolerance(m["w"])), lin(dy, *tolerance(m["h"])))
        colours = {"bg": delta_e(m["bg"], a["bg"])}
        em, ea = _edge(m), _edge(a)
        if em or ea:  # a border on one side only: its colour against the other side's background
            colours["edge"] = delta_e(em or m["bg"], ea or a["bg"])
        # Text colour on one-line leaf regions only: text in a container belongs to its children.
        leaf = m["h"] <= 48 and not any(_inside(o, m) for o in m_regs)
        if leaf and (m.get("text") or a.get("text")):
            colours["ink"] = delta_e(m["fg"] if m.get("text") else m["bg"], a["fg"] if a.get("text") else a["bg"])
        marks = {k: lin(v, 3, 15) if k == "ink" else lin(v, 2, 12) for k, v in colours.items()}
        ss = min(marks.values())
        lay.append(ls)
        sty.append(ss)
        if ls == 0 or ss == 0:
            why = [f"{max(dx, dy):.0f} px off"] if ls == 0 else []
            why += [f"{k} colour dE {v:.0f}" for k, v in colours.items() if marks[k] == 0]
            defects.append({"kind": "broken", "name": m["name"], "why": ", ".join(why),
                            "mock": [round(m[k]) for k in "xywh"], "app": [round(a[k]) for k in "xywh"]})
        if ls < 1 or ss < 1:
            worst.append({"name": m["name"], "off_px": round(max(dx, dy), 1), "dE": round(max(colours.values()), 1)})
    defects += quality_defects(a_regs)
    layout = sum(lay) / len(lay) if lay else 0.0
    style = sum(sty) / len(sty) if sty else 0.0
    match = 100 * (WEIGHTS["structure"] * structure + WEIGHTS["layout"] * layout + WEIGHTS["style"] * style)
    cap = 100 - PENALTY * len(defects)
    sim = ssim(mock_png, app_png) if mock_png and app_png and mock_png.exists() and app_png.exists() else None
    worst.sort(key=lambda w: (-w["off_px"], -w["dE"]))
    return {"score": max(0.0, min(match, cap)), "match": round(match, 1), "cap": cap,
            "structure": round(100 * structure), "layout": round(100 * layout), "style": round(100 * style),
            "ssim": round(sim, 4) if sim is not None else None, "extras": extra_names,
            "defects": defects, "worst": worst[:8], "pairs": len(pairs)}


def worst_text(r: dict) -> str:
    """The region that moved or changed colour most, e.g. `.card-actions button` 6px dE 12."""
    if not r.get("worst"):
        return ""
    w = r["worst"][0]
    return f"`{w['name']}` {w['off_px']:g}px dE {w['dE']:g}"


def shown(score: float) -> str:
    """Never rounded up across the gate: 89.96 shows as 89.9."""
    return f"{math.floor(score * 10) / 10:g}"


def score_row(st: str, mock_dir: Path, real_dir: Path) -> dict:
    mj, aj = mock_dir / f"{st}.regions.json", real_dir / f"{st}.regions.json"
    if not mj.exists() or not aj.exists():
        return {"state": st, "score": 0, "error": "no mockup" if not mj.exists() else "no real render"}
    return {"state": st, **score_state(json.loads(mj.read_text()), json.loads(aj.read_text()), mock_dir / f"{st}.png", real_dir / f"{st}.panel.png")}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mock_dir")
    ap.add_argument("real_dir")
    ap.add_argument("--out", default="")
    ap.add_argument("--md", default="")
    ap.add_argument("--gate", type=float, default=GATE)
    ap.add_argument("--states", default="", help="comma list of states that must be scored (others in REAL_DIR too)")
    args = ap.parse_args()
    mock_dir, real_dir = Path(args.mock_dir), Path(args.real_dir)
    states = sorted(p.name[: -len(".regions.json")] for p in real_dir.glob("*.regions.json"))
    for s in filter(None, args.states.split(",")):
        if s not in states:
            states.append(s)
    # One process per core: decoding the pictures for SSIM in plain Python is nearly all of the time.
    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(score_row, states, repeat(mock_dir), repeat(real_dir), chunksize=4))
    bad = [r for r in rows if r["score"] < args.gate]
    lines = ["| State | Score | Structure | Layout | Style | SSIM | Defects | Worst region |", "|---|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: (r["score"], r["state"])):
        if "error" in r:
            lines.append(f"| {r['state']} | **0** | | | | | {r['error']} | |")
            continue
        ds = sorted({f"{d['kind']} {d['name']}" for d in r["defects"]})
        mark = f"**{shown(r['score'])}**" if r["score"] < args.gate else shown(r["score"])
        lines.append(f"| {r['state']} | {mark} | {r['structure']} | {r['layout']} | {r['style']} | {r['ssim'] if r['ssim'] is not None else ''} | "
                     f"{', '.join(ds[:4]) + (f' +{len(ds) - 4}' if len(ds) > 4 else '')} | {worst_text(r)} |")
    head = (f"UI fidelity vs approved mockups: {len(rows) - len(bad)}/{len(rows)} states at {args.gate}+"
            + (f", lowest {shown(min(r['score'] for r in rows))}" if rows else ""))
    md = head + "\n\n" + "\n".join(lines) + "\n"
    print(md)
    if args.md:
        Path(args.md).write_text(md)
    if args.out:
        Path(args.out).write_text(json.dumps({"gate": args.gate, "states": rows}, indent=1))
    return 1 if bad or not rows else 0


if __name__ == "__main__":
    sys.exit(main())
