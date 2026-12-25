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

    def event(self, kind, /, **more):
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
        return [i - len(rows) for i, r in enumerate(rows) if r.startswith(("─" * 9, "┃ typed", "answering ·", "thinking ·")) or "edit mode" in r]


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
    talk.shows("┃ go")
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
    talk.shows("┃ go")
    talk.inp.send_text("also this\r")
    talk.shows("1 queued")
    assert "┃ also this" not in talk.term.all()
    talk.event("steered", ids=[1])
    talk.shows("┃ also this")
    talk.inp.send_text("later\r")
    talk.shows("1 queued")
    talk.inp.send_text("and that\rdraft\x03")
    talk.shows("stopping")
    talk.event("steered", ids=[3])          # read before the Stop came: shown, not given back
    talk.shows("┃ and that")
    talk.inp.send_text("\x03")              # a second Ctrl-C clears nothing
    talk.event("cancelled", text="")
    talk.shows("┃ later draft")
    talk.inp.send_text("\033\rend")     # Alt+Enter: a second line, still in one row
    talk.shows("┃ end")
    talk.shows("stopped")                   # printed above the box in a drawing of its own
    talk.until(lambda: talk.box_rows() == [-4, -2, -1])
    talk.until(lambda: talk.got[-1]["type"] == "cancel")
    assert [(m["type"], m.get("text")) for m in talk.got] == [
        ("task", "go"), ("steer", "also this"), ("steer", "later"), ("steer", "and that"),
        ("unsteer", None), ("unsteer", None), ("cancel", None)]


def test_an_answer_the_session_wrote_itself_is_printed_once(talk):
    talk.inp.send_text("go\r")
    talk.shows("┃ go")
    talk.event("say", text="The answer.\n")
    talk.event("done", text="The answer.")
    talk.event("tool_start", name="search")
    talk.event("done", text="Stopped: ran in circles.")
    talk.shows("Stopped: ran in circles.")
    assert talk.term.all().count("The answer.") == 1


def test_a_crash_of_the_session_ends_the_chat(monkeypatch, tmp_path):
    term = Stream()
    with create_pipe_input() as inp, create_app_session(
            input=inp, output=Vt100_Output(term, lambda: Size(rows=16, columns=60), term="xterm")):
        t = Talk(monkeypatch, tmp_path, term, inp)

        def crash(*a, **k):
            raise ValueError("broken")
        monkeypatch.setattr(agent_mod, "json_repl", crash)
        with pytest.raises(ValueError, match="broken"):
            t.chat.run()


def test_exit_ends_the_session(talk):
    talk.inp.send_text("/exit\r")
    talk.until(lambda: talk.got and talk.got[-1]["type"] == "quit")


def test_the_real_session_starts_a_new_chat_for_the_terminal(tmp_path):
    ui = agent_mod.JsonUI()
    (tmp_path / "p").mkdir()
    agent = agent_mod.Agent(root=tmp_path / "p", model="m", ui=ui, session_file=tmp_path / "chat.json")
    (tmp_path / "chat.json").write_text(json.dumps([{"role": "user", "content": "from the panel"}]))
    events = []
    ui._out = SimpleNamespace(write=lambda s: events.append(json.loads(s)), flush=lambda: None)
    agent.run = lambda text, images=None: f"answer to {text}"
    agent_mod.json_repl(agent, iter(['{"type": "task", "text": "hi"}\n', '{"type": "quit"}\n']), terminal=True)
    assert [e.get("text") for e in events if e["type"] == "done"] == ["answer to hi"]
    assert "restored" not in {e["type"] for e in events}


def test_a_run_ends_with_its_time_without_the_wait_for_the_person(talk):
    talk.inp.send_text("go\r")
    talk.shows("┃ go")
    talk.chat.began -= 3400
    talk.event("say", text="Fixed.\n")
    talk.event("done", text="Fixed.", waited=3_000_000)
    talk.shows("✓ 6m 40s")
    talk.event("done", text="", idle=True)
    talk.inp.send_text("again\r")
    talk.shows("┃ again")
    talk.event("cancelled", text="")
    talk.shows("stopped")
    talk.until(lambda: re.search(r"^1s *$", talk.term.all(), re.M))
    assert talk.term.all().count("✓") == 1


