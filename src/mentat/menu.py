"""The terminal's /mode and /resume menus: one row in place of the input line, so the box keeps its height and nothing moves.

State and drawing only: the input box (tui.py) feeds it key names and shows its rows. A list that doesn't fit slides
(‹ › show there is more), and typing letters jumps to the first entry that has them.
"""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

from prompt_toolkit.utils import get_cwidth as wide

from .access import hands_off_folder_refusal
from .modes import short

# The panel's mode accents (media/palette.css): Ask Bene Gesserit violet, Edit oasis teal, Auto sand, Hands-off (id shai-hulud) Ibad blue.
COLORS = {"ask": "#c39bd3", "edit": "#4fb3a2", "auto": "#c8c088", "shai-hulud": "#4a8cff"}


class Item(NamedTuple):
    value: str
    label: str
    about: str
    color: str
    opens: bool = False  # Enter opens another list
    brief: str = ""  # said instead of `about` where that would be cut


MODES = [Item("ask", "Ask", "Reads only, changes nothing", COLORS["ask"]),
         Item("edit", "Edit", "Asks before every change", COLORS["edit"]),
         Item("auto", "Auto", "Edits and safe commands run without asking", COLORS["auto"], True),
         Item("shai-hulud", "Hands-off", "Works without asking inside the folders you pick. Paths outside them still ask.",
              COLORS["shai-hulud"], True, "Asks outside your folders, or if unsure")]


def cut(text: str, width: int) -> str:
    if wide(text) <= width:
        return text
    while text and wide(text) >= width:
        text = text[:-1]
    return text + "…" if width > 0 else ""


TITLES = {"auto": "Auto ›", "hands-off": "Hands-off ›", "path": "Hands-off ›"}
ADD = Item("+", "+ folder", "Add another folder", COLORS["shai-hulud"])


