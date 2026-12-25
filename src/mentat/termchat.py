"""The terminal chat on the panel's session: typing works while mentat thinks and answers.

`json_repl` runs on a thread and its messages and events go through memory
instead of pipes. This thread owns the screen (screen.py): it turns the events into text and what is typed into the messages
the panel sends.
"""

from __future__ import annotations

import contextlib
import json
import os
import queue
import sys
import threading
import time

from prompt_toolkit.application import Application
from prompt_toolkit.filters import Condition
from prompt_toolkit.formatted_text import FormattedText
from prompt_toolkit.input import DummyInput
from prompt_toolkit.keys import Keys
from prompt_toolkit.output import DummyOutput
from prompt_toolkit.utils import get_cwidth as wide

from . import chatswitch, commands, msgcmds, pictures, stopping, tour
from .agent import JsonUI
from .answer import Answer, ran
from .approvals import in_hands_off
from .asking import CARDS, OVER, Ask, diff_lines
from .banner import DIM, _c
from .menu import cut
from .screen import BOX, MIN_COLS, MIN_ROWS, Screen, clip

QUIET_S = 1.0       # a question takes the row of a half-typed message once nothing was typed for this long
HERE_S = 1.0        # at most one "the person is here" in this time


def fits() -> bool:
    """Can this chat be shown here? The box needs parts of prompt_toolkit that a later version may rename."""
    try:
        size = os.get_terminal_size(sys.stdout.fileno())    # as the box does, whatever COLUMNS and LINES say
    except (OSError, ValueError):
        return False
    app = Application(input=DummyInput(), output=DummyOutput())
    return (size.lines >= MIN_ROWS and size.columns >= MIN_COLS and hasattr(app, "_redraw") and hasattr(app, "_on_resize")
            and hasattr(app.renderer, "_min_available_height") and hasattr(app.renderer, "_cursor_pos"))


def _during(line: str) -> bool:
    """This command also works while a run goes on."""
    return line.split()[0].lower() in commands.DURING_A_RUN


TAKE_BACK = "up takes it back"


