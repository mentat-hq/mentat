"""A "continue" after a stopped or unfinished run gets the original request, word for word, with what was added (#1265)."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from mentat import agent, orchestrator
from test_agent import FakeUI

FIX = "don't remove `legacy_login`, the mobile app still calls it"


class _UI(FakeUI):
    def info(self, text):
        pass


def _front(model, messages, tools):
    last = str(messages[-1]["content"])
    for asked, reply in (("what is taking so long", "It is reading the tests."), ("is dev merged", "Yes. Shall I delete dev?"),
                         ("why did it stop", "It ran out of steps. Want me to continue?")):
        if last.startswith(asked):
            return {"message": {"role": "assistant", "content": reply}}
    return {"message": {"role": "assistant", "content": "On it.",
                        "tool_calls": [{"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}]}}


def _chat(tmp_path, ends, during=lambda o: None):
    """A conductor whose workers end with `ends`, one after another. (conductor, the briefs and pictures they got)"""
    got = []

    class W:
        def __init__(self, *_a, **_k):
            self.sent = []

        def add_steer(self, item):
            self.sent.append(item)

        def run(self, brief, images=None):
            got.append((brief, images))
            if len(got) == 1:
                during(o)
            return ends[min(len(got), len(ends)) - 1]

    o = orchestrator.Orchestrator(tmp_path, "m", ui=_UI(), worker_factory=W, chat_fn=_front)
    return o, got


STOPPED = "Stopped after 40 steps. Say 'continue' to keep going."
LONG = "Move the login form to the new page. " + "Keep every field name exactly as the API has it. " * 30 + "Last: update the docs."


def test_continue_gets_the_whole_request_and_what_was_added(tmp_path: Path):
    def during(o):
        o.add_steer({"id": 1, "text": FIX, "via": "worker"})
        for q in ("what is taking so long?", "what is taking so long now?"):
            o.messages += [{"role": "user", "content": q}, {"role": "assistant", "content": "It is reading the tests."}]
    o, got = _chat(tmp_path, [STOPPED, STOPPED, "Done: moved it."], during)
    o.run(LONG, images=["aGk="])
    o.run("Continue, please.")
    brief, images = got[1]
    assert LONG in brief and FIX in brief and images == ["aGk="]
    assert "carry on with the latest unfinished request" in brief and "The person now says: Continue, please." in brief and "git diff" in brief
    o.run("continue")   # the second one stopped too
    assert got[2][0].count(f"\n- {FIX}") == 1 and LONG in got[2][0]
    assert o.request is None   # that one finished it
    o.run("continue")
    assert "Original request:\ncontinue" in got[3][0]


def test_a_new_request_takes_the_place_of_the_stopped_one(tmp_path: Path):
    o, got = _chat(tmp_path, [STOPPED])
    o.run(LONG)
    o.run("Fix the footer")
    o.run("continue")
    assert "Original request:\nFix the footer" in got[2][0] and LONG not in got[2][0]


def test_the_open_request_comes_back_with_its_chat(tmp_path: Path):
    main = agent.Agent(tmp_path, "m", _UI(), session_file=tmp_path / "s.json")
    o, _ = _chat(tmp_path, [STOPPED], lambda o: o.add_steer({"id": 1, "text": FIX}))
    o.record = main.chat_record
    main.messages.append({"role": "user", "content": LONG, "mid": "m1"})
    main.save_session()
    o.run(LONG)
    again = agent.Agent(tmp_path, "m", _UI(), session_file=tmp_path / "s.json")
    again.load_session()
    o2, got = _chat(tmp_path, ["Done."])
    o2.record = again.chat_record
    o2.run("continue")
    assert LONG in got[0][0] and FIX in got[0][0]
    o._added({"text": "and the footer"})   # passed on by the conductor: it goes by the chat's message
    main.messages.append({"role": "user", "content": "also the header", "mid": "m2"})
    o._added({"text": "also the header"})
    main.chat_record.cut([{"mid": "m2"}])   # the correction alone
    assert [a["text"] for a in o.request["added"]] == [FIX, "and the footer"] and o.request["text"] == LONG
    main.chat_record.cut([{"mid": "m1"}])   # the person took that message back
    assert o.request is None


def test_a_correction_that_repeats_words_of_the_request_is_kept(tmp_path: Path):
    o, got = _chat(tmp_path, [STOPPED], lambda o: o.add_steer({"id": 1, "text": "use tabs"}))
    o.run("Don't use tabs in the new file.")
    o.run("continue")
    assert "- use tabs" in got[1][0]


def test_go_ahead_to_a_question_of_mentats_own_is_not_about_the_stopped_request(tmp_path: Path):
    o, got = _chat(tmp_path, [STOPPED])
    o.run(LONG)
    o.run("is dev merged?")
    o.run("go ahead")
    assert "Original request:\ngo ahead" in got[1][0]


@pytest.mark.parametrize("end, then", [("Done: merged it.", LONG), (STOPPED, "Original request:\ncontinue")])
def test_that_go_ahead_neither_closes_nor_becomes_the_stopped_request(tmp_path: Path, end, then):
    o, got = _chat(tmp_path, [STOPPED, end])
    o.run(LONG)
    o.run("is dev merged?")
    o.run("go ahead")
    assert o.request["text"] == LONG
    o.run("continue")
    assert then in got[2][0] and (LONG in got[2][0]) == (then == LONG)


def test_a_message_as_the_run_ends_is_passed_on(tmp_path: Path, monkeypatch):
    o, _ = _chat(tmp_path, [STOPPED])
    sent = []
    o.active_worker = SimpleNamespace(add_steer=sent.append)
    o._chat_fn = lambda *_a, **_k: {"message": {"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "steer_worker", "arguments": {"instruction": FIX}}}]}}
    monkeypatch.setattr(o, "_added", lambda _item: setattr(o, "active_worker", None))   # the run ends right here
    o.run(FIX)
    assert sent and sent[0]["text"] == FIX


def test_continue_after_a_talk_about_the_stop(tmp_path: Path):
    o, got = _chat(tmp_path, [STOPPED])
    o.run(LONG)
    o.run("why did it stop?")
    o.run("continue")
    o.run("continue")
    assert LONG in got[1][0] and LONG in got[2][0]


def test_an_answer_to_the_workers_question_does_not_replace_the_request(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(orchestrator.Orchestrator, "_with_ends", lambda self, text: f"{text}\n\nThe work is on branch mentat/x.")
    o, got = _chat(tmp_path, ["Which of the two pages do you mean?", STOPPED])
    o.run(LONG + " Then open a pull request.")
    o.run("the login page")
    assert "Original request:\nthe login page" in got[1][0]
    o.run("continue")
    assert LONG in got[2][0] and "- the login page" in got[2][0] and o.request["asked"] == "pr"


def test_a_retry_gets_the_brief_it_always_got(tmp_path: Path):
    o, got = _chat(tmp_path, ["NOT finished: checks still fail", "Done."], lambda o: o.add_steer({"id": 1, "text": FIX}))
    o.run("Move the form")
    assert got[1][0].startswith("Original request:\nMove the form\n\nPrevious worker left failing checks:") and FIX not in got[1][0]


def test_a_message_after_the_end_does_not_open_the_request_again(tmp_path: Path):
    o, _ = _chat(tmp_path, ["Done: moved it."])
    o.run(LONG)
    assert o.request is None
    o._added({"id": 2, "text": FIX})
    assert o.request is None


def test_a_second_pull_request_is_not_asked_for(tmp_path: Path):
    o, got = _chat(tmp_path, [STOPPED])
    o.run(LONG + " Then open a pull request.")
    assert o.request["asked"] == "pr"
    o.asked = ""   # mentat was closed and started again
    o.run("continue")
    assert o.asked == "pr"
    o._keep(lambda req: {**req, "asked": "", "pr": "https://github.com/a/b/pull/7"})   # what _factual does once it is open
    o.run("continue")
    assert o.asked == "" and "pull/7): push to it, don't open another" in got[2][0]


@pytest.mark.parametrize("known, phase", [(False, "loading"), (True, "reading"), (None, "reading")])
def test_the_conductors_call_to_a_cold_model_says_loading(tmp_path, monkeypatch, known, phase):
    """#1255"""
    import time
    seen = []
    monkeypatch.setattr(orchestrator, "FRONT_BEAT_SECONDS", 0.05)
    monkeypatch.setattr(orchestrator, "COLD_AFTER_SECONDS", 0.4)
    monkeypatch.setattr(orchestrator.llm, "in_memory", lambda model: known)
    o, _ = _chat(tmp_path, [STOPPED])
    o.ui.progress = seen.append
    o._chat_fn = lambda *_a: time.sleep(1.5) or {"message": {"role": "assistant", "content": "ok"}}
    o._front_chat([{"role": "user", "content": "hi"}])
    assert seen[0]["phase"] == "reading" and seen[-1]["phase"] == phase
