"""The terminal chat on the panel's session: typing works while mentat thinks and answers.

Off unless MENTAT_STILL_TERMINAL=1 (switches.py). `json_repl` runs on a thread and its messages and events go through memory
instead of pipes. This thread owns the screen (screen.py): it turns the events into text and what is typed into the messages
the panel sends.
"""

from __future__ import annotations

import contextlib
import json
import queue
import shutil
import threading
import time

from prompt_toolkit.application import Application
from prompt_toolkit.filters import Condition
from prompt_toolkit.formatted_text import FormattedText
from prompt_toolkit.input import DummyInput
from prompt_toolkit.keys import Keys
from prompt_toolkit.output import DummyOutput
from prompt_toolkit.utils import get_cwidth as wide

from . import stopping
from .answer import Answer, ran
from .asking import CARDS, OVER, Ask
from .banner import DIM, _c
from .menu import cut
from .screen import BOX, MIN_COLS, MIN_ROWS, Screen, clip

QUIET_S = 1.0       # a question takes the row of a half-typed message once nothing was typed for this long
HERE_S = 1.0        # at most one "the person is here" in this time


def fits() -> bool:
    """Can this chat be shown here? The box needs parts of prompt_toolkit that a later version may rename."""
    size, app = shutil.get_terminal_size((0, 0)), Application(input=DummyInput(), output=DummyOutput())
    return (size.lines >= MIN_ROWS and size.columns >= MIN_COLS and hasattr(app, "_redraw") and hasattr(app, "_on_resize")
            and hasattr(app.renderer, "_min_available_height") and hasattr(app.renderer, "_cursor_pos"))


