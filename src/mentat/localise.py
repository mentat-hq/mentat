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
_MOD_REF_RX = re.compile(
    r"(?<!`)`(?:([a-z_][a-z0-9_]*)\.)?([a-z_][a-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)(?:\([^`\n]*\)|\s*=(?!=)\s*[^`\n]+)?`(?!`)"
)
_LOWER_IDENT_RX = re.compile(r"^[a-z_][a-z0-9_]*$")
_NON_MODULE_PREFIXES = frozenset({
    "self", "cls", "super", "os", "sys", "re", "json", "path", "file", "git", "uv", "node", "npm",
    "pytest", "python", "http", "https", "www", "env", "str", "dict", "list", "set", "int", "float",
    "bool", "type", "object", "subprocess", "pathlib", "typing", "dataclasses", "threading", "time",
    "datetime", "math", "random", "logging", "argparse", "unittest", "asyncio", "shutil", "tempfile",
    "itertools", "functools", "collections", "inspect", "ast", "copy", "io", "abc", "enum", "uuid",
    "hashlib", "base64", "urllib", "socket", "ssl", "sqlite3", "csv", "xml", "html", "email",
    "zipfile", "tarfile", "gzip", "glob", "fnmatch", "shlex", "signal", "errno", "stat", "fcntl",
    "platform", "importlib", "traceback", "warnings", "contextlib",
})
_FILE_EXT_NAMES = frozenset({
    "py", "js", "mjs", "cjs", "ts", "tsx", "jsx", "css", "html", "json", "jsonl", "md", "txt", "yml",
    "yaml", "toml", "sh", "ps1", "sql", "log", "patch", "diff", "png", "svg", "webp", "vsix", "lock",
    "cfg", "ini", "env", "exe", "bat", "cmd",
    "csv", "xml", "db", "sqlite", "sqlite3", "sock", "tar", "zip", "gz", "pyc", "pdf", "jpg", "jpeg",
    "gif", "ico", "wasm", "map", "bak", "orig", "rej", "swp", "tmp", "out", "pid",
})
_CODE_EXTS = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".css", ".html", ".json"}
_PRIMED_CODE_DIRS = ("src", "tests", "vscode-extension")
_PRIMED_CODE_DIR_SET = frozenset(_PRIMED_CODE_DIRS)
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
    for base in (*(root / d for d in _PRIMED_CODE_DIRS), root):
        if not base.is_dir():
            continue
        for dirpath, dirs, files in os.walk(base, followlinks=False):
            dp = Path(dirpath)
            skip = _SKIP_DIRS | _PRIMED_CODE_DIR_SET if (base == root and dp == root) else _SKIP_DIRS
            dirs[:] = sorted(
                d for d in dirs if d not in skip and not d.startswith(".") and not (dp / d).is_symlink()
            )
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


def _iter_py_files(root: Path, limit: int = 5000) -> list[Path]:
    root_resolved = Path(root).resolve()
    out: list[Path] = []
    primed = ("src", "tests")
    primed_set = frozenset(primed)
    for base in (*(root_resolved / d for d in primed), root_resolved):
        if not base.is_dir():
            continue
        for dirpath, dirs, files in os.walk(base, followlinks=False):
            dp = Path(dirpath)
            skip = _SKIP_DIRS | primed_set if (base == root_resolved and dp == root_resolved) else _SKIP_DIRS
            dirs[:] = sorted(
                d for d in dirs if d not in skip and not d.startswith(".") and not (dp / d).is_symlink()
            )
            for fn in sorted(files):
                if len(out) >= limit:
                    return out
                if not fn.endswith(".py"):
                    continue
                p = dp / fn
                if p.is_symlink():
                    continue
                try:
                    rp = p.resolve()
                    if root_resolved not in rp.parents or not rp.is_file() or rp.stat().st_size > _MAX_FILE_BYTES:
                        continue
                except OSError:
                    continue
                out.append(p)
    return out


def _has_json_key(code_files: list[Path], key: str, cache: dict[Path, str]) -> bool:
    pat = re.compile(rf'"{re.escape(key)}"\s*:')
    for fp in code_files:
        if fp.suffix != ".json":
            continue
        if fp not in cache:
            try:
                cache[fp] = fp.read_text(errors="replace")
            except OSError:
                cache[fp] = ""
        if pat.search(cache[fp]):
            return True
    return False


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


