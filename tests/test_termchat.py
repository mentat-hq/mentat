"""The terminal chat with the open input box (termchat.py): the box's rows never move and typing works during a run."""

import contextlib
import json
import queue
import re
import sys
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
from mentat import demo, modes, msgcmds, pictures, resume, termchat, tour, tui
from mentat.erg import data


class Stream(Terminal):
    encoding, flush, isatty = "utf-8", lambda self: None, lambda self: True

    def __init__(self, *size):
        super().__init__(*size)
        self.sent = []

    def write(self, text):
        self.sent.append(text)
        super().write(text)

    def fileno(self):
        raise OSError


class Talk:
    """A chat on a thread, and the session's side of it: the messages it got, the events the test sends."""

    def __init__(self, monkeypatch, tmp_path, term, inp, conductor=None):
        self.term, self.inp, self.got = term, inp, []
        self.ready = threading.Event()
        monkeypatch.setenv("COLUMNS", str(term.w))

        def session(agent, lines, orchestrator, terminal):
            self.ready.set()
            for line in lines:
                self.got.append(json.loads(line))
                if self.got[-1]["type"] == "quit":
                    return
        monkeypatch.setattr(agent_mod, "json_repl", session)
        self.agent = SimpleNamespace(ui=SimpleNamespace(), model="model", messages=[])
        switch = SimpleNamespace(mode="edit", label=lambda: "edit mode", root=tmp_path)
        self.box = tui.InputBox(switch, "model", root=tmp_path)
        self.chat = termchat.Chat(self.agent, self.box, "\n".join(f"banner {i}" for i in range(3)), conductor)
        term.answer = inp.send_text

    def event(self, kind, /, **more):
        self.agent.ui._out.write(json.dumps({"type": kind, **more}) + "\n")

    def ask(self, *texts):
        n = len(self.got) + len(texts)
        for text in texts:
            self.inp.send_text(f"{text}\r")
        self.until(lambda: len(self.got) == n)

    def start(self):
        self.ask("go")
        self.event("job_start", ack="On it.")
        self.event("answered")

    def until(self, check):
        end = time.time() + 20
        while not check():
            assert time.time() < end, f"{self.got}\n{self.term.all()}"
            time.sleep(0.01)

    def shows(self, text):
        self.until(lambda: text in self.term.all())

    def session_text(self):
        return self.box.session.default_buffer.text

    def box_rows(self):
        rows = self.term.lines()
        return [i - len(rows) for i, r in enumerate(rows) if r.startswith(("─" * 9, "┃ typed", "answering ·", "thinking ·")) or "edit mode" in r]


BOX = [-5, -4, -3, -2, -1]


@pytest.fixture
def talk(request, monkeypatch, tmp_path):
    term = Stream()
    with create_pipe_input() as inp:
        out = Vt100_Output(term, lambda: Size(rows=term.h, columns=term.w), term="xterm", enable_bell=False)
        with create_app_session(input=inp, output=out):
            t = Talk(monkeypatch, tmp_path, term, inp, getattr(request, "param", None))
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


def test_the_model_that_loads_is_named_until_it_reads(talk):
    talk.inp.send_text("go\r")
    talk.until(lambda: talk.chat.doing)
    talk.event("progress", phase="loading")
    talk.until(lambda: talk.chat.doing == talk.chat.loading and talk.chat.loading.startswith("loading "))
    talk.event("progress", phase="reading")
    talk.until(lambda: talk.chat.doing == "thinking")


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
    talk.shows("queued: also this")
    assert "┃ also this" not in talk.term.all()
    talk.event("steered", ids=[1])
    talk.shows("┃ also this")
    talk.inp.send_text("later\r")
    talk.shows("queued: later")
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


def test_a_pull_request_in_an_answer_has_its_address_under_it(talk):
    talk.event("ready", repo={"site": "github.com/a/shop", "sure": True})
    talk.inp.send_text("go\r")
    talk.shows("┃ go")
    talk.event("say", text="Fixed in PR #12.\n")
    talk.event("done", text="Fixed in PR #12.")
    talk.shows("PR #12: https://github.com/a/shop/pull/12")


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


def test_leaving_stops_the_run(talk, monkeypatch):
    left = []
    monkeypatch.setattr(termchat.stopping, "leave", lambda *a: left.append((a, talk.got[-1:])))
    talk.inp.send_text("/exit\r")
    talk.until(lambda: left)
    assert left[0][0] == (talk.agent, None, talk.chat.serving)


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
    talk.until(lambda: bottom(talk)[0] == "Allow this command?" and "arrows pick" in bottom(talk)[4]     # in one wait: a redraw may be under way
               and "$ pytest -q" in talk.term.all() and bottom(talk)[2] == "  No   Yes   Always pytest")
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


