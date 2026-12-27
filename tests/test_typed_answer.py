"""A card answered by typing in the chat (typedanswer.py): only the person's own plain words, and only for the card they saw."""
import io
import threading
from pathlib import Path

import pytest

from mentat import agent, typedanswer
from mentat.orchestrator import TO_WORKER, Orchestrator
from test_hang_regressions import _events, _pipe, _send, _wait_for
from test_stop_orchestrator import _dispatch

CARDS = {
    "edit": lambda ui: ui.approve_edit("a.py", "-a\n+b"),
    "command": lambda ui: ui.approve_command("rm -rf build"),
    "remote": lambda ui: ui.approve_remote("web1", "reboot", {})[0],
    "outside": lambda ui: ui.approve_access("/etc/x", "outside", ["once", "always"]),
    "credentials": lambda ui: ui.approve_access("/k", "credentials", ["once"]),
    "hostkey": lambda ui: ui.ssh_prompt("hostkey", "web1", {}),
    "password": lambda ui: ui.ssh_prompt("password", "web1", {}),
    "ask": lambda ui: ui.ask("Which name?"),
}


def tool(name, **args):
    return {"message": {"content": "", "tool_calls": [{"function": {"name": name, "arguments": args}}]}}


class Chat:
    """json_repl with a conductor whose worker shows one card. `front`: what the front model says once the worker runs."""

    def __init__(self, root: Path, card: str, front=None, orchestrator=True):
        inp, self.feed = _pipe()
        self.out, self.got, self.asked, self.steers = io.StringIO(), [], [], []
        self.end = threading.Event()
        self.main = agent.Agent(root, "m", agent.JsonUI(inp=inp, out=self.out))
        self.ui = self.main.ui

        def worker(r, model, **kw):
            w = agent.Agent(r, model, kw["ui"])

            def run(task, images=None):
                self.got.append(CARDS[card](kw["ui"]))
                self.steers += [s["text"] for s in w.steer]
                self.end.wait(10)
                return "done"
            w.run = run  # type: ignore[method-assign]
            return w

        def chat(model, messages, tools):
            self.asked.append(messages[-1]["content"])
            return _dispatch(model, messages, tools) if len(self.asked) == 1 else front

        self.orch = Orchestrator(root, "m", ui=self.ui, worker_factory=worker, chat_fn=chat)
        threading.Thread(target=agent.json_repl, args=(self.main,), kwargs={"inp": inp, "orchestrator": self.orch}, daemon=True).start()
        self.say("clean up", mid="m0")
        assert _wait_for(lambda: self.ui.waiting)
        self.id = self.events("approve_edit", "approve_command", "approve_access", "ssh_prompt", "ask")[0]["id"]

    def say(self, text, **more):
        _send(self.feed, {"type": "task", "text": text, **more})

    def events(self, *kinds):
        return [e for e in _events(self.out) if e["type"] in kinds]

    def close(self):
        self.end.set()
        self.orch.cancel.set()
        _send(self.feed, {"type": "quit"})


@pytest.fixture
def chat(tmp_path):
    made = []

    def make(*a, **kw):
        made.append(Chat(tmp_path, *a, **kw))
        return made[-1]
    yield make
    for c in made:
        c.close()


@pytest.mark.parametrize("card, text, got, state", [
    ("edit", "Yes!", True, "accepted"), ("command", "allow", True, "accepted"), ("command", " ok ", True, "accepted"),
    ("remote", "go ahead.", True, "accepted"), ("outside", "sure", "once", "accepted"), ("command", "No.", False, "rejected"),
    ("edit", "don’t", False, "rejected"), ("outside", "no", "no", "rejected"), ("credentials", "no", "no", "rejected"),
    ("hostkey", "nope", False, "rejected"), ("password", "no", None, "rejected"),
    ("ask", "call it foo, not bar", "call it foo, not bar", "replied")])
def test_plain_words_answer_the_card(chat, card, text, got, state):
    c = chat(card)
    c.say(text, re=c.id, mid="m1")
    assert _wait_for(lambda: c.got) and c.got == [got]
    assert _wait_for(lambda: any(e.get("mid") == "m1" for e in c.events("reaction")))
    assert [(e["id"], e["state"]) for e in c.events("card_answered")] == [(c.id, state)]
    assert len(c.asked) == 1 and c.orch.busy, "no model was asked, and the run goes on"
    assert c.main.messages[-1] | {"cp": 0} == {"role": "user", "content": text.strip(), "mid": "m1", "reaction": "👍", "cp": 0}
    assert c.orch.messages[-1]["content"] == TO_WORKER + text.strip()
    assert not c.ui.chat_rules and c.ui.run_log.cards() == []


