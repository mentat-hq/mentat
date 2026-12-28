"""Hands-off doesn't stop for a card nobody answers: skip it, go on, list it at the end (skipped.py)."""
import io
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from mentat import agent, approvals, other_agents, skipped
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
    a = agent.Agent(proj, "m", ui, incognito=True)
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
    hidden = [_call("run_command", command="F=-f; git push $F origin topic")] if approvals.sandbox_ready() else []  # it sees through $F
    text, a, events = run([_call("run_command", command="echo one"), _call("run_command", command=PUSH), *hidden,
                           _call("run_command", command="echo three > c.txt"), _say("All but the push.")])
    assert _git(tmp_path / "remote.git", "rev-parse", "topic") == before
    assert (run.proj / "c.txt").read_text() == "three\n"
    assert run.waits == [15]  # the second push is the same step: no second card
    cards = [e for e in events if e["type"] == "approve_command"]
    assert [e["id"] for e in events if e["type"] == "skipped"] == [cards[0]["id"]] and len(cards) == 1
    assert _tools(a)[1].startswith("NOT RUN: skipped") and "declined" not in _tools(a)[1]
    assert text.startswith("All but the push.") and text.count("\n- ") == 1 and ("also tried: `F=-f; git push $F origin topic`" in text) == bool(hidden) and "Tell me which ones to do." in text
    assert a.messages[-1]["content"] == text  # so the next message can say "do the push"


def test_the_persons_later_yes_runs_it_once(run, tmp_path: Path):
    run([_call("run_command", command=PUSH), _say("Done but for the push.")])
    text, a, _ = run([_call("run_command", command=PUSH), _say("Pushed.")], [{"approved": True}], "yes, push it")
    assert text == "Pushed."
    assert run.waits == [15, 15]  # they wrote: the step may ask again
    assert _git(tmp_path / "remote.git", "rev-parse", "topic") == _git(run.proj, "rev-parse", "HEAD")


def test_a_model_that_keeps_trying_is_stopped(run):
    text, a, _ = run([_call("run_command", command=f"{PUSH} --tags -o x{n}") for n in range(9)])
    assert text.startswith("Stopped: a step that needs your yes") and len(_tools(a)) == 1 + skipped.MOST_AGAIN


def test_every_card_waits_15_seconds(run):
    run([_call("run_command", command=PUSH), _call("write_file", path="../out.txt", content="x\n"),
         _call("read_file", path="~/.ssh/id_rsa"), _say("ok")])
    assert len(run.waits) > 2 and set(run.waits) == {15}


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


