"""Experimental harness switches (src/mentat/switches.py): each off by default, each does what it says when on."""
import subprocess
from pathlib import Path

import pytest

from mentat import agent, switches
from mentat.orchestrator import Orchestrator
from test_agent import FakeUI


def _call(name: str, **args) -> dict:
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": name, "arguments": args}}]}


def _run(a: agent.Agent, replies: list[dict], task: str = "do it") -> tuple[str, list[list[dict]]]:
    seen: list[list[dict]] = []
    it = iter(replies)

    def chat():
        seen.append(list(a.messages))
        return next(it)

    a.chat = chat  # type: ignore[method-assign]
    return a.run(task), seen


def _tool_results(a: agent.Agent) -> list[str]:
    return [m["content"] for m in a.messages if m.get("role") == "tool"]


def _git(root: Path) -> None:
    for c in (["init", "-q"], ["config", "user.email", "t@local"], ["config", "user.name", "t"]):
        subprocess.run(["git", *c], cwd=root, check=True)


def test_all_off_by_default(monkeypatch):
    for n in switches.NAMES:
        monkeypatch.delenv(f"MENTAT_{n}", raising=False)
        assert not switches.on(n)
    assert Orchestrator.build_worker_brief("fix it") == "fix it"


def test_intent_brief_does_not_change_what_the_plan_must_cover(monkeypatch):
    from mentat import plan
    asked = "Fix the rail: 1) make the dots amber 2) keep the tooltip"
    monkeypatch.delenv("MENTAT_INTENT", raising=False)
    plain = Orchestrator.build_worker_brief(asked, asked, "earlier turn")
    monkeypatch.setenv("MENTAT_INTENT", "1")
    for brief in (Orchestrator.build_worker_brief(asked, asked), Orchestrator.build_worker_brief(asked, asked, "earlier turn")):
        assert brief.count(asked) == 1 and "Orchestrator notes" not in brief
        assert plan.request_of(brief) == plan.request_of(plain) == asked


def test_poka_yoke_refuses_an_edit_that_breaks_syntax(tmp_path, monkeypatch):
    monkeypatch.setenv("MENTAT_POKA_YOKE", "1")
    (tmp_path / "m.py").write_text("def f():\n    return 1\n")
    (tmp_path / "bad.py").write_text("def g(:\n")
    ws = agent.Workspace(tmp_path, FakeUI())
    ws.ui.auto_edit = True
    ws.ensure_branch = lambda: (True, "")  # type: ignore[method-assign]
    res = ws.replace_in_file("m.py", "    return 1", "  return 1\n    x")
    assert res.startswith("NOT WRITTEN: this edit would break m.py") and "return 1" in (tmp_path / "m.py").read_text()
    assert ws.replace_in_file("bad.py", "def g(:", "def g(").startswith("updated")  # repairs aren't blocked
    assert switches.breaks_syntax(tmp_path / "n.json", None, "{", ws._syntax_note).startswith("NOT WRITTEN")


def test_poka_yoke_suggests_the_real_path(tmp_path):
    _git(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "rail.css").write_text("a{}")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    hint = switches.missing_path_hint(tmp_path, "cat: rail.css: No such file or directory")
    assert "src/rail.css" in hint


def test_trails_reach_the_next_attempt_at_the_same_task(tmp_path):
    _git(tmp_path)
    t = switches.Trails(tmp_path, "make the dots rail amber in rail.css")
    t.observe("search", {"pattern": "turn-dot", "path": "src"}, "(no matches)")
    t.observe("replace_in_file", {"path": "rail.css"}, "error: old text not found")
    again = switches.Trails(tmp_path, "Original request:\nmake the dots rail amber in rail.css")
    text = again.for_task()
    assert "turn-dot" in text and "rail.css failed" in text
    assert switches.Trails(tmp_path, "write a haiku about ssh hosts").for_task() == ""
    assert not (tmp_path / "mentat-trails.jsonl").exists()  # kept in .git, not the work tree


def test_intent_brief(monkeypatch):
    monkeypatch.setenv("MENTAT_INTENT", "1")
    b = Orchestrator.build_worker_brief("make the dots amber")
    assert b.startswith("Goal (the person's words):\nmake the dots amber") and "Limits:" in b


