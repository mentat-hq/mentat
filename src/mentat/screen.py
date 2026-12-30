"""Prints a chat above an input box that stays open and still.

The last BOX rows belong to the box, which prompt_toolkit draws: what mentat is doing, a rule, the input, a rule, the mode.
The chat goes above them in the normal screen, so the terminal's own scrollback, selection and copy work.
"""

from __future__ import annotations

import os
import re

from prompt_toolkit.utils import get_cwidth

BOX = 5
MIN_ROWS, MIN_COLS = BOX + 2, 24    # what a chat can start in
WRITE_S = 1 / 30                # little text is on its way when the window changes
KEPT = 200_000                  # characters kept to print the last screenful again
SETTLE_S, SETTLE_TRIES = 0.06, 15
_COLOR = re.compile(r"\033\[[0-9;]*m")
_PIECE = re.compile(r"\033\[[0-9;]*m|.", re.S)
JOINER = "\u200d"


def _pieces(text: str):
    """(piece, width): a colour code is (code, -1), a line break ("\\n", 0). Other control characters are left out: a cursor
    move in a model's answer must not reach the terminal."""
    for ch in _PIECE.findall(text.replace("\t", "    ")):
        if len(ch) > 1:
            yield ch, -1
        elif ch == "\n":
            yield ch, 0
        elif ch >= " " and not "\x7f" <= ch < "\xa0":
            yield ch, max(0, get_cwidth(ch))


def clip(line: str, width: int) -> str:
    """The start of a coloured line that fits in `width` columns."""
    out, used = "", 0
    for ch, w in _pieces(line):
        used += max(0, w)
        out += ch if used <= width else ""
    return out


