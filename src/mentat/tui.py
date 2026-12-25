"""The terminal chat's input: a folder trust check and a Claude-style input box.

Only used on a real terminal. The box is one input line between two rules, with a placeholder, and a status
line under it: the mode in its colour (shift+tab cycles Ask, Edit, Auto) on the left, the model on
the right. /mode turns the input line into a menu (menu.py). prompt_toolkit is imported here, after the banner is
on screen, so startup stays fast. Pipes, TERM=dumb and the VS Code panel never get here.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

MODES = ("ask", "edit", "auto")  # Shift+Tab never reaches Hands-off, it only leaves it
READING = "reading the clipboard"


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
                    symbol="┃", style=style, bottom_toolbar=" enter to confirm · ctrl-c to cancel")
    except (KeyboardInterrupt, EOFError):
        return False
    if ok and not is_home:
        remember_trust(root, store)
    return bool(ok)


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ---------- input box ----------

def history_file() -> Path:
    return Path.home() / ".local" / "share" / "mentat" / "cli-history"


class InputBox:
    """`read()` shows the box and returns the typed line. Shift+tab and the /mode menu change the mode through `switch`.

    Keys, as in most agent CLIs: Enter sends, Alt+Enter adds a line, Tab completes /commands and
    paths, Up/Down walk the history (kept across sessions unless incognito), Ctrl-L clears the screen,
    Ctrl-C clears the line and twice in a row leaves, Ctrl-D on an empty line leaves. Pastes keep their lines; a pasted path of a picture
    becomes an [Image #1] tag."""

    def __init__(self, switch, right: str, commands: list[str] | None = None,
                 history: Path | None = None, root: Path | None = None, chats=None):
        import asyncio
        import contextlib
        import contextvars
        import threading
        import time

        from . import menu, pictures, tour
        self.root = root
        self.pictures = pictures.Tray(root, history)
        self.typed = tour.resume(root) if root else ""  # the demo's next message, typed in but never sent

        from prompt_toolkit import PromptSession
        from prompt_toolkit.completion import Completer, Completion, PathCompleter
        from prompt_toolkit.document import Document
        from prompt_toolkit.filters import Condition, has_selection
        from prompt_toolkit.history import FileHistory, InMemoryHistory
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.key_binding.bindings.named_commands import get_by_name
        from prompt_toolkit.keys import Keys
        from prompt_toolkit.styles import Style

        self.switch, self.right, self.chats = switch, right, chats
        self.list_first = False  # `mentat -r`: the box opens with the list of chats
        self._picked: str | None = None  # the chat chosen in the /resume menu
        self.picked = lambda app, line: app.exit(result=line)
        self.menu: menu.Menu | None = None  # open: it has the keys, and its row stands where the text goes
        self.note = ""          # one-off hint in the status line ("press Ctrl-C again to exit")
        self._last_cc = 0.0
        self._reading: object | None = None  # the clipboard read under way; Ctrl-C drops it
        self._send = False      # Enter came during that read
        typing = Condition(lambda: self.menu is not None and self.menu.level == "path")
        cmds = sorted(set(commands or []))
        paths = PathCompleter(expanduser=True)

        class _Complete(Completer):
            def get_completions(self, document, event):
                text = document.text_before_cursor
                if typing():  # a folder, spaces and all
                    yield from paths.get_completions(document, event)
                    return
                if text.startswith("/") and " " not in text:
                    for c in cmds:
                        if c.startswith(text):
                            yield Completion(c, start_position=-len(text))
                    return
                word = text.split()[-1] if text and not text[-1].isspace() else ""
                if word and ("/" in word or word.startswith(("~", "."))):
                    yield from paths.get_completions(Document(word, len(word)), event)

        kb = KeyBindings()

        @kb.add("s-tab")
        def _(event):
            was = switch.mode
            switch(MODES[(MODES.index(was) + 1) % len(MODES)] if was in MODES else "ask")
            event.app.invalidate()

        complete = _Complete()

        @kb.add("tab")
        def _(event):
            """Complete in place; with several matches, add what they share and list them in the status line."""
            import os.path
            buf = event.current_buffer
            found = list(complete.get_completions(buf.document, None))
            if not found:
                return
            texts = [c.text for c in found]
            start = found[0].start_position
            common = os.path.commonprefix(texts)
            typed = buf.document.text_before_cursor[len(buf.document.text_before_cursor) + start:]
            if len(found) == 1 or len(common) > len(typed):
                buf.delete_before_cursor(-start)
                buf.insert_text(texts[0] if len(found) == 1 else common)
            self.note = "" if len(found) == 1 else "  ".join(c.display_text for c in found)[:80]
            event.app.invalidate()

        @kb.add("escape", "enter")  # not Ctrl-J: Enter typed ahead during a run arrives as Ctrl-J
        def _(event):
            event.current_buffer.insert_text("\n")

        @kb.add("c-c")
        def _(event):
            buf = event.current_buffer
            if buf.text or self._reading:
                self._reading = None
                buf.reset()
                self.note = ""
            elif time.monotonic() - self._last_cc < 2:
                event.app.exit(exception=KeyboardInterrupt())
                return
            else:
                self._last_cc = time.monotonic()
                self.note = "press Ctrl-C again to exit"
            event.app.invalidate()

        def from_clipboard(event):
            """Attach the clipboard's picture, else insert its text. On a thread: PowerShell takes seconds."""
            if self._reading or self.menu:
                return
            app, buf, loop = event.app, event.current_buffer, asyncio.get_running_loop()
            here = contextvars.copy_context()  # sending needs the running app, which a thread doesn't know
            mine = self._reading = object()
            self._send, self.note = False, READING

            def show(b64, text, why):
                if self._reading is not mine:  # Ctrl-C, or the box closed meanwhile
                    return
                self._reading, self.note = None, "" if b64 or text else why
                buf.insert_text(self.pictures.add(b64) if b64 else put(buf, text))
                if self._send and (b64 or text):
                    buf.validate_and_handle()
                app.invalidate()

            def read():
                b64, text, why = None, "", "couldn't read the clipboard"
                try:
                    b64, why = pictures.from_clipboard()
                    text = "" if b64 else pictures.clipboard_text()
                finally:
                    with contextlib.suppress(RuntimeError):  # the box is gone
                        loop.call_soon_threadsafe(show, b64, text, why, context=here)
            threading.Thread(target=read, daemon=True).start()
            app.invalidate()

        @kb.add("enter", filter=Condition(lambda: self._reading is not None))
        def _(event):  # sent once the clipboard has answered, never without its picture
            self._send = True

        def put(buf, data):
            data = data.replace("\r\n", "\n").replace("\r", "\n")
            if self.menu:
                return data.split("\n")[0]
            return data if buf.text.startswith("/") else self.pictures.paste(data)  # /add-folder PATH stays

        kb.add("c-v")(from_clipboard)        # terminals that paste with Ctrl+Shift+V pass it on
        kb.add("escape", "v")(from_clipboard)  # Windows Terminal keeps Ctrl+V for itself

        @kb.add(Keys.BracketedPaste)
        def _(event):
            if not event.data:  # some terminals paste "nothing" when the clipboard holds only a picture
                return from_clipboard(event)
            event.current_buffer.insert_text(put(event.current_buffer, event.data))

        @kb.add("backspace", filter=~has_selection)
        def _(event):
            buf = event.current_buffer
            tag = self.pictures.before(buf.document.text_before_cursor)
            if not tag:
                return get_by_name("backward-delete-char").call(event)
            buf.delete_before_cursor(tag[0])
            buf.insert_text(tag[1])

        open_ = Condition(lambda: self.menu is not None and self.menu.level != "path")

        @kb.add("enter", filter=~open_ & ~typing & Condition(lambda: self.session.default_buffer.text.strip() == "/mode"))
        def _(event):  # here, not sent: a sent command leaves its line in the chat and moves the box
            event.current_buffer.reset(append_to_history=True)
            self.note, self._reading = "", None
            self.menu = menu.Menu(switch)

        @kb.add("enter", filter=~open_ & ~typing & Condition(lambda: self.session.default_buffer.text.strip() == "/resume"))
        def _(event):
            if not self._list():
                return event.current_buffer.validate_and_handle()  # the chat says there is none
            event.current_buffer.reset()
            self.note, self._reading = "", None

        def menu_key(event, name):
            menu_, did = self.menu, self.menu.key(name)
            if did:
                self.menu = None
                if did[0] == "chat":  # sent, so the chat shows what was opened
                    self._picked = did[1]
                    line = f"/resume {menu_.items[menu_.cur].label}"
                    event.current_buffer.insert_text(line)
                    self.picked(event.app, line)  # not in the Up history: typed again it could mean another chat
                elif did != "close":
                    switch.pick(*did)

        for keys, name in {("left", "up"): "left", ("right", "down"): "right", ("enter",): "enter", ("escape",): "esc",
                           ("tab",): "tab", ("backspace",): "backspace", (Keys.Any,): None}.items():
            for k in keys:  # Any not eager: it would also swallow the terminal's own answers
                kb.add(k, filter=open_, eager=k != Keys.Any)(lambda e, name=name: menu_key(e, name or e.data))
        for k in ("c-c", "c-d", Keys.SIGINT):
            kb.add(k, filter=open_, eager=True)(lambda e: setattr(self, "menu", None))
        # Every other key does nothing: a paste could pick something, history or a search would fill the hidden text.
        def leave(event, menu_too=True):
            event.current_buffer.reset()
            self.note = ""
            if menu_too:
                self.menu = None
            else:
                self.menu.level, self.menu.warn = "hands-off", ""

        @kb.add("enter", filter=typing, eager=True)
        def _(event):
            self.note = ""
            if self.menu.add(event.current_buffer.text):
                event.current_buffer.reset()

        kb.add("escape", filter=typing, eager=True)(lambda e: leave(e, False))
        for k in ("c-c", "c-d", Keys.SIGINT):
            kb.add(k, filter=typing, eager=True)(leave)
        edits = {"left", "right", "home", "end", "delete", "c-h", "c-i", "c-a", "c-e", "c-k", "c-u", "c-w", "c-j", "c-m", "escape",
                 "c-c", "c-d", Keys.SIGINT.value, Keys.BracketedPaste.value}
        mine = {"left", "up", "right", "down", "c-m", "escape", "c-i", "c-h", "c-c", "c-d", "c-j", Keys.SIGINT.value}
        for k in Keys:
            if k.value not in mine and k not in (Keys.Any, Keys.CPRResponse, Keys.Ignore):
                kb.add(k, filter=open_, eager=True)(lambda e: None)
            if k.value not in edits and k not in (Keys.Any, Keys.CPRResponse, Keys.Ignore):
                kb.add(k, filter=typing, eager=True)(lambda e: None)

        if history:
            history.parent.mkdir(parents=True, exist_ok=True)
        self.session = PromptSession(
            history=FileHistory(str(history)) if history else InMemoryHistory(), key_bindings=kb,

            style=Style.from_dict({"rule": "#5c5c5c", "hint": "#7a7a7a", "bottom-toolbar": "noreverse",
                                   "placeholder": "#7a7a7a", "right": "#9a9a9a", "note": "#e8913a"}))
        self.session.layout.current_window.always_hide_cursor = open_
        self.session.wrap_lines = ~typing  # a long folder path slides, or the box would grow
        self.session.app.ttimeoutlen = 0.1  # a lone Esc closes the menu at once, not after half a second

    def _list(self) -> bool:
        """Open the list of older chats. False: there is none."""
        from . import menu
        rows = self.chats.rows() if self.chats else []
        self.menu = menu.Menu(self.switch, rows) if rows else None
        return bool(rows)

    def take_pick(self) -> str | None:
        """The id of the chat picked in the menu, once; None when /resume was typed with words."""
        picked, self._picked = self._picked, None
        return picked

    def _width(self) -> int:
        return shutil.get_terminal_size((80, 24)).columns

    def _message(self):
        w = self._width()
        if self.menu:
            return [*self.menu.rule(w), ("", "\n"), *self.menu.row(w)]
        return [("class:rule", "─" * w + "\n"), ("bold", "┃ ")]

    def _toolbar(self, keys: str = ""):
        from .menu import COLORS
        w, mode = self._width(), self.switch.mode
        if self.menu:
            return [("class:rule", "─" * w + "\n"), *self.menu.status(w, self.note)]
        left = f" {self.switch.label()}"
        hint = f" · {self.note}" if self.note else f" ({keys})" if keys else f" (shift+tab {'leaves' if mode == 'hands-off' else 'to cycle'})"
        right = self.right + " "
        if len(left) + len(hint) + len(right) >= w:  # too narrow: the mode and the note matter more than the model's name
            right = ""
        if len(left) + len(hint) > w and not (self.note or keys):
            hint = " (shift+tab)" if len(left) + 12 <= w else ""
        gap = max(1, w - len(left) - len(hint) - len(right))
        return [("class:rule", "─" * w + "\n"), (f"fg:{COLORS[mode]}", left),
                ("class:note" if self.note else "class:hint", hint), ("", " " * gap), ("class:right", right)]

    def read(self) -> str:
        from . import demo, tour
        from prompt_toolkit.formatted_text import FormattedText
        self.note, self._reading, self.menu, self._picked = "", None, None, None
        if self.list_first:
            self.list_first = False
            self.note = "" if self._list() else "no saved chat in this folder yet"
        typed, self.typed = self.typed, ""
        text = self.session.prompt(lambda: FormattedText(self._message()),
                                   bottom_toolbar=lambda: FormattedText(self._toolbar()),
                                   placeholder=lambda: FormattedText([("class:placeholder", "" if self.menu else 'Try "fix the failing test"')]),
                                   reserve_space_for_menu=0, default=typed)
        if self.root:
            tour.sent(self.root, text)
            self.typed = demo.prefill(self.root)  # a slash command leaves it for the next message
        return text
