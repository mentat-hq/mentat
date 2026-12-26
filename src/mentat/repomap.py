"""The code map in the first prompt: each source file with its classes and functions, by line number."""

from __future__ import annotations

import os
from pathlib import Path

from . import outline
from .workspace import SKIP_DIRS

_MAP_LATER = {"tests", "test", "bench", "benchmarks", "scripts", "examples", "docs", "fixtures"}


def repo_map(root: Path, max_files: int = 40, max_chars: int = 3000, max_scan: int = 5000,
             projects: list[str] | tuple[str, ...] = ()) -> str:
    """Code map with line numbers: per source file its length and its classes/functions (start line),
    methods of classes, and big template regions. Main source first, biggest files first, so the files
    a small model is most likely to get lost in are always on the map. Tests, bench and scripts come last.
    The walk stops after `max_scan` files: started in a home folder it used to read all of it (6 s on one computer).
    `projects`, repositories directly in root, share the map, so a big one doesn't push the others off it."""
    found = [_sources(root, root / name, max_scan // len(projects)) for name in projects]
    found = [files for files in (*found, _sources(root, root, max_scan, skip=projects)) if files]
    rows: dict[int, list[str]] = {}
    for left, i in zip(range(len(found), 0, -1), sorted(range(len(found)), key=lambda i: len(found[i]))):
        rows[i] = _rows(root, found[i][:max_files // left], max_chars // left)   # the smallest first: what it leaves goes on
        max_files -= len(rows[i])
        max_chars -= sum(len(row) + 1 for row in rows[i])
    entries = [row for i in sorted(rows) for row in rows[i]]
    if not entries:
        return ""
    return ("\nCode map (name:start line). For a BIG file, call outline(path) before reading it, then "
            "read only the range you need. Only edit functions that are on the map or in outline output:\n"
            + "\n".join(entries))


def _sources(root: Path, start: Path, max_scan: int, skip: list[str] | tuple[str, ...] = ()) -> list[Path]:
    """The source files below start, without root's folders in `skip`: main source first, the biggest first."""
    found: list[tuple[int, int, Path]] = []
    scanned = 0
    for dirpath, dirs, files in os.walk(start):
        scanned += len(files)
        if scanned > max_scan:
            break
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")
                         and not (d in skip and Path(dirpath) == root))
        rel_dir = Path(dirpath).relative_to(start).parts
        later = 1 if any(part in _MAP_LATER for part in rel_dir) else 0
        for fname in files:
            p = Path(dirpath) / fname
            if p.suffix.lower() not in (".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".go", ".rs"):
                continue
            try:
                size = p.stat().st_size
            except OSError:
                continue
            if size > 2_000_000:
                continue
            found.append((later, -size, p))
    return [p for *_, p in sorted(found)]


def _rows(root: Path, files: list[Path], max_chars: int) -> list[str]:
    entries, total = [], 0
    for p in files:
        try:
            src = p.read_text(errors="ignore")
            syms, regions = outline.symbols(p.name, src)
        except (OSError, ValueError, RecursionError):
            continue
        n_lines = src.count("\n") + 1
        big = n_lines > outline.BIG_FILE
        parts: list[str] = []
        for s in sorted(syms + regions, key=lambda s: s.start):
            if s.kind == "region":
                parts.append(f"{s.name} {s.start}-{s.end}")
            elif s.depth == 0 and not s.note:
                kids = [k for k in syms if k.depth == 1 and s.end and s.start < k.start <= s.end and not k.note]
                label = f"{'class ' if s.kind == 'class' else ''}{s.name}:{s.start}"
                if kids and (big or len(kids) <= 8):
                    shown = ", ".join(f"{k.name}:{k.start}" for k in kids[:24])
                    more = f", +{len(kids) - 24}" if len(kids) > 24 else ""
                    label += f" [{shown}{more}]"
                parts.append(label)
        rel = p.relative_to(root).as_posix()
        row = f"  {rel} ({n_lines} lines{', BIG' if big else ''}): {', '.join(parts[:30]) or '-'}"
        if total + len(row) > max_chars:
            row = row[:max(0, max_chars - total - 4)] + " ..."
            if len(row) < 60:
                break
        entries.append(row)
        total += len(row) + 1
        if total >= max_chars:
            break
    return entries
