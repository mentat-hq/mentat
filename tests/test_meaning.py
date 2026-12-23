"""The one-line meaning and the forced choice (switches MEANS and CHOOSE)."""

from __future__ import annotations

import io
import json
import subprocess
import threading
import time

import pytest

from mentat import agent, checks, meaning, plan
from mentat.orchestrator import ORCHESTRATOR_TOOLS, Orchestrator


class _Worker:
    briefs: list[str] = []

    def __init__(self, root, model, **kwargs):
        pass

    def run(self, brief, images=None):
        _Worker.briefs.append(brief)
        return "done"


class _UI:
    def __init__(self, *answers):
        self.answers, self.asked, self.lines = list(answers), [], []

    def ask(self, question, pick=None):
        self.asked.append(question)
        return self.answers.pop(0) if self.answers else ""

    def info(self, text):
        self.lines.append(text)


@pytest.fixture(autouse=True)
def _off(monkeypatch):
    for n in ("MEANS", "CHOOSE", "INTENT"):
        monkeypatch.delenv(f"MENTAT_{n}", raising=False)
    monkeypatch.setattr(meaning, "_prs", lambda root: {})
    _Worker.briefs.clear()


def _git(root, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=root, check=True, capture_output=True)


def _repo(root, *branches):
    _git(root, "init", "-qb", "main")
    _git(root, "commit", "-q", "--allow-empty", "-m", "a")
    for b in branches:
        _git(root, "checkout", "-qb", b, "main")
        (root / b.replace("/", "-")).write_text(b)
        _git(root, "add", "-A")
        _git(root, "commit", "-qm", b)
    _git(root, "checkout", "-q", "main")


def _orch(root, ui, seen=None, **args):
    def chat(model, messages, tools):
        if seen is not None:
            seen.append((messages[-1]["content"], tools))
        call = {"function": {"name": "dispatch_worker", "arguments": {"notes": "", "title": "Do the work", **args}}}
        return {"message": {"role": "assistant", "content": "On it.", "tool_calls": [call]}}
    return Orchestrator(root, "m", ui=ui, worker_factory=_Worker, chat_fn=chat)


def test_off_changes_nothing(tmp_path):
    ui, seen = _UI(), []
    _orch(tmp_path, ui, seen, means="Merge the roadmap doc").run("merge it")
    assert seen[0][1] is ORCHESTRATOR_TOOLS
    assert "roadmap" not in _Worker.briefs[0] and not ui.lines and not ui.asked


def test_means_is_required_shown_and_in_the_brief(tmp_path, monkeypatch):
    monkeypatch.setenv("MENTAT_MEANS", "1")
    ui, seen = _UI(), []
    _orch(tmp_path, ui, seen, means="Merge the roadmap doc into main").run("do it")
    tool = next(t for t in seen[0][1] if t["function"]["name"] == "dispatch_worker")["function"]
    assert tool["parameters"]["required"][0] == "means"
    assert "Taking this as: Merge the roadmap doc into main" in ui.lines
    assert meaning.MEANS_HEAD + "Merge the roadmap doc into main" in _Worker.briefs[0]
    assert "means" not in ORCHESTRATOR_TOOLS[1]["function"]["parameters"]["properties"]


@pytest.mark.parametrize("text, kept", [
    ("Merge this change", False), ("Push the current branch", False), ("Fix that bug", False), ("", False),
    ("Merge PR 127", True), ("Commit and push the scrollbar fix", True), ("Delete docs/old.md", True)])
def test_a_line_that_names_nothing_is_dropped(monkeypatch, text, kept):
    monkeypatch.setenv("MENTAT_MEANS", "1")
    assert bool(meaning.line(text)) is kept


@pytest.mark.parametrize("text, kind", [
    ("merge this change", "merge"), ("commit and push when done", "push"), ("can you delete that file?", "delete"),
    ("ok format the usb", "format"), ("finish the merge process", "merge"), ("push", "push"),
    ("did you push?", ""), ("don't push yet", ""), ("there is a merge conflict", ""), ("the merge failed, look at why", ""),
    ("check the auto merge and ci", ""), ("push back on that idea", ""), ("delete that comment", ""), ("format the code", ""),
    ("delete the unused import in a.py", ""), ("don't format the usb", ""), ("merge PR 131", ""), ("push fix/zzz", ""),
    ("push " + "word " * 50, "")])
def test_when_a_choice_is_even_considered(text, kind):
    assert meaning.kind_of(text) == kind


def test_two_targets_ask_first_and_the_pick_reaches_the_conductor(tmp_path, monkeypatch):
    monkeypatch.setenv("MENTAT_CHOOSE", "1")
    _repo(tmp_path, "fix/rail-dots", "docs/roadmap")
    ui, seen = _UI("2"), []
    orch = _orch(tmp_path, ui, seen)
    orch.messages.append({"role": "assistant", "content": "Pushed fix/rail-dots. Wrote the plan on docs/roadmap."})
    orch.run("merge this change")
    assert "Something else" in ui.asked[0] and len(seen) == 1
    assert seen[0][0].startswith("merge this change") and "picked: " in seen[0][0]
    assert seen[0][0].split("picked: ")[1] in _Worker.briefs[0]


@pytest.mark.parametrize("answers", [[""], ["3", ""], ["cancel"]])
def test_no_pick_starts_nothing_and_is_remembered(tmp_path, monkeypatch, answers):
    monkeypatch.setenv("MENTAT_CHOOSE", "1")
    _repo(tmp_path, "fix/rail-dots", "docs/roadmap")
    seen: list = []
    orch = _orch(tmp_path, _UI(*answers), seen)
    orch.messages.append({"role": "assistant", "content": "fix/rail-dots and docs/roadmap are ready."})
    reply, running = orch.submit("merge it")
    assert reply.startswith("Nothing started") and not running and not seen and not _Worker.briefs
    assert [m["content"] for m in orch.messages[-2:]] == ["merge it", reply] and "docs/roadmap" in reply


