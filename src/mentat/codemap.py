"""Code map: a symbol index the worker asks instead of grepping (switch: MENTAT_CODE_MAP=1, default off).

`find_symbol(name)` answers "where is X defined and who uses it" in one call: definitions with their line
ranges (from outline.symbols) and up to a dozen call sites. The index is built on first use and refreshed
per file by mtime, so edits made during the task show up on the next query. Stdlib only, local only.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from . import outline as outline_mod

SOURCE_EXT = (".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rs", ".css", ".md")
SKIP = {".git", "node_modules", ".venv", "venv", "__pycache__", ".mypy_cache", ".pytest_cache", "dist",
        "build", ".tox", ".ruff_cache"}
MAX_FILES = 3000
MAX_BYTES = 1_500_000
MAX_DEFS = 8
MAX_USES = 12
_IDENT = re.compile(r"^[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)?$")
_GREP_RX = re.compile(r"""^\s*(?:grep|rg|git\s+grep)\b(?:\s+-[\w-]+)*\s+(?:-e\s+)?(['"]?)([A-Za-z_$][\w$]*)\1(?:\s|$)""")


def enabled() -> bool:
    return os.environ.get("MENTAT_CODE_MAP", "").strip().lower() in ("1", "on", "true", "yes")


@dataclass
class Def:
    name: str
    kind: str
    path: str
    start: int
    end: int | None
    parent: str = ""


class CodeMap:
    def __init__(self, root: Path):
        self.root = root
        self.files: dict[str, tuple[float, list[Def], list[str]]] = {}  # rel -> (mtime, defs, lines)

    def _walk(self):
        n = 0
        for dirpath, dirs, files in os.walk(self.root):
            dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
            for f in sorted(files):
                if f.endswith(SOURCE_EXT):
                    n += 1
                    if n > MAX_FILES:
                        return
                    yield Path(dirpath) / f

    def refresh(self) -> None:
        seen = set()
        for p in self._walk():
            rel = p.relative_to(self.root).as_posix()
            seen.add(rel)
            try:
                st = p.stat()
            except OSError:
                continue
            if st.st_size > MAX_BYTES:
                continue
            old = self.files.get(rel)
            if old and old[0] == st.st_mtime:
                continue
            try:
                text = p.read_text(errors="replace")
            except OSError:
                continue
            defs: list[Def] = []
            if not rel.endswith((".css", ".md")):
                try:
                    syms, _ = outline_mod.symbols(p.name, text)
                except (ValueError, SyntaxError, RecursionError):
                    syms = []
                parents: list = []
                for s in sorted(syms, key=lambda s: (s.start, s.depth)):
                    while parents and (parents[-1].depth >= s.depth or (parents[-1].end and s.start > parents[-1].end)):
                        parents.pop()
                    if not s.note:
                        defs.append(Def(s.name, s.kind, rel, s.start, s.end, parents[-1].name if parents else ""))
                    parents.append(s)
            self.files[rel] = (st.st_mtime, defs, text.splitlines())
        for rel in list(self.files):
            if rel not in seen:
                del self.files[rel]

    def defs(self, name: str) -> list[Def]:
        want_parent, _, want = name.rpartition(".")
        out = []
        for _, defs, _ in self.files.values():
            for d in defs:
                if d.name == want and (not want_parent or d.parent == want_parent):
                    out.append(d)
        out.sort(key=lambda d: (d.path.startswith(("tests/", "bench/", "scripts/")), d.path, d.start))
        return out

    def similar(self, name: str, limit: int = 8) -> list[Def]:
        low = name.rpartition(".")[2].lower()
        hits = [d for _, defs, _ in self.files.values() for d in defs if low in d.name.lower()]
        hits.sort(key=lambda d: (len(d.name), d.path))
        return hits[:limit]

    def uses(self, name: str, skip: set[tuple[str, int]]) -> tuple[list[str], int]:
        bare = name.rpartition(".")[2]
        rx = re.compile(r"(?<![\w$])" + re.escape(bare) + r"(?![\w$])")
        out, total = [], 0
        order = sorted(self.files, key=lambda r: (r.startswith(("tests/", "bench/", "scripts/")), r))
        for rel in order:
            for i, line in enumerate(self.files[rel][2], 1):
                if (rel, i) in skip or not rx.search(line):
                    continue
                total += 1
                if len(out) < MAX_USES:
                    out.append(f"{rel}:{i}: {line.strip()[:100]}")
        return out, total

    def find(self, name: str) -> str:
        name = str(name or "").strip().strip("`'\"()")
        if not _IDENT.match(name):
            return ("error: [fix-arg] find_symbol takes one code name, like remember_options or Agent.trim "
                    "(no spaces or regex). For text, use search.")
        self.refresh()
        defs = self.defs(name)
        if not defs:
            near = self.similar(name)
            if not near:
                uses, total = self.uses(name, set())
                if not uses:
                    return f"{name}: not defined or used anywhere in the project's source files."
                return (f"{name}: no definition found (not a function/class/method here). Used {total} time(s):\n"
                        + "\n".join(uses))
            return (f"{name}: no exact definition. Similar names:\n"
                    + "\n".join(self._fmt(d) for d in near))
        lines = [self._fmt(d) for d in defs[:MAX_DEFS]]
        if len(defs) > MAX_DEFS:
            lines.append(f"(+{len(defs) - MAX_DEFS} more definitions)")
        uses, total = self.uses(name, {(d.path, d.start) for d in defs})
        head = f"{name}: defined at\n" + "\n".join(lines)
        if not uses:
            return head + "\nNo other uses found."
        more = f" (showing {len(uses)} of {total})" if total > len(uses) else ""
        return head + f"\nUsed at{more}:\n" + "\n".join(uses)

    @staticmethod
    def _fmt(d: Def) -> str:
        where = f"{d.path}:{d.start}" + (f"-{d.end}" if d.end else "")
        owner = f" (in {d.parent})" if d.parent else ""
        return f"  {where} {d.kind} {d.name}{owner}"

    def grep_hint(self, command: str) -> str:
        """For a plain grep of a code name, a one-line pointer to where it is defined (prepended to the output)."""
        m = _GREP_RX.match(command or "")
        if not m:
            return ""
        name = m.group(2)
        self.refresh()
        defs = self.defs(name)
        if not defs:
            return ""
        where = ", ".join(f"{d.path}:{d.start}" for d in defs[:3])
        return f"(code map: {name} is defined at {where}. find_symbol('{name}') also lists its uses in one call.)\n"
