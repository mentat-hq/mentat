"""The terminal chat's start: a small banner with the mentat sigil, and a spinner while it gets ready.

On a colour terminal the sigil is animated while mentat starts: the icon's two hooks are two sandworms that
crawl in and draw it, then it holds still. It is drawn in mentat's spice and sand colours (truecolor, or the
nearest of 256, which read on dark and light backgrounds). Off a terminal, or with NO_COLOR set, the banner
is plain text with no escape codes, and the spinner prints nothing.
"""

from __future__ import annotations

import atexit
import itertools
import os
import shutil
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from . import links


# mentat's icon (page/icons/mentat.svg) drawn in quadrant blocks, 6 rows: its two hooks are two sandworms.
SIGIL = (
    "   ▗▟▛▘ ",
    " ▗▟▛▜▙▖ ",
    "▟▛▘  ▝▜▙",
    "▜▙▖  ▗▟▛",
    " ▝▜▙▟▛▘ ",
    " ▗▟▛▘   ",
)
# How far along its worm each cell sits (a = tail tip ... z = head), for the pulse that runs along them.
ORDER = (
    "   fdca ",
    " kjhxwu ",
    "oml  tsq",
    "qst  lmo",
    " uwxhjk ",
    " acdf   ",
)
# The worms crawling in from the tail tips until they close the diamond.
GROW = (
    ("    ▝▛▘ ", "        ", "        ", "        ", "        ", " ▗▟▖    "),
    ("   ▗▟▛▘ ", "        ", "        ", "        ", "        ", " ▗▟▛▘   "),
    ("   ▗▟▛▘ ", "  ▝▛    ", "        ", "        ", "    ▟▖  ", " ▗▟▛▘   "),
    ("   ▗▟▛▘ ", " ▗▟▛    ", "  ▘     ", "     ▗  ", "    ▟▛▘ ", " ▗▟▛▘   "),
    ("   ▗▟▛▘ ", " ▗▟▛    ", "▝▛▘     ", "     ▗▟▖", "    ▟▛▘ ", " ▗▟▛▘   "),
    ("   ▗▟▛▘ ", " ▗▟▛    ", "▟▛▘   ▗▄", "▀▘   ▗▟▛", "    ▟▛▘ ", " ▗▟▛▘   "),
    ("   ▗▟▛▘ ", " ▗▟▛    ", "▟▛▘  ▝▜▙", "▜▙▖  ▗▟▛", "    ▟▛▘ ", " ▗▟▛▘   "),
    ("   ▗▟▛▘ ", " ▗▟▛▗▄▖ ", "▟▛▘  ▝▜▙", "▜▙▖  ▗▟▛", " ▝▀▘▟▛▘ ", " ▗▟▛▘   "),
    SIGIL,
)
# Amber at the top to spice at the bottom, one colour a row; and the pulse (head, trail).
ROWS_TRUE = ("244;170;52", "240;150;40", "234;130;30", "228;112;22", "222;96;16", "214;82;10")
ROWS_256 = (214, 214, 208, 208, 166, 166)
PULSE_TRUE, PULSE_256 = ("255;228;92", "255;196;48"), (227, 220)
SPICE, SAND, DIM = "38;5;166", "38;5;136", "2"
FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
TAGLINE = "I compute. You command."   # the same line as on the panel's new chat (ui/src/panel/quotes.ts)
HINT = "/help · Ctrl-C stops a run · /quit"


def is_tty(stream=None) -> bool:
    stream = stream or sys.stdout
    return bool(getattr(stream, "isatty", lambda: False)()) and os.environ.get("TERM") != "dumb"


def use_color(stream=None) -> bool:
    return is_tty(stream) and not os.environ.get("NO_COLOR")


def _c(code: str, text: str, on: bool) -> str:
    return f"\033[{code}m{text}\033[0m" if on else text


def _short(path: Path) -> str:
    home = str(Path.home())
    s = str(path)
    return "~" + s[len(home):] if s == home or s.startswith(home + os.sep) else s


def _truecolor() -> bool:
    return os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit")


def sigil(rows=SIGIL, pulse: float | None = None, color: bool = True) -> list[str]:
    """The icon's rows, coloured (truecolor where the terminal says it has it, else the nearest of 256).

    `pulse` (0 = tail tips, 1 = heads) lights the cells just behind that point on both worms.
    """
    if not color:
        return list(rows)
    true, out = _truecolor(), []
    for r, row in enumerate(rows):
        line, last = "", None
        for c, ch in enumerate(row):
            if ch == " ":
                line += ch
                continue
            behind = -1.0 if pulse is None or ORDER[r][c] == " " else pulse - (ord(ORDER[r][c]) - 97) / 25
            level = 0 if 0 <= behind < 0.14 else 1 if 0.14 <= behind < 0.30 else None
            if true:
                code = "38;2;" + (ROWS_TRUE[r] if level is None else PULSE_TRUE[level])
            else:
                code = f"38;5;{ROWS_256[r] if level is None else PULSE_256[level]}"
            if code != last:
                line, last = line + f"\033[{code}m", code
            line += ch
        out.append(line + "\033[0m")
    return out


def _name(version: str, color: bool) -> str:
    """The first row: the name, the version and mentat's line, which is left out where the window has no room for it."""
    width = shutil.get_terminal_size((80, 24)).columns
    line = f" · {TAGLINE}" if len(SIGIL[0]) + 2 + len(f"mentat {version} · {TAGLINE}") <= width else ""
    return _c(SAND, "mentat", color) + " " + _c(DIM, version + line, color)


