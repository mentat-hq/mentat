"""The code map, a switch for small-context models that is off by default, and the plain trim."""
import time
from pathlib import Path

from mentat import agent, codemap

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


def _agent(tmp_path: Path, monkeypatch, cm=False) -> agent.Agent:
    if cm:
        monkeypatch.setenv("MENTAT_CODE_MAP", "1")
    else:
        monkeypatch.delenv("MENTAT_CODE_MAP", raising=False)
    monkeypatch.setattr(agent, "local_identity", lambda refresh=False: agent.Identity("h", "me", set(), set()))
    return agent.Agent(_proj(tmp_path), "m", agent.TerminalUI(color=False), enable_mcp=False, incognito=True)


def test_switches_default_off(tmp_path, monkeypatch):
    a = _agent(tmp_path, monkeypatch)
    assert not a.code_map and a.codemap is None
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


def test_trim_masks_old_output_and_keeps_every_message(tmp_path, monkeypatch):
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
    import os
    from mentat import cli
    monkeypatch.delenv("MENTAT_CODE_MAP", raising=False)  # restored after the test
    monkeypatch.setattr(agent, "Agent", lambda *a, **kw: (_ for _ in ()).throw(SystemExit(0)))
    try:
        cli.main(["agent", "--code-map", "--once", "hi"])
    except SystemExit:
        pass
    assert os.environ.get("MENTAT_CODE_MAP") == "1"
