"""The terminal chat's live `⠋ thinking · 12s` line, shown during every quiet stretch of a run (issue 536).

The line is drawn only inside `WorkingUI.working()`, and only when the side stream is a terminal. Every
output method clears it first, and it stays away while a question is open. While a line is half written it
waits HALF_S seconds, then shows on the row below and leaves the cursor where it was.

Where the line shows and colour is on, the model's thinking is not printed: the line counts it, `thought for 12s` stays above the
text that follows, and /thoughts prints it (issue 856). A thought that ends in a tool call leaves nothing.
"""

from __future__ import annotations

import functools
import itertools
import shutil
import sys
import textwrap
import threading
import time
from contextlib import contextmanager, nullcontext

from .agent import TerminalUI
from .answer import Answer, ran
from .banner import DIM, FRAMES, SPICE, _c, is_tty, use_color


def during(ui, fn, *args, **kwargs):
    """Call fn with the line showing, if this UI has one. Under a run stands how long it took."""
    with getattr(ui, "working", nullcontext)(getattr(fn, "__name__", "") == "run"):
        return fn(*args, **kwargs)


def _holding(method):
    """No line for the whole call: it prints by itself, or waits for the person to type."""
    @functools.wraps(method)
    def call(self, *args, **kwargs):
        done = False
        try:
            with self._lock:
                self._end_text()
                self._clear()
                self._holds += 1
                if self._holds == 1:
                    self._asked = time.monotonic()
            result = method(self, *args, **kwargs)
            done = True
            return result
        finally:
            with self._lock:
                self._holds -= 1
                if not self._holds:
                    self._waited += time.monotonic() - self._asked
                self._midline = not done   # an interrupted prompt is still on its line
                self._since = time.monotonic()
    return call


class WorkingUI(TerminalUI):
    TICK = 0.1
    HALF_S = 2.0    # silence on a half-written line before the line shows below it
    MIN_COLS = 24   # narrower, the line would wrap and leave rows behind

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._lock = threading.RLock()   # one for every write and clear, so a frame can't land inside output
        self._drawn = None               # the stream the line is on right now
        self._below = False              # it is on the row under a half-written line
        self._holds = 0                  # open prompts (they nest)
        self._asked = self._waited = 0.0  # when the open prompt came, and the seconds this run waited on prompts
        self._midline = False
        self._since = 0.0
        self._live = False               # inside working(), on a terminal with colour
        self._after_tool = False         # the last output was a tool's line or a note
        self._answer = Answer()

    def _clear(self) -> None:
        if self._drawn:
            self._drawn.write("\0337\r\n\033[K\0338" if self._below else "\r\033[K")
            self._drawn.flush()
            self._drawn = None

    def _emit(self, write, text: str, end: str = "", on_screen: bool = True) -> None:
        if not text + end:
            return write(text)
        with self._lock:
            self._clear()
            write(text)
            if on_screen:   # an answer going to a pipe doesn't move the cursor here
                self._midline = not (text + end).endswith("\n")
            self._since = time.monotonic()

    def say(self, text: str) -> None:
        on_screen = self._side() is sys.stdout
        if not self._live or not on_screen:
            return self._emit(super().say, text, on_screen=on_screen)
        with self._lock:
            shown = self._answer.say(text, time.monotonic() - self._since, shutil.get_terminal_size().columns)
            if not self._answer.begun:   # only the blank lines before a text
                return
            self._clear()   # also when all of it is held back: the line has to move to the row below
            super().say(shown)
            self._midline = not text.endswith("\n")   # also when a half-arrived mark is held back
            self._since = time.monotonic()

    def _end_text(self) -> None:
        if held := self._answer.end():
            self._clear()
            super().say(held)

    def think(self, text: str) -> None:
        if not self._live:
            return self._emit(super().think, text)
        with self._lock:
            if self._answer.think(text) and self._after_tool:   # the seconds before were the tool's
                self._since, self._after_tool = time.monotonic(), False

    def show_thoughts(self) -> None:
        if text := self._answer.thoughts():
            width = max(20, shutil.get_terminal_size().columns)
            for line in text.split("\n"):
                super().think("\n".join(textwrap.wrap(line, width, replace_whitespace=False) or [""]) + "\n")
        else:
            self.info("no thinking in the last run" if self.color else "without colour the thinking is printed as it comes")

    def info(self, text: str) -> None:
        with self._lock:
            self._end_text()
            self._after_tool = True
            self._emit(super().info, text, end="\n")

    approve_edit = _holding(TerminalUI.approve_edit)
    approve_command = _holding(TerminalUI.approve_command)
    approve_remote = _holding(TerminalUI.approve_remote)
    approve_access = _holding(TerminalUI.approve_access)
    ssh_prompt = _holding(TerminalUI.ssh_prompt)
    ask = _holding(TerminalUI.ask)
    _input = _holding(TerminalUI._input)

    def _animate(self, stream, stop: threading.Event) -> None:
        color = use_color(stream)
        for frame in itertools.cycle(FRAMES):
            with self._lock:
                if stop.is_set():
                    return
                quiet = time.monotonic() - self._since
                fits = shutil.get_terminal_size().columns >= self.MIN_COLS
                if fits and not self._holds and (not self._midline or quiet >= self.HALF_S):
                    line = f"\033[K{_c(SPICE, frame, color)} {_c(DIM, f'thinking · {int(quiet)}s', color)}"
                    # below: index and back makes room on the last row, then save and restore the cursor
                    stream.write(f"\033D\033M\0337\r\n{line}\0338" if self._midline else f"\r{line}")
                    stream.flush()
                    self._drawn, self._below = stream, self._midline
            stop.wait(self.TICK)

    @contextmanager
    def working(self, timed: bool = False):
        stream = self._side()
        if not is_tty(stream):
            yield
            return
        self._holds, self._midline, self._since, self._waited = 0, False, time.monotonic(), 0.0
        start, ok = self._since, False
        self._live, self._after_tool, self._answer = self.color, False, Answer()
        stop = threading.Event()
        thread = threading.Thread(target=self._animate, args=(stream, stop), daemon=True)
        thread.start()
        try:
            yield
            ok = True
        finally:
            stop.set()   # first: a second Ctrl-C must not leave the thread drawing
            with self._lock:
                self._end_text()
                self._clear()
                if timed and self._live and stream is sys.stdout:
                    stream.write("\n" * self._midline + ran(time.monotonic() - start - self._waited, ok) + "\n")
                    self._midline = False
                self._live = False
            thread.join()