# ---- questions

@pytest.fixture
def asked(talk, monkeypatch):
    """A run is on, and asked(type, ...) sends a question. It returns once the question has the input row."""
    talk.inp.send_text("go\r")
    talk.shows("┃ go")
    ids = iter(range(1, 9))

    def ask(kind, /, **more):
        monkeypatch.setattr(termchat, "QUIET_S", 0.05)
        talk.event(kind, id=next(ids), **more)
        talk.until(lambda: talk.chat.asking)
        return talk
    return ask


def replies(talk):
    return [{k: v for k, v in m.items() if k != "type"} for m in talk.got if m["type"] in ("approval", "answer")]


COMMAND = {"command": "pytest -q", "remember": {"project": {"kind": "prefix", "rule": "pytest"}}}


def bottom(talk):
    return [row.rstrip() for row in talk.term.lines()[-5:]]


def test_a_command_is_allowed_in_the_input_row_and_the_draft_comes_back(talk, asked):
    talk.inp.send_text("also a test")
    talk.shows("┃ also a test")
    asked("approve_command", **COMMAND)
    talk.until(lambda: bottom(talk)[0] == "Allow this command?" and "arrows pick" in bottom(talk)[4])
    assert "$ pytest -q" in talk.term.all() and bottom(talk)[2] == "  No   Yes   Always pytest"
    talk.inp.send_text("yes\ry \t\x1b[200~y\n\x1b[201~\r")     # letters, a paste and Enter answer nothing
    talk.inp.send_text("\x1b[C")
    talk.shows("mentat goes on without it")
    talk.inp.send_text("\x1b[C\x1b[C\x1b[C")
    talk.shows("pytest ... runs without asking in this project")
    assert replies(talk) == [] and bottom(talk)[1] == bottom(talk)[3] == "─" * talk.term.w
    talk.inp.send_text("\r")
    talk.shows("┃ also a test")
    talk.until(lambda: replies(talk))
    assert replies(talk) == [{"id": 1, "approved": True, "remember": "project"}]
    assert any(m["type"] == "here" for m in talk.got)


@pytest.mark.parametrize("card, quiet", [(("ask", {"question": "Which?"}), 0), (("approve_command", COMMAND), 60)])
def test_a_question_never_takes_the_rest_of_a_message(talk, monkeypatch, card, quiet):
    monkeypatch.setattr(termchat, "QUIET_S", quiet)
    talk.inp.send_text("go\r")
    talk.shows("┃ go")
    talk.inp.send_text("also")
    talk.shows("┃ also")
    talk.event(card[0], id=1, **card[1])
    talk.shows("mentat has a question")
    talk.inp.send_text(" a test")
    talk.shows("┃ also a test")
    talk.inp.send_text("\t")
    talk.until(lambda: talk.chat.asking)
    talk.inp.send_text("\x1b[C\r" if quiet else "that\r")
    talk.until(lambda: replies(talk))
    talk.inp.send_text("\r")
    talk.until(lambda: talk.got[-1]["type"] == "steer")
    assert talk.got[-1]["text"] == "also a test" and replies(talk) == [{"id": 1, **({"approved": False} if quiet else {"text": "that"})}]


def test_a_password_after_the_host_key_is_masked_from_its_first_letter(asked):
    talk = asked("ssh_prompt", kind="hostkey", host="box")
    talk.inp.send_text("\x1b[C\x1b[C\r")
    talk.until(lambda: replies(talk))
    talk.chat.loop.call_soon_threadsafe(setattr, termchat, "QUIET_S", 60)
    talk.event("ssh_prompt", id=2, kind="password", host="box", user="me")
    talk.until(lambda: talk.chat.asking)
    talk.inp.send_text("\rhunter42")          # the Enter right after it came refuses nothing
    talk.shows("┃ ********")
    talk.event("skipped", id=2)
    talk.shows("Nobody answered in time")
    talk.inp.send_text("hunter42\r")          # still typing: it goes nowhere
    talk.until(lambda: not talk.chat.asking)
    assert "hunter" not in talk.term.all() + str(talk.got) and len(replies(talk)) == 1


