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
import re
import sys
import threading
import time
import uuid

from prompt_toolkit.application import Application
from prompt_toolkit.filters import Condition
from prompt_toolkit.formatted_text import FormattedText
from prompt_toolkit.input import DummyInput
from prompt_toolkit.keys import Keys
from prompt_toolkit.output import DummyOutput
from prompt_toolkit.utils import get_cwidth as wide

from . import blocked, chatswitch, commands, msgcmds, pictures, repolinks, rewind, stopping, termnews, tour
from .agent import JsonUI
from .answer import Answer, ran
from .approvals import in_hands_off
from .asking import CARDS, OVER, Ask, diff_lines
from .banner import DIM, _c
from .erg import draw, wafer
from .menu import cut
from .orchestrator import PERSON_STOP, REACTIONS
from .screen import BOX, MIN_COLS, MIN_ROWS, Screen, clip
from .slashlist import KEYS, ROWS, SlashList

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


def _words(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.lower())


def _during(line: str) -> bool:
    """This command also works while a run goes on."""
    return line.split()[0].lower() in commands.DURING_A_RUN


TAKE_BACK = "up takes it back"


class UI(JsonUI):
    """The session's side. The panel shows an edit it wasn't asked about in the editor, a terminal prints it."""

    undo_hint = "/undo takes back the last one"
    ways_on = "answer it in the input row", "press Ctrl-C"     # there are no cards here
    _message = False

    draws = True        # the chart tool sends what a picture shows, and Chat paints it

    def next_message(self, timeout: float | None = None) -> dict | None:
        if self._message:
            self.emit({"type": "answered"})     # the session is done with the last message; a worker may be on it
        msg = super().next_message(timeout)
        self._message = isinstance(msg, dict) and msg.get("type") == "task"
        return msg

    def approve_edit(self, path: str, diff: str, old: str | None = None, new: str | None = None) -> bool:
        if (self.auto_edit and not self.edit_outside) or in_hands_off(self, path):
            self.emit({"type": "info", "text": "", "diff": diff})
            return True
        return super().approve_edit(path, diff, old, new)