@pytest.mark.parametrize("keys, sent", [("\r", 1), ("\x15", 0), ("\x7f" * 6, 0), ("", 0)])
def test_a_password_gets_the_row_once_the_message_has_left_it(talk, keys, sent):
    talk.inp.send_text("go\r")
    talk.shows("┃ go")
    talk.inp.send_text("status")
    talk.shows("┃ status")
    talk.event("ssh_prompt", id=1, kind="sudo", host="box", user="me", command="apt update")
    talk.shows("tab answers it")
    drawn = []
    talk.term.drawn = lambda: drawn.append(talk.term.all())
    if not keys:        # emptied by something other than a key, as after a picture from the clipboard
        talk.chat.loop.call_soon_threadsafe(talk.box.session.default_buffer.reset)
        talk.until(lambda: not talk.box.session.default_buffer.text)
    talk.inp.send_text(keys + "hunter42")       # in one go: the first letter is masked too
    talk.shows("┃ ********")
    talk.inp.send_text("\r")
    talk.until(lambda: replies(talk))
    assert replies(talk) == [{"id": 1, "approved": True, "secret": "hunter42"}]
    assert [m["text"] for m in talk.got if m["type"] in ("task", "steer")] == ["go", *["status"] * sent]
    assert not any("hunter" in text or "┃ h" in text for text in drawn)
    assert "hunter" not in str(list(talk.box.session.history.get_strings()))


@pytest.mark.parametrize("keys, sent", [("\r", ["status"]), ("\x15", []), ("\x7f" * 6, [])])
@pytest.mark.parametrize("card, answer, reply", [
    (("ask", {"question": "Which database?"}), "postgres\r", {"text": "postgres"}),
    (("approve_command", COMMAND), "\x1b[C\x1b[C\r", {"approved": True})])
def test_any_question_gets_the_row_once_the_message_has_left_it(talk, monkeypatch, keys, sent, card, answer, reply):
    monkeypatch.setattr(termchat, "QUIET_S", 60)        # not by waiting
    talk.inp.send_text("go\r")
    talk.shows("┃ go")
    talk.inp.send_text("status")
    talk.shows("┃ status")
    talk.event(card[0], id=1, **card[1])
    talk.shows("mentat has a question")
    assert not talk.chat.asking
    talk.inp.send_text(keys + answer)       # in one go: the next key is the answer's first
    talk.until(lambda: replies(talk))
    assert replies(talk) == [{"id": 1, **reply}]
    assert [m["text"] for m in talk.got if m["type"] in ("task", "steer")] == ["go", *sent]


def test_a_row_emptied_without_a_key_goes_to_the_question_at_once(talk, monkeypatch):
    """Ctrl-V and Enter: the message is sent once the clipboard was read."""
    read = threading.Event()
    monkeypatch.setattr(pictures, "from_clipboard", lambda: (None, "") if read.wait(10) else None)
    monkeypatch.setattr(pictures, "clipboard_text", lambda: "status")
    talk.inp.send_text("go\r")
    talk.shows("┃ go")
    talk.inp.send_text("my \x16\r")
    talk.shows("┃ my")
    talk.event("ask", id=1, question="Which database?")
    talk.shows("mentat has a question")
    read.set()
    talk.until(lambda: talk.got[-1].get("text") == "my status")
    talk.until(lambda: talk.chat.asking)        # so the row says so before the next message is typed
    talk.shows("enter answers")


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


# ---- commands, on a real agent