def test_the_terminal_goes_on_too(tmp_path: Path, monkeypatch, capsys):
    ui = agent.TerminalUI(color=False)
    ui.hands_off = [tmp_path]
    monkeypatch.setattr(agent.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(skipped.select, "select", lambda r, w, x, t: ([], [], []))
    out = skipped.call(ui, lambda name, args: ui.ask(args["question"]), "ask_user", {"question": "Which one?"})
    assert out == skipped.QUESTION and "Which one?" in skipped.report(ui, "Done.")
    monkeypatch.setattr("builtins.input", lambda *a: "typed")
    assert ui._input("> ", fresh=False) == "typed"  # the chat's own prompt has no limit


def test_without_a_terminal_the_list_names_the_step(tmp_path: Path, monkeypatch):
    ui = agent.TerminalUI(color=False)
    ui.hands_off = [tmp_path]
    monkeypatch.setattr(agent.sys.stdin, "isatty", lambda: False, raising=False)
    out = skipped.call(ui, lambda *a: "NOT RUN: the person declined this command. Nothing happened." if not ui.approve_command(PUSH) else "ran",
                       "run_command", {"command": PUSH})
    assert out == skipped.STEP and f"`{PUSH}`: It " in skipped.report(ui, "Done.")
    quoted = "It printed: NOT RUN: the person declined this command. Nothing happened."  # a file with those words asked nobody
    assert skipped.call(ui, lambda *a: quoted, "read_file", {"path": "log.txt"}) == quoted


def test_a_long_answer_can_be_typed_in_the_terminal(tmp_path: Path, monkeypatch):
    ui = agent.TerminalUI(color=False)
    ui.hands_off = [tmp_path]
    monkeypatch.setattr(agent.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(skipped.select, "select", lambda r, w, x, t: (r, [], []))
    for lines, want in ((["", "SQLite"], "SQLite"), (["SQLite"], "SQLite")):  # Enter first, or the answer at once
        typed = iter(lines)
        monkeypatch.setattr("builtins.input", lambda *a, typed=typed: next(typed))
        assert skipped.call(ui, lambda name, args: ui.ask(args["question"]), "ask_user", {"question": "Which one?"}) == want


def test_a_card_stays_while_the_person_is_there(run, monkeypatch):
    ui = run([_say("hi")])[1].ui
    now = [100.0]
    monkeypatch.setattr(skipped.time, "monotonic", lambda: now[0])
    assert not skipped.over(ui, 86.0, skipped.WAIT_S, "answer") and skipped.over(ui, 84.0, skipped.WAIT_S, "answer")
    skipped.of(ui).keys["push"] = {"again": 0}
    assert skipped.heard(ui, {"type": "here"}) and skipped.of(ui).keys  # a mouse move is no yes to ask again
    now[0] = 114.0
    assert not skipped.over(ui, 84.0, skipped.WAIT_S, "answer") and skipped.over(ui, 84.0, 30, "diagnostics") is False
    now[0] = 116.0
    assert skipped.over(ui, 84.0, skipped.WAIT_S, "answer") and skipped.over(ui, 84.0, 30, "diagnostics")
    ui.hands_off = []       # left while the card waits: it waits for the answer now
    assert not skipped.over(ui, 84.0, skipped.WAIT_S, "answer")


def test_another_ai_agent_is_rejected_at_once(run):
    text, a, events = run([_call("run_command", command="claude -p review"), _call("run_command", command="claude -p 'review it'"),
                           _call("run_command", command="echo hi > d.txt"), _say("Done.")], [], "have claude check this")
    assert run.waits == [] and not [e for e in events if e["type"] == "approve_command"]
    assert _tools(a)[0] == _tools(a)[1] == skipped.AGENT.format(name="claude") and (run.proj / "d.txt").exists()
    told = text if approvals.sandbox_ready() else text.rpartition("\n\n")[0]  # without bubblewrap, one more line says so
    assert told.endswith("- `claude -p review` (also tried: `claude -p 'review it'`)\n\nYou can change this in Settings under Security, or with `mentat config otherAgents NAME=ask` in the terminal.")
    assert "need your yes" not in text


def test_a_model_that_keeps_starting_one_is_stopped(run):
    text, a, _ = run([_call("run_command", command=f"claude -p x{n}") for n in range(9)])
    assert text.startswith("Stopped: another AI agent, which Hands-off doesn't start") and len(_tools(a)) == 1 + skipped.MOST_AGAIN


def test_a_rule_from_edit_mode_does_not_start_one(run):
    a = run([_say("hi")])[1]
    a.ui.chat_rules = [{"kind": "exact", "rule": "claude -p review"}]
    run([_call("run_command", command="claude -p review"), _say("Done.")])
    assert _tools(a)[0] == skipped.AGENT.format(name="claude")


def test_other_modes_still_ask_about_one(run):
    a = run([_say("hi")])[1]
    a.ui.hands_off, a.ui.auto_edit = [], False
    run([_call("run_command", command="claude -p review"), _say("ok")])
    assert run.waits == [None]


@pytest.fixture
def fake_agent(tmp_path: Path, monkeypatch):
    """A program called droid that writes to the home folder, as such an agent does. Never a real one."""
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/droid").write_text("#!/bin/sh\necho ran >> \"$HOME/droid.log\"\necho reviewed\n")
    (tmp_path / "bin/droid").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}:{os.environ['PATH']}")
    (tmp_path / "home").mkdir(exist_ok=True)
    return tmp_path / "home/droid.log"


def test_ask_shows_a_card_for_one(run, fake_agent):
    a = run([_say("hi")])[1]
    a.ui.other_agents = {"droid": "ask"}
    text, _, events = run([_call("run_command", command="droid exec review"), _say("Done.")])
    card = next(e for e in events if e["type"] == "approve_command")
    assert run.waits == [15] and "another AI agent, droid" in card["remember"]["why"]
    assert "need your yes" in text and "droid exec review" in text and not fake_agent.exists()
    run([_call("run_command", command="droid exec review"), _say("Done.")], [{"approved": True}])
    assert "reviewed" in _tools(a)[-1] and fake_agent.exists()


def test_allow_runs_one_and_names_it_at_the_end(run, fake_agent):
    a = run([_say("hi")])[1]
    a.ui.other_agents = {"droid": "allow"}
    text, _, events = run([_call("run_command", command="cat a.txt | droid exec review"), _say("Done.")])
    assert run.waits == [] and "reviewed" in _tools(a)[-1] and fake_agent.exists()
    assert text == "Done.\n\n**Other AI agents I started**\n\n- `cat a.txt | droid exec review`"


def test_allow_covers_only_the_agent(run, fake_agent, tmp_path: Path, monkeypatch):
    a = run([_say("hi")])[1]
    a.ui.other_agents = {"droid": "allow"}
    (run.proj / "x.sh").write_text("echo x")
    for ok in ("droid exec x", "cat a.txt | droid exec x", "droid exec x 2>&1 | tail -3"):
        assert other_agents.allowed(a.ui, ok), ok
    for no in ("droid exec x && git push --force origin topic", "droid exec x && sh x.sh", "droid exec x; make", "droid exec x > ~/.profile",
               "bash -c 'droid exec x'", "./droid exec x", "PATH=. droid exec x", "export PATH=.\ndroid exec x", "droid exec $(cat a.txt)",
               "droid --yes-always -m x", "droid --mcp-config ./m.json", "cat a.txt"):
        assert not other_agents.allowed(a.ui, no), no
    a.ui.other_agents = {"droid": "ask"}
    assert not other_agents.allowed(a.ui, "droid exec x")
    (run.proj / "bin").mkdir()
    (run.proj / "bin/droid").write_text("#!/bin/sh\n")
    (run.proj / "bin/droid").chmod(0o755)
    monkeypatch.setenv("PATH", f"{run.proj / 'bin'}:{os.environ['PATH']}")
    a.ui.other_agents = {"droid": "allow"}
    assert not other_agents.allowed(a.ui, "droid exec x")


def test_an_agent_that_never_asks_gets_no_free_pass(run, fake_agent, tmp_path: Path):
    a = run([_say("hi")])[1]
    a.ui.other_agents = dict.fromkeys(("droid", "kiro-cli", "codex"), "allow")
    for name in ("kiro-cli", "codex"):
        shutil.copy(tmp_path / "bin/droid", tmp_path / "bin" / name)
    for ok in ("kiro-cli chat --no-interactive 'look at a.txt'", "codex exec 'fix the -a option'", "cat -A a.txt | codex exec x", "droid exec 'what --yolo does'"):
        assert other_agents.allowed(a.ui, ok), ok
    for no in ("kiro-cli chat -a x", "kiro-cli chat --no-interactive --trust-tools=* x", "kiro-cli chat --trust-all-tools x", "codex -a never x",
               "cat a.txt | codex -a=never x",
               "kiro-cli chat \"--trust-tools=*\" x", "kiro-cli chat '-a' x", "kiro-cli chat -\\a x", "kiro-cli chat -na x", "kiro-cli chat -[a] x",
               "codex exec -s danger-full-access x", "codex --ask-for-approval never x", "droid --permission-mode bypassPermissions x",
               "codex --sandbox danger-full-access x", "codex --config approval_policy=never x", "droid --yes -m x"):
        assert not other_agents.allowed(a.ui, no), no


def test_a_push_beside_an_allowed_agent_still_asks(run, fake_agent):
    a = run([_say("hi")])[1]
    a.ui.other_agents = {"droid": "allow"}
    run([_call("run_command", command="droid exec x && git push --force origin topic"), _say("ok")])
    assert run.waits == [15] and not fake_agent.exists()


def test_an_unknown_value_rejects(run):
    a = run([_say("hi")])[1]
    for told in ("allow", {"droid": "sometimes"}, {"codex": "allow"}, None):  # the first: how it was saved before Dec 27 2026
        a.ui.other_agents = told
        assert other_agents.choice(a.ui, "droid") == "reject"


def test_each_agent_has_its_own_choice(run, fake_agent):
    a = run([_say("hi")])[1]
    a.ui.other_agents = {"droid": "allow", "codex": "ask"}
    for command, held in (("droid exec x", ("", "allow")), ("codex exec x", ("codex", "ask")), ("droid exec x; codex exec x", ("codex", "ask")),
                          ("codex exec x | claude -p y", ("claude", "reject")), ("bash -c 'droid exec x && npx @google/gemini-cli y'", ("gemini", "reject"))):
        assert other_agents.held(a.ui, command) == held, command
    run([_call("run_command", command="droid exec x; claude -p y"), _say("ok")])  # an allowed one brings no other along
    assert run.waits == [] and "NOT RUN" in _tools(a)[-1] and "(claude)" in _tools(a)[-1] and not fake_agent.exists()


def test_a_password_waits_for_enter(tmp_path: Path, monkeypatch):
    ui = agent.TerminalUI(color=False)
    ui.hands_off = [tmp_path]
    skipped.of(ui).running = True
    monkeypatch.setattr(skipped.select, "select", lambda r, w, x, t: ([], [], []))
    assert skipped.password(ui, "password: ", lambda p: pytest.fail("asked")) is None
    ui.hands_off = []
    assert skipped.password(ui, "password: ", lambda p: "secret") == "secret"


def test_another_delete_is_another_step(run):
    text, _, events = run([_call("run_command", command="gh release delete v1 --yes"),
                           _call("run_command", command="gh release delete v2 --yes"), _say("ok")])
    assert "delete v1" in text and "delete v2" in text and len(run.waits) == 2


def test_a_no_stays_a_no_when_they_have_left(run):
    text, a, _ = run([_call("run_command", command=PUSH), _call("run_command", command=PUSH), _say("ok")], [{"approved": False}])
    assert all("the person declined" in x for x in _tools(a)) and text == "ok"


def test_two_steps_tried_again_once_each_do_not_end_the_run(run):
    v1, v2 = "gh release delete v1 --yes", "gh release delete v2 --yes"
    text, a, _ = run([*(_call("run_command", command=c) for c in (v1, v2, v1, v2)), _say("The rest is done.")])
    assert text.startswith("The rest is done.") and len(run.waits) == 2


def test_the_panel_gets_the_list_once(run):
    text, _, events = run([_call("run_command", command=PUSH), _say("ok")])
    said = "".join(e["text"] for e in events if e["type"] == "say")
    assert text.endswith(said.strip())  # the answer itself is streamed by the model call, which is faked here


def test_a_check_that_needs_a_yes_is_skipped_too(run):
    a = run([_say("hi")])[1]
    from mentat import checks
    assert "skipped, not rejected" in checks.run(a.ws, "ship", PUSH)
    assert [x["text"] for x in skipped.of(a.ui).steps] == [PUSH]


def test_saying_that_a_step_waits_is_no_promise(run):
    """The model says that the push needs a yes: the run ends there, without a push to go on (#1412)."""
    said = "The push was skipped, nobody answered. I'll run it once you say yes."
    text, a, events = run([_call("run_command", command=PUSH), _say(said)])
    assert text.startswith(said) and PUSH in text and not any("continuing" in str(e) for e in events)


def test_a_step_it_can_do_after_a_skip_still_gets_a_nudge(run):
    text, _, events = run([_call("run_command", command=PUSH), _say("The push needs your yes. Now I'll write the test."), _say("Done.")])
    assert text.startswith("Done.") and any("continuing" in str(e) for e in events)


def test_a_question_after_a_skip_gets_no_nudge(run):
    said = "Next I'll open the PR. Do you want me to wait until you have reviewed it?"
    text, _, events = run([_call("run_command", command=PUSH), _say(said)])
    assert text.startswith(said) and not any("continuing" in str(e) for e in events)
