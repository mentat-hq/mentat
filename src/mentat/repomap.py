"""Deterministic, stdlib-only repository map and BM25 + import-graph file ranker (#432).

Read-only and offline: walks code files under a project root, extracts symbols via `outline.symbols()`,
builds a directed Python/JS import graph, caches per `(root, git HEAD, mtime fingerprint)`, and ranks
files for a natural-language or symbol query using BM25 plus 1-hop import-neighbor propagation.
"""

from __future__ import annotations

import ast
import math
import os
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from . import outline
from .workspace import SKIP_DIRS

_MAP_LATER = {"tests", "test", "bench", "benchmarks", "scripts", "examples", "docs", "fixtures"}

_CODE_EXTS = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".css", ".html"}
_SKIP_DIRS = {".git", ".mentat", ".venv", "venv", "node_modules", "__pycache__", ".worktrees", "dist", "build"}
_MAX_FILE_BYTES = 512_000
_CACHE_MAX = 4

_TEST_PATH_RX = re.compile(r"(^|/)(tests?/|test_[^/]*$|[^/]*_test\.\w+$|[^/]*\.test\.\w+$|[^/]*\.spec\.\w+$)")
_WORD_RX = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
_CAMEL_1 = re.compile(r"([a-z0-9])([A-Z])")
_CAMEL_2 = re.compile(r"([A-Z]+)([A-Z][a-z])")
_JS_IMPORT_RX = re.compile(
    r"""(?:import\s+(?:[^'"]+\s+from\s+)?|export\s+[^'"]+\s+from\s+|require\s*\(\s*)['"]([^'"]+)['"]"""
)

_STOPWORDS = frozenset({
    "a", "an", "the", "and", "or", "for", "of", "to", "in", "on", "at", "by", "as", "is", "be", "it",
    "that", "this", "these", "those", "with", "from", "are", "was", "were", "been", "being",
    "have", "has", "had", "not", "no", "but", "can", "will", "into", "onto", "when", "then", "than",
    "also", "only", "its", "all", "any", "one", "two", "three", "more", "most", "some", "such",
    "do", "does", "did", "done", "doesn", "don", "isn", "aren", "won", "would", "should", "could",
    "must", "may", "might", "each", "every", "other", "another", "same", "just", "like", "still",
    "before", "after", "over", "under", "about", "while", "where", "which", "what", "who", "how", "why",
    "there", "here", "their", "them", "they", "you", "your", "our", "we", "he", "she", "him", "her",
    "out", "off", "up", "down", "new", "old", "now", "so", "if", "else", "elif", "very", "too",
    "make", "made", "use", "used", "using", "uses", "see", "get", "gets", "got", "set", "sets",
    "put", "puts", "add", "adds", "added", "fix", "fixes", "fixed", "change", "changes", "changed",
    "update", "updates", "updated", "keep", "keeps", "kept", "let", "lets", "give", "gives", "given",
    "take", "takes", "taken", "need", "needs", "want", "wants", "try", "tries", "work", "works",
    "return", "returns", "returned", "true", "false", "none", "null", "undefined", "self", "cls",
    "def", "class", "import", "pass", "except", "finally", "raise", "yield", "lambda", "async", "await",
    "const", "var", "function", "export", "default", "str", "int", "float", "bool", "list", "dict",
    "tuple", "path", "file", "files", "line", "lines", "text", "string", "code", "result", "results",
    "value", "values", "name", "names", "item", "items", "first", "last", "next", "back", "left",
    "right", "part", "parts", "way", "time", "good", "well", "ok", "yes", "hello", "hi", "thanks",
    "please", "continue", "again", "already", "always", "never", "both", "instead", "without", "because",
    "example", "following", "above", "below", "between", "through", "during", "until", "since",
})


@dataclass
class FileNode:
    rel: str
    tokens: list[str]
    symbols: list[outline.Sym]
    imports: list[str] = field(default_factory=list)
    imported_by: list[str] = field(default_factory=list)
    nlines: int = 0


