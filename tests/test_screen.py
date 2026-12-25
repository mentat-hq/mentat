"""The writer above the input box (screen.py), against a fake terminal: no line is lost and the box is never printed over."""

import re
import threading
from types import SimpleNamespace

import pytest
from prompt_toolkit.data_structures import Point, Size
from prompt_toolkit.utils import get_cwidth

from mentat.screen import BOX, Screen

CODE = re.compile(r"\033\].*?\033\\|\033\[([?\d;]*)([A-Za-z])|\033[()].|[^\033]", re.S)


class Row(list):
    wrapped = False     # it goes on in the next row


class Terminal:
    """What is sent, drawn: rows, scroll region and scrollback. A new size wraps the rows anew and moves rows to or from the
    scrollback, with the cursor's row at the bottom, as most terminals do."""

    def __init__(self, width=60, height=16):
        self.w, self.h = width, height
        self.rows, self.back = [self._blank() for _ in range(height)], []
        self.x = self.y = 0
        self.top, self.bot = 0, height - 1
        self.answer = lambda text: None
        self.drawn = lambda: None       # called after each write
        self.lock = threading.RLock()

    def _blank(self):
        return Row([" "] * self.w)

    def _down(self):
        if self.y != self.bot:
            self.y = min(self.h - 1, self.y + 1)
            return
        gone = self.rows.pop(self.top)
        if self.top == 0:
            self.back.append(gone)
        self.rows.insert(self.bot, self._blank())

    def write(self, text):
        with self.lock:
            for m in CODE.finditer(text):
                self._code(m[1], m[2]) if m[2] else self._char(m[0]) if len(m[0]) == 1 else None
            self.drawn()

    def _char(self, ch):
        if ch == "\r":
            self.x = 0
        elif ch == "\n":
            self._down()
        elif ch == "\b":
            self.x = max(0, self.x - 1)
        elif ch >= " " and (wide := get_cwidth(ch)):
            if self.x + wide > self.w:
                self.rows[self.y].wrapped = True
                self.x = 0
                self._down()
            self.rows[self.y][self.x:self.x + wide] = [ch, ""][:wide]
            self.x += wide

    def _code(self, args, name):
        n = [int(a or 0) for a in args.strip("?").split(";")]
        one = max(1, n[0])
        if name == "H":
            self.y, self.x = min(self.h, one) - 1, min(self.w, max(1, n[-1] if len(n) > 1 else 1)) - 1
        elif name == "r" and (len(n) == 1 or n[1] > n[0]):      # a region of one row is refused
            self.top, self.bot = (n[0] - 1, n[1] - 1) if len(n) > 1 else (0, self.h - 1)
            self.x = self.y = 0
        elif name in "ABCDG":
            self.y += {"A": -one, "B": one}.get(name, 0)
            self.x = one - 1 if name == "G" else min(self.x, self.w - 1) + {"C": one, "D": -one}.get(name, 0)
            self.y, self.x = min(self.h - 1, max(0, self.y)), min(self.w - 1, max(0, self.x))
        elif name in "JK":
            self.rows[self.y][self.x:], self.rows[self.y].wrapped = [" "] * (self.w - self.x), False
            for y in range(self.y + 1, self.h if name == "J" else 0):
                self.rows[y] = self._blank()
        elif name == "n":
            self.answer(f"\033[{self.y + 1};{self.x + 1}R")

    def resize(self, width, height):
        with self.lock:
            old, at = [*self.back, *self.rows], len(self.back) + self.y
            new, cursor = Terminal(width, len(old) * (self.w // width + 1) + 1), 0
            for i, row in enumerate(old):
                if i == at:
                    cursor = new.y
                new.write("".join(row) if row.wrapped else "".join(row).rstrip() + "\r\n")
            rows = new.rows[:max([cursor + 1, height, *(y + 1 for y, r in enumerate(new.rows) if "".join(r).strip())])]
            first = max(0, min(len(rows) - height, cursor))
            self.w, self.h, self.back, self.rows = width, height, rows[:first], rows[first:first + height]
            self.rows += [self._blank() for _ in range(height - len(self.rows))]
            self.y, self.x, self.top, self.bot = cursor - first, 0, 0, height - 1

    def lines(self):
        with self.lock:
            return ["".join(r).rstrip() for r in self.rows]

    def all(self):
        """The whole text, wrapped rows joined."""
        with self.lock:
            return "".join("".join(r) if r.wrapped else "".join(r).rstrip() + "\n" for r in [*self.back, *self.rows])


class Bench:
    """A Screen with a clock of its own and a box that is drawn like prompt_toolkit's."""

    def __init__(self, answers=True):
        self.term, self.timers = Terminal(), []
        renderer = SimpleNamespace(_cursor_pos=Point(0, 0), reset=lambda: None)
        loop = SimpleNamespace(call_later=self._later)
        out = SimpleNamespace(write_raw=self.term.write, flush=lambda: None,
                              get_size=lambda: Size(rows=self.term.h, columns=self.term.w))
        self.screen = Screen(SimpleNamespace(output=out, loop=loop, renderer=renderer, _redraw=self.box))
        if answers:
            self.term.answer = lambda text: self.screen.reported(int(text[2:].split(";")[0]))
        self.renderer = renderer
        self.screen.clear("first\n")
        self.box()

    def box(self):
        rule = "─" * self.term.w
        rows = ["live", rule, "┃ typed", rule, "mode"]
        self.term.write("".join(f"\033[{self.term.h - BOX + 1 + i};1H{r}" for i, r in enumerate(rows)))
        self.renderer._cursor_pos, self.screen.live = Point(2, 2), 4
        self.term.write(f"\033[{self.term.h - 2};3H")

    def _later(self, _seconds, fn, *args):
        timer = SimpleNamespace(off=False, cancel=lambda: setattr(timer, "off", True), run=lambda: timer.off or fn(*args))
        self.timers.append(timer)
        return timer

    def settle(self):
        while self.timers:
            self.timers.pop(0).run()

    def say(self, *numbers):
        for i in numbers:
            self.screen.write(f"line {i} 日本 {'long ' * 14 if i % 7 == 3 else ''}|\n")
            self.settle()

    def resize(self, width, height):
        self.term.resize(width, height)
        self.screen.resized()
        self.settle()

    def numbers(self):
        return [int(n) for n in re.findall(r"line (\d+) 日本 (?:long )*\|", self.term.all())]

    def box_is_whole(self):
        rule = "─" * self.term.w
        return self.term.lines()[-BOX:] == ["live", rule, "┃ typed", rule, "mode"]


@pytest.mark.parametrize("answers", [True, False])
def test_every_line_is_kept_once_through_changes_of_the_window(answers):
    b = Bench(answers)
    for start, size in zip(range(0, 60, 10), [(60, 11), (44, 11), (80, 20), (50, 12), (60, 16), (60, 16)]):
        b.say(*range(start, start + 10))
        assert b.box_is_whole()
        b.resize(*size)
        assert b.box_is_whole()
    assert sorted(set(b.numbers())) == list(range(60))      # none lost, none broken
    if answers:                                             # without an answer some may come twice
        assert b.numbers() == list(range(60)) and b.term.all().count("first") == 1


def test_a_window_too_low_for_the_box_waits_for_a_taller_one():
    b = Bench()
    b.say(*range(8))
    b.resize(60, 6)
    b.say(*range(8, 14))
    assert "line 8 " not in b.term.all()
    b.resize(60, 16)
    assert b.box_is_whole() and b.numbers() == list(range(14))


def test_text_that_comes_in_pieces_goes_on_where_it_ended():
    b = Bench()
    text = "a" * 57 + "日本" + "b" * 58 + "e\u0301" + "c" * 70     # full rows, a wide character that doesn't fit, an accent
    for piece in re.findall(".{1,3}", text):
        b.screen.write(piece)
        b.settle()
    b.screen.line("next")
    b.settle()
    rows = b.term.lines()
    assert "".join(rows[1:5]) == text.replace("\u0301", "") and rows[5] == "next" and b.box_is_whole()


def test_after_a_joined_emoji_the_column_is_set_anew():
    b = Bench()
    sent = []
    b.term.write = sent.append
    b.screen.out.write_raw = sent.append
    b.screen.write("a⚠\ufe0fb")     # one column for some terminals, two for others
    b.settle()
    assert "a⚠\ufe0f\033[3Gb" in "".join(sent)


def test_a_cursor_move_in_the_text_never_reaches_the_terminal():
    b = Bench()
    b.screen.write("a\033[2Jb\033[5;1Hc\x9b2Jd\n")
    b.settle()
    assert "a[2Jb[5;1Hc2Jd" in b.term.all() and b.box_is_whole()