@pytest.fixture
def chat(monkeypatch, tmp_path):
    """run(typed, ...) opens the chat with a real agent and one saved chat, and returns once /exit has ended it."""
    monkeypatch.setattr(pictures, "from_clipboard", lambda: ("iVBOR", ""))
    monkeypatch.setattr(msgcmds.shutil, "which", lambda name: None)
    monkeypatch.setattr(agent_mod.llm, "local_models", lambda: ["m", "other"])
    term = Stream(90, 40)
    with create_pipe_input() as inp:
        out = Vt100_Output(term, lambda: Size(rows=term.h, columns=term.w), term="xterm", enable_bell=False)
        with create_app_session(input=inp, output=out):
            t = Talk(monkeypatch, tmp_path, term, inp)
            t.agent = a = agent_mod.Agent(tmp_path, "m", ui=termchat.UI(), session_file=tmp_path / "s.json")
            for job in ("the first job", "the second job"):
                a.reset()
                a.messages += [{"role": "user", "content": job}, {"role": "assistant", "content": "It is done."}]
                a.save_session()
            a.checkpoints.append((1, 0))
            t.box = tui.InputBox(modes.Switch(a), "m", root=tmp_path, chats=resume.Chats(a))
            t.chat = termchat.Chat(a, t.box, "banner")

            failed, over = [], threading.Event()

            def run(*typed, first="", itself=False, **start):      # itself: it has to end without a key
                t.box.typed = first

                def type_():
                    try:
                        t.until(over.is_set if itself else lambda: t.ready.is_set() or t.chat.missing)
                        for text, seen in typed:
                            inp.send_text(text)
                            t.shows(seen)
                    except AssertionError as e:
                        failed.append(e)
                    with contextlib.suppress(RuntimeError):     # it has ended by itself
                        t.chat.loop.call_soon_threadsafe(t.chat._leave)
                typist = threading.Thread(target=type_, daemon=True)
                typist.start()
                t.rc = t.chat.run(**start)
                over.set()
                typist.join(20)
                assert not failed, failed
                return t
            yield run


@pytest.mark.parametrize("line, seen", [
    ("/status", "context 0 of"), ("/model other", "model: other"), ("/profile UX", "profile: ux"), ("/undo", "nothing to undo"),
    ("/mode auto", "Auto · Default"), ("/help", "Shift+Tab ask/edit/auto"), ("/news", "Only a mentat that came from a release"), ("/nope", "Shift+Tab ask/edit/auto"),
    ("/copy", "sent the last answer"), ("/edit", "┃ the second job"), ("/quote", "now write your message"), ("/clear", "new conversation"),
    ("/paste", "┃ [Image #1]"), ("/trust-env on", ".env"), ("/thoughts", "no thinking in the last run"), ("/rollback", "rolled back"),
    ("/resume first", "resumed: the first job")])
def test_the_commands_of_todays_terminal_work(chat, line, seen):
    said = chat((line + "\r", seen))
    if line == "/copy":
        assert "SXQgaXMgZG9uZS4=" in "".join(said.term.sent)      # the clipboard's code went through the screen's writer
    assert said.box.right == said.agent.model


@pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
def test_a_wafer_is_drawn_above_its_counts(chat, tmp_path, duckdb, monkeypatch):
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "copies")
    (tmp_path / "w.csv").write_text("die_x,die_y,result\n" + "".join(f"{x},{y},{'fail' if x == 3 else 'pass'}\n" for x in range(9) for y in range(9)))
    t = chat(("/wafer w.csv\r", "counts as a fail."), ("/wafer nope.csv\r", "there is no file nope.csv"))
    shown = "".join(t.term.sent)
    assert shown.index("result by die") < shown.index("9 of 81 dies fail (11.1%), so 88.9% yield.")


def test_a_quote_and_a_picture_go_out_with_their_message(chat):
    t = chat(("/quote why?\r", "┃ why?"))
    assert [m["text"] for m in t.got if m["type"] == "task"] == ["> It is done.\n\nwhy?"]


def test_paste_with_words_sends_the_picture(chat):
    t = chat(("/paste look\r", "┃ look"))
    assert [(m["text"], m["images"]) for m in t.got if m["type"] == "task"] == [("look", ["iVBOR"])]


def test_compact_goes_through_the_session_and_keeps_what_is_typed(talk):
    talk.inp.send_text("/compact\r")
    talk.until(lambda: talk.got and talk.got[-1]["type"] == "compact")
    talk.inp.send_text("next\r")
    talk.shows("one moment")
    talk.event("done", text="- the summary")
    talk.shows("- the summary")
    talk.inp.send_text("\r")
    talk.until(lambda: talk.got[-1]["type"] == "task")
    assert talk.got[-1]["text"] == "next"


@pytest.mark.parametrize("start, typed", [({"last": True}, ()), ({"name": "first"}, ()), ({"name": ""}, (("\r", "resumed"),)),
                                          ({}, (("/resume\r", "enter pick"), ("\r", "resumed")))])
def test_an_older_chat_opens_and_shows_where_it_stood(chat, start, typed):
    t = chat(*typed, **start)
    assert "resumed: the first job" in t.term.all() and "It is done." in t.term.all() and t.rc == 0


@pytest.mark.parametrize("task, sent, seen", [("fix it", ["fix it"], "Done."), ("/status", [], "context 0 of"), ("/quit", [], ""),
                                              ("/paste", ["Inspect this screenshot."], "Done.")])