@dataclass
class RepoGraph:
    root: Path
    nodes: dict[str, FileNode]
    _tf: dict[str, Counter[str]] = field(default_factory=dict, repr=False)
    _df: dict[str, int] = field(default_factory=dict, repr=False)
    _dl: dict[str, int] = field(default_factory=dict, repr=False)
    _avgdl: float = field(default=1.0, repr=False)


_CACHE: dict[tuple[str, str, tuple[tuple[str, int, int], ...]], RepoGraph] = {}


def _is_test_rel(rel: str) -> bool:
    return bool(_TEST_PATH_RX.search(rel))


def _singular(tok: str) -> str:
    if len(tok) > 4 and tok.endswith("s") and not tok.endswith(("ss", "us", "is")):
        return tok[:-1]
    return ""


def _tokenize(text: str) -> list[str]:
    """Extract lowercase sub-tokens (snake_case + camelCase + whole identifier), dropping stopwords."""
    out: list[str] = []
    for m in _WORD_RX.finditer(text or ""):
        raw = m.group(0)
        low_raw = raw.lower()
        # Keep compound identifiers intact alongside their sub-tokens for high-IDF exact hits.
        has_split = ("_" in raw) or (any(c.isupper() for c in raw[1:]) and any(c.islower() for c in raw))
        if has_split and len(low_raw) >= 3 and low_raw not in _STOPWORDS:
            out.append(low_raw)
        for seg in raw.split("_"):
            if not seg:
                continue
            spaced = _CAMEL_2.sub(r"\1 \2", _CAMEL_1.sub(r"\1 \2", seg))
            for part in spaced.split():
                w = part.lower()
                if len(w) < 2 or w in _STOPWORDS:
                    continue
                out.append(w)
                sing = _singular(w)
                if sing and sing not in _STOPWORDS:
                    out.append(sing)
    return out


def _git_head(root: Path) -> str:
    """Read HEAD sha without spawning git; returns '' outside git repos."""
    git_entry = root / ".git"
    try:
        if git_entry.is_file():
            line = git_entry.read_text(errors="replace").strip()
            if line.startswith("gitdir:"):
                gd = Path(line.split(":", 1)[1].strip())
                git_dir = gd if gd.is_absolute() else (root / gd).resolve()
            else:
                return ""
        elif git_entry.is_dir():
            git_dir = git_entry
        else:
            return ""
        head = (git_dir / "HEAD").read_text(errors="replace").strip()
        if head.startswith("ref:"):
            ref = head.split(":", 1)[1].strip()
            ref_path = git_dir / ref
            if ref_path.is_file():
                return ref_path.read_text(errors="replace").strip()
            return ref
        return head
    except OSError:
        return ""


def _discover_files(root: Path, limit: int = 400) -> list[tuple[Path, str, int, int]]:
    """Return [(path, rel, mtime_ns, size), ...] prioritizing source dirs over tests."""
    found: list[tuple[int, str, Path, int, int]] = []
    for dirpath, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS and not d.startswith("."))
        dp = Path(dirpath)
        rel_dir = dp.relative_to(root).as_posix()
        top = "" if rel_dir == "." else rel_dir.split("/", 1)[0]
        if top == "src":
            tier = 0
        elif top == "vscode-extension":
            tier = 1
        elif top == "tests":
            tier = 3
        else:
            tier = 2
        for fn in sorted(files):
            if fn.startswith("."):
                continue
            p = dp / fn
            if p.suffix.lower() not in _CODE_EXTS:
                continue
            if p.is_symlink():
                try:
                    rp = p.resolve()
                except OSError:
                    continue
                if root not in rp.parents or not rp.is_file():
                    continue
            else:
                rp = p
            try:
                st = rp.stat()
            except OSError:
                continue
            if st.st_size > _MAX_FILE_BYTES:
                continue
            rel = fn if rel_dir == "." else f"{rel_dir}/{fn}"
            found.append((tier, rel, rp, st.st_mtime_ns, st.st_size))
    found.sort(key=lambda item: (item[0], item[1]))
    return [(rp, rel, mtime_ns, size) for _, rel, rp, mtime_ns, size in found[:limit]]