def test_a_search_of_old_messages_gives_way_to_a_question(talk, asked):
    talk.inp.send_text("\x12")
    talk.shows("search")
    asked("ssh_prompt", kind="password", host="box", user="me")
    talk.inp.send_text("hunter42")
    talk.shows("┃ ********")


@pytest.mark.parametrize("event, keys, reply", [
    (("approve_edit", {"path": "a.py", "diff": "--- a\n+++ b\n-old\n+new"}), "\x1b[C\x1b[C\r", {"approved": True}),
    (("approve_command", {"command": "rm x", "remember": {"why": "Asks every time: deletes files"}}), "\x1b[D\r", {"approved": False}),
    (("approve_access", {"path": "/x/a", "kind": "outside", "choices": ["once", "always"], "question": "Read /x/a?"}),
     "\x1b[C" * 9 + "\r", {"choice": "always"}),
    (("ssh_prompt", {"kind": "hostkey", "host": "box", "fingerprints": ["SHA256:abc"]}), "\x1b[C\x1b[C\r", {"approved": True}),
    (("ssh_prompt", {"kind": "password", "host": "box", "user": "me"}), "\r", {"approved": False}),
    (("ask", {"question": "Which one?"}), "\r/the first\r", {"text": "/the first"})])
def test_each_question_gets_its_reply(asked, event, keys, reply):
    talk = asked(event[0], **event[1])
    for part in ("-old", "+new", "Asks every time: deletes files", "SHA256:abc"):
        talk.shows(part if part in str(event) else "")
    talk.chat.opened = 0
    talk.inp.send_text(keys)
    talk.until(lambda: replies(talk))
    assert replies(talk) == [{"id": 1, **reply}]


def test_a_password_is_never_shown_or_kept(asked):
    talk = asked("ssh_prompt", kind="sudo", host="box", user="me", command="apt update")
    drawn = []
    talk.term.drawn = lambda: drawn.append(talk.term.all())
    talk.inp.send_text("oops\x15hunter\x1b[200~42\n\x1b[201~")
    talk.shows("┃ ********")
    talk.inp.send_text("\t\r")
    talk.until(lambda: replies(talk))
    assert replies(talk) == [{"id": 1, "approved": True, "secret": "hunter42"}]
    talk.inp.send_text("\x1b[A\x19")       # Up, and Ctrl-Y puts back what was cut
    talk.inp.send_text("next")
    talk.shows("next")
    assert "sudo password for me@box:" in str(drawn) and not any("hunter" in text or "oops" in text for text in drawn)
    assert "hunter42" not in str(list(talk.box.session.history.get_strings()))


@pytest.mark.parametrize("end", ["stop", "skipped", "done"])
def test_a_question_that_is_over_leaves_the_row(talk, asked, end):
    talk.inp.send_text("draft")
    talk.shows("┃ draft")
    asked("approve_command", **COMMAND)
    talk.inp.send_text("\x1b[C\x1b[C")
    talk.shows("Only this time")
    talk.inp.send_text("\x03") if end == "stop" else talk.event(end, id=1)
    if end != "stop":
        talk.shows("Nobody answered in time")
        talk.inp.send_text("\x1b[C\r")
    talk.shows("┃ draft")
    talk.inp.send_text("\r")
    if end == "stop":
        talk.event("approve_command", id=2, **COMMAND)      # was on its way when the Stop came
        talk.event("cancelled", text="")
        talk.shows("stopped")
    talk.until(lambda: talk.got[-1]["type"] in ("task", "steer"))
    assert not talk.chat.asks and not replies(talk)