def test_fire_counts_reach_the_trace(tmp_path, monkeypatch):
    for n in ("POKA_YOKE", "INTENT"):
        monkeypatch.setenv(f"MENTAT_{n}", "1")
    monkeypatch.setenv("MENTAT_EDIT_CHECK", "0")
    _git(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "calc.py").write_text("def add(a, b):\n    return a - b\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    a = agent.Agent(tmp_path, "m", FakeUI(), enable_mcp=False)
    a.ui.auto_edit = True
    a.role_note = agent.WORKER_ROLE
    a.ws.ensure_branch = lambda: (True, "")  # type: ignore[method-assign]
    edit = {"path": "src/calc.py", "old": "    return a - b"}
    _run(a, [
        _call("replace_in_file", **edit, new="  return (a"),               # poka yoke: broken syntax
        _call("run_command", command="cat calc.py"),                       # poka yoke: wrong path
        _call("replace_in_file", **edit, new="    return a + b"),
        *[{"role": "assistant", "content": "done"}] * 3], task=switches.intent_brief("fetch the file"))
    rec = a.trace.finish("done")
    want = {"poka_yoke", "poka_yoke_path", "intent", "slim_tools"}
    assert {k: v for k, v in rec["guards"].items() if k in want} == dict.fromkeys(want, 1)
    assert rec["switches"]["SLIM_TOOLS"] is True


@pytest.mark.parametrize("worker,env,slim", [(False, "", False), (True, "", True), (True, "0", False)])
def test_no_fire_counts_with_the_switches_off(tmp_path, monkeypatch, worker, env, slim):
    for n in switches.NAMES:
        monkeypatch.delenv(f"MENTAT_{n}", raising=False)
    monkeypatch.setenv("MENTAT_SLIM_TOOLS", env)
    a = agent.Agent(tmp_path, "m", FakeUI(), enable_mcp=False)
    a.role_note = agent.WORKER_ROLE if worker else ""
    _run(a, [_call("run_command", command="cat nope.py"), {"role": "assistant", "content": "done"}],
         task=switches.intent_brief("say hi"))
    rec = a.trace.finish("done")
    assert rec["switches"]["SLIM_TOOLS"] is slim
    assert set(rec["guards"]) & ({n for n, _, _ in switches.FIRED} | {"intent", "slim_tools", "poka_yoke_path"}) \
        == ({"slim_tools"} if slim else set())


def test_fired_is_silent_for_ordinary_results():
    assert switches.fired("write_file", "NOT WRITTEN: this edit would break a.py: line 1") == "poka_yoke"
    assert switches.fired("read_file", "NOT WRITTEN: test first. quoted in a file") == ""
    assert switches.fired("submit_plan", "NOT ACCEPTED: the plan leaves out what the person asked for:") == ""
    assert switches.fired("run_command", "exit code 0") == ""


@pytest.mark.parametrize("name", switches.NAMES)
def test_every_switch_is_documented(name):
    doc = (Path(__file__).resolve().parent.parent / "docs" / "self-hosting-benchmark.md").read_text()
    assert f"`{name}`" in doc


def test_slim_tools_keeps_core_coding_tools_and_loads_ssh_or_gpu_only_when_named(tmp_path, monkeypatch):
    # Default ON after slim-solo-1 confirmation; no env var needed.
    monkeypatch.setattr(agent.gpuqueue, "available", lambda: True)
    cfg = tmp_path / "ssh_config"
    cfg.write_text("Host box1\n  HostName 10.0.0.2\n")
    a = agent.Agent(tmp_path, "m", FakeUI(), enable_mcp=False)
    a.ssh = agent.ssh_mod.SSHManager(config_path=cfg)
    a.role_note = agent.WORKER_ROLE
    a.messages.append({"role": "user", "content": "fix a bug in calc.py"})
    a._task_idx = len(a.messages) - 1
    names = {t["function"]["name"] for t in a.tools()}
    assert {"read_file", "replace_in_file", "run_command", "checklist"}.issubset(names)
    assert not (names & {"ask_specialist", "open_preview", "note", "save_item", "read_saved", "gpu_status", "remote_exec"})
    a.messages[a._task_idx]["content"] = "check gpu_status and ollama VRAM on box1"
    names2 = {t["function"]["name"] for t in a.tools()}
    assert {"gpu_status", "remote_exec", "remote_write"}.issubset(names2)
    # Opt-out via MENTAT_SLIM_TOOLS=0 restores the full toolset for workers.
    monkeypatch.setenv("MENTAT_SLIM_TOOLS", "0")
    assert "ask_specialist" in {t["function"]["name"] for t in a.tools()}
    monkeypatch.delenv("MENTAT_SLIM_TOOLS", raising=False)
    # Direct chat (no role_note) keeps the full toolset.
    a.role_note = ""
    assert "ask_specialist" in {t["function"]["name"] for t in a.tools()}