def _build_py_module_index(rels: list[str]) -> dict[str, str]:
    """Map dotted Python module names (e.g. 'mentat.agent', 'src.mentat.agent') -> rel."""
    idx: dict[str, str] = {}
    for rel in rels:
        if not rel.endswith(".py"):
            continue
        parts = rel[:-3].split("/")
        if parts[-1] == "__init__":
            parts = parts[:-1]
        if not parts:
            continue
        dotted = ".".join(parts)
        idx.setdefault(dotted, rel)
        if len(parts) >= 2 and parts[0] == "src":
            idx.setdefault(".".join(parts[1:]), rel)
    return idx


def _py_imports(rel: str, tree: ast.AST, mod_index: dict[str, str]) -> list[str]:
    """Extract sorted repo-local Python import targets for `rel`."""
    parts = rel[:-3].split("/") if rel.endswith(".py") else rel.split("/")
    pkg_parts = parts[:-1]
    if pkg_parts and pkg_parts[0] == "src":
        pkg_parts_nosrc = pkg_parts[1:]
    else:
        pkg_parts_nosrc = pkg_parts

    targets: set[str] = set()

    def _add(mod: str) -> None:
        if not mod:
            return
        hit = mod_index.get(mod)
        if hit and hit != rel:
            targets.add(hit)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                _add(alias.name)
                if "." in alias.name:
                    _add(alias.name.rsplit(".", 1)[0])
        elif isinstance(node, ast.ImportFrom):
            if node.level > 0:
                up = node.level - 1
                for base_list in (pkg_parts_nosrc, pkg_parts):
                    if up > len(base_list):
                        continue
                    prefix = base_list[: len(base_list) - up] if up else list(base_list)
                    base = ".".join(prefix + ([node.module] if node.module else []))
                    _add(base)
                    for alias in node.names:
                        if alias.name != "*":
                            cand = f"{base}.{alias.name}" if base else alias.name
                            _add(cand)
            elif node.module:
                _add(node.module)
                for alias in node.names:
                    if alias.name != "*":
                        _add(f"{node.module}.{alias.name}")
    return sorted(targets)


def _js_imports(rel: str, text: str, all_rels: set[str]) -> list[str]:
    """Extract sorted repo-local JS/TS import/require targets for `rel`."""
    parent = Path(rel).parent
    targets: set[str] = set()
    for m in _JS_IMPORT_RX.finditer(text):
        spec = m.group(1)
        if not spec.startswith("."):
            continue
        base = os.path.normpath((parent / spec).as_posix())
        cands = [base] + [base + ext for ext in (".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx")] + [
            base + "/index.js", base + "/index.ts",
        ]
        for c in cands:
            if c in all_rels and c != rel:
                targets.add(c)
                break
    return sorted(targets)


def _py_doc_and_const_tokens(tree: ast.AST) -> list[str]:
    """Extract tokens from module/class/function docstrings and top-level constant names."""
    extra: list[str] = []
    if isinstance(tree, ast.Module):
        mod_doc = ast.get_docstring(tree, clean=False)
        if mod_doc:
            extra.extend(_tokenize(mod_doc[:600]))
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                doc = ast.get_docstring(node, clean=False)
                if doc:
                    extra.extend(_tokenize(doc.splitlines()[0][:200]))
                if isinstance(node, ast.ClassDef):
                    for sub in node.body:
                        if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            sdoc = ast.get_docstring(sub, clean=False)
                            if sdoc:
                                extra.extend(_tokenize(sdoc.splitlines()[0][:160]))
            elif isinstance(node, ast.Assign):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name) and len(tgt.id) >= 3:
                        extra.extend(_tokenize(tgt.id))
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                if len(node.target.id) >= 3:
                    extra.extend(_tokenize(node.target.id))
    return extra