def test_stop_ends_the_question(tmp_path, monkeypatch):
    """Stop while the question waits: nothing starts, and the backend takes the next message."""
    monkeypatch.setenv("MENTAT_CHOOSE", "1")
    _repo(tmp_path, "fix/rail-dots", "docs/roadmap")
    out, seen, asked = io.StringIO(), [], threading.Event()
    ui = agent.JsonUI(out=out)
    emit = ui.emit
    monkeypatch.setattr(ui, "emit", lambda ev: (emit(ev), asked.set() if ev["type"] == "ask" else None)[0])
    a = agent.Agent(tmp_path, "m", ui, enable_mcp=False)
    orch = _orch(tmp_path, ui, seen)
    orch.messages.append({"role": "assistant", "content": "fix/rail-dots and docs/roadmap are ready."})

    def lines():
        yield json.dumps({"type": "task", "text": "merge it"}) + "\n"
        assert asked.wait(5)
        while not ui.waiting:
            time.sleep(0.01)
        yield json.dumps({"type": "cancel"}) + "\n"
        while "Nothing started" not in out.getvalue():
            time.sleep(0.01)
        yield json.dumps({"type": "quit"}) + "\n"
    t = threading.Thread(target=agent.json_repl, args=(a, lines(), orch), daemon=True)
    t.start()
    t.join(10)
    assert not t.is_alive() and not seen and not orch.cancel.is_set()


def test_one_target_never_asks(tmp_path, monkeypatch):
    monkeypatch.setenv("MENTAT_CHOOSE", "1")
    _repo(tmp_path, "fix/rail-dots", "docs/roadmap", "test")
    ask, both = _UI().ask, "fix/rail-dots and docs/roadmap are ready, run the test"
    assert meaning.choose("merge it", "fix/rail-dots is ready", tmp_path, ask) == ("merge it", True)
    assert meaning.choose("merge the docs/roadmap branch", both, tmp_path, ask)[1]
    assert [o[0] for o in meaning.options("push", "push", both, tmp_path)] == ["fix/rail-dots", "docs/roadmap"]
    assert len(meaning.options("push", "push", both + " on `test`", tmp_path)) == 3


def test_a_squash_merged_branch_is_no_target(tmp_path):
    _repo(tmp_path, "docs/roadmap")
    _git(tmp_path, "checkout", "-qb", "fix/rail-dots")
    (tmp_path / "a.txt").write_text("a\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "dots")
    _git(tmp_path, "checkout", "-q", "main")
    assert meaning._branches(tmp_path, "fix/rail-dots") == ["fix/rail-dots"]
    _git(tmp_path, "merge", "-q", "--squash", "fix/rail-dots")
    _git(tmp_path, "commit", "-qm", "squashed")
    assert meaning._branches(tmp_path, "fix/rail-dots") == []


def test_mentats_reading_is_not_the_persons_words():
    brief = Orchestrator.build_worker_brief("do it", means="Fix a.py")
    assert plan.request_of(brief) == "do it" and "Fix a.py" not in checks._extract_user_request(brief)
    brief = Orchestrator.build_worker_brief("do it", history="Person: hi", means="Fix a.py")
    assert plan.request_of(brief) == "do it" and "Fix a.py" not in checks._extract_user_request(brief)


def test_a_pr_and_its_own_branch_are_one_target(tmp_path, monkeypatch):
    _repo(tmp_path, "fix/rail-dots", "docs/roadmap")
    talk, pr = "PR #127 has fix/rail-dots; docs/roadmap is ready", ("PR 127: Fix dots", "fix/rail-dots")
    monkeypatch.setattr(meaning, "_prs", lambda root: {127: ("fix/rail-dots", "Fix dots")})
    assert meaning.options("push", "push", talk, tmp_path) == [pr, ("docs/roadmap", "branch")]
    assert meaning.options("merge", "merge the pr", talk, tmp_path) == [pr]
    monkeypatch.setattr(meaning, "_prs", lambda root: None)  # gh can't say: never count the pair twice
    assert meaning.options("push", "push", talk, tmp_path) == [("PR 127", "")]


def test_uncommitted_work_counts_for_merge(tmp_path):
    _repo(tmp_path, "fix/rail-dots")
    (tmp_path / "roadmap.md").write_text("x\n")
    found = meaning.options("merge", "merge this change", "fix/rail-dots is ready", tmp_path)
    assert found == [("fix/rail-dots", "branch"), ("Uncommitted changes", "roadmap.md")]


def test_drives(tmp_path, monkeypatch):
    monkeypatch.setenv("MENTAT_CHOOSE", "1")
    monkeypatch.setattr(meaning, "_drives", lambda root: [
        ("PNY 28.9G", "/dev/sdb"), ("SanDisk 58G", "/dev/sdc"), ("SanDisk 115G", "/dev/sdd")])
    ui = _UI("1", "2")
    assert meaning.choose("format the pny usb", "", tmp_path, ui.ask) == ("format the pny usb", True) and not ui.asked
    assert "/dev/sdb" in meaning.choose("format the usb", "", tmp_path, ui.ask)[0]
    assert "/dev/sdc" in meaning.choose("format the sandisk usb", "", tmp_path, ui.ask)[0]  # two match: still asks
