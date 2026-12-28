"""An old line and its new self as one line. The same rule as the page's ui/src/shared/linediff.ts, which says why each limit
is there; tests/fixtures/line_diff.json holds both to it."""

from __future__ import annotations

import re
import unicodedata
from itertools import takewhile
from typing import NamedTuple

Bit = tuple[str, str]  # "same", "old", "now" or "cut" (old spaces that are gone at an end), and its text


class Pair(NamedTuple):
    gone: int
    come: int
    bits: list[Bit] | None  # None: it stays two lines
    share: float


PLACES, PIECE, STRUCK, NEW, ALL = 3, 24, 40, 40, 80
WORDS, AHEAD, RUN, LEFT = 200, 6, 100, 3
WORK = 1_000_000  # words held against words in one change, about 0.2 s here

_W = r"\w\u0300-\u036f"
_TOKEN = re.compile(r"===|!==|\*\*=|//=|\?\?=|\.\.\.|==|!=|<=|>=|=>|->|&&|\|\||\?\?|\?\.|\+=|-=|\*=|/=|\*\*|//|<<|>>|:=|::|\+\+|--"
                    rf"|[0-9]+(?:\.[0-9]+)+|[{_W}]+|\s+|[^{_W}\s]")
_NAME = re.compile(rf"[{_W}]+(?:\.[0-9]+)*")
_BEFORE_MINUS = re.compile(rf"[{_W})\]]$")


def _letters(s: str) -> int:
    return len(re.sub(rf"[^{_W}]", "", s))


def _mark(c: str) -> bool:
    return unicodedata.category(c)[0] == "M"


def _split(s: str) -> list[str]:
    """Its words, spaces and signs. A mark belongs to what stands before it: an accent to its letter, the sign that makes
    a tick an emoji to the tick. `re` knows only some marks, so a word with others, as in Hindi, is put together here."""
    if s.isascii():
        return _TOKEN.findall(s)
    out: list[str] = []
    for t in _TOKEN.findall(s):
        marks = next((i for i, c in enumerate(t) if not _mark(c)), len(t))
        if marks and out:
            out[-1] += t[:marks]
        elif marks:
            out.append(t[:marks])
        t = t[marks:]
        if t and out and _mark(out[-1][-1]) and not _mark(out[-1][0]) and _NAME.match(out[-1]) and _NAME.match(t):
            out[-1] += t
        elif t:
            out.append(t)
    return out


def _solid(words: list[str]) -> int:
    return sum(1 for w in words if w.strip())


def _alike(a, b) -> int:
    return sum(1 for _ in takewhile(lambda p: p[0] == p[1], zip(a, b, strict=False)))


def _places(a: list[str], b: list[str], spent: list[int]) -> list[str | list[str]] | None:
    """What stayed (a string) and what changed ([old, new]), in order. None: too long to compare."""
    top = _alike(a, b)
    end = _alike(reversed(a[top:]), reversed(b[top:]))
    x, y = a[top:len(a) - end], b[top:len(b) - end]
    if len(x) > WORDS or len(y) > WORDS:
        return None
    spent[0] += len(x) * len(y)
    best = [[0] * (len(y) + 1) for _ in range(len(x) + 1)]  # the longest common run of words, in order
    for i in range(len(x) - 1, -1, -1):
        for j in range(len(y) - 1, -1, -1):
            best[i][j] = best[i + 1][j + 1] + 1 if x[i] == y[j] else max(best[i + 1][j], best[i][j + 1])
    out: list[str | list[str]] = []

    def same(s: str) -> None:
        if s and out and isinstance(out[-1], str):
            out[-1] += s
        elif s:
            out.append(s)

    def differ(old: str, now: str) -> None:
        if out and isinstance(out[-1], str) and len(out) > 1 and re.fullmatch(r"\s{1,2}", out[-1]):
            between = out.pop()  # a lone space between two changes goes with them
            out[-1][0] += between
            out[-1][1] += between
        if out and isinstance(out[-1], list):
            out[-1][0] += old
            out[-1][1] += now
        else:
            out.append([old, now])

    same("".join(a[:top]))
    i = j = 0
    while i < len(x) or j < len(y):
        if i < len(x) and j < len(y) and x[i] == y[j]:
            same(x[i])
            i, j = i + 1, j + 1
        elif j >= len(y) or (i < len(x) and best[i + 1][j] >= best[i][j + 1]):
            differ(x[i], "")
            i += 1
        else:
            differ("", y[j])
            j += 1
    same("".join(a[len(a) - end:]))
    return out


