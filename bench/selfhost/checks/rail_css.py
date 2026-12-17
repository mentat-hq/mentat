"""Checks for the dots rail CSS (vscode-extension/media/rail.css).

    python3 rail_css.py amber|circles|no-shift [path/to/rail.css]

amber:    inactive dots use --m-sand, the active dot uses --m-spice, no --vscode-foreground in dots rules.
circles:  every dots rule that sets a size has width == height and border-radius 50%.
no-shift: the active dot keeps the inactive dot's box (same width/height, no margin/left/translate),
          so its centre doesn't move; growing is only allowed with transform: scale().
"""

from __future__ import annotations

import re
import sys
from pathlib import Path


def rules(css: str) -> list[tuple[list[str], dict[str, str]]]:
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        sels = [" ".join(s.split()) for s in sel.split(",")]
        decls = {}
        for d in body.split(";"):
            if ":" in d:
                k, v = d.split(":", 1)
                decls[k.strip().lower()] = " ".join(v.split())
        out.append((sels, decls))
    return out


def merged(rs, want) -> dict[str, str]:
    """Declarations that apply to selector `want` from rules naming it exactly (later wins)."""
    acc: dict[str, str] = {}
    for sels, decls in rs:
        if want in sels:
            acc.update(decls)
    return acc


def px(v: str | None) -> float | None:
    m = re.fullmatch(r"(\d+(?:\.\d+)?)px", (v or "").strip())
    return float(m.group(1)) if m else None


def main() -> int:
    mode = sys.argv[1]
    path = Path(sys.argv[2] if len(sys.argv) > 2 else "vscode-extension/media/rail.css")
    rs = rules(path.read_text())
    base = merged(rs, ".rail-dots .turn-dot")
    act = merged(rs, ".rail-dots .turn-dot.active")
    errs = []
    if not base:
        errs.append("no .rail-dots .turn-dot rule")
    if mode == "amber":
        bg = base.get("background-color", base.get("background", ""))
        abg = act.get("background-color", act.get("background", ""))
        if "--m-sand" not in bg:
            errs.append(f"inactive dot background is {bg!r}, want var(--m-sand)")
        if "--m-spice" not in abg:
            errs.append(f"active dot background is {abg!r}, want var(--m-spice)")
        for sels, decls in rs:
            if any(s.startswith(".rail-dots") for s in sels) and any("--vscode-foreground" in v for v in decls.values()):
                errs.append(f"{sels[0]} still uses --vscode-foreground")
    elif mode == "circles":
        for name, d in (("inactive", base), ("active", {**base, **act})):
            w, h = px(d.get("width")), px(d.get("height"))
            if w is None or h is None or w != h:
                errs.append(f"{name} dot is {d.get('width')} x {d.get('height')}, want equal sizes")
            if d.get("border-radius") not in ("50%", "999px", "9999px"):
                errs.append(f"{name} dot border-radius is {d.get('border-radius')!r}, want 50%")
        bg = base.get("background-color", "") + act.get("background-color", "")
        if "--m-sand" not in bg or "--m-spice" not in bg:
            errs.append("amber colors (--m-sand / --m-spice) were lost")
    elif mode == "no-shift":
        full = {**base, **act}
        for k in ("width", "height"):
            if px(full.get(k)) != px(base.get(k)):
                errs.append(f"active {k} {full.get(k)} differs from inactive {base.get(k)}")
        for k in ("margin", "margin-left", "left", "right", "padding", "padding-left"):
            if k in act and act[k] not in ("0", "0px"):
                errs.append(f"active dot sets {k}: {act[k]}")
        if "translate" in act.get("transform", ""):
            errs.append("active dot is translated")
        if "--m-spice" not in full.get("background-color", "") and "--m-spice" not in full.get("background", ""):
            pass  # color is another task's concern
    else:
        print(f"unknown mode {mode}")
        return 2
    for e in errs:
        print("FAIL:", e)
    if not errs:
        print("ok:", mode)
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
