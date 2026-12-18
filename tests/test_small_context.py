"""Working memory and the code map: switches for small-context models, both off by default."""
import json
import time
from pathlib import Path

from mentat import agent, codemap, memory

SRC = '''class Box:
    def open(self):
        return helper(1)


def helper(x):
    return x + 1
'''


def _proj(tmp_path: Path) -> Path:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "box.py").write_text(SRC)
    (tmp_path / "pkg" / "use.py").write_text("from .box import helper\n\nprint(helper(2))\n")
    return tmp_path


def _agent(tmp_path: Path, monkeypatch, wm=False, cm=False) -> agent.Agent:
    for var, on in (("MENTAT_WORKING_MEMORY", wm), ("MENTAT_CODE_MAP", cm)):
        if on:
            monkeypatch.setenv(var, "1")
        else:
            monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(agent, "local_identity", lambda refresh=False: agent.Identity("h", "me", set(), set()))
    return agent.Agent(_proj(tmp_path), "m", agent.TerminalUI(color=False), enable_mcp=False, incognito=True)


def test_switches_default_off(tmp_path, monkeypatch):
    a = _agent(tmp_path, monkeypatch)
    assert not a.working_memory and not a.code_map and a.codemap is None
    assert "find_symbol" not in {t["function"]["name"] for t in a.tools()}
    assert "find_symbol" not in a.messages[0]["content"]


def test_code_map_switch_adds_tool_and_hint(tmp_path, monkeypatch):
    a = _agent(tmp_path, monkeypatch, cm=True)
    assert "find_symbol" in {t["function"]["name"] for t in a.tools()}
    assert "find_symbol" in a.messages[0]["content"]
    out = a.call("find_symbol", {"symbol": "helper"})
    assert "pkg/box.py:6-7 def helper" in out
    assert "pkg/use.py:3:" in out and "pkg/box.py:3:" in out


def test_find_symbol_methods_similar_and_refresh(tmp_path):
    root = _proj(tmp_path)
    cm = codemap.CodeMap(root)
    assert "method open (in Box)" in cm.find("Box.open")
    assert "Similar names" in cm.find("help")
    assert cm.find("a b").startswith("error: [fix-arg]")
    p = root / "pkg" / "box.py"
    p.write_text(SRC + "\n\ndef added():\n    pass\n")
    future = time.time() + 5
    import os
    os.utime(p, (future, future))
    assert "def added" in cm.find("added")


def test_grep_hint(tmp_path):
    cm = codemap.CodeMap(_proj(tmp_path))
    assert "pkg/box.py:6" in cm.grep_hint('grep -n "helper" pkg/box.py')
    assert cm.grep_hint("grep -rn 'no_such_name' .") == ""
    assert cm.grep_hint("ls -la") == ""


def test_distill_facts(tmp_path):
    root = _proj(tmp_path)
    ws = agent.Workspace(root, agent.TerminalUI(color=False))
    wm = memory.WorkingMemory(root)
    f = wm.add("read_file", {"path": "pkg/box.py", "start": 1, "end": 7}, ws.read_file("pkg/box.py", 1, 7))
    assert f == "read pkg/box.py lines 1-7: has Box:1, open:2, helper:6"
    f = wm.add("search", {"pattern": "helper"}, ws.search("helper"))
    assert f.startswith("search 'helper': ") and "pkg/use.py:3" in f
    assert wm.add("run_command", {"command": "pytest -q"}, "...\n3 passed in 0.1s\n") == "ran `pytest -q`: 3 passed in 0.1s"
    wm.add("replace_in_file", {"path": "pkg/box.py"}, "ok: replaced")
    assert next(iter(wm.facts.values())).endswith("(before an edit)")
    assert wm.add("read_file", {"path": "x.py"}, "error: [fix-arg] no such file").startswith("read_file(x.py) failed")
    note = wm.note("make helper add two")
    assert "Goal: make helper add two" in note and "- ran `pytest -q`" in note


def test_rebuild_keeps_prefix_and_starts_tail_at_assistant():
    msgs = [{"role": "system", "content": "S"}, {"role": "user", "content": "task"}]
    for i in range(10):
        msgs += [{"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "read_file"}}]},
                 {"role": "tool", "content": f"out {i}"}]
    out = memory.rebuild(msgs, 1, "NOTE", tail=5)
    assert out[:2] == msgs[:2] and out[2] == {"role": "user", "content": "NOTE"}
    assert out[3]["role"] == "assistant" and out[-1] == msgs[-1] and len(out) == 3 + 4


def test_trim_rebuilds_with_working_memory(tmp_path, monkeypatch):
    a = _agent(tmp_path, monkeypatch, wm=True)
    a.context = 2000
    a.messages.append({"role": "user", "content": "fix helper"})
    a._task_idx = len(a.messages) - 1
    a.wm = memory.WorkingMemory(a.ws.root)
    system = json.dumps(a.messages[0])
    for i in range(12):
        a.messages.append({"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "read_file"}}]})
        a.messages.append({"role": "tool", "content": f"{i}\n" + "x" * 900})
        a.wm.add("run_command", {"command": f"step {i}"}, f"result {i}")
    a.trim()
    assert json.dumps(a.messages[0]) == system and a.messages[1]["content"] == "fix helper"
    assert a.messages[2]["content"].startswith("(Working memory") and "ran `step 0`: result 0" in a.messages[2]["content"]
    assert len(a.messages) < 12


def test_trim_unchanged_without_working_memory(tmp_path, monkeypatch):
    a = _agent(tmp_path, monkeypatch)
    a.context = 2000
    a.messages.append({"role": "user", "content": "fix helper"})
    for i in range(12):
        a.messages.append({"role": "assistant", "content": ""})
        a.messages.append({"role": "tool", "content": f"{i}\n" + "x" * 900})
    n = len(a.messages)
    a.trim()
    assert len(a.messages) == n and "(old output removed to save space)" in a.messages[3]["content"]


def test_cli_flags_set_env(monkeypatch):
    from mentat import cli
    monkeypatch.delenv("MENTAT_WORKING_MEMORY", raising=False)
    monkeypatch.delenv("MENTAT_CODE_MAP", raising=False)
    seen = {}

    def fake_agent(**kw):
        import os
        seen.update(wm=os.environ.get("MENTAT_WORKING_MEMORY"), cm=os.environ.get("MENTAT_CODE_MAP"))
        raise SystemExit(0)

    monkeypatch.setattr(agent, "Agent", lambda *a, **kw: fake_agent(**kw))
    try:
        cli.main(["agent", "--working-memory", "--code-map", "--once", "hi"])
    except SystemExit:
        pass
    assert seen == {"wm": "1", "cm": "1"}