class Chat:
    """The client: what is typed goes to the session as the panel's messages, its events come back as printed text."""

    def __init__(self, agent, box, banner: str, conductor=None, notify: bool = True):
        self.agent, self.box, self.banner, self.conductor = agent, box, banner, conductor
        self.session, self.app = box.session, box.session.app
        self.screen = Screen(self.app)
        self.answer = Answer()
        self.inbox: queue.Queue = queue.Queue()
        self.doing, self.since = "", 0.0    # "" when nothing runs
        self.loading = f"loading {agent.model or 'the model'}"
        self.began = 0.0                    # when the run began
        self.local = False                  # `doing` is no run but a short job, which can't be stopped: /compact, /copy
        self.stopping, self.stopped = False, 0.0    # when Stop was pressed last
        self.taken_back: list[int] = []     # queued messages that Stop gives back
        self.said = False                   # text since the last tool call
        self.repo: dict | None = None       # where PR #12 is (repolinks.py)
        self.queued: dict[int, str] = {}    # sent during the run, not read yet
        self.undone: dict[int, str] = {}    # taken back with Up
        self.handed = False                 # the run is over, and the next one begins with what is queued
        self.told_later: list = []          # prints what came in the middle of a line of the answer
        # with a conductor: it answers each message at once, also while its worker runs
        self.asked: list[str] = []          # messages it has not answered yet
        self.counted = False                # the one it is on is off that list already
        self.job, self.job_mid = False, ""  # a worker runs, and the message it is for
        self.charted = False                # the worker asked the chart tool: only its report says what stays of its words
        self.spoken = ""                    # what the worker said, so its report doesn't say it again
        self.upright = False        # the person asked for a chart the terminal draws sideways
        self.plots: dict[str, dict] = {}    # the charts of this run by their first line; a worker's are drawn in its report
        self.tour_due: bool | None = None   # the run ended (True: finished) while a question was open
        self.reacted: tuple[str, str] | None = None     # the message's id and the emoji, which may be the whole answer
        self.asks: list[Ask] = []           # questions of the session; the first is asked
        self.asking = False                 # it has the input row
        self.draft = None                   # what was in the row before
        self.keyed = self.told = self.opened = 0.0  # the last key, the last "here" sent, when the question took the row
        self.missing = False                # the chat to go on with could not be opened
        self.failed: BaseException | None = None
        self.serving: threading.Thread | None = None
        self.list = SlashList()             # the commands, while a / is typed
        self._steers = 0
        self.once = False                   # leave after the first task
        self.away_from = 0.0                # when the first of several runs in a row began
        self.notify = notify                # say on the desktop what happens while the person is in another program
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
            agent_mod.json_repl(self.agent, iter(self.inbox.get, None), orchestrator=self.conductor, terminal=True)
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
        self.upright = bool(re.search(r"\b(vertical(ly)?|upright)\b", text, re.IGNORECASE))
        # the colour ends on each row: a row that scrolls in would be filled with it
        rows = "\n".join(f"\033[38;5;255;48;5;238m┃ {line}\033[0m" for line in text.split("\n"))
        self.screen.write("\n" * max(0, 2 - self.screen.breaks) + rows + "\n\n")

    def _info(self, text: str) -> None:
        self.screen.write(self.answer.end())
        self.screen.line(_c("36", text, True))

    def _addresses(self, text: str) -> None:
        """Under an answer: where its pull requests and issues are."""
        if found := repolinks.lines(text, self.repo):
            self._info(found)

    def _tell(self, text: str) -> None:
        """What a command says."""
        self._later(lambda: self.screen.line(text))

    def _later(self, show) -> None:
        """During an answer it waits until the line under way has ended."""
        self.told_later.append(show)
        if not self.answer.begun or self.screen.breaks:
            self._tell_now()

    def _tell_now(self) -> None:
        for show in self.told_later:
            show()
        self.told_later = []

    def _reply_text(self, text: str) -> None:
        """An answer that comes whole, with an empty line around it."""
        answer = Answer()
        shown = (answer.say(text, 0, self.screen.width) + answer.end()).rstrip("\n")
        if shown:
            self._later(lambda: self.screen.write("\n" * max(0, 2 - self.screen.breaks) + shown + "\n\n"))

    # ---- the conductor's events

    def _conducted(self, kind: str, text: str, ev: dict) -> bool:
        """An event that only a chat with a conductor has, or that means something else there. True: that was all."""
        if kind == "answered":
            if not self.counted:
                self.asked = self.asked[1:]
            self.counted = False
            self._reaction()
            self._rest()
            if self.tour_due is not None and not (self.doing or self.asked):
                self._tour(self.tour_due)
            self._once()
        elif kind == "reaction":
            if ev.get("emoji") and ev.get("mid") != self.job_mid:       # that one is the worker's end, which `done` says
                self.reacted = str(ev.get("mid")), ev["emoji"]
        elif kind == "orch_reply":
            self.reacted = None
            self._reply_text(text)
            self._later(lambda: self._addresses(text))
        elif kind == "job_start":
            self.plots, self.charted = {}, False
            self.job, self.job_mid, self.reacted, self.spoken = True, self.reacted[0] if self.reacted else "", None, ""
            self._count()
            self._do("thinking")
            self._reply_text(str(ev.get("ack") or ""))
        elif kind == "run_start":
            self.screen.write(self.answer.end() + ("" if self.screen.breaks else "\n"))     # a restarted worker's own line
            return False
        elif kind == "note":
            self._later(lambda: self._info(text))
        elif kind == "worktree":
            if not ev.get("adopted"):
                self._later(lambda: self._info(f"(working on branch {ev.get('branch')}, your own files stay as they are)"))
        elif kind == "usage":
            self.agent.last_prompt_tokens = int(ev.get("prompt_tokens") or 0)   # for /status: the worker's
        elif kind == "info" and text.startswith(("(conductor: ", "(Working in a ")):
            pass        # said by `note` and `worktree`
        elif kind == "error" and self.job:
            self._later(lambda: self._info(text))       # the worker goes on
        else:
            if kind == "tool_start" and ev.get("name") == "chart":
                self.charted = True
            if kind == "say":
                if self.charted and self.job:
                    return True
                self.spoken += text
            return False
        return True

    def _draw(self, plot: dict) -> None:
        rows = draw.paint(plot, self.screen.width, self.screen.color)
        if self.upright and "boxes" in plot:
            rows += "\n" + _c(DIM, cut("the terminal draws boxes sideways, with the same numbers", self.screen.width), self.screen.color)
        self._later(lambda: self.screen.write("\n" * max(0, 2 - self.screen.breaks) + rows + "\n\n"))

    def _wafer(self, found) -> None:
        self._draw(found.plot)
        self._reply_text(wafer.said(found))

    def _with_charts(self, text: str, whole: str) -> None:
        """A report, each chart that it tells about above its sentences. The others were steps on the way."""
        wanted, before = {_words(head): plot for head, plot in self.plots.items() if _words(head) in _words(whole)}, []
        for part in text.split("\n\n"):
            for head in [h for h in wanted if h in _words(part)]:
                self._reply_text("\n\n".join(before))
                self._draw(wanted.pop(head))
                before = []
            before.append(part)
        for plot in wanted.values():       # its sentences are on the screen already
            self._draw(plot)
        self._reply_text("\n\n".join(before))
        self.plots = {}

    def _count(self) -> None:
        self.asked, self.counted = self.asked[1:], True

    def _reaction(self) -> None:
        if self.reacted:
            emoji, self.reacted = self.reacted[1], None
            self._tell(f"{emoji} {REACTIONS.get(emoji, '')}".rstrip())

    def _rest(self) -> None:
        """What goes on now that one thing has ended."""
        if self.asked and not self.job:
            self._do("thinking")
        elif not self.job and not self.local:
            self.doing, self.began = "", 0.0

    def _unsaid(self, text: str) -> str:
        """The report without what was on the screen as the worker wrote it. The report has it as other lines, such as bullets."""
        said = _words(self.spoken)
        new = []
        for part in text.split("\n\n"):
            if "```" in part:
                new.append("" if _words(part) in said else part)
            else:
                new.append("\n".join(ln for ln in part.split("\n") if any(_words(s) not in said for s in re.split(r"(?<=[.!?:;])\s", ln))))
        return "\n\n".join(p for p in new if p.strip())

    def _reported(self, kind: str, text: str) -> None:
        """The end of a run or of an answer. A stopped run may say where its work is."""
        self._reaction() if not text else None
        self.reacted = None
        self._with_charts(self._unsaid(text.replace(PERSON_STOP, "").strip()) if self.job else text if kind == "done" else "", text)
        self._tell_now()
        if self.job:
            self.job = False
        else:
            self._count()

    def _say(self, text: str) -> None:
        took = time.monotonic() - self.since
        self.screen.write(self.answer.say(text, took, self.screen.width))

    def on(self, ev: dict) -> None:
        kind, text = ev.get("type"), str(ev.get("text") or "")
        if self.conductor and self._conducted(kind, text, ev):
            pass
        elif kind == "ready":
            self.repo = ev.get("repo")
        elif kind == "progress":
            if self.doing and ev.get("phase") == "loading":
                self._do(self.loading)
            elif self.doing == self.loading:
                self._do("thinking")
        elif kind == "think":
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
                self.screen.line(diff_lines(ev["diff"], self.screen.color))
            else:
                self._info(text)
        elif kind == "chart_plot":
            head, plot = str(ev.get("head")), ev.get("plot")
            if not self.job and self.plots.get(head) != plot:       # asked for twice, it is drawn once
                self.screen.write(self.answer.end())
                self._draw(plot)
            self.plots[head] = plot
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
            self._ask(Ask(ev, self.screen.color))
        elif kind == "skipped":                 # Hands-off waited long enough
            self._asked(ev.get("id"), late=True)
        elif kind in ("done", "cancelled", "error"):
            self.screen.write(self.answer.end())
            self._asked(late=True)
            self._give_back()
            if conducted := self.conductor and not self.local and not ev.get("idle"):
                self._reported(kind, text)
            elif not self.job:
                self.plots = {}
            if ev.get("blocked"):
                self._info(blocked.lines(ev["blocked"]))
            if kind != "done":
                hint = ". Is it running? (mentat doctor)" if text.startswith("error talking to") else ""
                if not ev.get("idle") or self.stopping and self.asked:
                    self._info("stopped" if kind == "cancelled" else text + hint)
            elif not conducted and not self.said and text:      # the session wrote this one itself: a run that was cut short, for one
                self.screen.line(text)
            if kind == "done":
                self._addresses(text)
            began = self.began
            if not ev.get("idle") or self.stopping:
                self.job = False
                self.doing, self.began, self.local = "", 0.0, False
            if began and not ev.get("idle"):
                self.screen.line(ran(time.monotonic() - began - (ev.get("waited") or 0) / 1000, kind == "done"))
                self.away_from = self.away_from or began
                if not self.queued and not self.asked:
                    if time.monotonic() - self.away_from >= 30 and (kind != "cancelled" or ev.get("by") == "mentat"):
                        self._notify({"done": "mentat has finished.", "error": "mentat stopped with an error."}.get(kind, "mentat stopped."))
                    self.away_from = 0.0
                if self.asked:
                    self.tour_due = kind == "done"
                elif not self.queued:
                    self._tour(kind == "done")
            self.stopping = self.said = False
            self.handed = bool(self.queued)
            if self.handed or self.asked:       # not read by this run: the session is about to begin the next one with it
                self._do("thinking")
            self._once()
        if self.told_later and not self.answer.begun:
            self._tell_now()
        if self.box.note == TAKE_BACK and (self.handed or not self.queued):
            self.box.note = ""
        self.app.invalidate()

    def _notify(self, text: str) -> None:
        """A silent desktop notification (OSC 99), only while the terminal isn't in front: the terminal knows that and decides.
        Kitty shows them on the desktop, VS Code's terminal inside its window. The others ignore the code."""
        if self.notify and os.environ.get("TERM") != "linux":
            self.screen.out.write_raw("\x1b]99;i=mentat:o=unfocused:s=c2lsZW50;" + text + "\x1b\\")   # s: "silent"
            self.screen.out.flush()

    # ---- questions: one takes the input row, so the box keeps its height

    def _ask(self, ask: Ask) -> None:
        self.screen.write(self.answer.end())
        self.screen.line(ask.text)
        if rule := ask.cut_rule(self.screen.width):
            self.screen.line(_c(DIM, rule, True))
        if self.stopping:
            return      # the Stop is on its way: nobody waits for the answer
        self.asks.append(ask)
        self._notify("mentat is waiting for your answer.")
        self._open()

    def _open(self, now: bool = False) -> None:
        """Give the first question the input row. A half-typed message or an open menu keeps it for as long as somebody types,
        and a message against a question that is answered by typing until Tab or an empty row: the rest of the message would be the answer."""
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

    def _listed(self) -> bool:
        """Is the list of commands open? Asked before each key, so that it goes by the row and not by what was drawn last."""
        free = not (self.asks or self.box.menu) and self.screen.bottom > 4
        return self.list.follow(self.session.default_buffer.text if free else "", bool(self.doing))

    def _lay(self, _=None) -> None:
        screen = self.screen
        height = min(ROWS + 1, screen.bottom - 1)
        screen.lay(self.list.rows(screen.width, height, screen.color, bool(screen._wait)) if self._listed() else [])

    def _take(self, event) -> None:
        event.current_buffer.text = self.list.taken()
        event.current_buffer.cursor_position = len(event.current_buffer.text)

    def _shut(self, event) -> None:
        self.list.close()
        rest = event.key_processor.input_queue
        if rest and rest[0].key == Keys.ControlM:       # Alt+Enter comes as Escape and Enter: a new line, and nothing runs
            rest.popleft()
            event.current_buffer.insert_text("\n")

    def _key_pressed(self, _) -> None:
        self._listed()
        self._row_free()
        self.keyed = time.monotonic()
        if self.asks and self.keyed - self.told > HERE_S:   # Hands-off gives them the time again
            self.told = self.keyed
            self.send(type="here")

    def _row_free(self, _=None) -> None:
        """The message that kept a question waiting has left the row: the next key is the answer's first."""
        if self.asks and not (self.session.default_buffer.text or self.box.menu):
            self._open()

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
            self._task(text)
            self.stop()     # also gives back what the run hasn't read
        elif self.doing and self.conductor:
            self._task(text, images)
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
        self._do("thinking")
        tour.sent(self.box.root, text)
        self._task(text, images)

    def _task(self, text: str, images=None) -> None:
        self._later(lambda: self._sent(text))
        if self.conductor:
            self.asked.append(text)
        self.send(type="task", text=text, images=images, mid=uuid.uuid4().hex[:12])

    # ---- slash commands: most only while nothing runs, so the session waits for a message and the agent is free

    def command(self, line: str, sid: str | None = None) -> bool:
        """Do it. `sid`: the chat picked in the list of /resume. True: the chat is over."""
        name, _, rest = line.partition(" ")
        name, rest = name.lower(), rest.strip()
        if rest and name in ("/clear", "/thoughts", "/copy", "/edit", "/compact", "/news"):
            name = ""       # "/clear the cache please" is a message, so it only gets /help
        if name in ("/exit", "/quit"):
            self._leave()
            return True
        if name == "/clear":
            told = chatswitch.start_over(self.agent, self.conductor)
            if told != rewind.RUNS:
                self.answer = Answer()
                self._clear()
            self._info(told)
        elif name == "/resume":
            told = self.box.chats.command(rest, sid)
            if "resumed: " in told:
                self._clear()     # the other chat's text goes
            self._info(told)
        elif name == "/thoughts":
            self._tell(_c(DIM, self.answer.thoughts() or f"no thinking in {'this' if self.began else 'the last'} run", True))
        elif name == "/news":
            self._tell(termnews.said(color=True))
        elif name == "/wafer":
            say = lambda text: self.loop.call_soon_threadsafe(self._info, text)
            self._job("drawing the wafer", lambda: commands.wafer_map(self.agent, rest, say), self._wafer)
        elif name == "/copy":
            self._job("copying", lambda: msgcmds.copy(self.agent, self._raw), self._info)
        elif name == "/edit":
            typed, note = msgcmds.edit(self.agent, self.conductor)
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
            if rewind.running(self.conductor):
                self._info(rewind.RUNS)
                return False
            self.answer = Answer()
            self._do("condensing the chat", local=True)
            self.send(type="compact")
        elif name == "/paste":
            self._job("reading the clipboard", pictures.from_clipboard, lambda got: self._pasted(rest or ("Inspect this screenshot." if self.once else ""), *got))
        else:
            self._tell(_c("36", commands.answer(self.agent, line, self.box.switch, self.box.chats, conductor=self.conductor), True))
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
        self.tour_due = None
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
        if lost := [cut(t.replace("\n", " "), 40) for t in self.asked[0 if self.job else 1:] if not stopping.WORDS.match(t)]:
            self._later(lambda: self._info("not answered: " + " · ".join(lost)))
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
        listed = Condition(self._listed)
        for k, act in {"up": lambda e: self.list.move(-1), "down": lambda e: self.list.move(1), "escape": self._shut,
                       "tab": self._take}.items():
            kb.add(k, filter=listed, eager=True)(act)
        # Enter never runs what isn't in the row yet
        kb.add("enter", filter=listed & Condition(lambda: not self.list.finished()), eager=True)(self._take)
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
            elif self.asked and self.job:
                right = "asked: " + cut(self.asked[-1].replace("\n", " "), width // 2 - 7)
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
            return FormattedText(self.box._toolbar(KEYS if self.list.hits else ""))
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
        app.key_processor.after_key_press += self._row_free
        # emptied without a key: a message sent once the clipboard was read, or one that was read before Up took it back
        app.before_render += self._lay
        app.before_render += lambda _: self.loop.call_soon(self._row_free)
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
            self.serving = threading.Thread(target=self._serve, daemon=True)
            self.serving.start()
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
            stopping.leave(self.agent, self.conductor, self.serving)
        if self.failed:
            raise self.failed
        return int(self.missing)
