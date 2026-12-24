"""The terminal chat with the open input box (termchat.py): the box's rows never move and typing works during a run."""

import contextlib
import json
import re
import threading
import time
from types import SimpleNamespace

import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.data_structures import Size
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output.vt100 import Vt100_Output
from test_screen import Terminal

from mentat import agent as agent_mod
from mentat import termchat, tui


class Stream(Terminal):
    encoding, flush, isatty = "utf-8", lambda self: None, lambda self: True

    def fileno(self):
        raise OSError


class Talk:
    """A chat on a thread, and the session's side of it: the messages it got, the events the test sends."""

    def __init__(self, monkeypatch, tmp_path, term, inp):
        self.term, self.inp, self.got = term, inp, []
        self.ready = threading.Event()
        monkeypatch.setenv("COLUMNS", str(term.w))

        def session(agent, lines, terminal):
            self.ready.set()
            for line in lines:
                self.got.append(json.loads(line))
                if self.got[-1]["type"] == "quit":
                    return
        monkeypatch.setattr(agent_mod, "json_repl", session)
        self.agent = SimpleNamespace(ui=SimpleNamespace())
        switch = SimpleNamespace(mode="edit", label=lambda: "edit mode", root=tmp_path)
        self.box = tui.InputBox(switch, "model", root=tmp_path)
        self.chat = termchat.Chat(self.agent, self.box, "\n".join(f"banner {i}" for i in range(3)))
        term.answer = inp.send_text

    def event(self, kind, **more):
        self.agent.ui._out.write(json.dumps({"type": kind, **more}) + "\n")

    def until(self, check):
        end = time.time() + 20
        while not check():
            assert time.time() < end, f"{self.got}\n{self.term.all()}"
            time.sleep(0.01)

    def shows(self, text):
        self.until(lambda: text in self.term.all())

    def box_rows(self):
        rows = self.term.lines()
        return [i - len(rows) for i, r in enumerate(rows) if r.startswith(("─" * 9, "❯ typed", "answering ·", "thinking ·")) or "edit mode" in r]


BOX = [-5, -4, -3, -2, -1]


@pytest.fixture
def talk(monkeypatch, tmp_path):
    term = Stream()
    with create_pipe_input() as inp:
        out = Vt100_Output(term, lambda: Size(rows=term.h, columns=term.w), term="xterm", enable_bell=False)
        with create_app_session(input=inp, output=out):
            t = Talk(monkeypatch, tmp_path, term, inp)
            failed = []

            def run():
                with create_app_session(input=inp, output=out):
                    try:
                        t.chat.run()
                    except Exception as e:  # noqa: BLE001 - raised below, on the test's thread
                        failed.append(e)
            thread = threading.Thread(target=run, daemon=True)
            thread.start()
            t.until(t.ready.is_set)
            yield t
            with contextlib.suppress(RuntimeError):
                t.chat.loop.call_soon_threadsafe(t.chat._leave)
            thread.join(10)
            assert not thread.is_alive() and not failed, failed


def test_the_box_stays_while_an_answer_streams_and_the_window_changes(talk):
    talk.inp.send_text("go\r")
    talk.shows("❯ go")
    talk.inp.send_text("typed")
    talk.until(lambda: talk.box_rows() == BOX)
    seen = []
    talk.term.drawn = lambda: seen.append((talk.box_rows(), "line " in talk.term.all()))
    for i in range(60):
        talk.event("say", text=f"line {i} 日本 {'long ' * 14 if i % 7 == 3 else ''}|\n")
        if i % 20 == 19:
            talk.shows(f"line {i} ")
        if i == 39:
            assert {rows == BOX for rows, _ in seen} == {True} and seen[-1][1]
            talk.term.drawn = lambda: None
            talk.term.resize(44, 12)
            talk.chat.app.loop.call_soon_threadsafe(talk.chat.app._on_resize)
    talk.until(lambda: talk.box_rows() == BOX)
    assert [int(n) for n in re.findall(r"line (\d+) 日本 (?:long )*\|", talk.term.all())] == list(range(60))


def test_a_stop_typed_during_a_run_stops_it(talk):
    talk.inp.send_text("tidy the tests\r")
    talk.until(lambda: len(talk.got) == 1)
    talk.inp.send_text("stop, wrong folder\r")
    talk.until(lambda: len(talk.got) == 3)
    assert [(m["type"], m.get("text")) for m in talk.got[1:]] == [("task", "stop, wrong folder"), ("cancel", None)]
    talk.shows("stopping")


def test_a_message_during_a_run_is_queued_shown_when_read_and_given_back_on_stop(talk):
    talk.inp.send_text("go\r")
    talk.shows("❯ go")
    talk.inp.send_text("also this\r")
    talk.shows("1 queued")
    assert "❯ also this" not in talk.term.all()
    talk.event("steered", ids=[1])
    talk.shows("❯ also this")
    talk.inp.send_text("later\r")
    talk.shows("1 queued")
    talk.inp.send_text("and that\rdraft\x03")
    talk.shows("stopping")
    talk.event("steered", ids=[3])          # read before the Stop came: shown, not given back
    talk.shows("❯ and that")
    talk.inp.send_text("\x03")              # a second Ctrl-C clears nothing
    talk.event("cancelled", text="")
    talk.shows("❯ later draft")
    talk.inp.send_text("\033\rend")     # Alt+Enter: a second line, still in one row
    talk.shows("❯ end")
    talk.shows("stopped")                   # printed above the box in a drawing of its own
    talk.until(lambda: talk.box_rows() == [-4, -2, -1])
    talk.until(lambda: talk.got[-1]["type"] == "cancel")
    assert [(m["type"], m.get("text")) for m in talk.got] == [
        ("task", "go"), ("steer", "also this"), ("steer", "later"), ("steer", "and that"),
        ("unsteer", None), ("unsteer", None), ("cancel", None)]
