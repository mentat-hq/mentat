"""The list of commands above the input row while a `/` is typed. It lies over the chat's last rows (Screen.lay gives them back)
and keeps its height until it closes, so nothing moves while the matches get fewer."""

from __future__ import annotations

from prompt_toolkit.utils import get_cwidth as wide

from . import commands
from .banner import DIM, _c
from .menu import cut

ROWS = 8
NAMES = 29      # columns for a command and what goes after it
KEYS = "up/down move · esc closes"
_ON, _RULE = "38;5;255;48;5;238", "38;5;240"
_ALSO = {"/exit": "/quit"}


def _fits(name: str, typed: str) -> bool:
    return name.startswith(typed) or _ALSO.get(name, "").startswith(typed)


class SlashList:
    def __init__(self):
        self.typed, self.following, self.during = "", False, False
        self.hits: list[tuple] = []     # none: the list is closed
        self.cur = self.first = 0

    def follow(self, typed: str, during: bool) -> bool:
        """What stands in the row now. Whether the list is open. It opens at a `/` that is typed: a command that comes whole, from
        the history or a paste, must not take the arrow keys. `during`: a run goes on, and only the commands that work then are
        listed; the list stays as it opened when the run ends."""
        was = self.typed
        if typed != was:
            if typed == "/" and not (self.following and was.startswith("/")):
                self.following, self.during = True, during
            elif not (typed and (typed.startswith(was) or was.startswith(typed))):
                self.following = False
            self.typed, self.cur, self.first = typed, 0, 0
            word = typed.lower()
            self.hits = [c for c in commands.COMMANDS if _fits(c[0], word) and (not self.during or c[0] in commands.DURING_A_RUN)
                         ] if self.following and word.split() == [word] else []
            self.hits.sort(key=lambda c: c[0] != word)      # /mode before /model
        return bool(self.hits)

    def close(self) -> None:
        self.following, self.hits = False, []

    def move(self, by: int) -> None:
        self.cur = max(0, min(len(self.hits) - 1, self.cur + by))

    def taken(self) -> str:
        """The highlighted command, ready for what goes after it."""
        name, args, _ = self.hits[self.cur]
        return f"{name} " if args else name

    def finished(self) -> bool:
        """The highlighted command stands in the row already, by either name."""
        name = self.hits[self.cur][0]
        return self.typed.lower() in (name, _ALSO.get(name))

    def rows(self, width: int, height: int, color: bool, waits: bool) -> list[str]:
        """`height` rows, a rule first. `waits`: new text of the chat is waiting below."""
        room = height - 1
        self.first = min(max(self.first, self.cur - room + 1), self.cur)
        where = f" {self.cur + 1:>2} of {len(self.hits)} " if len(self.hits) > room else ""
        new = " new text below " if waits and width >= 40 else ""
        rule = "─" * (width - len(where) - len(new) - 4)
        out = [_c(_RULE, "──", color) + _c(DIM, new, color) + _c(_RULE, rule, color) + _c(DIM, where, color) + _c(_RULE, "──", color)]
        names = min(NAMES, max(13, width // 2))
        for i, (name, args, about) in enumerate(self.hits[self.first:self.first + room], self.first):
            on, bold = i == self.cur, len(self.typed) if name.startswith(self.typed.lower()) else 1
            left = cut(f"{name} {args}".rstrip(), names - 1)
            after = left[len(name):] + " " * (names - wide(left))
            tab = " Tab " if on and width >= 60 else ""
            says = cut(about, width - names - 3 - len(tab))
            fill = " " * (width - 2 - names - wide(says) - len(tab)) + tab
            if on:
                out.append(_c(_ON, "  ", color) + _c(f"{_ON};1", left[:bold], color) + _c(_ON, left[bold:len(name)] + after + says + fill, color)
                           if color else "> " + left[:len(name)] + after + says + fill)
            else:
                out.append("  " + _c("1", left[:bold], color) + left[bold:len(name)] + _c(DIM, after + says, color))
        return out + [""] * (height - len(out))