def _file_tokens(rel: str, text: str, syms: list[outline.Sym], py_tree: ast.AST | None) -> list[str]:
    """Build weighted BM25 document tokens for a file from path, symbols, and docstrings/comments."""
    toks: list[str] = []
    p = Path(rel)
    stem_toks = _tokenize(p.stem)
    dir_toks = _tokenize(" ".join(p.parent.parts))
    # Filename stem carries strong identity signal; directory segments carry weaker context.
    toks.extend(stem_toks * 3)
    toks.extend(dir_toks)
    for s in syms:
        st = _tokenize(s.name)
        toks.extend(st * (2 if s.depth == 0 else 1))
    if py_tree is not None:
        toks.extend(_py_doc_and_const_tokens(py_tree))
    else:
        # First 20 non-empty lines capture header comments / CSS selectors / JS exports cheaply.
        head_lines = [ln for ln in text.splitlines()[:30] if ln.strip()][:20]
        toks.extend(_tokenize("\n".join(head_lines)[:800]))
    return toks


def _index_bm25(graph: RepoGraph) -> None:
    tf_map: dict[str, Counter[str]] = {}
    df_map: dict[str, int] = {}
    dl_map: dict[str, int] = {}
    total_len = 0
    for rel, node in graph.nodes.items():
        c = Counter(node.tokens)
        tf_map[rel] = c
        dl = len(node.tokens)
        dl_map[rel] = dl
        total_len += dl
        for tok in c:
            df_map[tok] = df_map.get(tok, 0) + 1
    graph._tf = tf_map
    graph._df = df_map
    graph._dl = dl_map
    graph._avgdl = (total_len / len(graph.nodes)) if graph.nodes else 1.0


def build(root: Path, *, limit: int = 400) -> RepoGraph:
    """Walk code files under `root`, extract symbols and import edges, and return a cached RepoGraph."""
    root = Path(root).resolve()
    if not root.is_dir():
        return RepoGraph(root=root, nodes={})
    entries = _discover_files(root, limit=limit)
    fingerprint = tuple((rel, mtime_ns, size) for _, rel, mtime_ns, size in entries)
    key = (str(root), _git_head(root), fingerprint)
    cached = _CACHE.get(key)
    if cached is not None:
        return cached

    rels = [rel for _, rel, _, _ in entries]
    all_rels = set(rels)
    mod_index = _build_py_module_index(rels)
    nodes: dict[str, FileNode] = {}

    for rp, rel, _, _ in entries:
        try:
            text = rp.read_text(errors="replace")
        except OSError:
            continue
        nlines = len(text.splitlines())
        syms, _ = outline.symbols(rel, text)
        py_tree: ast.AST | None = None
        imports: list[str] = []
        if rel.endswith(".py"):
            try:
                py_tree = ast.parse(text)
                imports = _py_imports(rel, py_tree, mod_index)
            except SyntaxError:
                imports = []
        elif rel.endswith((".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx")):
            imports = _js_imports(rel, text, all_rels)
        toks = _file_tokens(rel, text, syms, py_tree)
        nodes[rel] = FileNode(rel=rel, tokens=toks, symbols=syms, imports=imports, imported_by=[], nlines=nlines)

    for src_rel, node in nodes.items():
        for dst_rel in node.imports:
            if dst_rel in nodes:
                nodes[dst_rel].imported_by.append(src_rel)
    for node in nodes.values():
        node.imported_by.sort()

    graph = RepoGraph(root=root, nodes=nodes)
    _index_bm25(graph)
    if len(_CACHE) >= _CACHE_MAX:
        _CACHE.pop(next(iter(_CACHE)))
    _CACHE[key] = graph
    return graph