def test_once_leaves_after_its_task(chat, monkeypatch, task, sent, seen):
    monkeypatch.setattr(termchat.Chat, "_serve", lambda self: None)
    send, tasks = termchat.Chat.send, []

    def answered(self, **msg):
        send(self, **msg)
        if msg["type"] == "task":
            tasks.append(msg["text"])
            self.loop.call_soon(self.on, {"type": "text", "text": "Done.\n"})
            self.loop.call_soon(self.on, {"type": "done", "text": "Done."})
    monkeypatch.setattr(termchat.Chat, "send", answered)
    t = chat(task=task, once=True, itself=True)
    assert tasks == sent and seen in t.term.all()


def test_a_message_for_a_chat_that_does_not_open_is_not_sent(chat, monkeypatch):
    monkeypatch.setattr(resume.Chats, "open", lambda self, sid: self.agent.messages.clear())
    t = chat(task="go on", last=True)
    assert t.rc == 1 and not [m for m in t.got if m["type"] == "task"]


def test_an_edit_nobody_was_asked_about_shows_its_diff(talk):
    ui = termchat.UI(auto_edit=True, out=SimpleNamespace(write=talk.chat.write, flush=lambda: None))
    talk.inp.send_text("go\r")
    assert ui.approve_edit("a.py", "--- a/a.py\n+++ b/a.py\n-old\n+new")
    talk.shows("+new")
    assert "-old" in talk.term.all()


def test_the_demo_offers_its_next_message(talk, monkeypatch, tmp_path):
    monkeypatch.setattr(demo, "_prefill_file", lambda: tmp_path / "prefill.json")
    demo.save_prefill(tmp_path)
    monkeypatch.setattr(demo, "check", lambda root: (set(tour.REPORTS), True))
    talk.inp.send_text("fix it\r")
    talk.shows("┃ fix it")
    (tmp_path / "shop.py").write_text("changed")
    talk.event("done", text="Fixed.")
    talk.shows("3 of 3 fixed")
    talk.until(lambda: talk.session_text() == tour.FEATURE)


def test_the_first_message_is_offered_once(chat):
    assert not chat(("", "┃ fix the shop"), first="fix the shop").box.typed    # what is there after a run is the next one


def test_a_command_with_more_words_does_nothing(chat):
    t = chat(("/clear the cache please\r", "Shift+Tab ask/edit/auto"), ("/edit that\r", "Shift+Tab ask/edit/auto"))
    assert t.agent.messages


def test_a_job_that_fails_says_so_and_frees_the_row(chat, monkeypatch):
    def broken():
        raise ValueError("no such picture")
    monkeypatch.setattr(pictures, "from_clipboard", broken)
    assert not chat(("/paste\r", "no such picture")).chat.doing


def test_a_message_left_at_the_end_of_a_run_keeps_the_row_busy_until_it_begins(talk):
    talk.inp.send_text("go\r")
    talk.until(lambda: talk.got)
    talk.inp.send_text("more\r")
    talk.until(lambda: talk.chat.queued)
    talk.event("done", text="ok")
    talk.shows("thinking")
    assert talk.chat.began and not talk.chat.local
    talk.event("steered", ids=[1])
    talk.shows("┃ more")
    talk.inp.send_text("\x03")
    talk.until(lambda: talk.got[-1]["type"] == "cancel")


def test_a_run_nobody_saw_begin_can_be_stopped(talk):
    talk.event("think", text="hm")
    talk.shows("thinking")
    talk.inp.send_text("\x03")
    talk.until(lambda: talk.got and talk.got[-1]["type"] == "cancel")


# ---- commands and the queue during a run

@pytest.fixture
def running(talk):
    talk.inp.send_text("go\r")
    talk.until(lambda: talk.got)
    return talk


def test_a_command_during_an_answer_waits_for_the_end_of_the_line(running):
    running.event("say", text="The first ")
    running.shows("The first")
    running.inp.send_text("/help\r")
    running.until(lambda: running.chat.told_later)
    running.event("say", text="line ends.\nThe second")
    running.event("say", text=" one.")
    running.shows("The second one.")
    lines = [line.strip() for line in running.term.all().split("\n")]
    assert lines.index("The first line ends.") < lines.index("Commands:") < lines.index("The second one.")


def test_a_command_while_it_thinks_says_so_at_once(running):
    running.event("think", text="hm, deep")
    running.inp.send_text("/thoughts\r")
    running.shows("hm, deep")
    running.inp.send_text("/undo\r")
    running.shows("/undo works after this run")
    assert running.session_text() == "/undo"


