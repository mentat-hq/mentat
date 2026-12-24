"""The terminal's /mode menu: one row in place of the input line, so the box keeps its height and nothing moves.

State and drawing only: the input box (tui.py) feeds it key names and shows its rows. A list that doesn't fit slides
(‹ › show there is more), and typing letters jumps to the first entry that has them.
"""

from __future__ import annotations

from typing import NamedTuple

from prompt_toolkit.utils import get_cwidth as wide

# The panel's mode accents (media/palette.css): Ask Bene Gesserit violet, Edit oasis teal, Auto spice, Shai-Hulud Ibad blue.
COLORS = {"ask": "#c39bd3", "edit": "#4fb3a2", "auto": "#e8913a", "shai-hulud": "#4a8cff"}


class Item(NamedTuple):
    value: str
    label: str
    about: str
    color: str
    opens: bool = False  # Enter opens another list


MODES = [Item("ask", "Ask", "Reads only, changes nothing", COLORS["ask"]),
         Item("edit", "Edit", "Asks before every change", COLORS["edit"]),
         Item("auto", "Auto", "Edits and safe commands run without asking", COLORS["auto"], True)]


def cut(text: str, width: int) -> str:
    if wide(text) <= width:
        return text
    while text and wide(text) >= width:
        text = text[:-1]
    return text + "…" if width > 0 else ""


class Menu:
    """`key()` takes a key name or a typed letter and says what to do: None (stay), "close", or (mode, preset)."""

    def __init__(self, mode: str, presets: list[dict], preset: str):
        self.presets = [Item(p["name"], p["label"], p["short"][:1].upper() + p["short"][1:], COLORS["auto"]) for p in presets]
        self.preset = preset
        self._open(MODES, mode)

    def _open(self, items: list[Item], value: str) -> None:
        self.items, self.first, self.find = items, 0, ""
        self.cur = next((i for i, it in enumerate(items) if it.value == value), 0)

    def _hits(self) -> list[int]:
        return [i for i, it in enumerate(self.items) if self.find.lower() in it.label.lower()]

    def key(self, k: str):
        top, hits = self.items is MODES, self._hits()
        if k in ("left", "right"):
            self.find = ""
            self.cur = max(0, min(len(self.items) - 1, self.cur + (1 if k == "right" else -1)))
        elif k == "esc":
            if self.find:
                self.find = ""
            elif top:
                return "close"
            else:
                self._open(MODES, "auto")
        elif k == "enter" and hits:
            it = self.items[self.cur]
            if not top:
                return "auto", it.value
            if not it.opens:
                return it.value, None
            self._open(self.presets, self.preset)
        elif k == "tab" and self.find and hits:
            self.cur = next((i for i in hits if i > self.cur), hits[0])
        elif k == "backspace" or (len(k) == 1 and k.isprintable() and not top):
            self.find = self.find[:-1] if k == "backspace" else (self.find + k).lstrip()
            if self.find and self._hits() and self.cur not in self._hits():
                self.cur = self._hits()[0]
        return None

    def _room(self, width: int) -> int:
        return width - (3 if self.items is MODES else 9)  # "❯ ", "Auto ›" and the last column

    def _window(self, room: int) -> tuple[int, int]:
        """First and last + 1 of the entries that fit, moved as little as it takes to show the current one."""
        def fits(a: int, b: int) -> bool:
            used = sum(wide(self._name(i, room)) + 1 for i in range(a, b))
            return used + (3 if a else 0) + (1 if b < len(self.items) else 0) <= room
        if fits(0, len(self.items)):
            self.first = 0
        self.first = min(self.first, self.cur)
        while self.first < self.cur and not fits(self.first, self.cur + 1):
            self.first += 1
        last = self.cur + 1
        while last < len(self.items) and fits(self.first, last + 1):
            last += 1
        return self.first, last

    def _name(self, i: int, room: int) -> str:
        it = self.items[i]
        return f" {cut(it.label, max(1, min(24, room - 7)))}{' ›' if it.opens else ''} "

    def row(self, width: int) -> list[tuple[str, str]]:
        """The menu line; it leaves the last column free, where the terminal's cursor waits."""
        out = [("bold", "❯ ")] + ([] if self.items is MODES else [(f"fg:{COLORS['auto']} bold", "Auto ›")])
        room = self._room(width)
        first, last = self._window(room)
        out += [("class:hint", " ‹ ")] if first else []
        for i in range(first, last):
            out += [(f"fg:{self.items[i].color}" + (" reverse bold" if i == self.cur else ""), self._name(i, room)), ("", " ")]
        return out + ([("class:hint", "›")] if last < len(self.items) else [])

    def status(self, width: int) -> list[tuple[str, str]]:
        """What the current entry does, and the keys. A narrow window cuts the first, then drops the second."""
        it, hits, top = self.items[self.cur], self._hits(), self.items is MODES
        first, last = self._window(self._room(width))
        where, about, keys = "", it.about, "←→ move · enter pick · esc " + ("close" if top else "back")
        if self.find:
            where = f"find: {cut(self.find, 20)} · "
            if hits:
                where += f"{hits.index(self.cur) + 1} of {len(hits)} · " if self.cur in hits else ""
                keys = "tab next match · enter pick · esc clear"
            else:
                about, keys = "no match", "backspace · esc clear"
        elif first or last < len(self.items):
            where, keys = f"{self.cur + 1} of {len(self.items)} · ", "a-z find · enter pick · esc back"
        where = cut(where, width - 2)
        keys = keys + " " if wide(where) + len(keys) + 16 <= width else ""
        about = cut(about, width - wide(where) - len(keys) - 3)
        gap = max(0, width - 1 - wide(where) - wide(about) - len(keys))
        return [("class:hint", " " + where), (f"fg:{it.color}", about), ("", " " * gap), ("class:right", keys)]