class Menu:
    """`key()` takes a key name or a typed letter and says what to do: None (stay), "close", or the arguments of
    modes.Switch.pick; with `chats` (resume.Chats.rows) "chat" and the id of the one picked. `level` is the list on
    show: modes, auto (presets), hands-off (folders), path (typing a folder) or chats."""

    def __init__(self, switch, chats: list[dict] | None = None):
        self.switch, self.warn, self.on, self.chats = switch, "", set(), chats or []
        self._open("chats" if chats else "modes", switch.mode)

    def _open(self, level: str, value: str) -> None:
        self.level, self.first, self.find = level, 0, ""
        if level == "modes":
            self.items = MODES
        elif level == "chats":
            self.items = [Item(c["id"], c["title"], f"{c['when']} · {c['title']}", COLORS[value]) for c in self.chats]
        elif level == "auto":
            self.items = [Item(p["name"], p["label"], p["short"][:1].upper() + p["short"][1:], COLORS["auto"])
                          for p in self.switch.presets()]
        else:
            found = self.switch.folders()
            self.on = {f["path"] for f in found if f["on"]}
            self.items = [self._folder(f["path"], f["why"]) for f in found] + [ADD]
        self.cur = next((i for i, it in enumerate(self.items) if it.value == value), 0)

    @staticmethod
    def _folder(path: str, why: str) -> Item:
        name = short(path)
        return Item(path, name, path if "…" in name else why, COLORS["shai-hulud"])

    def _hits(self) -> list[int]:
        return [i for i, it in enumerate(self.items) if self.find.lower() in it.label.lower() and (it is not ADD or not self.find)]

    def key(self, k: str):
        self.warn = ""
        hits, it = self._hits(), self.items[self.cur]
        if k in ("left", "right"):
            self.find = ""
            self.cur = max(0, min(len(self.items) - 1, self.cur + (1 if k == "right" else -1)))
        elif k == "esc":
            if not self.find and self.level in ("modes", "chats"):
                return "close"
            if not self.find:
                self._open("modes", "auto" if self.level == "auto" else "shai-hulud")
            self.find = ""
        elif k == "enter" and hits:
            return self._enter(it)
        elif k == "tab" and self.find and hits:
            self.cur = next((i for i in hits if i > self.cur), hits[0])
        elif self.level == "hands-off" and k in (" ", "+"):  # never letters here
            if k == "+":
                self.find, self.cur = "", len(self.items) - 1
            elif hits and it is not ADD:
                self.find = ""
                self.on ^= {it.value}
        elif k == "backspace" or (len(k) == 1 and k.isprintable() and self.level != "modes"):
            self.find = self.find[:-1] if k == "backspace" else (self.find + k).lstrip()
            if self.find and self._hits() and self.cur not in self._hits():
                self.cur = self._hits()[0]
        return None

    def _enter(self, it: Item):
        if self.level in ("auto", "chats"):
            return "auto" if self.level == "auto" else "chat", it.value
        if self.level == "modes":
            if not it.opens:
                return it.value, None
            self._open(*(("auto", self.switch.preset["name"]) if it.value == "auto" else ("hands-off", "")))
        elif self.find:  # ends the search only: letters and Enter pick a preset, and must not start this by habit
            self.find = ""
        elif it is ADD:
            self.level = "path"
        elif not self.on:
            self.warn = "Tick a folder first"
        else:
            return "shai-hulud", None, [i.value for i in self.items if i.value in self.on]
        return None

    def add(self, text: str) -> bool:
        """The folder typed after "+ folder": ticked, with the cursor on it. False: refused, and `warn` says why."""
        path = str((Path(self.switch.root) / Path(text.strip()).expanduser()).resolve())
        why = hands_off_folder_refusal(path) if text.strip() else "type a path"
        if why:
            self.warn = f"Not this one: {why}"
            return False
        if path not in [i.value for i in self.items]:
            self.items.insert(sum(i.value in self.on for i in self.items), self._folder(path, "Added. Deletes here can't be undone"))
        self.on.add(path)
        self.level, self.warn = "hands-off", ""
        self.cur = [i.value for i in self.items].index(path)
        return True

    def _title(self, width: int) -> str:
        return TITLES.get(self.level, "") if width >= 40 else ""

    def _room(self, width: int) -> int:
        return width - 3 - len(self._title(width))  # "❯ ", the title and the last column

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
        tick = "" if self.level != "hands-off" or it is ADD else "■ " if it.value in self.on else "□ "
        return f" {tick}{cut(it.label, max(1, min(24, room - 7 - len(tick))))}{' ›' if it.opens else ''} "

    def rule(self, width: int) -> list[tuple[str, str]]:
        """The line above the menu. It names every ticked folder, also the ones the row has slid past."""
        if self.level not in ("hands-off", "path"):
            return [("class:rule", "─" * width)]
        on = [i.label for i in self.items if i.value in self.on]
        says = "works without asking in: " + (" · ".join(on) or "nothing ticked yet")
        for less in (f"works without asking in {len(on)} folders", f"{len(on)} ticked"):
            if wide(says) > width - 6:
                says = less
        return [("class:rule", "── "), (f"fg:{COLORS['shai-hulud' if on else 'auto']}", says),
                ("class:rule", " " + "─" * (width - wide(says) - 4))]

    def row(self, width: int) -> list[tuple[str, str]]:
        """The menu line; it leaves the last column free, where the terminal's cursor waits."""
        out = [("bold", "❯ "), (f"fg:{self.items[0].color} bold", self._title(width))]
        if self.level == "path":
            return out + [("class:hint", " add folder: ")]
        room = self._room(width)
        first, last = self._window(room)
        out += [("class:hint", " ‹ ")] if first else []
        for i in range(first, last):
            color = "" if self.level == "hands-off" and i != self.cur and self.items[i].value not in self.on else f"fg:{self.items[i].color}"
            out += [(color + (" reverse bold" if i == self.cur else ""), self._name(i, room)), ("", " ")]
        return out + ([("class:hint", "›")] if last < len(self.items) else [])

    def status(self, width: int, note: str = "") -> list[tuple[str, str]]:
        """What the current entry does, and the keys. A narrow window cuts the first, then drops the second."""
        it, hits, folders = self.items[self.cur], self._hits(), self.level == "hands-off"
        first, last = self._window(self._room(width))
        slides, where, about = first or last < len(self.items), "", self.warn or it.about
        go = "space tick · enter " + ("update" if self.switch.mode == "shai-hulud" else "start") if folders else "enter pick"
        keys = f"←→ move · {go} · esc " + ("close" if self.level in ("modes", "chats") else "back")
        if folders:
            keys = "enter type a path · esc back" if it is ADD else f"{go} · esc back"
        if self.level == "path":
            about, keys = note or self.warn or "Works without asking in this folder too", "tab complete · enter add · esc back"
        elif self.find:
            where = f"find: {cut(self.find, 20)} · "
            if hits:
                where += f"{hits.index(self.cur) + 1} of {len(hits)} · " if self.cur in hits else ""
                keys = "tab next · space tick · enter ok · esc clear" if folders else "tab next match · enter pick · esc clear"
            else:
                about, keys = "no match", "backspace · esc clear"
        elif slides:
            where = f"{self.cur + 1} of {len(self.items)} · "
            keys = keys.replace("←→ move", "a-z find") if not folders else keys if it is ADD else f"a-z find · {go}"
        if self.level == "chats" and wide(where) + wide(it.about) + len(keys) + 3 > width:
            keys = keys.split(" · ", 1)[-1]  # the title matters more than the first hint
        where = cut(where, width - 2)
        keys = keys + " " if wide(where) + len(keys) + 16 <= width else ""
        if it.brief and about == it.about and wide(where) + wide(about) + len(keys) + 3 > width:
            about = it.brief
        about = cut(about, width - wide(where) - len(keys) - 3)
        gap = max(0, width - 1 - wide(where) - wide(about) - len(keys))
        return [("class:hint", " " + where), (f"fg:{COLORS['auto'] if self.warn else it.color}", about), ("", " " * gap),
                ("class:right", keys)]