def test_the_mode_changes_during_a_run(chat):
    t = chat(("go\r", "┃ go"), ("\x1b[Z", "Auto · Default"), ("/mode ask\r", "ask mode: read-only"))
    assert t.agent.plan and "steer" not in [m["type"] for m in t.got]


def test_up_takes_the_last_queued_message_back(running):
    for i, text in enumerate(("one", "two")):
        running.inp.send_text(text + "\r")
        running.until(lambda i=i: len(running.chat.queued) == i + 1)
    running.shows("2 queued")
    running.inp.send_text("\x1b[A")
    running.until(lambda: running.session_text() == "two" and running.got[-1] == {"type": "unsteer", "id": 2})
    running.shows("queued: one")
    running.event("steered", ids=[2])       # it had been read a moment before
    running.shows("┃ two")
    running.until(lambda: running.session_text() == "")


def test_up_leaves_a_message_that_begins_the_next_run(running):
    running.inp.send_text("next\r")
    running.until(lambda: running.chat.queued)
    running.event("done", text="ok")
    running.until(lambda: running.chat.handed)
    running.inp.send_text("\x1b[A")
    running.inp.send_text("x")
    running.until(lambda: "x" in running.session_text())
    assert running.got[-1]["type"] == "steer" and running.chat.queued


def test_a_question_waits_for_the_keys_of_the_menu(running):
    running.inp.send_text("/mode\r")
    running.until(lambda: running.box.menu)
    running.event("approve_command", id=9, command="rm -rf build", remember={})
    running.shows("rm -rf build")
    running.inp.send_text("\x1b[C")          # still the menu's
    running.until(lambda: running.chat.asks and not running.chat.asking and running.box.menu)
    running.until(lambda: running.chat.asking and not running.box.menu)
    assert not [m for m in running.got if m["type"] == "approval"]


conducted = pytest.mark.parametrize("talk", [SimpleNamespace(live=False)], indirect=True)


@conducted
def test_a_question_during_a_run_is_answered_while_the_worker_goes_on(talk):
    talk.start()
    talk.event("say", text="Reading the ca")
    talk.shows("Reading the ca")
    talk.ask("how far?")
    talk.shows("asked: how far?")
    assert talk.got[1]["type"] == "task" and talk.got[1]["mid"] != talk.got[0]["mid"]
    talk.inp.send_text("typed")
    talk.until(lambda: talk.box_rows() == BOX)
    seen = []
    talk.term.drawn = lambda: seen.append(talk.box_rows())
    talk.event("orch_reply", text="Nearly done.")
    talk.event("answered")
    talk.event("say", text="rt.\n\nIt works now.\n")
    talk.shows("It works now.")
    talk.event("done", text="It works now.\n\n- Changed: cart.py")
    talk.shows("Changed: cart.py")
    rows = [r for r in talk.term.all().split("\n") if r.strip()]
    order = [next(i for i, r in enumerate(rows) if want in r) for want in ("On it.", "Reading the cart.", "┃ how far?", "Nearly done.", "It works now.", "Changed: cart.py")]
    assert order == sorted(order) and talk.term.all().count("It works now.") == 1
    assert talk.chat.doing == "" and not talk.chat.asked and {tuple(r) for r in seen[:-3]} == {tuple(BOX)}


@conducted
def test_what_a_worker_writes_after_the_chart_tool_waits_for_its_report(talk):
    talk.start()
    talk.event("say", text="Reading it.\n")
    talk.event("tool_start", name="chart", detail="t.csv")
    talk.event("tool_end", name="chart", status="ok")
    talk.event("say", text="Coater C2 is a second culprit.\nShall I go on?\n")
    talk.event("done", text="y runs 2 lower with press P3.\n\nShall I go on?")
    talk.shows("Shall I go on?")
    assert "Reading it." in talk.term.all() and "press P3" in talk.term.all() and "culprit" not in talk.term.all()


@conducted
def test_two_messages_are_answered_one_after_the_other(talk):
    talk.ask("one", "two")
    talk.event("done", text="first answer", actions=[])
    talk.event("answered")
    talk.shows("first answer")
    assert talk.chat.asked == ["two"] and talk.chat.doing == "thinking"
    talk.event("reaction", emoji="👍", mid=talk.got[1]["mid"])
    talk.event("done", text="", reacted=True)
    talk.event("answered")
    talk.until(lambda: talk.chat.doing == "" and "👍" in talk.term.all())


