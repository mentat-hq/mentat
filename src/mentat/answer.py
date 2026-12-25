"""What the terminal shows of an answer: one line for the thinking (issue 856) and the text drawn from its markdown
(issue 857). `Answer` takes a run's events (think, say, and anything else as `end`) and returns what to print. It
prints nothing and knows no clock, so whatever shows the chat can use it.

`Markdown.feed` takes the text as it arrives and returns what to print. It returns text and colours only, never a cursor
move, and knows no width, so nothing printed is ever changed. A mark waits until it is clear what it is: `**` and
a backtick until their other half comes on the same line, else they are printed as written. Tables, links and
numbered lists stay as they are.
"""

from __future__ import annotations

import re

from .banner import DIM, SAND, SPICE, _c

_FENCE = re.compile(r"\s*(?:(`{3,})[^`]*|(~{3,}).*)")
_WAIT = re.compile(r" *(?:#{0,6}|[-*]|`{1,2}|~{1,2}|#{1,6} +|[-*] +)")   # may still become a heading, bullet or fence
_HEAD = re.compile(r" {0,3}#{1,6} +(?=\S)")
_BULLET = re.compile(r"( *)[-*] +(?=\S)")   # not `+`: an added line of a diff
_MARK = re.compile(r"`+|\*+")
FAR = 300   # a mark whose other half is farther away than this is printed as written, so text never waits long


