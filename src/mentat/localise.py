"""Code-side pre-Turn-1 localisation (#431): resolve files, symbols, and nearest tests before a worker starts.

Deterministic Python lookup only (no model calls, bounded time/size). Returns '' when the request names no
recognizable files or code symbols so simple chat turns stay untouched.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from . import edittx, repomap, switches

_PATH_RX = re.compile(r"(?<![\w/.-])((?:[\w.-]+/)+[\w.-]+\.[A-Za-z0-9]{1,6})(?![\w/])")
_BARE_FILE_RX = re.compile(
    r"(?<![\w/.-])([A-Za-z0-9_-]+\.(?:py|js|mjs|cjs|ts|tsx|jsx|css|html|json))(?![\w/.-])"
)
_BACKTICK_RX = re.compile(r"`([A-Za-z_][A-Za-z0-9_.]{2,60})`")
_IDENT_RX = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*_[A-Za-z0-9_]+|[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]+)\b")
_CODE_EXTS = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".css", ".html", ".json"}
_SKIP_DIRS = {".git", ".mentat", ".venv", "venv", "node_modules", "__pycache__", ".worktrees", "dist", "build"}
_MAX_FILE_BYTES = 512_000


def _extract_paths(request: str) -> list[str]:
    seen: list[str] = []
    for m in _PATH_RX.finditer(request or ""):
        p = m.group(1).removeprefix("./")
        if p not in seen:
            seen.append(p)
    return seen[:6]


def _extract_symbols(request: str, paths: list[str]) -> list[str]:
    path_set = set(paths)
    seen: list[str] = []
    for rx in (_BACKTICK_RX, _IDENT_RX):
        for m in rx.finditer(request or ""):
            raw = m.group(1).strip(".")
            if not raw or raw in path_set or raw.endswith(tuple(_CODE_EXTS)):
                continue
            # Keep trailing segment only when it's a specific code identifier (snake_case or camelCase),
            # never a plain lowercase word from a dotted config key like `mentat.reviewer`.
            cands = [raw]
            if "." in raw:
                tail = raw.rsplit(".", 1)[-1]
                if "_" in tail or any(c.isupper() for c in tail):
                    cands.append(tail)
            for cand in cands:
                if len(cand) >= 3 and cand not in seen and not cand.isdigit():
                    seen.append(cand)
    return seen[:8]


def _iter_code_files(root: Path, limit: int = 400) -> list[Path]:
    out: list[Path] = []
    for base in (root / "src", root / "tests", root / "vscode-extension", root):
        if not base.is_dir():
            continue
        if base == root and out:
            break
        for dirpath, dirs, files in os.walk(base, followlinks=False):
            dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS and not d.startswith("."))
            dp = Path(dirpath)
            for fn in sorted(files):
                if len(out) >= limit:
                    return out
                p = dp / fn
                if p.suffix not in _CODE_EXTS or p.is_symlink():
                    continue
                try:
                    if p.stat().st_size > _MAX_FILE_BYTES:
                        continue
                except OSError:
                    continue
                out.append(p)
    return out


def _grep_lines(path: Path, sym: str, limit: int = 3) -> list[tuple[int, str]]:
    try:
        if path.stat().st_size > _MAX_FILE_BYTES:
            return []
        lines = path.read_text(errors="replace").splitlines()
    except OSError:
        return []
    hits: list[tuple[int, str]] = []
    rx = re.compile(rf"\b{re.escape(sym)}\b")
    for idx, ln in enumerate(lines, 1):
        if rx.search(ln):
            hits.append((idx, ln.strip()[:120]))
            if len(hits) >= limit:
                break
    return hits


def _extract_bare_files(request: str, explicit_paths: list[str]) -> list[str]:
    explicit_names = {Path(p).name for p in explicit_paths}
    seen: list[str] = []
    for m in _BARE_FILE_RX.finditer(request or ""):
        name = m.group(1)
        if name not in explicit_names and name not in seen:
            seen.append(name)
    return seen[:6]


def _resolve_bare_files(root: Path, bare_names: list[str], files: list[Path] | None = None) -> list[str]:
    """Resolve bare filenames like `agent.py` -> `src/mentat/agent.py`, preferring `src/` over `tests/`."""
    if not bare_names:
        return []
    candidates = files if files is not None else _iter_code_files(root)
    by_name: dict[str, list[str]] = {}
    for fp in candidates:
        try:
            rp = fp.resolve()
        except OSError:
            continue
        if root not in rp.parents or not rp.is_file():
            continue
        rel = fp.relative_to(root).as_posix()
        by_name.setdefault(fp.name, []).append(rel)

    def _pref(rel: str) -> tuple[int, int, str]:
        top = rel.split("/", 1)[0]
        if top == "src":
            tier = 0
        elif top == "tests":
            tier = 2
        else:
            tier = 1
        return (tier, rel.count("/"), rel)

    resolved: list[str] = []
    for name in bare_names:
        hits = by_name.get(name)
        if not hits:
            continue
        best = min(hits, key=_pref)
        if best not in resolved:
            resolved.append(best)
    return resolved


def locate(root: Path, request: str, max_lines: int = 60, *, use_repomap: bool | None = None) -> str:
    """Resolve named files, symbols, and nearest test files into a compact pre-Turn-1 reference block."""
    if not root or not (request or "").strip():
        return ""
    root = Path(root).resolve()
    if not root.is_dir():
        return ""
    want_repomap = switches.on("REPOMAP") if use_repomap is None else bool(use_repomap)
    paths = _extract_paths(request)
    bare_names = _extract_bare_files(request, paths)
    code_files: list[Path] | None = None
    if bare_names:
        code_files = _iter_code_files(root)
        for rel in _resolve_bare_files(root, bare_names, code_files):
            if rel not in paths:
                paths.append(rel)
    symbols = _extract_symbols(request, paths)
    out: list[str] = []
    found_syms: set[str] = set()
    listed_rels: list[str] = []
    test_hints: list[str] = []

    def _add_test_hint(fp: Path) -> str:
        tf = edittx.nearest_tests(root, fp)
        tf_rel = tf.relative_to(root).as_posix() if (tf and tf != fp and root in tf.parents) else ""
        if tf_rel and tf_rel not in test_hints:
            test_hints.append(tf_rel)
        return tf_rel

    for rel in paths[:4]:
        p = (root / rel).resolve()
        if not p.is_file() or (root not in p.parents):
            continue
        try:
            if p.stat().st_size > _MAX_FILE_BYTES:
                continue
            nlines = len(p.read_text(errors="replace").splitlines())
        except OSError:
            continue
        tf_rel = _add_test_hint(p)
        listed_rels.append(rel)
        out.append(f"- {rel} ({nlines} lines)" + (f" [nearest test: {tf_rel}]" if tf_rel else ""))
        for sym in symbols:
            hits = _grep_lines(p, sym, limit=2)
            if hits:
                found_syms.add(sym)
                for lno, text in hits:
                    out.append(f"    L{lno}: {text}")

    remaining = [s for s in symbols if s not in found_syms][:4]
    if remaining:
        files = code_files if code_files is not None else _iter_code_files(root)
        for sym in remaining:
            def_rx = re.compile(
                rf'^\s*(?:def|class|async\s+def|function)\s+{re.escape(sym)}\b'
                rf'|^\s*{re.escape(sym)}\s*='
                rf'|^\s*"{re.escape(sym)}"\s*:'
            )
            matches: list[str] = []
            for fp in files:
                try:
                    lines = fp.read_text(errors="replace").splitlines()
                except OSError:
                    continue
                for idx, ln in enumerate(lines, 1):
                    if def_rx.search(ln):
                        rel = fp.relative_to(root).as_posix()
                        matches.append(f"{rel}:L{idx}: {ln.strip()[:100]}")
                        if rel not in listed_rels:
                            listed_rels.append(rel)
                        _add_test_hint(fp)
                        break
                if len(matches) >= 3:
                    break
            if matches:
                out.append(f"- symbol `{sym}`:")
                for m in matches:
                    out.append(f"    {m}")

    if want_repomap:
        ranked = repomap.rank(root, request, top_k=6)
        graph = repomap.build(root) if ranked else None
        extra_lines: list[str] = []
        for rel, _score in ranked:
            if rel in listed_rels:
                continue
            p = (root / rel).resolve()
            if not p.is_file() or (root not in p.parents):
                continue
            listed_rels.append(rel)
            tf_rel = _add_test_hint(p)
            node = graph.nodes.get(rel) if graph else None
            nlines = node.nlines if node else 0
            top_syms = [f"{s.name} L{s.start}" for s in (node.symbols if node else []) if s.depth == 0][:6]
            sym_note = f" — {', '.join(top_syms)}" if top_syms else ""
            test_note = f" [nearest test: {tf_rel}]" if tf_rel else ""
            extra_lines.append(f"- {rel} ({nlines} lines){test_note}{sym_note}")
        if extra_lines:
            out.extend(extra_lines)

    if test_hints:
        out.append(f"- related test files: {', '.join(test_hints[:6])}")
    return "\n".join(out[:max_lines])