@conducted
def test_a_stopped_worker_says_where_its_work_is(talk):
    talk.start()
    talk.event("error", text="the engine is slow")
    talk.shows("the engine is slow")
    assert talk.chat.job and talk.chat.doing
    talk.inp.send_text("stop\r")
    talk.until(lambda: talk.got[-1]["type"] == "cancel")
    talk.event("cancelled", text=termchat.PERSON_STOP + "\n\nThe changes are on branch b.")
    talk.event("cancelled", text="", idle=True)
    talk.event("answered")
    talk.until(lambda: talk.chat.doing == "" and all(t in talk.term.all() for t in ("on branch b.", "stopped")))
    assert termchat.PERSON_STOP not in talk.term.all()


@conducted
def test_stop_names_the_messages_that_get_no_answer(talk):
    talk.ask("go", "how long will it take?")
    talk.inp.send_text("\x03")
    talk.shows("not answered: how long will it take?")
    talk.event("cancelled", text="", idle=False)
    talk.event("answered")
    talk.event("answered")
    talk.until(lambda: talk.chat.doing == "" and not talk.chat.asked)


@conducted
def test_a_job_that_ends_while_a_question_is_open(talk):
    talk.start()
    talk.event("say", text="Second try st")
    talk.event("run_start")
    talk.event("say", text="It adds, checks; and logs. All fine.\n")
    talk.ask("done?")
    talk.event("done", text="- It adds, checks\n- and logs.\n- Changed: cart.py")
    talk.shows("Changed: cart.py")
    assert talk.chat.asked == ["done?"] and talk.chat.doing == "thinking" and not talk.chat.job and "- and logs" not in talk.term.all() and "stIt" not in talk.term.all()
    talk.event("orch_reply", text="Yes.")
    talk.event("answered")
    talk.until(lambda: talk.chat.doing == "" and "Yes." in talk.term.all())


def test_the_session_says_when_it_is_done_with_a_message():
    sent, ui = [], termchat.UI(out=SimpleNamespace(write=lambda t: sent.append(json.loads(t)["type"]), flush=lambda: None))
    ui._q = queue.Queue()
    for kind in ("stats", "task", "quit"):
        ui._q.put({"type": kind})
    assert [ui.next_message(5)["type"] for _ in range(3)] == ["stats", "task", "quit"] and sent == ["answered"]


def test_the_desktop_is_told_only_what_the_person_would_miss(talk, monkeypatch):
    monkeypatch.setenv("TERM", "xterm")
    told = lambda: re.findall(r"\x1b\]99;i=mentat:o=unfocused:s=c2lsZW50;(.*?)\x1b", "".join(talk.term.sent))  # noqa: E731

    def run(seconds, kind, **more):
        talk.ask("go")
        talk.chat.began -= seconds
        talk.event(kind, **more)
        talk.until(lambda: not talk.chat.began)
    run(5, "done")
    run(31, "cancelled")
    assert told() == []
    run(31, "done")
    run(31, "error")
    run(31, "cancelled", by="mentat")
    talk.ask("go")                      # a long run and a short one after it, sent meanwhile: told once, at the end
    talk.chat.began -= 31
    talk.ask("and this")
    talk.event("done")
    talk.until(lambda: talk.chat.handed)
    assert len(told()) == 3
    talk.event("steered", ids=[talk.got[-1].get("id")])
    talk.event("done")
    talk.until(lambda: len(told()) == 4)
    monkeypatch.setenv("TERM", "linux")
    run(31, "done")
    monkeypatch.setenv("TERM", "xterm")
    talk.ask("go")
    talk.event("ask", id=1, question="Which one?")
    want = ["mentat has finished.", "mentat stopped with an error.", "mentat stopped.", "mentat has finished.", "mentat is waiting for your answer."]
    talk.until(lambda: len(talk.chat.asks) == 1)
    assert told() == want
    talk.chat.notify = False
    talk.event("ask", id=2, question="And this?")
    talk.until(lambda: len(talk.chat.asks) == 2)
    assert told() == want


PLOT = {"kind": "bar", "where": "", "what": "rows", "x": "tool", "bars": [{"name": "P4", "v": 8}], "left_out": 0}


@conducted
def test_each_chart_of_a_report_is_drawn_once_above_its_sentences(talk):
    talk.start()
    for head, name in (("P4 runs 8 below every other press.", "press"), ("A step on the way.", "never"), ("The lots drift.", "lots")):
        talk.event("chart_plot", head=head, plot={**PLOT, "x": name})
    talk.event("done", text="It's P4.\n\nP4 runs 8 below every other press.\n\nThe lots drift.\n\n- tested")
    talk.shows("tested")
    shown = talk.term.all()
    order = [shown.index(w) for w in ("It's P4.", "rows by press", "P4 runs 8", "rows by lots", "The lots drift.", "tested")]
    assert order == sorted(order) and "never" not in shown and not talk.chat.plots