class Chat:
    """The client: what is typed goes to the session as the panel's messages, its events come back as printed text."""

    def __init__(self, agent, box, banner: str):
        self.agent, self.box, self.banner = agent, box, banner
        self.session, self.app = box.session, box.session.app
        self.screen = Screen(self.app)
        self.answer = Answer()
        self.inbox: queue.Queue = queue.Queue()
        self.doing, self.since = "", 0.0    # "" when nothing runs
        self.began = 0.0                    # when the run began
        self.stopping, self.stopped = False, 0.0    # when Stop was pressed last
        self.taken_back: list[int] = []     # queued messages that Stop gives back
        self.said = False                   # text since the last tool call
        self.queued: dict[int, str] = {}    # sent during the run, not read yet
        self.asks: list[Ask] = []           # questions of the session; the first is asked
        self.asking = False                 # it has the input row
        self.draft = None                   # what was in the row before
        self.keyed = self.told = self.opened = 0.0  # the last key, the last "here" sent, when the question took the row
        self.failed: BaseException | None = None
        self._steers = 0
        self._keys()

    def send(self, **msg) -> None:
        self.inbox.put(json.dumps(msg) + "\n")

    # ---- the session's side: JsonUI writes its events here, on its own thread

    def write(self, text: str) -> None:
        for line in text.splitlines():
            with contextlib.suppress(RuntimeError):     # the chat was left: the loop is closed
                self.loop.call_soon_threadsafe(self.on, json.loads(line))

    def flush(self) -> None:
        pass

    def _serve(self) -> None:
        from . import agent as agent_mod
        try:
            agent_mod.json_repl(self.agent, iter(self.inbox.get, None), terminal=True)
        except BaseException as e:  # noqa: BLE001 - raised again once the box is closed
            self.failed = e
        with contextlib.suppress(RuntimeError):
            self.loop.call_soon_threadsafe(self._leave)

    def _leave(self) -> None:
        if self.app.is_running and not self.app.is_done:
            self.app.exit(result="")

    # ---- events

    def _do(self, what: str) -> None:
        if what != self.doing:
            self.doing, self.since = what, time.monotonic()

    def _sent(self, text: str) -> None:
        # the colour ends on each row: a row that scrolls in would be filled with it
        rows = "\n".join(f"\033[38;5;255;48;5;238m┃ {line}\033[0m" for line in text.split("\n"))
        self.screen.write("\n" * max(0, 2 - self.screen.breaks) + rows + "\n\n")

    def _info(self, text: str) -> None:
        self.screen.write(self.answer.end())
        self.screen.line(_c("36", text, True))

    def on(self, ev: dict) -> None:
        kind, text = ev.get("type"), str(ev.get("text") or "")
        if kind == "think":
            if self.answer.think(text):
                self._do("thinking")
        elif kind == "say":
            took = time.monotonic() - self.since
            self.screen.write(self.answer.say(text, took, self.screen.width))
            if self.answer.begun:
                self.said = True
                self._do("answering")
        elif kind == "info":
            self._info(text)
        elif kind == "tool_start":
            self.screen.write(self.answer.end())
            self.said = False
            self._do(f"running {ev.get('name')}")
        elif kind == "tool_end":
            self._do("thinking")
        elif kind == "secret_found":
            self._info("Secret found, git did not run: " + ", ".join(f"{f.get('file')}:{f.get('line')}" for f in ev.get("found") or []))
        elif kind == "steered":
            self.screen.write(self.answer.end())
            for i in ev.get("ids") or []:
                if i in self.queued:
                    self._sent(self.queued.pop(i))
            self._do("thinking")
        elif kind == "check_diagnostics":       # only an editor has them
            self.send(type="diagnostics", id=ev.get("id"), errors=[])
        elif kind in CARDS:
            self._ask(Ask(ev))
        elif kind == "skipped":                 # Hands-off waited long enough
            self._asked(ev.get("id"), late=True)
        elif kind in ("done", "cancelled", "error"):
            self.screen.write(self.answer.end())
            self._asked(late=True)
            self._give_back()
            if kind != "done":
                self._info("stopped" if kind == "cancelled" else text) if not ev.get("idle") else None
            elif not self.said and text:        # the session wrote this one itself: a run that was cut short, for one
                self.screen.line(text)
            if self.began and not ev.get("idle"):
                self.screen.line(ran(time.monotonic() - self.began - (ev.get("waited") or 0) / 1000, kind == "done"))
                self.began = 0.0
            self.doing, self.stopping, self.said = "", False, False
        self.app.invalidate()

    # ---- questions: one takes the input row, so the box keeps its height

    def _ask(self, ask: Ask) -> None:
        self.screen.write(self.answer.end())
        self.screen.line(ask.text)
        if rule := ask.cut_rule(self.screen.width):
            self.screen.line(_c(DIM, rule, True))
        if self.stopping:
            return      # the Stop is on its way: nobody waits for the answer
        self.asks.append(ask)
        self._open()

    def _open(self, now: bool = False) -> None:
        """Give the first question the input row. A half-typed message keeps it for as long as somebody types, and against a
        question that is answered by typing until Tab: the rest of the message would be the answer."""
        if not self.asks or self.asking:
            return
        buf = self.session.default_buffer
        if buf.text and self.keyed and not now:
            if self.asks[0].options:
                if (wait := self.keyed + QUIET_S - time.monotonic()) > 0:
                    self.loop.call_later(wait, self._open)
                    return
            else:
                return
        layout = self.app.layout
        layout.focus(buf)       # not in a search of old messages
        layout.search_links.clear()
        self.asking, self.draft, self.box.menu, self.box._reading, self.box.note = True, buf.document, None, None, ""
        self.opened = time.monotonic()
        buf.reset()
        self.app.invalidate()

    def _asked(self, req_id=None, late: bool = False) -> None:
        """This question is over, or without an id all of them. What was typed before it comes back. `late`: it ended by
        itself, so somebody may still be typing the answer."""
        first = self.asks[0] if self.asks else None
        self.asks = [a for a in self.asks if (req_id is not None and a.id != req_id) or (late and a.id == OVER)]
        if self.asking and first not in self.asks:
            if late and (first.secret or self.keyed > self.opened):
                self.asks.insert(0, Ask.over())
                self.session.default_buffer.reset()
                return
            self.session.default_buffer.reset(self.draft)   # also drops what was typed, and its undo steps
            self.asking, self.draft, self.box._reading, self.box.note = False, None, None, ""
            self.since = time.monotonic()
        self._open()

    def _reply(self, reply: dict | None) -> None:
        if reply is None:
            return
        ask = self.asks[0]
        if ask.kind == "ask" and reply:
            self._sent(reply["text"])
        self.keyed = 0.0        # these keys were the answer: the next question needn't wait for them
        self._asked(ask.id)
        if reply:
            self.send(type="answer" if ask.kind == "ask" else "approval", id=ask.id, **reply)
        self.app.invalidate()

    def _enter(self) -> None:
        """Enter on a typed answer. One right after the question came was meant for something else."""
        ask, text = self.asks[0], self.session.default_buffer.text
        if text or time.monotonic() - self.opened > QUIET_S:
            self._reply(ask.typed(text))

    def _key_pressed(self, _) -> None:
        self.keyed = time.monotonic()
        if self.asks and self.keyed - self.told > HERE_S:   # Hands-off gives them the time again
            self.told = self.keyed
            self.send(type="here")

    # ---- the box

    def accept(self, buf) -> bool:
        text, images = buf.text.strip(), self.box.pictures.of(buf.text)
        self.box.note = ""
        if not text:
            return False
        if self.doing and not images and stopping.WORDS.match(text):
            self._sent(text)
            self.send(type="task", text=text)
            self.stop()     # also gives back what the run hasn't read
        elif self.doing:
            self._steers += 1
            self.queued[self._steers] = text
            self.send(type="steer", id=self._steers, text=text, images=images)
        elif text.lower() in ("/exit", "/quit"):
            self._leave()
            return True
        elif text.lower() == "/thoughts":
            self.screen.line(_c(DIM, self.answer.thoughts() or "no thinking in the last run", True))
        elif text.startswith("/"):
            self._info(f"{text.split()[0]} doesn't work in this screen yet")
        else:
            self.start(text, images)
        return False    # nothing stays in the row

    def start(self, text: str, images=None) -> None:
        self.answer, self.said = Answer(), False
        self._sent(text)
        self._do("thinking")
        self.began = self.since
        self.send(type="task", text=text, images=images)

    def stop(self) -> None:
        self._asked()
        self.stopping, self.stopped, self.taken_back = True, time.monotonic(), list(self.queued)
        for i in self.taken_back:
            self.send(type="unsteer", id=i)
        self.send(type="cancel")

    def _give_back(self) -> None:
        """What the stopped run hasn't read goes back to the input, before what is being typed. Not at the Stop itself:
        its `steered` may still be on the way."""
        texts, self.taken_back = [self.queued.pop(i) for i in self.taken_back if i in self.queued], []
        buf = self.session.default_buffer
        if texts:
            buf.text = " ".join([*texts, *([buf.text] if buf.text else [])])
            buf.cursor_position = len(buf.text)

    def _keys(self) -> None:
        kb = self.session.key_bindings
        runs = Condition(lambda: bool(self.doing))
        text = lambda: self.session.default_buffer.text.strip()  # noqa: E731

        def note(event, words: str) -> None:
            self.box.note = words
            event.app.invalidate()

        # a double press must not clear what is typed or was just given back; on an empty row it leads out, as always
        again = Condition(lambda: bool(text()) and (self.stopping or time.monotonic() - self.stopped < 1))
        kb.add("c-c", filter=again)(lambda e: note(e, "stopping" if self.stopping else "stopped"))
        kb.add("c-c", filter=runs & Condition(lambda: not self.stopping))(lambda e: self.stop())
        kb.add("c-d", filter=runs)(lambda e: note(e, "Ctrl-C stops the run"))
        kb.add("s-tab", filter=runs)(lambda e: note(e, "the mode can change after this run"))
        kb.add("enter", filter=runs & Condition(lambda: text().startswith("/")))(
            lambda e: note(e, f"{text().split()[0]} works after this run"))
        kb.add("c-l")(lambda e: None if self.asks else self.screen.clear())

        pick = Condition(lambda: self.asking and bool(self.asks[0].options))
        type_ = Condition(lambda: self.asking and not self.asks[0].options)
        waits = Condition(lambda: bool(self.asks) and not self.asking)
        secret = Condition(lambda: self.asking and self.asks[0].secret)
        self._picks, self._secret = pick, secret
        mine = {"c-c", "c-d", Keys.SIGINT.value, Keys.CPRResponse.value, Keys.Ignore.value, Keys.Any.value}
        edits = {"c-h", "delete", "left", "right", "home", "end", "c-a", "c-e", "c-u", Keys.BracketedPaste.value}
        for k in Keys:      # nothing else reaches the row: no letter picks, no old message or file name stands in for a password
            if k.value not in mine:
                kb.add(k, filter=pick, eager=True)(lambda e: None)
                if k.value not in edits:
                    kb.add(k, filter=secret, eager=True)(lambda e: None)
        for k in ("up", "down", "c-l", "c-r", "c-s"):
            kb.add(k, filter=type_, eager=True)(lambda e: None)
        kb.add(Keys.Any, filter=pick)(lambda e: None)
        kb.add(Keys.BracketedPaste, filter=secret, eager=True)(lambda e: e.current_buffer.insert_text(e.data.strip("\r\n")))
        kb.add("c-u", filter=secret, eager=True)(lambda e: e.current_buffer.reset())     # its own Ctrl-U keeps what it cuts
        for k in ("left", "right", "up", "down", "enter", "c-j"):
            name = {"up": "left", "down": "right", "c-j": "enter"}.get(k, k)
            kb.add(k, filter=pick, eager=True)(lambda e, name=name: self._reply(self.asks[0].key(name)))
            if name == "enter":
                kb.add(k, filter=type_, eager=True)(lambda e: self._enter())
        kb.add("c-c", filter=pick & ~runs)(lambda e: self._asked())
        kb.add("tab", filter=waits)(lambda e: self._open(now=True))

        @kb.add(Keys.CPRResponse, eager=True)
        def _(event):
            row = int(event.data[2:-1].split(";")[0])
            if self.screen.held is not None:
                self.screen.reported(row)
            else:
                event.app.renderer.report_absolute_cursor_row(row)

    def _message(self):
        width, left, right = self.screen.width, "", ""
        if self.asking:
            left = cut(self.asks[0].question, width - 2)
        elif self.asks:
            left = cut("mentat has a question" + ("" if self.asks[0].options else ": tab answers it"), width - 2)
        elif self.doing:
            left = f"{'stopping' if self.stopping else self.doing} · {int(time.monotonic() - self.since)}s"
            right = f"{len(self.queued)} queued" if self.queued else ""
        left = left[:max(0, width - len(right) - 2)]
        row = (left + " " * (width - 1 - wide(left) - len(right)) + right).rstrip()
        self.screen.live = wide(row)
        box = [("class:rule", "─" * width + "\n"), *self.asks[0].row(width)] if self._picks() else self.box._message()
        return FormattedText([("ansiyellow" if self.asks else "class:hint", row + "\n"), *box])

    def _toolbar(self):
        width = self.screen.width
        if not self.asking:
            return FormattedText(self.box._toolbar())
        about, keys = self.asks[0].status(width)
        if not about:       # the mode stays in its place, with this hint after it
            return FormattedText(self.box._toolbar(keys))
        return FormattedText([("class:rule", "─" * width + "\n"), ("", f" {about}"), ("class:hint", " " * (width - wide(about) - len(keys) - 2) + keys)])

    def run(self, task: str | None = None) -> int:
        app, screen = self.app, self.screen
        self.agent.ui._out = self
        # the mark of a task under way is the panel's: it would report this chat's run as cut short
        self.agent.mark_inflight = self.agent.clear_inflight = lambda *a, **k: None
        self.session.wrap_lines = False                         # one row: a long message slides
        self.session.layout.current_window.height = 1           # of several lines, the one with the cursor
        self.session.prompt_continuation = FormattedText([("bold", "┃ ")])
        self.session.default_buffer.accept_handler = self.accept
        self.session.is_password = self._secret
        window = self.session.layout.current_window
        window.always_hide_cursor = window.always_hide_cursor | self._picks
        app.key_processor.before_key_press += self._key_pressed
        app.erase_when_done = True
        app.cpr_not_supported_callback = lambda: None           # its warning would be printed into the chat
        draw = app._redraw
        app._redraw = lambda *a, **k: None if screen.held is not None else draw(*a, **k)
        app._on_resize = screen.resized

        def begin() -> None:
            self.loop = app.loop                                # the app forgets it when it ends
            app.renderer._min_available_height = BOX            # it is at the bottom already: no need to ask where
            threading.Thread(target=self._serve, daemon=True).start()
            if task:
                self.start(task)

        screen.clear("\n".join(clip(row, screen.width) for row in self.banner.split("\n")) + "\n")
        try:
            self.session.prompt(self._message, bottom_toolbar=self._toolbar,
                                reserve_space_for_menu=0, refresh_interval=0.2, pre_run=begin)
        except (EOFError, KeyboardInterrupt):
            pass
        finally:
            screen.close()
        self.send(type="quit")
        if self.failed:
            raise self.failed
        return 0
