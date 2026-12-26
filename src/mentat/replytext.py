"""Keep the chat replies the person reads short and scannable (no walls of text).

The panel shows a finished run's first paragraph and puts the rest behind "Full report", so that first
paragraph is what the person sees. `tidy` reshapes a reply so it stays short: empty "Label: ." fields go,
a run-on list joined with semicolons becomes bullets, and a long first paragraph is cut after its first
sentences (the rest moves to the next paragraph). `wall_problems` is the check tests and CI use.
"""
from __future__ import annotations

import re

HEAD_MAX = 400        # chars in the first paragraph (what the panel shows before "Full report")
PARA_MAX = 600        # chars in any one paragraph of plain prose
SEMI_LIST_MIN = 3     # this many "; "-joined parts in one paragraph is a list, not a sentence

_EMPTY_FIELD = re.compile(r"\s*\b[A-Z][\w /-]{0,30}:\s*\Z")   # a label with nothing after it, at the very end
_EMPTY_INLINE = re.compile(r"[ \t]*\b[A-Z][\w /-]{0,30}:[ \t]*(?:\.[ \t]*)+(?=\s|$)")
_PATH = re.compile(r"(?<![\w/`])(?:[\w.-]+/)+([\w.-]+\.\w+)\b")   # a/b/c.py -> c.py in a bullet
_SENT_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z`*(\"'])")
_TABLE_ROW = re.compile(r"^\s*\|.*\|", re.M)
_CODE_FENCE = re.compile(r"^\s*```", re.M)
_CODE = re.compile(r"(?<!`)(`+)(?!`).+?(?<!`)\1(?!`)", re.S)   # `code`, or ``code with a ` in it``


_DOUBLED = re.compile(r"(?<![.])\.\.(?!\.)")


def _code_apart(text: str) -> list[str]:
    """The text in pieces: prose, code, prose, ... so code always has an odd index."""
    out, at = [], 0
    for m in _CODE.finditer(text):
        out += [text[at:m.start()], m.group(0)]
        at = m.end()
    return [*out, text[at:]]


def split_text(rx: re.Pattern, text: str) -> list[str]:
    """rx.split, but never inside a piece of code: the ". " in `round(... * 100)` ends no sentence."""
    return split_keep(rx, text)[::2]


def split_keep(rx: re.Pattern, text: str) -> list[str]:
    """split_text with what stood between the pieces: piece, joint, piece, ..."""
    code = [m.span() for m in _CODE.finditer(text)]
    out, at = [], 0
    for m in rx.finditer(text):
        if not any(a < m.start() < b for a, b in code):
            out += [text[at:m.start()], m.group(0)]
            at = m.end()
    return [*out, text[at:]]


def sentences(text: str) -> list[str]:
    return split_text(_SENT_END, text)


def _blocks(text: str) -> list[str]:
    return [b for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]


def _is_listish(block: str) -> bool:
    lines = [ln for ln in block.splitlines() if ln.strip()]
    return bool(lines) and all(re.match(r"\s*(?:[-*+]|\d+[.)])\s", ln) for ln in lines[1:]) and len(lines) > 1


def _semi_parts(block: str) -> list[str]:
    if "\n" in block.strip() or _CODE_FENCE.search(block):
        return []
    parts = [p.strip() for p in split_text(re.compile(r";\s+"), block) if p.strip()]
    if any(len(sentences(re.sub(r"^\d+[.)]\s*", "", p))) > 1 for p in parts[1:-1]):
        return []  # sentences that each hold a semicolon, no list
    return parts if len(parts) >= SEMI_LIST_MIN else []


def _bulletize(block: str) -> str:
    """'Steps not done: 2. Do A; 3. Do B; 4. Do C.' -> 'Steps not done:' and a bullet per part."""
    parts = _semi_parts(block)
    m = re.match(r"(.{0,80}?:)\s+(.*)", parts[0], re.S)
    lead, parts[0] = (m.group(1), m.group(2)) if m else ("", parts[0])
    items = [_PATH.sub(r"\1", re.sub(r"^\d+[.)]\s*", "", p)).rstrip(" .") for p in parts]
    return (lead + "\n" if lead else "") + "\n".join(f"- {x}" for x in items if x)


def _split_long(block: str, limit: int) -> list[str]:
    """A long prose paragraph -> its first sentence(s) under `limit`, then the rest as its own paragraph."""
    if len(block) <= limit or _CODE_FENCE.search(block) or _is_listish(block) or _TABLE_ROW.search(block):
        return [block]
    sents = sentences(block)
    head = ""
    for s in sents:
        if head and len(head) + 1 + len(s) > limit:
            break
        head = (head + " " + s).strip()
    if not head or len(head) > limit:
        code = [m.span() for m in _CODE.finditer(block)]
        spaces = [m.start() for m in re.finditer(" ", block[:limit])]
        cut = block[:max((i for i in spaces if not any(a < i < b for a, b in code)), default=limit)]
        return [cut + " …", "… " + block[len(cut):].strip()]
    rest = block[len(head):].strip()
    return [head] + (_split_long(rest, PARA_MAX) if rest else [])


def tidy(text: str) -> str:
    """Reshape a reply for the chat. Never drops real content: it only removes empty fields and moves text."""
    t = str(text or "").strip()
    if not t:
        return t
    t = _EMPTY_FIELD.sub("", t)
    t = _EMPTY_INLINE.sub("", t)
    t = "".join(x if i % 2 else _DOUBLED.sub(".", x) for i, x in enumerate(_code_apart(t)))   # "active.." -> "active."
    out: list[str] = []
    for b in _blocks(t):
        b = b.strip()
        if _semi_parts(b):
            b = _bulletize(b)
        out.extend(_split_long(b, HEAD_MAX if not out else PARA_MAX))
    return "\n\n".join(out)


def wall_problems(text: str) -> list[str]:
    """What makes a reply a wall of text. [] when it reads fine."""
    probs = []
    blocks = _blocks(str(text or ""))
    if blocks and len(blocks[0]) > HEAD_MAX and not _CODE_FENCE.search(blocks[0]) and not _is_listish(blocks[0]):
        probs.append(f"first paragraph is {len(blocks[0])} chars (max {HEAD_MAX})")
    for b in blocks:
        if _CODE_FENCE.search(b):
            continue
        if len(b) > PARA_MAX and not _is_listish(b):
            probs.append(f"a {len(b)}-char paragraph (max {PARA_MAX})")
        if _semi_parts(b):
            probs.append("a list joined with semicolons: " + b[:60] + "…")
        if _EMPTY_INLINE.search(b):
            probs.append("an empty field: " + _EMPTY_INLINE.search(b).group(0).strip())
        if any(_DOUBLED.search(x) for x in _code_apart(b)[::2]):
            probs.append("a doubled period")
    if blocks and _EMPTY_FIELD.search(blocks[-1]):
        probs.append("an empty field at the end: " + _EMPTY_FIELD.search(blocks[-1]).group(0).strip())
    return probs