@pytest.mark.parametrize("card, text, more", [
    ("command", "allow, but not the tests", {}), ("command", "yes and run the tests", {}), ("command", "always allow", {}),
    ("command", "ja", {}), ("command", "yess", {}), ("command", "yes?", {}), ("command", "", {"images": ["x"]}),
    ("command", "yes", {"images": ["x"]}), ("ask", "> quoted\n\nyes", {}), ("command", "yes", {"re": 99}),
    ("command", "yes", {"re": None}), ("command", "yes", {"re": True}), ("command", "yes", {"re": 1.0}), ("credentials", "yes", {}), ("hostkey", "yes", {}), ("password", "hunter2", {}), ("password", "ok", {})])
def test_anything_else_leaves_the_card_waiting_and_says_so(chat, card, text, more):
    c = chat(card, {"message": {"content": "Allowed. The worker carries on."}})
    c.say(text, **{"re": c.id, **more})
    assert _wait_for(lambda: c.events("orch_reply"))
    said = c.events("orch_reply")[0]["text"]
    how = "Answer the card in the chat" if card in ("credentials", "hostkey", "password") else "or use the card"
    assert said.startswith("The worker waits for you to ") and how in said
    assert c.ui.waiting and not c.got and not c.events("card_answered") and len(c.asked) == 2


def test_words_not_typed_for_a_card_answer_none(chat):
    c = chat("command", {"message": {"content": "It wants to delete the build folder."}})
    c.say("yes")
    assert _wait_for(lambda: c.events("orch_reply"))
    assert c.events("orch_reply")[0]["text"] == ("It wants to delete the build folder.\n\nThe worker waits for you to approve "
                                                 "the command: rm -rf build. Answer the card in the chat, or press Stop.")
    assert c.ui.waiting and not c.got


def test_the_terminal_speaks_of_no_card(tmp_path):
    from mentat import termchat
    waiting = {"kind": "approval", "what": "approve the command: rm -rf build", "since": 0}
    orch = Orchestrator(tmp_path, "m", ui=termchat.UI())
    orch.busy, orch.ui.waiting = True, waiting
    assert typedanswer.still_waiting(orch.ui, waiting) == ("The worker waits for you to approve the command: rm -rf build. "
                                                          "Answer it in the input row, or press Ctrl-C.")
    assert orch.status_line().endswith("Nothing happens until they answer it in the input row or press Ctrl-C.")
    orch.ui = agent.JsonUI()
    orch.ui.waiting = waiting
    assert orch.status_line().endswith("Nothing happens until they answer the card in the chat or press Stop.")


def test_two_open_cards_take_no_typed_answer(chat):
    c = chat("command", {"message": {"content": ""}})
    t = threading.Thread(target=c.ui.ask, args=("And which name?",), daemon=True)
    t.start()
    assert _wait_for(lambda: c.events("ask"))
    for card in (c.id, c.events("ask")[0]["id"]):
        c.say("yes", re=card)
    assert _wait_for(lambda: len(c.asked) == 3) and not c.got and t.is_alive() and not c.events("card_answered")


def test_a_second_yes_does_not_answer_the_next_card(chat):
    c = chat("command", {"message": {"content": "Fine."}})
    c.say("yes", re=c.id)
    c.say("yes", re=c.id)
    assert _wait_for(lambda: len(c.asked) == 2 and c.got) and c.got == [True] and len(c.events("card_answered")) == 1


@pytest.mark.parametrize("front, passed", [(tool("react", emoji="👍"), []), (tool("steer_worker", instruction="not the tests"), ["not the tests"])])
def test_a_thumbs_up_never_looks_like_a_yes(chat, front, passed):
    c = chat("command", front)
    c.say("allow, but not the tests", re=c.id, mid="m1")
    assert _wait_for(lambda: c.events("orch_reply"))
    assert not [e for e in c.events("reaction") if e.get("mid") == "m1"] and c.ui.waiting
    assert ("It reads your message after that." in c.events("orch_reply")[0]["text"]) is bool(passed)
    c.say("yes", re=c.id)
    assert _wait_for(lambda: c.got and c.steers == passed) and c.got == [True]


