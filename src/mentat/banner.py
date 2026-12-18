"""The terminal chat's start: a small banner with the mentat sigil, and a spinner while it gets ready.

On a terminal the banner is drawn in mentat's spice and sand colours (256-colour codes that read on dark and
light backgrounds). Off a terminal, or with NO_COLOR set, it is plain text with no escape codes, and the
spinner prints nothing.
"""

from __future__ import annotations

import itertools
import os
import sys
import threading
from contextlib import contextmanager
from pathlib import Path

# The extension icon (media/icon.svg) converted with chafa (quadrant blocks, 8 rows).
SIGIL = (
    "        ▃▅▖   ",
    "     ▂▅█▛▔    ",
    "  ▁▄▇▀▘▝▀▇▄▁  ",
    "▗▟▛▘      ▝▜▙▖",
    "▝▜▙▃      ▃▟▛▘",
    "  ▔▀▜▅▂▂▅█▀▔  ",
    "    ▂▟█▀▘     ",
    "   ▝▀▘        ",
)
SPICE, SAND, DIM = "38;5;166", "38;5;136", "2"
FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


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


def banner(version: str, model: str, api: str, folder: Path, plan: bool = False, reviewer: str | None = None,
           color: bool | None = None) -> str:
    color = use_color() if color is None else color
    host = api.split("://", 1)[-1].rstrip("/")
    lines = [
        _c(SAND, "mentat", color) + " " + _c(DIM, version, color),
        f"{model} · review {reviewer or 'off'} · {'plan' if plan else 'act'}",
        f"{_short(folder)} · ollama {host}",
    ]
    lines.append(_c(DIM, "/help for commands · Ctrl-C stops a run · /quit to leave", color))
    top = (len(SIGIL) - len(lines)) // 2
    rows = []
    for i, art in enumerate(SIGIL):
        text = lines[i - top] if 0 <= i - top < len(lines) else ""
        rows.append((_c(_icon_color(), art, color) + "  " + text).rstrip())
    return "\n".join(rows)


def _icon_color() -> str:
    """The icon's spice: truecolor where the terminal says it has it, else the nearest of 256."""
    if os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit"):
        return "38;2;215;110;40"
    return SPICE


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