def _lines(version: str, model: str, api: str, folder: Path, plan: bool, color: bool, newer: str = "", was: str = "") -> list[str]:
    host = api.split("://", 1)[-1].rstrip("/")
    says, run = (f"What's new since {was} · ", "/news") if was else (f"mentat {newer} is out · /quit, then: ", "mentat update")
    return [
        _name(version, color),
        model,   # the mode is on the input box's status line
        f"{' + '.join(_short(d) for d in links.projects(folder))} · llama.cpp {host}",
        _c(DIM, HINT, color),
        *([_c(DIM, says, color) + _c(SPICE, run, color)] if newer or was else []),
    ]


def _join(art: list[str], lines: list[str]) -> list[str]:
    top = (len(art) - len(lines)) // 2
    return [(a + "  " + (lines[i - top] if 0 <= i - top < len(lines) else "")).rstrip() for i, a in enumerate(art)]


def banner(version: str, model: str, api: str, folder: Path, plan: bool = False,
           color: bool | None = None, auto: bool = False, newer: str = "", was: str = "") -> str:
    """newer: the version of a newer mentat that is out. was: the one before an update that this chat is the first to tell of; it goes first."""
    color = use_color() if color is None else color
    return "\n".join(_join(sigil(color=color), _lines(version, model, api, folder, plan, color, newer, was)))


class Spinner:
    """One line `⠋ step...` redrawn every 80 ms on a terminal; does nothing otherwise."""

    def __init__(self, stream=None):
        self.stream = stream or sys.stdout
        self.on = is_tty(self.stream)
        self.color = use_color(self.stream)
        self.text = ""
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _draw(self) -> None:
        for frame in itertools.cycle(FRAMES):
            self.stream.write(f"\r\033[K{_c(SPICE, frame, self.color)} {_c(DIM, self.text + '...', self.color)}")
            self.stream.flush()
            if self._stop.wait(0.08):
                break
        self.stream.write("\r\033[K")
        self.stream.flush()

    def step(self, text: str) -> None:
        self.text = text
        if self.on and self._thread is None:
            self._thread = threading.Thread(target=self._draw, daemon=True)
            self._thread.start()

    def stop(self) -> None:
        if self._thread:
            self._stop.set()
            self._thread.join()
            self._thread = None


@contextmanager
def spinner(stream=None):
    s = Spinner(stream)
    try:
        yield s
    finally:
        s.stop()


class Intro:
    """The chat's start. On a colour terminal the two sandworms crawl in and draw the icon, a pulse runs along
    them while mentat gets ready (`step`), and `done` leaves the still banner. Anywhere else it is the plain
    spinner followed by the printed banner."""

    GROW_S, PULSE_S, PULSE_STEPS = 0.06, 0.1, 13

    def __init__(self, version: str, stream=None, newer: str = "", was: str = ""):
        self.stream = stream or sys.stdout
        self.version, self.newer, self.was = version, newer, was
        self.color = use_color(self.stream)
        size = shutil.get_terminal_size((0, 0))
        self.live = self.color and size.columns >= 48 and size.lines >= len(SIGIL) + 4
        self.lines: list[str] | None = None   # the banner's text, once the model is known
        self.status = ""
        self._spin = None if self.live else Spinner(self.stream)
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._drawn = False
        self._grown = False
        atexit.register(self.done)   # never leave the cursor hidden

    def _frame(self, art: list[str], final: bool = False) -> None:
        if self.lines:
            text = list(self.lines)
        else:
            text = [_name(self.version, True), "", "", "", *([""] if self.newer or self.was else [])]  # as many rows as the banner: nothing jumps
        if not final and self.status:
            text[3] = _c(DIM, self.status + "...", True)
        # no cursor and no line wrap: a line too long for the window is clipped, so the art stays in one piece
        up = f"\033[{len(art)}A" if self._drawn else "\033[?25l\033[?7l"
        self.stream.write(up + "".join(f"\r{row}\033[K\n" for row in _join(art, text)))
        self.stream.flush()
        self._drawn = True

    def _run(self) -> None:
        for i, rows in enumerate(GROW):
            with self._lock:
                self._frame(sigil(rows, pulse=(i + 1) / len(GROW) + 0.02))
            self._stop.wait(self.GROW_S)   # the worms always finish their crawl, about half a second
        self._grown = True
        for i in itertools.cycle(range(self.PULSE_STEPS)):
            if self._stop.is_set():
                break
            with self._lock:
                self._frame(sigil(pulse=i / 10))
            self._stop.wait(self.PULSE_S)

    def step(self, text: str) -> None:
        self.status = text
        if not self.live:
            self._spin.step(text)
        elif self._thread is None:
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def show(self, model: str, api: str, folder: Path, plan: bool = False) -> None:
        """The banner's text is known: print the banner (plain mode) or put the text beside the worms."""
        lines = _lines(self.version, model, api, folder, plan, self.color, self.newer, self.was)
        if self.live:
            with self._lock:
                self.lines = lines
        else:
            self._spin.stop()
            self._spin = Spinner(self.stream)   # a stopped spinner does not start again
            print("\n".join(_join(sigil(color=self.color), lines)), file=self.stream, flush=True)

    def _halt(self) -> None:
        if self._thread:
            while not self._grown and self._thread.is_alive():
                time.sleep(0.01)
            self._stop.set()
            self._thread.join()
            self._thread = None

    def done(self) -> None:
        """Settle on the still banner (or stop the spinner). Safe to call twice."""
        if not self.live:
            self._spin.stop()
            return
        self._halt()
        if self._drawn:
            if self.lines:
                self._frame(sigil(), final=True)
            else:   # nothing to show after all (Ollama is down): take the worms away
                self.stream.write(f"\033[{len(SIGIL)}A\r\033[J")
            self.stream.write("\033[?7h\033[?25h")
            self.stream.flush()
            self._drawn = False