def test_a_card_answered_by_its_button_takes_no_words_and_the_other_way_round(chat):
    c = chat("command", {"message": {"content": "Fine."}})
    _send(c.feed, {"type": "approval", "id": c.id, "approved": False})
    c.say("yes", re=c.id)
    assert _wait_for(lambda: len(c.asked) == 2 and c.got) and c.got == [False] and not c.events("card_answered")


def test_a_button_after_the_words_changes_nothing(chat):
    c = chat("command")
    c.say("no", re=c.id)
    _send(c.feed, {"type": "approval", "id": c.id, "approved": True})
    assert _wait_for(lambda: c.got) and not c.ui.waiting
    assert len(c.events("card_answered")) == 1 and c.events("card_answered")[0]["state"] == "rejected"


@pytest.mark.parametrize("said, kept", [
    ("Allowed. The worker carries on.", ""), ("I gave it the go-ahead.", ""), ("Yes, running it now.", ""),
    ("It deletes build. I approved it.", "It deletes build."), ("You have not approved it yet.", None),
    ("It needs npm install before it goes on.", None), ("Here is what's going on: it wants to delete build.", None)])
def test_only_a_sentence_that_says_the_card_was_answered_goes(said, kept):
    text = typedanswer.told(None, {"what": "approve it"}, said)
    assert text.startswith("The worker waits" if kept == "" else said if kept is None else kept + "\n\nThe worker waits")


def test_without_a_conductor_a_yes_is_never_an_answer_to_the_final_reply(tmp_path):
    inp, feed = _pipe()
    out = io.StringIO()
    main = agent.Agent(tmp_path, "m", agent.JsonUI(inp=inp, out=out))

    def run(task, images=None):
        main.messages.append({"role": "user", "content": task})
        main.ui.approve_command("rm -rf build")
        main.messages.append({"role": "assistant", "content": "Removed build. Want me to push it too?"})
        return "Removed build. Want me to push it too?"
    main.run = run  # type: ignore[method-assign]
    threading.Thread(target=agent.json_repl, args=(main,), kwargs={"inp": inp}, daemon=True).start()
    _send(feed, {"type": "task", "text": "clean up"})
    assert _wait_for(lambda: main.ui.waiting)
    _send(feed, {"type": "steer", "id": 7, "text": "yes", "re": 1})
    assert _wait_for(lambda: len(main.messages) >= 3 and any(m.get("content") == "yes" for m in main.messages))
    assert [m["content"] for m in main.messages][-3:] == ["clean up", "yes", "Removed build. Want me to push it too?"]
    _send(feed, {"type": "quit"})


def test_stop_still_stops(chat):
    c = chat("ask")
    c.say("stop", re=c.id)
    assert _wait_for(lambda: c.got) and c.got == [""] and not c.events("card_answered")


def test_without_a_conductor_the_words_come_as_a_steer(tmp_path):
    inp, feed = _pipe()
    out = io.StringIO()
    ui = agent.JsonUI(inp=inp, out=out)
    main = agent.Agent(tmp_path, "m", ui)
    ui.start_reader(main)
    got = []
    threading.Thread(target=lambda: got.append(ui.approve_command("rm -rf build")), daemon=True).start()
    assert _wait_for(lambda: ui.waiting)
    _send(feed, {"type": "steer", "id": 7, "text": "yes", "re": 1})
    assert _wait_for(lambda: got) and got == [True] and not main.steer
    assert [e["type"] for e in _events(out)][-2:] == ["card_answered", "steered"]
    assert ui.next_message(1)["_stopped"], "kept in the chat, starts nothing"


def test_the_question_in_a_plain_terminal_knows_the_same_words(monkeypatch):
    ui = agent.TerminalUI(color=False)
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    for typed, yes in (("Allow", True), ("ok", True), ("y", True), ("", False), ("allow, but not X", False), ("no", False)):
        monkeypatch.setattr(ui, "_input", lambda q, typed=typed: typed)
        assert ui._yes("Allow this command?") is yes


def test_no_word_means_both():
    assert not typedanswer.YES & typedanswer.NO