def _settled(all_: list[str | list[str]]) -> list[str | list[str]]:
    """Of spaces only the ones more or fewer are the change. A minus takes the number or name that it belongs to along."""
    out: list[str | list[str]] = []
    for i, c in enumerate(all_):
        if not c:
            continue
        if isinstance(c, list) and not (c[0] + c[1]).strip() and (n := _alike(*c)):
            out.append(c[1][:n])
            c[:] = c[0][n:], c[1][n:]
        out.append(c)
        before, after = all_[i - 1] if i else "", all_[i + 1] if i + 1 < len(all_) else None
        if c in (["-", ""], ["", "-"]) and isinstance(after, str) and not (isinstance(before, str) and _BEFORE_MINUS.search(before)):
            its = m.group() if (m := _NAME.match(after)) else ""
            c[:] = c[0] + its, c[1] + its
            all_[i + 1] = after[len(its):]
    return out


def _tidy(bits: list[Bit]) -> list[Bit]:
    out: list[Bit] = []
    for kind, text in bits:
        if text and out and out[-1][0] == kind:
            out[-1] = (kind, out[-1][1] + text)
        elif text:
            out.append((kind, text))
    return out


def _spacing(old: str, now: str) -> list[Bit]:
    """Only the spaces at its ends differ."""
    text = now.strip()
    (a, c), (b, d) = old.split(text, 1), now.split(text, 1)

    def ends(was: str, is_: str) -> list[Bit]:
        n = _alike(was, is_)
        return [("same", is_[:n]), ("cut", was[n:]), ("now", is_[n:])]
    return _tidy([*ends(a, b), ("same", text), *ends(c, d)])


def _shown(bits: list[Bit]) -> list[Bit] | None:
    """A change of characters that nobody sees, such as a space without width, stays two lines: in one it would look like no change."""
    return None if any(kind != "same" and (_mark(text[0]) or not text.replace("\t", "").isprintable()) for kind, text in bits) else bits


def _small(changed: list[list[str]]) -> bool:
    return (0 < len(changed) <= PLACES and all(len(o) <= PIECE for o, _ in changed) and sum(len(o) for o, _ in changed) <= STRUCK
            and (len(changed) == 1 or (sum(len(n) for _, n in changed) <= ALL and sum(len(n) for o, n in changed if o) <= NEW)))


def _compare(old: str, now: str, spent: list[int], alone: bool) -> tuple[list[Bit] | None, float] | None:
    if old.strip() and old != now and old.strip() == now.strip():
        return _shown(_spacing(old, now)), 1
    a, b = _split(old), _split(now)
    if (raw := _places(a, b, spent)) is None:
        return None
    kept = "".join(c for c in raw if isinstance(c, str))  # before a minus takes its name along, or `return -total` is not the old self of `return total`
    n, least = _letters(kept), min(_letters(old), _letters(now))
    all_ = _settled(raw)
    few, signs = _small([c for c in all_ if isinstance(c, list)]), _solid(_split(kept))
    like = least > 0 and (n * 5 >= least * 2 or (n >= 2 and signs * 5 >= max(_solid(a), _solid(b)) * 3))
    if not like and not (alone and few and signs):
        return None
    bits = _shown(_tidy([b for c in all_ for b in ([("same", c)] if isinstance(c, str) else [("old", c[0]), ("now", c[1])])])) if few else None
    return bits, n / max(1, _letters(old), _letters(now))


def pairs(gone: list[str], come: list[str], spent: list[int]) -> list[Pair]:
    """Old lines and the new ones after them: each old line's new self is the one most like it among the next few. In order."""
    if len(gone) > RUN or len(come) > RUN:
        return []
    like: list[Pair] = []
    j = 0
    for g, old in enumerate(gone):
        best = None
        for k in range(j, min(len(come), j + AHEAD)):
            if spent[0] < WORK and (got := _compare(old, come[k], spent, False)) and got[1] > (best.share if best else 0):
                best = Pair(g, k, *got)
        if best:
            like.append(best)
            j = best.come + 1
    out: list[Pair] = []
    i = j = 0
    for p in [*like, None]:
        left = (p.gone if p else len(gone)) - i
        if 0 < left <= LEFT and left == (p.come if p else len(come)) - j and spent[0] < WORK:
            its = [_compare(gone[i + k], come[j + k], spent, True) for k in range(left)]
            if all(its):
                out += [Pair(i + k, j + k, *got) for k, got in enumerate(its) if got]
        if p:
            out.append(p)
            i, j = p.gone + 1, p.come + 1
    return out
