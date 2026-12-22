"""The terminal chat's live `⠋ thinking · 12s` line, shown during every quiet stretch of a run (issue 536).

The line is drawn only inside `WorkingUI.working()`, and only when the side stream is a terminal. Every
output method clears it first, and it stays away while a question is open. While a line is half written it
waits HALF_S seconds, then shows on the row below and leaves the cursor where it was.
"""

from __future__ import annotations

import functools
import itertools
import shutil
import sys
import threading
import time
from contextlib import contextmanager, nullcontext

from .agent import TerminalUI
from .banner import DIM, FRAMES, SPICE, _c, is_tty, use_color


def during(ui, fn, *args, **kwargs):
    """Call fn with the line showing, if this UI has one."""
    with getattr(ui, "working", nullcontext)():
        return fn(*args, **kwargs)


def _holding(method):
    """No line for the whole call: it prints by itself, or waits for the person to type."""
    @functools.wraps(method)
    def call(self, *args, **kwargs):
        done = False
        try:
            with self._lock:
                self._clear()
                self._holds += 1
            result = method(self, *args, **kwargs)
            done = True
            return result
        finally:
            with self._lock:
                self._holds -= 1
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
        self._midline = False
        self._since = 0.0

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
        self._emit(super().say, text, on_screen=self._side() is sys.stdout)

    def think(self, text: str) -> None:
        self._emit(super().think, text)

    def info(self, text: str) -> None:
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
    def working(self):
        stream = self._side()
        if not is_tty(stream):
            yield
            return
        self._holds, self._midline, self._since = 0, False, time.monotonic()
        stop = threading.Event()
        thread = threading.Thread(target=self._animate, args=(stream, stop), daemon=True)
        thread.start()
        try:
            yield
        finally:
            stop.set()   # first: a second Ctrl-C must not leave the thread drawing
            with self._lock:
                self._clear()
            thread.join()
