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

# The panel's mode accents (media/panel.css): Ask Bene Gesserit violet, Edit oasis teal, Auto spice,
# Shai-Hulud Ibad blue. Shift+Tab never reaches Shai-Hulud, it only leaves it.
MODES = ("ask", "edit", "auto")
COLORS = {"ask": "#c39bd3", "edit": "#4fb3a2", "auto": "#e8913a", "shai-hulud": "#4a8cff"}
READING = "reading the clipboard"
LABELS = {"ask": "ask mode: read-only", "edit": "edit mode: asks before changes", "auto": "auto mode on",
          "shai-hulud": "Shai-Hulud on"}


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

def history_file() -> Path:
    return Path.home() / ".local" / "share" / "mentat" / "cli-history"


class InputBox:
    """`read()` shows the box and returns the typed line. Shift+tab cycles the mode; `on_mode` applies it.

    Keys, as in most agent CLIs: Enter sends, Alt+Enter adds a line, Tab completes /commands and
    paths, Up/Down walk the history (kept across sessions unless incognito), Ctrl-L clears the screen,
    Ctrl-C clears the line and twice in a row leaves, Ctrl-D on an empty line leaves. Pastes keep their lines; a pasted path of a picture
    becomes an [Image #1] tag."""

    def __init__(self, mode: str, right: str, on_mode, commands: list[str] | None = None,
                 history: Path | None = None, root: Path | None = None):
        import asyncio
        import contextlib
        import contextvars
        import threading
        import time

        from . import demo, pictures
        self.root = root
        self.pictures = pictures.Tray(root, history)
        self.typed = demo.prefill(root) if root else ""  # the first message, typed in but never sent

        from prompt_toolkit import PromptSession
        from prompt_toolkit.completion import Completer, Completion, PathCompleter
        from prompt_toolkit.document import Document
        from prompt_toolkit.filters import Condition, has_selection
        from prompt_toolkit.history import FileHistory, InMemoryHistory
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.key_binding.bindings.named_commands import get_by_name
        from prompt_toolkit.keys import Keys
        from prompt_toolkit.styles import Style

        self.mode, self.right, self.on_mode = mode, right, on_mode
        self.note = ""          # one-off hint in the status line ("press Ctrl-C again to exit")
        self._last_cc = 0.0
        self._reading: object | None = None  # the clipboard read under way; Ctrl-C drops it
        self._send = False      # Enter came during that read
        cmds = sorted(set(commands or []))
        paths = PathCompleter(expanduser=True)

        class _Complete(Completer):
            def get_completions(self, document, event):
                text = document.text_before_cursor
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
            self.mode = MODES[(MODES.index(self.mode) + 1) % len(MODES)] if self.mode in MODES else "ask"
            self.on_mode(self.mode)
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
            if self._reading:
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

        if history:
            history.parent.mkdir(parents=True, exist_ok=True)
        self.session = PromptSession(
            history=FileHistory(str(history)) if history else InMemoryHistory(), key_bindings=kb,

            style=Style.from_dict({"rule": "#5c5c5c", "hint": "#7a7a7a", "bottom-toolbar": "noreverse",
                                   "placeholder": "#7a7a7a", "right": "#9a9a9a", "note": "#e8913a"}))

    def _width(self) -> int:
        return shutil.get_terminal_size((80, 24)).columns

    def _message(self):
        return [("class:rule", "─" * self._width() + "\n"), ("bold", "❯ ")]

    def _toolbar(self):
        w = self._width()
        left = f" ⏵⏵ {LABELS[self.mode]}"
        hint = f" · {self.note}" if self.note else " (shift+tab to cycle)"
        right = self.right + " "
        if self.note and len(left) + len(hint) + len(right) >= w:  # the note matters more than the model's name
            right = ""
        gap = max(1, w - len(left) - len(hint) - len(right))
        return [("class:rule", "─" * w + "\n"), (f"fg:{COLORS[self.mode]}", left),
                ("class:note" if self.note else "class:hint", hint), ("", " " * gap), ("class:right", right)]

    def read(self) -> str:
        from . import demo
        from prompt_toolkit.formatted_text import FormattedText
        self.note = ""
        self._reading = None
        typed, self.typed = self.typed, ""
        text = self.session.prompt(lambda: FormattedText(self._message()),
                                   bottom_toolbar=lambda: FormattedText(self._toolbar()),
                                   placeholder=FormattedText([("class:placeholder", 'Try "fix the failing test"')]),
                                   reserve_space_for_menu=0, default=typed)
        if self.root and text.strip() and not text.lstrip().startswith("/"):
            demo.use_prefill(self.root)
        return text