class UI(JsonUI):
    """The session's side. The panel shows an edit it wasn't asked about in the editor, a terminal prints it."""

    def approve_edit(self, path: str, diff: str, old: str | None = None, new: str | None = None) -> bool:
        if (self.auto_edit and not self.edit_outside) or in_hands_off(self, path):
            self.emit({"type": "info", "text": "", "diff": diff})
            return True
        return super().approve_edit(path, diff, old, new)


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
        self.local = False                  # `doing` is no run but a short job, which can't be stopped: /compact, /copy
        self.stopping, self.stopped = False, 0.0    # when Stop was pressed last
        self.taken_back: list[int] = []     # queued messages that Stop gives back
        self.said = False                   # text since the last tool call
        self.queued: dict[int, str] = {}    # sent during the run, not read yet
        self.undone: dict[int, str] = {}    # taken back with Up
        self.handed = False                 # the run is over, and the next one begins with what is queued
        self.told_later: list[str] = []     # what a command said in the middle of a line of the answer
        self.asks: list[Ask] = []           # questions of the session; the first is asked
        self.asking = False                 # it has the input row
        self.draft = None                   # what was in the row before
        self.keyed = self.told = self.opened = 0.0  # the last key, the last "here" sent, when the question took the row
        self.missing = False                # the chat to go on with could not be opened
        self.failed: BaseException | None = None
        self._steers = 0
        self.once = False                   # leave after the first task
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

    def _do(self, what: str, local: bool = False) -> None:
        if self.local and not local:
            return      # /compact thinks and answers too
        self.local = local
        if what != self.doing:
            self.doing, self.since = what, time.monotonic()
        if not local:       # whatever began the run: Ctrl-C has to reach it
            self.began = self.began or self.since

    def _once(self) -> None:
        if self.once and not self.doing:
            self._leave()

    def _clear(self) -> None:
        self.screen.clear()
        self.app._redraw()      # the box at once, or it would flash

    def _sent(self, text: str) -> None:
        # the colour ends on each row: a row that scrolls in would be filled with it
        rows = "\n".join(f"\033[38;5;255;48;5;238m┃ {line}\033[0m" for line in text.split("\n"))
        self.screen.write("\n" * max(0, 2 - self.screen.breaks) + rows + "\n\n")

    def _info(self, text: str) -> None:
        self.screen.write(self.answer.end())
        self.screen.line(_c("36", text, True))

    def _tell(self, text: str) -> None:
        """What a command says. During an answer it waits until the line under way has ended."""
        self.told_later.append(text)
        if not self.answer.begun or self.screen.breaks:
            self._tell_now()

    def _tell_now(self) -> None:
        for text in self.told_later:
            self.screen.line(text)
        self.told_later = []

    def _say(self, text: str) -> None:
        took = time.monotonic() - self.since
        self.screen.write(self.answer.say(text, took, self.screen.width))

    def on(self, ev: dict) -> None:
        kind, text = ev.get("type"), str(ev.get("text") or "")
        if kind == "think":
            if self.answer.think(text):
                self._do("thinking")
        elif kind == "say":
            if self.told_later and "\n" in text:
                line, _, text = text.partition("\n")
                self._say(line + "\n")
                self._tell_now()
            self._say(text)
            if self.answer.begun:
                self.said = True
                self._do("answering")
        elif kind == "info":
            if ev.get("diff"):
                self.screen.line(diff_lines(ev["diff"]))
            else:
                self._info(text)
        elif kind == "open_preview":
            self._info(f"preview: {ev.get('url')}")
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
                elif taken := self.undone.pop(i, None):     # it was read before Up took it back
                    self._sent(taken)
                    buf = self.session.default_buffer
                    if buf.text.strip() == taken:
                        buf.reset()
            self.handed = False
            self.local = False      # sent at the very end of a run, it began the next one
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
                hint = ". Is it running? (mentat doctor)" if text.startswith("error talking to") else ""
                self._info("stopped" if kind == "cancelled" else text + hint) if not ev.get("idle") else None
            elif not self.said and text:        # the session wrote this one itself: a run that was cut short, for one
                self.screen.line(text)
            began = self.began
            if not ev.get("idle") or self.stopping:
                self.doing, self.began, self.local = "", 0.0, False
            if began and not ev.get("idle"):
                self.screen.line(ran(time.monotonic() - began - (ev.get("waited") or 0) / 1000, kind == "done"))
                if not self.queued:
                    self._tour(kind == "done")
            self.stopping = self.said = False
            self.handed = bool(self.queued)
            if self.handed:     # not read by this run: the session is about to begin the next one with it
                self._do("thinking")
            self._once()
        if self.told_later and not self.answer.begun:
            self._tell_now()
        if self.box.note == TAKE_BACK and (self.handed or not self.queued):
            self.box.note = ""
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
        """Give the first question the input row. A half-typed message or an open menu keeps it for as long as somebody types,
        and a message against a question that is answered by typing until Tab: the rest of the message would be the answer."""
        if not self.asks or self.asking:
            return
        buf = self.session.default_buffer
        if (buf.text or self.box.menu) and self.keyed and not now:
            if self.asks[0].options or self.box.menu:
                if (wait := self.keyed + QUIET_S - time.monotonic()) > 0:
                    self.loop.call_later(wait, self._open)
                    return
            else:
                return
        if self.box.menu:
            buf.reset()     # a folder typed there is no message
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
        if text.startswith("/") and self.doing and _during(text):
            return self.command(text)
        if self.local:      # soon over
            self.box.note = "one moment"
            return True
        if self.doing and not images and stopping.WORDS.match(text):
            self._sent(text)
            self.send(type="task", text=text)
            self.stop()     # also gives back what the run hasn't read
        elif self.doing:
            self._steers += 1
            self.queued[self._steers] = text
            self.box.note = TAKE_BACK
            self.send(type="steer", id=self._steers, text=text, images=images)
        elif text.startswith("/"):
            return self.command(text)
        else:
            self.start(text, images)
        return False    # nothing stays in the row

    def start(self, text: str, images=None) -> None:
        self.answer, self.said = Answer(), False
        self._sent(text)
        self._do("thinking")
        tour.sent(self.box.root, text)
        self.send(type="task", text=text, images=images)

    # ---- slash commands: most only while nothing runs, so the session waits for a message and the agent is free

    def command(self, line: str, sid: str | None = None) -> bool:
        """Do it. `sid`: the chat picked in the list of /resume. True: the chat is over."""
        name, _, rest = line.partition(" ")
        name, rest = name.lower(), rest.strip()
        if rest and name in ("/clear", "/thoughts", "/copy", "/edit", "/compact"):
            name = ""       # "/clear the cache please" is a message, so it only gets /help
        if name in ("/exit", "/quit"):
            self._leave()
            return True
        if name == "/clear":
            self.agent.reset()
            chatswitch.forget(self.agent)
            self.answer = Answer()
            self._clear()
            self._info("new conversation")
        elif name == "/resume":
            told = self.box.chats.command(rest, sid)
            if "resumed: " in told:
                self._clear()     # the other chat's text goes
            self._info(told)
        elif name == "/thoughts":
            self._tell(_c(DIM, self.answer.thoughts() or f"no thinking in {'this' if self.began else 'the last'} run", True))
        elif name == "/copy":
            self._job("copying", lambda: msgcmds.copy(self.agent, self._raw), self._info)
        elif name == "/edit":
            typed, note = msgcmds.edit(self.agent)
            self._info(note)
            self.loop.call_soon(self.fill, typed)       # after this line has left the row
        elif name == "/quote":
            quoted = msgcmds.quote(self.agent)
            if not quoted:
                self._info("no answer to quote yet")
            elif rest:
                self.start(quoted + rest)
            else:
                self.loop.call_soon(self.fill, quoted)
                self.box.note = "quoted, now write your message"
        elif name == "/compact":
            self.answer = Answer()
            self._do("condensing the chat", local=True)
            self.send(type="compact")
        elif name == "/paste":
            self._job("reading the clipboard", pictures.from_clipboard, lambda got: self._pasted(rest or ("Inspect this screenshot." if self.once else ""), *got))
        else:
            self._tell(_c("36", commands.answer(self.agent, line, self.box.switch, self.box.chats), True))
            self.box.right = self.agent.model
        return False

    def fill(self, text: str) -> None:
        """Put text into the row, before what is typed there."""
        buf = self.session.default_buffer
        if text:
            buf.text = text + buf.text
            buf.cursor_position = len(buf.text)

    def _raw(self, code: str) -> None:
        """A code that prints nothing, from any thread."""
        self.loop.call_soon_threadsafe(lambda: (self.screen.out.write_raw(code), self.screen.out.flush()))

    def _job(self, what: str, fn, then) -> None:
        """fn() on a thread, so the row stays alive, then then(result) here."""
        def over(got) -> None:
            if self.local:      # a message from the end of the last run may have begun the next
                self.doing, self.local = "", False
            then(got) if not isinstance(got, Exception) else self._info(str(got))
            self._once()
            self.app.invalidate()

        def work() -> None:
            try:
                got = fn()
            except Exception as e:  # noqa: BLE001 - said in the chat, or the row would wait for good
                got = e
            with contextlib.suppress(RuntimeError):     # the chat was left
                self.loop.call_soon_threadsafe(over, got)
        self._do(what, local=True)
        threading.Thread(target=work, daemon=True).start()

    def _pasted(self, prompt: str, b64: str | None, why: str) -> None:
        if not b64:
            self._info(why)
        elif prompt:
            self._info("attached clipboard screenshot")
            self.start(prompt, [b64])
        else:
            self.fill(self.box.pictures.add(b64))

    def _tour(self, finished: bool) -> None:
        """After a run in the demo: what the shop's check found, and the next message in the row."""
        root, said, box = self.box.root, [], self.box
        if not tour.on(root):
            return

        def then(_) -> None:
            for text in said:
                self._info(text)
            if not self.session.default_buffer.text:
                self.fill(box.typed)
            box.typed = ""
        self._job("checking the shop", lambda: tour.in_terminal(root, box, finished, said.append), then)

    def stop(self) -> None:
        self._asked()
        self.stopping, self.stopped, self.taken_back = True, time.monotonic(), list(self.queued)
        for i in self.taken_back:
            self.send(type="unsteer", id=i)
        self.send(type="cancel")

    def _take_back(self) -> None:
        """The message queued last goes back to the row."""
        i, text = self.queued.popitem()
        self.undone[i] = text
        self.send(type="unsteer", id=i)
        self.fill(text)
        self.box.note = TAKE_BACK if self.queued else ""

    def _give_back(self) -> None:
        """What the stopped run hasn't read goes back to the input, before what is being typed. Not at the Stop itself:
        its `steered` may still be on the way."""
        texts, self.taken_back = [self.queued.pop(i) for i in self.taken_back if i in self.queued], []
        if texts:
            self.fill(" ".join(texts) + (" " if self.session.default_buffer.text else ""))

    def _keys(self) -> None:
        kb = self.session.key_bindings
        runs = Condition(lambda: bool(self.began))      # not /compact or /copy: those can't be stopped
        text = lambda: self.session.default_buffer.text.strip()  # noqa: E731

        def note(event, words: str) -> None:
            self.box.note = words
            event.app.invalidate()

        # a double press must not clear what is typed or was just given back; on an empty row it leads out, as always
        again = Condition(lambda: bool(text()) and (self.stopping or time.monotonic() - self.stopped < 1))
        for k in ("c-c", Keys.SIGINT):      # the key, or `kill -INT`
            kb.add(k, filter=again)(lambda e: note(e, "stopping" if self.stopping else "stopped"))
            kb.add(k, filter=runs & Condition(lambda: not self.stopping))(lambda e: self.stop())
        kb.add("c-d", filter=runs)(lambda e: note(e, "Ctrl-C stops the run"))
        later = Condition(lambda: bool(self.doing) and text().startswith("/") and not _during(text()))
        kb.add("enter", filter=later)(lambda e: note(e, f"{text().split()[0]} works after this run"))
        mine_back = Condition(lambda: bool(self.queued) and not (self.session.default_buffer.text or self.handed or self.stopping
                                                                 or self.asks or self.box.menu))
        kb.add("up", filter=mine_back)(lambda e: self._take_back())
        kb.add("c-l")(lambda e: None if self.asks else self._clear())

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
            if len(self.queued) == 1:
                right = "queued: " + cut(next(iter(self.queued.values())).replace("\n", " "), width // 2 - 8)
        left = left[:max(0, width - wide(right) - 2)]
        row = (left + " " * (width - 1 - wide(left) - wide(right)) + right).rstrip()
        self.screen.live = wide(row)
        box = [("class:rule", "─" * width + "\n"), *self.asks[0].row(width)] if self._picks() else self.box._message()
        return FormattedText([("ansiyellow" if self.asks else "class:hint", row + "\n"), *box])

    def _placeholder(self):
        fresh = len(self.agent.messages) < 2 and not (self.doing or self.asking or self.box.menu)
        return FormattedText([("class:placeholder", 'Try "fix the failing test"' if fresh else "")])

    def _toolbar(self):
        width = self.screen.width
        if not self.asking:
            return FormattedText(self.box._toolbar())
        about, keys = self.asks[0].status(width)
        if not about:       # the mode stays in its place, with this hint after it
            return FormattedText(self.box._toolbar(keys))
        return FormattedText([("class:rule", "─" * width + "\n"), ("", f" {about}"), ("class:hint", " " * (width - wide(about) - len(keys) - 2) + keys)])

    def run(self, task: str | None = None, last: bool = False, name: str | None = None, said=(), once: bool = False) -> int:
        """`last`, `name`: which older chat to open (-c, -r). An empty name shows the list. `said`: lines from the start.
        `once`: leave after the task."""
        self.once = once
        app, screen = self.app, self.screen
        self.agent.ui._out = self
        # the mark of a task under way is the panel's: it would report this chat's run as cut short
        self.agent.mark_inflight = self.agent.clear_inflight = lambda *a, **k: None
        self.session.wrap_lines = False                         # one row: a long message slides
        self.session.layout.current_window.height = 1           # of several lines, the one with the cursor
        self.session.prompt_continuation = FormattedText([("bold", "┃ ")])
        self.session.default_buffer.accept_handler = self.accept
        self.box.picked = lambda _, line: (self.session.default_buffer.reset(), self.command(line, self.box.take_pick()))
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
            for text in said:
                self._info(text)
            if name == "":
                self.box.note = "" if self.box._list() else "no saved chat in this folder yet"
            elif last or name is not None:
                self._info(self.box.chats.command(name or ""))
                if task and len(self.agent.messages) < 2:   # it could not be opened: the message is not for a new chat
                    self.missing = True
                    return self._leave()
            threading.Thread(target=self._serve, daemon=True).start()
            if task and task.startswith("/"):
                self.command(task)
                self._once()
            elif task:
                self.start(task)

        typed, self.box.typed = self.box.typed, ""
        screen.clear("\n".join(clip(row, screen.width) for row in self.banner.split("\n")) + "\n")
        try:
            self.session.prompt(self._message, bottom_toolbar=self._toolbar, placeholder=self._placeholder,
                                reserve_space_for_menu=0, refresh_interval=0.2, pre_run=begin, default=typed)
        except (EOFError, KeyboardInterrupt):
            pass
        finally:
            screen.close()
        self.send(type="quit")
        if self.failed:
            raise self.failed
        return int(self.missing)
