"""Theme check: UI code takes its colours from the palette, never from a literal.

A project opts in with `.mentat/theme.json`:

    {"files": ["vscode-extension/media/*.css", "vscode-extension/media/*.js"],
     "palette": ["vscode-extension/media/palette.css"],        # the only place literal colours may live
     "pinned": {"--m-spice": "--mode-accent"},                 # a token that must be reached through another
     "hint": "use var(--mode-accent) or a palette token",
     "baseline": ".mentat/theme-baseline.json"}                # colours that were there before the rule

In the files it names, a hex colour, an rgb()/hsl() call, or a pinned token used directly is a violation. A line
with `theme-ok` in a comment is skipped (say why on that line). The baseline counts the old violations per file
and colour, so the rule holds for everything new while the old ones are cleaned up; it may only shrink.

One checker, two callers: the project's test suite (`check_project`, or `python -m mentat.themecheck`), and
mentat's own edit check, which tells the model "THEME: ..." the moment an edit adds a colour (`edit_note`).
"""

from __future__ import annotations

import fnmatch
import json
import re
import sys
from collections import Counter
from pathlib import Path

CONFIG = ".mentat/theme.json"
HEX = re.compile(r"(?<![\w&])#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b")
FUNC = re.compile(r"\b(?:rgba?|hsla?)\([^()]*\)")
MAX_SHOWN = 6


def load_config(root: Path) -> dict | None:
    """The project's theme rule, or None when it has none (then nothing is checked)."""
    try:
        cfg = json.loads((root / CONFIG).read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(cfg, dict) or not isinstance(cfg.get("files"), list):
        return None
    return cfg


def covers(cfg: dict, rel: str) -> bool:
    if any(fnmatch.fnmatch(rel, g) for g in cfg.get("palette", [])):
        return False
    return any(fnmatch.fnmatch(rel, g) for g in cfg["files"])


def _pinned_patterns(cfg: dict) -> list[tuple[re.Pattern, str, str]]:
    out = []
    for token, through in (cfg.get("pinned") or {}).items():
        t, v = re.escape(token), re.escape(through)
        # Fine: as the fallback of the token it must go through, or on the line that defines that token.
        pat = re.compile(rf"(?<!{v},\s)(?<!{v},)var\(\s*{t}\s*\)")
        out.append((pat, token, through))
    return out


def violations(cfg: dict, text: str) -> list[tuple[int, str, str]]:
    """(line number, the offending text, what to use instead) for every literal colour or pinned token."""
    hint = str(cfg.get("hint") or "use a palette token")
    pinned = _pinned_patterns(cfg)
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        if "theme-ok" in line:
            continue
        for m in HEX.finditer(line):
            out.append((n, m.group(0).lower(), hint))
        for m in FUNC.finditer(line):
            out.append((n, re.sub(r"\s+", "", m.group(0).lower()), hint))
        for pat, token, through in pinned:
            if re.search(rf"{re.escape(through)}\s*:", line):
                continue
            for _ in pat.finditer(line):
                out.append((n, f"var({token})", f"use var({through})"))
    return out


def new_violations(cfg: dict, before: str | None, after: str) -> list[tuple[int, str, str]]:
    """Violations in `after` beyond what `before` already had (counted per colour, so moving a line is free)."""
    left = Counter(tok for _n, tok, _h in violations(cfg, before or ""))
    out = []
    for n, tok, hint in violations(cfg, after):
        if left[tok] > 0:
            left[tok] -= 1
        else:
            out.append((n, tok, hint))
    return out


def edit_note(root: Path, path: Path, old: str | None, new: str) -> str:
    """For mentat's edit check: '' or a THEME note naming each colour this edit added."""
    cfg = load_config(root)
    try:
        rel = path.relative_to(root).as_posix()
    except ValueError:
        return ""
    if cfg is None or not covers(cfg, rel):
        return ""
    found = new_violations(cfg, old, new)
    if not found:
        return ""
    lines = [f"  line {n} uses {tok}: {hint}" for n, tok, hint in found[:MAX_SHOWN]]
    if len(found) > MAX_SHOWN:
        lines.append(f"  and {len(found) - MAX_SHOWN} more")
    return (f"\nTHEME: this edit to {rel} added {len(found)} hard-coded colour{'s' if len(found) != 1 else ''}. "
            f"This project's UI takes every colour from its palette. Fix now:\n" + "\n".join(lines))


def _files(root: Path, cfg: dict) -> list[str]:
    seen = set()
    for g in cfg["files"]:
        for p in root.glob(g):
            rel = p.relative_to(root).as_posix()
            if p.is_file() and covers(cfg, rel):
                seen.add(rel)
    return sorted(seen)


def counts(root: Path, cfg: dict) -> dict[str, dict[str, int]]:
    out = {}
    for rel in _files(root, cfg):
        c = Counter(tok for _n, tok, _h in violations(cfg, (root / rel).read_text(errors="replace")))
        if c:
            out[rel] = dict(sorted(c.items()))
    return out


def load_baseline(root: Path, cfg: dict) -> dict[str, dict[str, int]]:
    name = cfg.get("baseline")
    if not name:
        return {}
    try:
        data = json.loads((root / name).read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def check_project(root: Path) -> list[str]:
    """One line per colour that is in the files but not in the baseline. Empty means the rule holds."""
    cfg = load_config(root)
    if cfg is None:
        return []
    base = load_baseline(root, cfg)
    problems = []
    for rel in _files(root, cfg):
        left = Counter(base.get(rel, {}))
        for n, tok, hint in violations(cfg, (root / rel).read_text(errors="replace")):
            if left[tok] > 0:
                left[tok] -= 1
            else:
                problems.append(f"{rel}:{n}: {tok}: {hint}")
    return problems


def baseline_growth(old: dict, new: dict) -> list[str]:
    """Entries of `new` that are not in `old` or count more: a baseline may only shrink."""
    out = []
    for rel, toks in new.items():
        for tok, n in toks.items():
            if n > old.get(rel, {}).get(tok, 0):
                out.append(f"{rel}: {tok} x{n} (was {old.get(rel, {}).get(tok, 0)})")
    return out


def main(argv: list[str]) -> int:
    root = Path.cwd()
    cfg = load_config(root)
    if cfg is None:
        print(f"no {CONFIG} here: nothing to check")
        return 0
    if "--shrink-baseline" in argv:   # after cleaning colours up: drop what is gone, never add
        now, base = counts(root, cfg), load_baseline(root, cfg)
        kept = {rel: {t: min(n, now.get(rel, {}).get(t, 0)) for t, n in toks.items()} for rel, toks in base.items()}
        kept = {rel: {t: n for t, n in toks.items() if n > 0} for rel, toks in kept.items()}
        kept = {rel: toks for rel, toks in kept.items() if toks}
        (root / cfg["baseline"]).write_text(json.dumps(kept, indent=1, sort_keys=True) + "\n")
        print(f"baseline now holds {sum(sum(t.values()) for t in kept.values())} old colours")
        return 0
    problems = check_project(root)
    for p in problems:
        print(p)
    print(f"theme check: {len(problems)} hard-coded colour{'s' if len(problems) != 1 else ''} outside the palette")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
