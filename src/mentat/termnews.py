"""`/news`: What's new of the terminal chat's own. The same notes as on the page (updates.py), but first those that name something
to type or see in a terminal, each with that line. The others are only counted, with the command that prints all."""

from __future__ import annotations

import re
import shutil
import textwrap

from . import __version__, updates
from .banner import DIM, SAND, SPICE, _c

OWN = "terminal-news"  # the note about /news: who reads it here knows
_KINDS = ("new", "better", "fixed", "know")
_HERE = re.compile(r"`(?:mentat |/[a-z-]+[ `])|\bterminal chat\b", re.I)


def _line(note: dict) -> str | None:
    """What it says for the terminal. None: it is about something else."""
    lines = [x for x in (note["text"], *note["points"]) if x]
    if found := next((x for x in lines if _HERE.search(x)), None):
        return found
    return (lines or [""])[0] if _HERE.search(note["title"]) else None


def _first(notes: list[dict]) -> list[dict]:
    return sorted((n for n in notes if n["kind"] in _KINDS and n["topic"] != OWN and _line(n) is not None), key=lambda n: _KINDS.index(n["kind"]))


def _rows(text: str, ahead: str, width: int, code: str, color: bool) -> list[str]:
    whole = re.sub(r"`[^`]+`", lambda m: m[0].replace(" ", "\0"), text)  # a command stays in one row
    rows = textwrap.wrap(whole, max(20, width - len(ahead)))
    parts = lambda row: re.split(r"`([^`]+)`", row.replace("\0", " "))  # noqa: E731
    return [ahead + "".join(_c(SPICE if i % 2 else code, x.replace("`", ""), color and bool(x) and bool(i % 2 or code)) for i, x in enumerate(parts(row))) for row in rows]


def said(color: bool = False) -> str:
    news = updates.news()
    if not news:
        return "Only a mentat that came from a release says what is new in it."
    now = updates.since(news)
    here = _first(now["notes"])
    size = shutil.get_terminal_size((80, 24))
    width, most = min(size.columns - 1, 100), max(3, min(6, (size.lines - 10) // 3))  # the heading stays in the window
    more = sum(n["topic"] != OWN for n in now["notes"]) - len(here[:most])
    out = [_c(SAND, "What's new in the terminal", color) + _c(DIM, f" · {__version__}" + (f", since {now['since']}" if now["since"] else ""), color)]
    if now["security"]:
        out.append("This release has security fixes.")
    if not here:  # what came last, so that it is never empty
        seen = {n["topic"]: n for r in reversed(news["older"]) for n in r["notes"]}
        here = _first([n for r in news["older"] for n in r["notes"] if seen.pop(n["topic"], None)])
        out.append("Nothing for the terminal in this version." + (" The last ones were:" if here else ""))
    for n in here[:most]:
        out += ["", *_rows(n["title"], "  ", width, "", color), *_rows(_line(n) or "", "    ", width, DIM, color)]
    out += ["", *_rows((f"{more} more change{'s' * (more > 1)}" if more else "All versions") + f" · /quit, then: `mentat update --notes{'' if more else ' all'}`", "", width, DIM, color)]
    return "\n".join(out)