def test_who_asks_for_upright_boxes_reads_that_the_terminal_draws_them_sideways(talk):
    box = {"kind": "compare", "where": "", "y": "v", "group": "tool", "marks": [0, 1], "left_out": 0, "beyond": 0, "farthest": [],
           "boxes": [{"name": "P4", "n": 9, "apart": False, "box": [0, 0.2, 0.5, 0.8, 1], "far": [], "below": False, "above": False}]}
    for ask, times in (("a box plot of v by tool", 0), ("the same as a vertical box plot", 1), ("and v by press", 1)):
        talk.ask(ask)
        talk.event("chart_plot", head=ask, plot=box)
        talk.event("done", text="Drawn: " + ask)
        talk.shows("Drawn: " + ask)
        assert talk.term.all().count("draws boxes sideways") == times


def test_without_a_conductor_a_chart_is_drawn_at_once_and_only_once(talk):
    talk.ask("go")
    talk.event("chart_plot", head="x", plot=PLOT)
    talk.event("chart_plot", head="x", plot=PLOT)
    talk.event("say", text="Done.\n")
    talk.shows("Done.")
    assert talk.term.all().count("rows by tool") == 1
    talk.event("done", text="Done.")
    talk.until(lambda: not talk.chat.plots)
    talk.ask("again")
    talk.event("chart_plot", head="x", plot=PLOT)
    talk.until(lambda: talk.term.all().count("rows by tool") == 2)


def _list(talk):
    """The rows of the list of commands, without its rule. None when it is closed."""
    rows = talk.term.lines()
    top = [i for i, r in enumerate(rows[:-5]) if r.startswith("──")]
    return [r.strip() for r in rows[top[0] + 1:-5]] if top else None


def _long(talk):
    """More chat than fits, with colours over several rows, wide signs and a line that wraps."""
    talk.event("info", text="colour\nover\nfour\nrows")
    talk.event("info", text="日本" * 40)
    for i in range(12):
        talk.event("info", text=f"row {i} " + "long " * (15 if i % 5 == 4 else 1))
    talk.shows("row 11")


def test_the_list_of_commands_lies_over_the_chat_and_gives_it_back(talk):
    _long(talk)
    talk.until(lambda: talk.box_rows() == [-4, -2, -1])
    before, back = talk.term.lines(), len(talk.term.back)
    talk.inp.send_text("/")
    talk.until(lambda: _list(talk))
    assert len(_list(talk)) == 8 and "1 of 23" in talk.term.all() and _list(talk)[0].startswith("/help")
    seen = []
    talk.term.drawn = lambda: seen.append(talk.box_rows()[-3:])     # without the list's own rule
    talk.inp.send_text("tr")
    talk.until(lambda: "/trust [on" in _list(talk)[0])
    assert _list(talk)[1].startswith("/trust-env") and _list(talk)[2:] == [""] * 6    # the height stays
    talk.event("info", text="came meanwhile")
    talk.shows("new text below")
    assert "came meanwhile" not in talk.term.all()
    talk.inp.send_text("\x1b")
    talk.shows("came meanwhile")
    assert talk.session_text() == "/tr" and set(map(tuple, seen)) == {(-4, -2, -1)}
    assert len(talk.term.back) == back + 1 and talk.term.lines()[:9] == before[1:10]
    talk.term.drawn = lambda: None


def test_enter_and_tab_fill_a_command_in_and_only_then_it_runs(talk):
    ran = []
    talk.chat.command = lambda line, sid=None: bool(ran.append(line))
    talk.inp.send_text("/cl\r")          # in one go: the keys go by the row, not by what was drawn
    talk.until(lambda: talk.session_text() == "/clear")
    assert not ran
    talk.inp.send_text("\r")
    talk.until(lambda: ran == ["/clear"])
    talk.inp.send_text("/r\x1b[B\t")
    talk.until(lambda: talk.session_text() == "/rollback")
    talk.inp.send_text("\x15/q\x1b[B\t")
    talk.until(lambda: talk.session_text() == "/exit")
    talk.inp.send_text("\x15/ad\t")
    talk.until(lambda: talk.session_text() == "/add-folder " and _list(talk) is None)
    talk.inp.send_text("\x15/xyz\r")
    talk.until(lambda: ran == ["/clear", "/xyz"])