def rank(root: Path, query: str, *, top_k: int = 8) -> list[tuple[str, float]]:
    """Rank repository files for `query` using BM25 + 1-hop import-neighbor propagation."""
    q_tokens = _tokenize(query)
    if not q_tokens:
        return []
    graph = build(root)
    if not graph.nodes:
        return []

    n_docs = len(graph.nodes)
    k1 = 1.2
    b = 0.75
    avgdl = graph._avgdl or 1.0
    q_counts = Counter(q_tokens)

    base_scores: dict[str, float] = {}
    for tok, qtf in q_counts.items():
        df = graph._df.get(tok, 0)
        if df == 0:
            continue
        idf = math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)
        q_weight = 1.0 + math.log(qtf)  # damp repeated query words
        for rel, tf_map in graph._tf.items():
            tf = tf_map.get(tok, 0)
            if tf == 0:
                continue
            dl = graph._dl[rel]
            num = tf * (k1 + 1.0)
            den = tf + k1 * (1.0 - b + b * dl / avgdl)
            base_scores[rel] = base_scores.get(rel, 0.0) + q_weight * idf * (num / den)

    if not base_scores:
        return []

    # Down-weight test files so source targets aren't crowded out (localise attaches nearest_tests separately).
    for rel in list(base_scores):
        if _is_test_rel(rel):
            base_scores[rel] *= 0.2

    scores = dict(base_scores)

    # 1-hop import-neighbor boost across non-test source files so a helper module surfaces its main callers.
    top_seeds = sorted(
        ((rel, sc) for rel, sc in base_scores.items() if sc > 0 and not _is_test_rel(rel)),
        key=lambda kv: (-round(kv[1], 9), kv[0]),
    )[:6]
    for rel, sc in top_seeds:
        node = graph.nodes[rel]
        callers = [u for u in node.imported_by if not _is_test_rel(u)]
        callees = [v for v in node.imports if not _is_test_rel(v)]
        if callers:
            boost = 0.28 * sc / math.sqrt(len(callers))
            for u in callers:
                scores[u] = scores.get(u, 0.0) + boost
        if callees:
            boost = 0.14 * sc / math.sqrt(len(callees))
            for v in callees:
                scores[v] = scores.get(v, 0.0) + boost

    ranked = sorted(
        ((rel, sc) for rel, sc in scores.items() if sc > 0.0),
        key=lambda kv: (-round(kv[1], 9), kv[0]),
    )
    return ranked[:top_k]


def render(root: Path, query: str, *, max_chars: int = 4800, top_k: int = 8) -> str:
    """Render a compact, byte-stable repo map of the top-ranked files for `query`."""
    ranked = rank(root, query, top_k=top_k)
    if not ranked:
        return ""
    graph = build(root)
    lines: list[str] = []
    used = 0
    for rel, _ in ranked:
        node = graph.nodes.get(rel)
        if node is None:
            continue
        src_imports = [Path(p).name for p in node.imports if not _is_test_rel(p)][:4]
        src_imported_by = [Path(p).name for p in node.imported_by if not _is_test_rel(p)][:4]
        parts = [f"{rel} ({node.nlines}L)"]
        if src_imports:
            parts.append(f"imports: {', '.join(src_imports)}")
        if src_imported_by:
            parts.append(f"imported by: {', '.join(src_imported_by)}")
        header = " | ".join(parts)

        top_syms = [s for s in node.symbols if s.depth == 0][:10]
        if not top_syms:
            top_syms = node.symbols[:8]
        sym_line = ""
        if top_syms:
            sym_line = "  " + ", ".join(f"{s.name} L{s.start}" for s in top_syms)

        block = header + ("\n" + sym_line if sym_line else "")
        sep = 1 if lines else 0
        if used + sep + len(block) > max_chars:
            if not lines:
                lines.append(block[:max_chars])
            break
        lines.append(block)
        used += sep + len(block)
    return "\n".join(lines)


def repo_map(root: Path, max_files: int = 40, max_chars: int = 3000, max_scan: int = 5000) -> str:
    """Code map with line numbers: per source file its length and its classes/functions (start line),
    methods of classes, and big template regions. Main source first, biggest files first, so the files
    a small model is most likely to get lost in are always on the map. Tests, bench and scripts come last.
    The walk stops after `max_scan` files: started in a home folder it used to read all of it (6 s on odin)."""
    found: list[tuple[int, int, Path]] = []
    scanned = 0
    for dirpath, dirs, files in os.walk(root):
        scanned += len(files)
        if scanned > max_scan:
            break
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        rel_dir = Path(dirpath).relative_to(root).parts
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
    found.sort()
    entries, total = [], 0
    for later, _, p in found[:max_files]:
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
    if not entries:
        return ""
    return ("\nCode map (name:start line). For a BIG file, call outline(path) before reading it, then "
            "read only the range you need. Only edit functions that are on the map or in outline output:\n"
            + "\n".join(entries))