def extract_module_refs(text: str) -> list[tuple[str | None, str, str]]:
    """Extract unique backticked ``<mod>.<sym>`` / ``<pkg>.<mod>.<sym>`` references from text."""
    seen: list[tuple[str | None, str, str]] = []
    for m in _MOD_REF_RX.finditer(text or ""):
        pkg, mod, sym = m.group(1), m.group(2), m.group(3)
        if (pkg or mod) in _NON_MODULE_PREFIXES or mod in {"self", "cls", "super"}:
            continue
        if sym.lower() in _FILE_EXT_NAMES:
            continue
        ref = (pkg, mod, sym)
        if ref not in seen:
            seen.append(ref)
    return seen


def _is_test_path(rel: str) -> bool:
    parts = rel.split("/")
    return "tests" in parts[:-1] or "test" in parts[:-1]


def resolve_module_file(
    root: Path,
    pkg: str | None,
    mod: str,
    code_files: list[str] | None = None,
) -> str | None:
    """Resolve a Python module name to a unique relative POSIX path under root, or None if missing/ambiguous."""
    if not mod or "/" in mod or "\\" in mod or (pkg is not None and ("/" in pkg or "\\" in pkg)):
        return None
    root = Path(root).resolve()
    if code_files is None:
        files = [fp.relative_to(root).as_posix() for fp in _iter_py_files(root)]
    else:
        files = [
            fp.relative_to(root).as_posix() if isinstance(fp, Path) else str(fp).replace("\\", "/").removeprefix("./")
            for fp in code_files
        ]
    exact = f"{pkg}/{mod}.py" if pkg else f"{mod}.py"
    suffix = f"/{exact}"
    matches = list(dict.fromkeys(rel for rel in files if rel == exact or rel.endswith(suffix)))
    non_test = [rel for rel in matches if not _is_test_path(rel)]
    pool = non_test if non_test else matches
    return pool[0] if len(pool) == 1 else None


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
    mod_refs = extract_module_refs(request)
    code_files: list[Path] | None = None
    mod_syms_by_rel: dict[str, list[str]] = {}
    if bare_names or mod_refs:
        code_files = _iter_code_files(root)
        if bare_names:
            for rel in _resolve_bare_files(root, bare_names, code_files):
                if rel not in paths:
                    paths.append(rel)
        if mod_refs:
            py_rel_files = [fp.relative_to(root).as_posix() for fp in _iter_py_files(root)]
            json_cache: dict[Path, str] = {}
            for pkg, mod, sym in mod_refs:
                if pkg is None and _LOWER_IDENT_RX.match(sym):
                    pkg_mod_rel = resolve_module_file(root, mod, sym, py_rel_files)
                    if pkg_mod_rel:
                        if not _has_json_key(code_files, f"{mod}.{sym}", json_cache) and pkg_mod_rel not in paths:
                            paths.append(pkg_mod_rel)
                        continue
                rel = resolve_module_file(root, pkg, mod, py_rel_files)
                if rel:
                    if rel not in paths:
                        paths.append(rel)
                    syms_for_rel = mod_syms_by_rel.setdefault(rel, [])
                    if sym not in syms_for_rel:
                        syms_for_rel.append(sym)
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
        mod_syms = mod_syms_by_rel.get(rel, ())
        mod_syms_set = set(mod_syms)
        file_syms = list(symbols)
        for sym in mod_syms:
            if sym not in file_syms:
                file_syms.append(sym)
        missing_mod_syms: list[str] = []
        for sym in file_syms:
            hits = _grep_lines(p, sym, limit=2)
            if hits:
                found_syms.add(sym)
                for lno, text in hits:
                    out.append(f"    L{lno}: {text}")
            elif sym in mod_syms_set:
                missing_mod_syms.append(sym)
        if missing_mod_syms:
            from . import checks as checks_mod
            aff_syms = {sym for _p, _m, sym in checks_mod._extract_affirmative_refs(request)}
            missing_mod_syms = [s for s in missing_mod_syms if s in aff_syms]
        if missing_mod_syms:
            names = ", ".join(f"`{s}`" for s in missing_mod_syms[:4])
            out.append(f"    note: {names} not in {rel} yet — if adding, define at module top level (not on a class)")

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
