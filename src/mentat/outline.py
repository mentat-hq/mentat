"""outline(path): the shape of a big file, with line numbers, so a small model can read just the part it needs.

Python uses `ast`. JS/TS and other C-like files use a small lexer (strings, comments, template literals)
plus line regexes for classes, functions and methods. Big template literals (an HTML page inside a JS
string) are reported as regions, with their <style>/<script> parts. Stdlib only.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field

from . import lineends

BIG_FILE = 500          # lines; over this, the agent should outline before reading
TEMPLATE_MIN = 30       # template literals at least this many lines are listed as regions
MAX_OUT = 7000          # characters


@dataclass
class Sym:
    kind: str
    name: str
    start: int
    end: int | None
    depth: int = 0
    note: str = ""
    children: list["Sym"] = field(default_factory=list)


# ---------------------------------------------------------------- Python

def _py_symbols(text: str) -> list[Sym]:
    tree = ast.parse(text)
    out: list[Sym] = []

    def walk(nodes, depth: int) -> None:
        for n in nodes:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                kind = "class" if isinstance(n, ast.ClassDef) else ("def" if depth == 0 else "method")
                start = min([n.lineno] + [d.lineno for d in n.decorator_list])
                out.append(Sym(kind, n.name, start, getattr(n, "end_lineno", None), depth))
                if depth < 2:
                    walk(n.body, depth + 1)
            elif isinstance(n, ast.Assign) and depth == 0 and isinstance(n.value, ast.Constant) \
                    and isinstance(n.value.value, str) and (getattr(n, "end_lineno", n.lineno) - n.lineno) >= TEMPLATE_MIN:
                names = [t.id for t in n.targets if isinstance(t, ast.Name)]
                out.append(Sym("string", ", ".join(names) or "string", n.lineno, n.end_lineno, depth))

    walk(tree.body, 0)
    return out


_PY_RX = re.compile(r"^(\s*)(?:async\s+)?(def|class)\s+(\w+)")


def _py_regex_symbols(lines: list[str]) -> list[Sym]:
    out = []
    for i, ln in enumerate(lines, 1):
        m = _PY_RX.match(ln)
        if m:
            depth = len(m.group(1).expandtabs()) // 4
            out.append(Sym(m.group(2), m.group(3), i, None, depth))
    return out


# ---------------------------------------------------------------- JS / C-like

_KEYWORDS = {"if", "for", "while", "switch", "catch", "with", "function", "return", "else", "do", "try",
             "typeof", "new", "await", "yield", "delete", "void", "in", "of", "case", "throw", "super"}
_JS_PATTERNS = [
    ("class", re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)")),
    ("function", re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)\s*\(")),
    ("function", re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s+)?"
                            r"(?:function\b|\([^)]*\)\s*=>|[A-Za-z_$][\w$]*\s*=>)")),
    ("function", re.compile(r"^\s*(?:func|fn|pub\s+fn|pub\(crate\)\s+fn)\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)\s*[(<]")),
    ("method", re.compile(r"^\s*(?:(?:public|private|protected|static|async|override|readonly)\s+)*(?:get\s+|set\s+)?"
                          r"\*?([A-Za-z_$][\w$]*)\s*\([^()]*(?:\([^()]*\)[^()]*)*\)\s*(?::\s*[^{=]+)?\{\s*$")),
    ("method", re.compile(r"^\s*([A-Za-z_$][\w$]*)\s*:\s*(?:async\s+)?(?:function\b|\([^)]*\)\s*=>)")),
]


def _lex_regions(text: str) -> tuple[list[tuple[int, int]], list[bool]]:
    """Template literal spans (start line, end line) and, per line, whether the line starts inside a
    string/comment (so its text isn't real code). Handles nested ${ } in templates; regex literals roughly."""
    templates: list[tuple[int, int]] = []
    n = len(text)
    line = 1
    in_str_at_line_start = [False]
    stack: list[str] = []      # 'tpl' for template string, '{' for brace inside ${ }
    tpl_start: list[int] = []
    i = 0
    prev_sig = ""              # last significant code char, for regex detection
    mode = "code"              # code | sq | dq | tpl | line | block | regex
    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
            if mode in ("line", "sq", "dq", "regex"):
                mode = "code"  # line comment ends; an unterminated string or regex recovers here
            in_str_at_line_start.append(mode in ("tpl", "block"))
            i += 1
            continue
        if mode == "code":
            if c == "/" and i + 1 < n and text[i + 1] == "/":
                mode = "line"; i += 2; continue
            if c == "/" and i + 1 < n and text[i + 1] == "*":
                mode = "block"; i += 2; continue
            if c == "'":
                mode = "sq"
            elif c == '"':
                mode = "dq"
            elif c == "`":
                mode = "tpl"; stack.append("tpl"); tpl_start.append(line)
            elif c == "/" and (prev_sig == "" or prev_sig in "(,=:[!&|?{};+-*%<>~^"):
                mode = "regex"
            elif c == "{" and stack:
                stack.append("{")
            elif c == "}" and stack and stack[-1] == "{":
                stack.pop()
            elif c == "}" and stack and stack[-1] == "${":
                stack.pop()
                mode = "tpl"
            if not c.isspace():
                prev_sig = c
            i += 1
            continue
        if mode in ("sq", "dq"):
            if c == "\\":
                i += 2; continue
            if (mode == "sq" and c == "'") or (mode == "dq" and c == '"'):
                mode = "code"; prev_sig = "a"
            i += 1
            continue
        if mode == "regex":
            if c == "\\":
                i += 2; continue
            if c == "[":
                j = text.find("]", i + 1)
                i = j + 1 if j != -1 else i + 1
                continue
            if c == "/":
                mode = "code"; prev_sig = "a"
            i += 1
            continue
        if mode == "block":
            if c == "*" and i + 1 < n and text[i + 1] == "/":
                mode = "code"; i += 2; continue
            i += 1
            continue
        if mode == "tpl":
            if c == "\\":
                i += 2; continue
            if c == "`":
                stack.pop()
                s = tpl_start.pop()
                if line - s + 1 >= TEMPLATE_MIN:
                    templates.append((s, line))
                mode = "code"; prev_sig = "a"
                i += 1
                continue
            if c == "$" and i + 1 < n and text[i + 1] == "{":
                stack.append("${")
                mode = "code"; prev_sig = "{"
                i += 2
                continue
            i += 1
            continue
        i += 1  # mode == "line"
    return templates, in_str_at_line_start


def _brace_end(lines: list[str], start: int, limit: int) -> int | None:
    """End line of a block that opens on line `start`: the first later line at the same indent that
    starts with '}' (formatted code). None when not found before `limit`."""
    first = lines[start - 1]
    if "{" not in first:
        return start
    if first.rstrip().endswith("}") and first.count("{") == first.count("}"):
        return start
    indent = len(first) - len(first.lstrip())
    for j in range(start, min(limit, len(lines))):
        ln = lines[j]
        if ln.strip().startswith("}") and len(ln) - len(ln.lstrip()) == indent:
            return j + 1
    return None


def _js_symbols(text: str, lines: list[str]) -> tuple[list[Sym], list[Sym]]:
    templates, in_str = _lex_regions(text)
    regions = []
    for s, e in sorted(templates):
        body = "\n".join(lines[s - 1:e])
        label = "template literal"
        note_parts = []
        if re.search(r"<(!DOCTYPE|html|body|div)\b", body, re.I):
            label = "template literal (HTML page)"
            for tag, what in (("style", "CSS"), ("script", "JS")):
                for k, ln in enumerate(lines[s - 1:e], s):
                    if re.search(rf"<{tag}\b", ln, re.I):
                        close = next((m for m in range(k, e + 1) if re.search(rf"</{tag}>", lines[m - 1], re.I)), None)
                        if close and close - k > 5:
                            note_parts.append(f"{what} {k}-{close}")
        regions.append(Sym("region", label, s, e, 0, ", ".join(note_parts)))

    def region_of(i: int):
        return next((r for r in regions if r.start < i <= r.end), None)

    out: list[Sym] = []
    class_stack: list[Sym] = []
    for i, ln in enumerate(lines, 1):
        reg = region_of(i)
        if i - 1 < len(in_str) and in_str[i - 1] and reg is None:
            continue  # inside a short string or a comment
        if not ln.strip() or ln.lstrip().startswith(("//", "*", "/*")):
            continue
        for kind, rx in _JS_PATTERNS:
            m = rx.match(ln)
            if not m:
                continue
            name = m.group(1)
            if name in _KEYWORDS:
                break
            indent = len(ln) - len(ln.lstrip())
            while class_stack and (class_stack[-1].end or 0) < i:
                class_stack.pop()
            in_class = bool(class_stack)
            if kind == "method" and not in_class and reg is None and indent == 0:
                kind = "function"
            limit = reg.end if reg else len(lines)
            sym = Sym(kind, name, i, _brace_end(lines, i, limit), min(len(class_stack), 2),
                      "in template" if reg else "")
            if kind == "method" and not in_class and reg is None:
                sym.depth = 1
            out.append(sym)
            if kind == "class":
                class_stack.append(sym)
            break
    return out, regions


# ---------------------------------------------------------------- Markdown

def _md_symbols(lines: list[str]) -> list[Sym]:
    heads = []
    fence = False
    for i, ln in enumerate(lines, 1):
        if ln.startswith("```"):
            fence = not fence
        m = None if fence else re.match(r"^(#{1,4})\s+(.*)", ln)
        if m:
            heads.append(Sym("heading", m.group(2).strip()[:70], i, None, len(m.group(1)) - 1))
    for k, h in enumerate(heads):
        nxt = next((x.start - 1 for x in heads[k + 1:] if x.depth <= h.depth), len(lines))
        h.end = nxt
    return heads


# ---------------------------------------------------------------- public

def symbols(path: str, text: str) -> tuple[list[Sym], list[Sym]]:
    """(symbols, regions) for a file's text. Regions are big template literals."""
    lines = lineends.split(text)
    low = path.lower()
    if low.endswith((".py", ".pyw")):
        try:
            return _py_symbols(text), []
        except SyntaxError:
            return _py_regex_symbols(lines), []
    if low.endswith((".md", ".markdown")):
        return _md_symbols(lines), []
    return _js_symbols(text, lines)


def _fmt(s: Sym) -> str:
    span = f"{s.start}-{s.end}" if s.end and s.end != s.start else (f"{s.start}" if s.end else f"{s.start}-?")
    note = f"   ({s.note})" if s.note else ""
    return f"{'  ' * (s.depth + 1)}{span:<11} {s.kind} {s.name}{note}"


def outline(path: str, text: str, start: int | None = None, end: int | None = None) -> str:
    lines = lineends.split(text)
    syms, regions = symbols(path, text)
    lo, hi = int(start or 1), int(end or len(lines))
    items = [s for s in syms + regions if lo <= s.start <= hi]
    items.sort(key=lambda s: (s.start, 0 if s.kind == "region" else 1))
    head = f"outline of {path} ({len(lines)} lines)" + (f", lines {lo}-{hi}" if (start or end) else "")
    if not items:
        return head + "\n  (no classes or functions found; use search or read_file with start/end)"
    body = [_fmt(s) for s in items]
    text_out = head + "\n" + "\n".join(body)
    if len(text_out) > MAX_OUT:
        # Too much: keep classes, top-level functions and regions; say how to see the rest.
        keep = [s for s in items if s.depth == 0 and s.note != "in template"]
        hidden = len(items) - len(keep)
        text_out = head + "\n" + "\n".join(_fmt(s) for s in keep)
        text_out = text_out[:MAX_OUT]
        text_out += (f"\n  ...{hidden} more (methods and code inside templates) not shown. Call outline with "
                     "start and end to list everything in one range.")
    text_out += ("\nRead only the range you need: read_file(path, start, end). Edit with replace_lines "
                 "(start, end, first_line) or replace_in_file.")
    return text_out


_DECL_RX = re.compile(r"(?:\bdef|\bclass|\bfunction|\bfunc|\bfn)\s+([A-Za-z_$][\w$]*)|"
                      r"^\s*(?:async\s+|static\s+)*([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*\{|"
                      r"\.([A-Za-z_$][\w$]*)\s*\(")


def missing_symbols(old: str, text: str) -> list[str]:
    """Names that `old` declares or calls (first few lines) but that appear nowhere in the file."""
    names: list[str] = []
    for ln in old.splitlines()[:4]:
        for m in _DECL_RX.finditer(ln):
            name = next(g for g in m.groups() if g)
            if name not in _KEYWORDS and len(name) > 2 and name not in names:
                names.append(name)
    return [n for n in names if not re.search(rf"(?<![\w$]){re.escape(n)}(?![\w$])", text)]