def test_old_messages_and_pastes_do_not_open_the_list(talk):
    talk.chat.command = lambda line, sid=None: False
    talk.inp.send_text("first\r")
    talk.until(lambda: talk.got)
    talk.event("done", text="")
    talk.until(lambda: not talk.chat.doing)
    talk.inp.send_text("/status\r\r")
    talk.until(lambda: len(talk.box.session.default_buffer._working_lines) == 3)     # the history is read anew at the next drawing
    talk.inp.send_text("\x1b[A")
    talk.until(lambda: talk.session_text() == "/status")
    assert not talk.chat.list.hits
    talk.inp.send_text("\x1b[A")
    talk.until(lambda: talk.session_text() == "first")
    talk.inp.send_text("\x15\x1b[200~/st\x1b[201~")
    talk.until(lambda: talk.session_text() == "/st")
    assert not talk.chat.list.hits


def test_during_a_run_only_what_works_then_is_listed_and_the_end_changes_nothing(talk):
    talk.inp.send_text("go\r")
    talk.until(lambda: talk.chat.doing)
    talk.inp.send_text("/")
    talk.until(lambda: _list(talk))
    was = _list(talk)
    assert [r.split()[0] for r in was if r] == ["/help", "/status", "/mode", "/thoughts", "/allowed", "/news"]
    talk.event("done", text="")
    talk.until(lambda: not talk.chat.doing)
    talk.inp.send_text("\x1b[B" * 9 + "\t")
    talk.until(lambda: talk.session_text() == "/news")


@pytest.mark.parametrize("size", [(44, 16), (60, 12), (80, 24)])
def test_the_window_changes_under_the_list(talk, size):
    _long(talk)
    talk.inp.send_text("/")
    talk.until(lambda: _list(talk))
    talk.term.resize(*size)
    talk.chat.app.loop.call_soon_threadsafe(talk.chat.app._on_resize)
    talk.until(lambda: talk.chat.screen.held is None and talk.chat.screen.width == size[0] and _list(talk))
    talk.inp.send_text("\x1b")
    talk.until(lambda: _list(talk) is None)
    every = talk.term.all()
    assert all(f"row {i} " in every for i in range(12)) and "/help" not in every.split("row 11")[-1]
    assert "row 11" in "\n".join(talk.term.lines())


def _resize(talk, *size):
    talk.term.resize(*size)
    talk.chat.app.loop.call_soon_threadsafe(talk.chat.app._on_resize)
    talk.until(lambda: talk.chat.screen.held is None and (talk.chat.screen.width, talk.chat.screen.height) == size)


@pytest.mark.parametrize("size", [(80, 9), (60, 12)])
def test_text_that_waited_below_the_list_comes_when_the_window_leaves_no_room_for_it(talk, size):
    _long(talk)
    talk.inp.send_text("/")
    talk.until(lambda: _list(talk))
    talk.event("info", text="waited")
    talk.shows("new text below")
    _resize(talk, *size)
    talk.inp.send_text("\x7f")
    talk.shows("waited")
    talk.event("info", text="later")
    talk.shows("later")
    assert [talk.term.all().count(x) for x in ("row 0 ", "row 11", "waited", "later")] == ([1] * 4 if size[0] == 60 else [talk.term.all().count("row 0 "), *[1] * 3])
    assert _list(talk) is None


def test_a_question_closes_the_list_and_tab_answers_it(talk):
    talk.inp.send_text("go\r")
    talk.until(lambda: talk.chat.doing)
    talk.inp.send_text("/")
    talk.until(lambda: _list(talk))
    talk.event("ask", id="1", question="Which one?")
    talk.shows("Which one?")
    talk.until(lambda: _list(talk) is None)
    talk.inp.send_text("\t")
    talk.until(lambda: talk.chat.asking)
    assert talk.session_text() == ""


def test_quit_and_a_new_line_under_the_list(talk):
    ran = []
    talk.chat.command = lambda line, sid=None: bool(ran.append(line))
    talk.inp.send_text("/undo\x1b\r")
    talk.until(lambda: talk.session_text() == "/undo\n")
    assert not ran
    talk.inp.send_text("\x15\x7f\x15/quit\r")
    talk.until(lambda: ran == ["/quit"])


def test_quitting_leaves_nothing_of_the_list(talk):
    talk.inp.send_text("/")
    talk.until(lambda: _list(talk))
    talk.event("info", text="waited")
    talk.shows("new text below")
    talk.chat.loop.call_soon_threadsafe(talk.chat._leave)
    talk.shows("waited")
    talk.until(lambda: "/status" not in talk.term.all())
