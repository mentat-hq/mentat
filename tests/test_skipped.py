"""Hands-off doesn't stop for a card nobody answers: skip it, go on, list it at the end (skipped.py)."""
import io
import json
import subprocess
from pathlib import Path

import pytest

from mentat import agent, skipped
from mentat.access import Access


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


def _call(name: str, **args) -> dict:
    return {"role": "assistant", "content": args.pop("said", ""), "tool_calls": [{"function": {"name": name, "arguments": args}}]}


def _say(text: str) -> dict:
    return {"role": "assistant", "content": text}


@pytest.fixture
def run(tmp_path: Path, monkeypatch):
    """run(replies, answers) -> (the answer, the agent, its events). An answer of None: nobody is there."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    proj = tmp_path / "proj"
    proj.mkdir()
    _git(tmp_path, "init", "-q", "--bare", "remote.git")
    _git(proj, "init", "-q", "-b", "topic")
    (proj / "a.txt").write_text("one\n")
    _git(proj, "add", ".")
    _git(proj, "commit", "-qm", "one")
    _git(proj, "remote", "add", "origin", str(tmp_path / "remote.git"))
    _git(proj, "push", "-q", "origin", "topic")
    _git(proj, "commit", "-q", "--amend", "-m", "other")
    out = io.StringIO()
    ui = agent.JsonUI(out=out)
    a = agent.Agent(proj, "m", ui, enable_mcp=False, incognito=True)
    ui.access = Access(proj, home=tmp_path / "home")
    a.auto_checks = False
    a.ws.use_worktree = False
    ui.auto_edit, ui.hands_off = True, [proj.resolve()]
    waits: list = []

    def go(replies: list, answers: list = [], task: str = "do it"):  # noqa: B006
        left, given = iter(replies), iter(answers)

        def wait(req_id, kind, what="", limit=None):
            waits.append(limit)
            return next(given, None) or {}

        ui._wait = wait
        a.chat = lambda: next(left)
        text = a.run(task)
        return text, a, [json.loads(x) for x in out.getvalue().splitlines()]

    go.waits, go.proj = waits, proj
    return go


PUSH = "git push --force origin topic"


def _tools(a) -> list[str]:
    return [m["content"] for m in a.messages if m["role"] == "tool"]


def test_the_run_goes_on_without_the_step_and_lists_it_once(run, tmp_path: Path):
    before = _git(tmp_path / "remote.git", "rev-parse", "topic")
    text, a, events = run([_call("run_command", command="echo one"), _call("run_command", command=PUSH),
                           _call("run_command", command="F=-f; git push $F origin topic"),
                           _call("run_command", command="echo three > c.txt"), _say("All but the push.")])
    assert _git(tmp_path / "remote.git", "rev-parse", "topic") == before
    assert (run.proj / "c.txt").read_text() == "three\n"
    assert run.waits == [skipped.FIRST_S]  # the second push is the same step: no second card
    cards = [e for e in events if e["type"] == "approve_command"]
    assert [e["id"] for e in events if e["type"] == "skipped"] == [cards[0]["id"]] and len(cards) == 1
    assert _tools(a)[1].startswith("NOT RUN: skipped") and "declined" not in _tools(a)[1]
    assert text.startswith("All but the push.") and text.count("\n- ") == 1 and "also tried: `F=-f; git push $F origin topic`" in text and "Tell me which ones to do." in text
    assert a.messages[-1]["content"] == text  # so the next message can say "do the push"


def test_the_persons_later_yes_runs_it_once(run, tmp_path: Path):
    run([_call("run_command", command=PUSH), _say("Done but for the push.")])
    text, a, _ = run([_call("run_command", command=PUSH), _say("Pushed.")], [{"approved": True}], "yes, push it")
    assert text == "Pushed."
    assert run.waits == [skipped.FIRST_S, skipped.FIRST_S]  # they wrote: a card waits the long time again
    assert _git(tmp_path / "remote.git", "rev-parse", "topic") == _git(run.proj, "rev-parse", "HEAD")


def test_a_model_that_keeps_trying_is_stopped(run):
    text, a, _ = run([_call("run_command", command=f"{PUSH} --tags -o x{n}") for n in range(9)])
    assert text.startswith("Stopped: a step that needs your yes") and len(_tools(a)) == 1 + skipped.MOST_AGAIN


def test_an_edit_outside_the_folders_is_skipped(run, tmp_path: Path):
    text, a, _ = run([_call("write_file", path=str(tmp_path / "out.txt"), content="x\n"), _say("ok")])
    assert not (tmp_path / "out.txt").exists()
    assert _tools(a)[0] == skipped.STEP and "out.txt" in text


def test_a_no_is_a_no(run):
    text, a, events = run([_call("run_command", command=PUSH), _say("ok")], [{"approved": False}])
    assert "the person declined" in _tools(a)[0] and text == "ok"
    assert not [e for e in events if e["type"] == "skipped"]


def test_a_question_goes_on_with_the_best_guess(run):
    text, a, _ = run([_call("ask_user", question="Which database?"),
                      _call("run_command", command="echo hi", said="Guess: SQLite, the project has it already."), _say("Built.")])
    assert _tools(a)[0] == skipped.QUESTION
    assert "**Questions I had**\n\n- Which database? I went with: SQLite, the project has it already." in text


def test_other_modes_wait_for_good(run):
    a = run([_say("hi")])[1]
    a.ui.hands_off, a.ui.auto_edit = [], False
    run([_call("ask_user", question="Which one?"), _say("ok")])
    assert run.waits == [None]


def test_stop_while_a_card_waits_skips_nothing(run):
    a = run([_say("hi")])[1]
    a.ui._agent = a
    a.cancel.set()
    assert not a.ui.approve_command(PUSH)
    assert not skipped.of(a.ui).steps


def test_a_no_stays_a_no_when_they_have_left(run):
    text, a, _ = run([_call("run_command", command=PUSH), _call("run_command", command=PUSH), _say("ok")], [{"approved": False}])
    assert all("the person declined" in x for x in _tools(a)) and text == "ok"
