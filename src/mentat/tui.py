"""The terminal chat's input: a folder trust check and a Claude-style input box.

Only used on a real terminal. The box is one input line between two rules, with a placeholder, and a status
line under it: the mode (shift+tab cycles Ask, Edit, Auto in mentat's mode colours) on the left, the model
and reviewer on the right. prompt_toolkit is imported here, after the banner is on screen, so startup stays
fast. Pipes, TERM=dumb and the VS Code panel never get here.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

# The panel's mode accents (media/panel.css): Ask Bene Gesserit violet, Edit oasis teal, Auto spice.
MODES = ("ask", "edit", "auto")
COLORS = {"ask": "#c39bd3", "edit": "#4fb3a2", "auto": "#e8913a"}
LABELS = {"ask": "ask mode: read-only", "edit": "edit mode: asks before changes", "auto": "auto mode on"}


def _store() -> Path:
    return Path.home() / ".config" / "mentat" / "access.json"


# ---------- folder trust ----------

def _load(store: Path) -> dict:
    try:
        data = json.loads(store.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def is_trusted(root: Path, store: Path | None = None) -> bool:
    store = store or _store()
    return str(root) in [x for x in _load(store).get("trusted_folders", []) if isinstance(x, str)]


def remember_trust(root: Path, store: Path | None = None) -> None:
    store = store or _store()
    data = _load(store)
    items = [x for x in data.get("trusted_folders", []) if isinstance(x, str)]
    if str(root) not in items:
        items.append(str(root))
    data["trusted_folders"] = items
    try:
        store.parent.mkdir(parents=True, exist_ok=True)
        store.write_text(json.dumps(data, indent=2))
    except OSError:
        pass


def trust_check(root: Path, home: Path | None = None, store: Path | None = None) -> bool:
    """Ask once per folder whether mentat may work in it. The home folder is asked every time, with a warning."""
    home = (home or Path.home()).resolve()
    is_home = root == home
    if not is_home and is_trusted(root, store):
        return True
    from prompt_toolkit.formatted_text import HTML
    from prompt_toolkit.shortcuts import choice
    from prompt_toolkit.styles import Style

    warn = ("\n<warn>This is your home folder. mentat can read and change everything under it."
            " Start it in a project folder instead.</warn>\n" if is_home else "")
    msg = HTML(f"<title>Accessing workspace:</title>\n\n<b>{_esc(str(root))}</b>\n\n"
               "Quick safety check: is this a project you created or one you trust?\n"
               "mentat will be able to read, edit, and run commands here.\n" + warn)
    style = Style.from_dict({"title": "#e8913a bold", "warn": "#e8913a", "selected-option": "#e8913a bold",
                             "bottom-toolbar": "noreverse #808080"})
    try:
        ok = choice(msg, options=[(False, "No, exit"), (True, "Yes, I trust this folder")], default=False,
                    symbol="❯", style=style, bottom_toolbar=" enter to confirm · ctrl-c to cancel")
    except (KeyboardInterrupt, EOFError):
        return False
    if ok and not is_home:
        remember_trust(root, store)
    return bool(ok)


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ---------- input box ----------

class InputBox:
    """`read()` shows the box and returns the typed line. Shift+tab cycles the mode; `on_mode` applies it."""

    def __init__(self, mode: str, right: str, on_mode):
        from prompt_toolkit import PromptSession
        from prompt_toolkit.history import InMemoryHistory
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.styles import Style

        self.mode, self.right, self.on_mode = mode, right, on_mode
        kb = KeyBindings()

        @kb.add("s-tab")
        def _(event):
            self.mode = MODES[(MODES.index(self.mode) + 1) % len(MODES)]
            self.on_mode(self.mode)
            event.app.invalidate()

        self.session = PromptSession(history=InMemoryHistory(), key_bindings=kb, style=Style.from_dict({
            "rule": "#5c5c5c", "hint": "#7a7a7a", "bottom-toolbar": "noreverse", "placeholder": "#7a7a7a",
            "right": "#9a9a9a"}))

    def _width(self) -> int:
        return shutil.get_terminal_size((80, 24)).columns

    def _message(self):
        return [("class:rule", "─" * self._width() + "\n"), ("bold", "❯ ")]

    def _toolbar(self):
        w = self._width()
        left = f" ⏵⏵ {LABELS[self.mode]}"
        hint = " (shift+tab to cycle)"
        right = self.right + " "
        gap = max(1, w - len(left) - len(hint) - len(right))
        return [("class:rule", "─" * w + "\n"), (f"fg:{COLORS[self.mode]}", left), ("class:hint", hint),
                ("", " " * gap), ("class:right", right)]

    def read(self) -> str:
        from prompt_toolkit.formatted_text import FormattedText
        return self.session.prompt(lambda: FormattedText(self._message()),
                                   bottom_toolbar=lambda: FormattedText(self._toolbar()),
                                   placeholder=FormattedText([("class:placeholder", 'Try "fix the failing test"')]),
                                   reserve_space_for_menu=0)


def mode_of(plan: bool, auto_edit: bool) -> str:
    return "ask" if plan else ("auto" if auto_edit else "edit")