def _word(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


class Markdown:
    def __init__(self) -> None:
        self._held = ""                 # source that is not printed yet
        self._fence = ("", 0)           # the open code block's mark and length
        self._kind = ""                 # what the current line is; "" until that is clear
        self._prev = " "                # the last source character printed on this line

    def feed(self, text: str) -> str:
        self._held += text
        return self._drain(False)

    def end(self) -> str:
        """What is still held, as written, and a fresh start."""
        out = self._drain(True)
        self.__init__()
        return out

    def _drain(self, last: bool) -> str:
        out = ""
        while self._held:
            line, newline, rest = self._held.partition("\n")
            whole = bool(newline) or last
            if not self._kind:
                lead = self._start(line, whole)
                if lead is None:
                    break
                out += lead[0]
                line = lead[1]
            if self._kind in ("code", "table", "fence"):
                out += self._paint(line, code=self._kind == "code")
                held = ""
            else:
                text, held = self._inline(line, whole)
                out += text
            if not newline:
                self._held = held
                break
            out += "" if self._kind == "fence" else "\n"
            self._held, self._kind, self._prev = rest, "", " "
        return out

    def _start(self, line: str, whole: bool) -> tuple[str, str] | None:
        """Decide what this line is: (what to print for its mark, the rest of it), or None to wait for more."""
        mark, size = self._fence
        if mark:
            run = line.strip()
            closing = not run.strip(mark)
            if closing and not whole:
                return None
            if closing and len(run) >= size:
                self._fence, self._kind = ("", 0), "fence"
                return "", ""
            self._kind = "code"
            return "", line
        fence = _FENCE.fullmatch(line)
        if not whole and (fence or _WAIT.fullmatch(line)):
            return None
        if fence:
            run = fence[1] or fence[2]
            self._fence, self._kind = (run[0], len(run)), "fence"
            return "", ""
        if line.lstrip().startswith("|"):
            self._kind = "table"
            return "", line
        if head := _HEAD.match(line):
            self._kind = "head"
            return "", line[head.end():]
        self._kind = "text"
        if bullet := _BULLET.match(line):
            return bullet[1] + "• ", line[bullet.end():]
        return "", line

    def _paint(self, text: str, bold: bool = False, code: bool = False) -> str:
        head = self._kind == "head"
        style = ";".join((["1"] if bold or head else []) + ([SAND] if code else [SPICE] if head else []))
        return f"\033[{style}m{text}\033[0m" if style and text else text

    def _inline(self, line: str, whole: bool, bold: bool = False) -> tuple[str, str]:
        """(what to print, the end of the line that has to wait)."""
        out, at = "", 0
        while m := _MARK.search(line, at):
            out += self._paint(line[at:m.start()], bold)
            before = line[m.start() - 1] if m.start() else self._prev
            at = m.end()
            if not whole and at == len(line):
                return self._wait(out, line, m.start(), before)
            if m[0][0] == "`":
                close = self._code_end(line, at, m[0], whole)
            elif m[0] == "**" and not bold and not _word(before) and before not in "/." and not line[at:at + 1].isspace() and at < len(line):
                close = self._bold_end(line, at, whole)
            else:
                out += self._paint(m[0], bold)
                continue
            if close is None:
                return self._wait(out, line, m.start(), before)
            if close < 0:
                out += self._paint(m[0], bold)
                continue
            inner = line[at:close]
            out += self._paint(inner, bold, code=True) if m[0][0] == "`" else self._inline(inner, True, bold=True)[0]
            at = close + len(m[0])
        out += self._paint(line[at:], bold)
        if line and not bold:
            self._prev = line[-1]
        return out, ""

    def _wait(self, out: str, line: str, start: int, before: str) -> tuple[str, str]:
        self._prev = before
        return out, line[start:]

    @staticmethod
    def _code_end(line: str, at: int, run: str, whole: bool) -> int | None:
        """Where the closing half starts, -1 if there is none within FAR characters, None if it may still come."""
        far = at + FAR
        for m in re.compile("`+").finditer(line, at):
            if m.start() > far:
                return -1
            if m.end() == len(line) and not whole:   # it may still grow
                return None
            if m[0] == run:
                return m.start()
        return -1 if whole or len(line) > far else None

    def _bold_end(self, line: str, at: int, whole: bool) -> int | None:
        """As _code_end, for `**`; one inside code is no mark."""
        far = at + FAR
        while m := _MARK.search(line, at):
            at = m.end()
            if m.start() > far:
                return -1
            if at == len(line) and not whole:
                return None
            if m[0][0] == "`":
                end = self._code_end(line, at, m[0], whole)
                if end is None:
                    return None
                at = at if end < 0 else end + len(m[0])
            elif m[0] == "**" and not line[m.start() - 1].isspace() and not _word(line[at:at + 1] or " "):
                return m.start()
        return -1 if whole or len(line) > far else None


def ran(seconds: float, ok: bool = True) -> str:
    """The line under a finished run: `✓ 6m 40s`, without the mark when it was stopped or failed."""
    m, s = divmod(max(1, round(seconds)), 60)
    h, m = divmod(m, 60)
    return _c(DIM, ("✓ " if ok else "") + (f"{h}h {m:02}m" if h else f"{m}m {s:02}s" if m else f"{s}s"), True)


class Answer:
    """The model's thinking is kept, not shown: `thought for 12s` stays above the text that follows, and `thoughts`
    has the rest. A thought that ends in a tool call leaves nothing."""

    def __init__(self) -> None:
        self._thoughts: list[str] = []
        self._thinking = False   # a thought that nothing was printed for yet
        self.begun = False      # the text has begun
        self._markdown = Markdown()

    def think(self, text: str) -> bool:
        """Keep it. True when a new thought starts."""
        self._thoughts.append(text)
        starts = bool(text.strip()) and not self._thinking and not self.begun
        self._thinking = self._thinking or starts
        return starts

    def say(self, text: str, seconds: float, columns: int) -> str:
        """`seconds`: how long the thought before this text took."""
        row = ""
        if not self.begun:
            text = text.lstrip("\n")
            if not text.strip():
                return ""
            if self._thinking:
                took, hint = f"thought for {max(1, int(seconds))}s", " · /thoughts shows it"
                row = _c(DIM, took + (hint if len(took + hint) < columns else ""), True) + "\n\n"
        self.begun, self._thinking = True, False
        return row + self._markdown.feed(text)

    def end(self) -> str:
        """Something else comes, or the run is over: what is still held back, as written."""
        self.begun = self._thinking = False
        return self._markdown.end()

    def thoughts(self) -> str:
        return re.sub(r"\n{3,}", "\n\n", "".join(self._thoughts)).strip()