class Screen:
    """Prints above the box. Each write sets the scroll region, goes to where the text ended, prints, releases the region
    and goes back to the input row. The terminal wraps long lines itself, so they copy whole and follow the width."""

    def __init__(self, app):
        self.app, self.out = app, app.output
        self.color = not os.environ.get("NO_COLOR")
        self.width, self.height = self._size()
        self.row = self.col = 1         # where the next character goes; col is width + 1 on a full row
        self.live = 0                   # columns used on the box's first row
        self.breaks = 1                 # line breaks at the end of the text so far
        self._last, self._kept = " ", ""
        self._wait: list[str] = []      # not printed yet: at most one write each WRITE_S
        self.held: list[str] | None = None   # what came since the window changed, until the terminal has answered
        self.cover: list[str] = []      # rows that lie over the chat's last ones (lay)
        self._old = (0, 0, 0)
        self._rows: list[int] = []      # the cursor rows the terminal reported since then
        self._timer = None

    @property
    def bottom(self) -> int:
        return max(1, self.height - BOX)

    def _size(self) -> tuple[int, int]:
        size = self.out.get_size()
        return size.columns, size.rows

    def write(self, text: str) -> None:
        if not text:
            return
        if plain := _PIECE.sub(lambda m: "" if len(m[0]) > 1 else m[0], text):
            ends = len(plain) - len(plain.rstrip("\n"))
            self.breaks = ends + (self.breaks if ends == len(plain) else 0)
        self._wait.append(text)
        if len(self._wait) == 1 and not self.cover:
            self.app.loop.call_later(WRITE_S, self.flush)

    def line(self, text: str) -> None:
        """A line of its own."""
        self.write(("" if self.breaks else "\n") + text + "\n")

    def flush(self) -> None:
        if self.cover and self.held is None and self._size() == (self.width, self.height):
            return
        text, self._wait = "".join(self._wait), []
        if self.held is None and self._size() != (self.width, self.height):   # the signal is still on its way
            self.resized()
        if self.held is not None:
            self.held.append(text)
        elif text:
            self._kept = (self._kept + text)[-KEPT:]
            self.out.write_raw(self._paint(text))
            self.out.flush()

    def close(self) -> None:
        """The box is gone: print what still waits and leave the cursor below the chat."""
        if self.cover and self.held is not None:    # in the middle of a change of the window: as it is now
            self._settle(self._size()[1] - 2)
        self.lay([])
        rest = "".join([*(self.held or []), *self._wait])
        self.out.write_raw(self._paint(rest) + f"\033[{min(self.row + 1, self.height)};1H\033[J")
        self.out.flush()

    def clear(self, text: str = "") -> None:
        """An empty chat area, then `text`."""
        if self.held is not None:
            return
        self._kept, self.breaks = text, 1
        self._reprint(text, 1)
        self.flush()

    def _reprint(self, text: str, top: int) -> None:
        # not ESC[2K on each row: GNOME Terminal fills the row with spaces, which wrap in a narrower window. And not ESC[J
        # from the first row: tmux files the whole screen in the scrollback then.
        wipe = f"\033[r\033[{top};1H\033[K\033[{min(top + 1, self.height)};1H\033[J"
        self.row, self.col = min(top, self.bottom), 1
        self.cover = []                 # wiped, and laid again when the box is drawn
        self.app.renderer.reset()       # the box is wiped too: it is drawn anew, at the bottom without asking where it is
        self.app.renderer._min_available_height = BOX
        self.out.write_raw(wipe + self._paint(text) + f"\033[{self.bottom + 1};1H")
        self.out.flush()

    def _paint(self, text: str) -> str:
        full = self.col > self.width    # the next character wraps: print the last one again, so the terminal knows it too
        col = self.width + 1 - get_cwidth(self._last[0]) if full else self.col
        buf = f"\033[?7h\033[1;{self.bottom}r\033[{self.row};{col}H\033[0m" + (self._last if full else "")
        odd = False     # after a joined emoji or an accent, terminals disagree on the column
        for ch, w in _pieces(text):
            if w < 0:
                buf += ch if self.color else ""
            elif ch == "\n":
                buf += "\r\n"
                self.row, self.col, odd = min(self.bottom, self.row + 1), 1, False
            elif w == 0:
                buf, self._last, odd = buf + ch, self._last + ch, True
            else:
                if self.col + w - 1 > self.width:
                    self.row, self.col = min(self.bottom, self.row + 1), 1
                elif odd and not self._last.endswith(JOINER):
                    buf += f"\033[{self.col}G"
                    odd = False
                buf, self._last = buf + ch, ch
                self.col += w
        # not ESC 7 and ESC 8: VS Code's terminal goes back one row too high for each line that scrolled in between
        cursor = self.app.renderer._cursor_pos
        return buf + f"\033[0m\033[r\033[{self.bottom + 1 + cursor.y};{cursor.x + 1}H"

    def lay(self, rows: list[str]) -> None:
        """Rows over the chat's last ones, just above the box. [] gives those back. Nothing scrolls: new text waits meanwhile."""
        if rows == self.cover or self.held is not None:
            return
        if not self.cover:
            self.flush()
            if self.held is not None:       # the window has just changed
                return
        first, top = self.bottom - len(rows) + 1, self.bottom - max(len(rows), len(self.cover)) + 1
        buf = "\033[0m" + "".join(f"\033[{row};1H\033[K" for row in range(top, self.bottom + 1))
        if first > top:
            for row, (text, color, goes_on) in enumerate(self._shown(), 1):
                if top <= row < first:      # a long line goes on by itself, so it still copies whole and follows the width
                    buf += (f"\033[{row};1H\033[0m" + color if row == top or not goes_on else "") + text
        buf += "".join(f"\033[{row};1H\033[0m{text}" for row, text in enumerate(rows, first))
        self.cover = rows
        cursor = self.app.renderer._cursor_pos
        self.out.write_raw(buf + f"\033[0m\033[{self.bottom + 1 + cursor.y};{cursor.x + 1}H")
        self.out.flush()
        if not rows:
            self.flush()

    def _shown(self) -> list[tuple[str, str, bool]]:
        """The chat's rows on the screen: the text, the colours it begins with, whether it goes on from the row before."""
        lines = self._kept.split("\n")
        before = "\n".join(lines[:-self.row])
        color = "".join(_COLOR.findall(before, before.rfind("\033[0m") + 4 if "\033[0m" in before else 0)) if self.color else ""
        rows = []
        for line in lines[-self.row:]:
            text, begins, goes_on, col = "", color, False, 1
            for ch, w in _pieces(line):
                if w < 0:
                    if self.color:
                        text, color = text + ch, "" if ch == "\033[0m" else color + ch
                    continue
                if col + w - 1 > self.width:
                    rows.append((text, begins, goes_on))
                    text, begins, goes_on, col = "", color, True, 1
                text, col = text + ch, col + w
            rows.append((text, begins, goes_on))
        return rows[-self.row:]

    def _rows_of(self, line: str, width: int = 0) -> int:
        col = rows = 1
        for _, w in _pieces(line):
            if w > 0:
                if col + w - 1 > (width or self.width):
                    col, rows = 1, rows + 1
                col += w
        return rows

    # The window changed. The terminal has wrapped its rows anew and moved some to or from the scrollback, each in its own
    # way. Only the row where it now has the cursor tells which lines are still on the screen, so nothing is printed until
    # it has given the same row three times.
    def resized(self) -> None:
        if self.held is None:
            self.held, self._old = [], (self.width, self.height, self.row)
        self._rows = []
        if self._timer:
            self._timer.cancel()
        self._timer = self.app.loop.call_later(SETTLE_S, self._ask, 0)

    def _ask(self, tries: int) -> None:
        if tries >= SETTLE_TRIES:       # a terminal that doesn't answer: the cursor is where the box has it
            return self._settle(self._size()[1] - 2)
        self._timer = self.app.loop.call_later(SETTLE_S, self._ask, tries + 1)
        self.out.write_raw("\033[6n")
        self.out.flush()

    def reported(self, row: int) -> None:
        self._rows.append(row)
        if len(self._rows) >= 3 and len(set(self._rows[-3:])) == 1:
            self._settle(row)

    def _settle(self, row: int) -> None:
        self._timer.cancel()
        if self._size()[1] < MIN_ROWS:   # no room for text above the box: wait for a taller window
            return
        width, height, text_row = self._old
        self.width, self.height = self._size()
        fold = lambda used: max(1, -(-used // self.width))  # noqa: E731
        empty = max(1, height - BOX) - text_row
        above = row - 1 - fold(width) - fold(self.live) - empty     # rows of the chat that are still on the screen
        lines = self._kept.split("\n")
        i, used = len(lines), 0
        if self.cover and (width != self.width or above < len(self.cover)):
            # the cover has wrapped too or is partly in the scrollback: print all again that was or can be on the screen, some of it twice
            now = 0
            while i and (used < text_row or now < self.bottom):
                i, used, now = i - 1, used + self._rows_of(lines[i - 1], width), now + self._rows_of(lines[i - 1])
            above = used
        while i and used + (more := self._rows_of(lines[i - 1])) <= above:
            i, used = i - 1, used + more
        held, self.held = "".join(self.held or []), None
        # above `top` is the end of a long line that starts in the scrollback, or the shell's own text
        self._reprint("\n".join(lines[i:]), max(1, above - used + 1))
        if held:
            self._wait.insert(0, held)
        if self._wait:      # also what waited below a cover, which is gone
            self.flush()
        self.app._redraw()
