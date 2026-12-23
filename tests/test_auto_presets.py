"""Auto mode presets: Default, Aggressive, and the person's own."""
import io
import json
from pathlib import Path

from mentat import access as access_mod
from mentat import agent


def _ui(tmp_path: Path, preset) -> agent.TerminalUI:
    (tmp_path / "proj").mkdir(exist_ok=True)
    ui = agent.TerminalUI(allow=agent.default_allow(), auto_edit=True, color=False)
    ui.access = access_mod.Access(tmp_path / "proj", home=tmp_path / "home")
    ui.auto_preset = agent.auto_preset(preset)
    return ui


def test_default_runs_nothing_extra(tmp_path: Path):
    ui = _ui(tmp_path, "default")
    assert not agent.preset_runs(ui, "touch notes.txt")
    assert not agent.preset_runs(ui, "npm install left-pad")


def test_aggressive_runs_inside_the_project(tmp_path: Path):
    ui = _ui(tmp_path, "aggressive")
    for cmd in ["touch notes.txt", "npm install left-pad", "mkdir -p build/out && cp a.txt build/out/",
                "python3 scripts/gen.py --out=dist", "git push origin topic", "make 2>&1 | tail -5"]:
        assert agent.preset_runs(ui, cmd), cmd


def test_aggressive_keeps_its_guardrails(tmp_path: Path):
    ui = _ui(tmp_path, "aggressive")
    for cmd in ["rm -rf build", "rm -f x.txt", "git push --force origin topic", "git reset --hard HEAD~1",
                "git rebase -i HEAD~2", "sudo apt install x", "cat .env", "cat ~/.ssh/id_ed25519",
                "cp a.txt /etc/", "touch ~/x", "echo $HOME", "cd .. && ls", "cat list | xargs touch",
                "ssh odin uptime", "bash -c 'touch x'", "git checkout -- a.py"]:
        assert not agent.preset_runs(ui, cmd), cmd


def test_off_outside_auto_mode(tmp_path: Path):
    ui = _ui(tmp_path, "aggressive")
    ui.auto_edit = False
    assert not agent.preset_runs(ui, "touch notes.txt")


def test_own_preset_allow_and_ask(tmp_path: Path):
    ui = _ui(tmp_path, {"name": "web", "base": "default", "allow": ["npm install", "npx prettier"], "ask": []})
    assert ui.auto_preset["label"] == "web" and not ui.auto_preset.get("aggressive")
    assert agent.preset_runs(ui, "npm install left-pad")
    assert agent.preset_runs(ui, "npx prettier --write src && git status")
    assert not agent.preset_runs(ui, "touch x")
    hot = _ui(tmp_path, {"name": "hot", "base": "aggressive", "ask": ["git push", "npm publish"]})
    assert hot.auto_preset.get("aggressive")
    assert agent.preset_runs(hot, "touch x")
    assert not agent.preset_runs(hot, "git push origin topic")
    assert not agent.preset_runs(hot, "npm test && npm publish")


def test_set_mode_carries_the_preset(tmp_path: Path):
    proj = tmp_path / "proj"
    proj.mkdir()
    out = io.StringIO()
    ui = agent.JsonUI(allow=[], out=out)
    a = agent.Agent(proj, "m", ui, enable_mcp=False)
    lines = [json.dumps({"type": "set_mode", "mode": "auto", "preset": "aggressive"}),
             json.dumps({"type": "set_mode", "mode": "edit"}), json.dumps({"type": "quit"})]
    agent.json_repl(a, inp=io.StringIO("\n".join(lines) + "\n"))
    modes = [json.loads(x) for x in out.getvalue().splitlines() if '"mode"' in x]
    modes = [m for m in modes if m.get("type") == "mode"]
    assert modes[0]["preset"]["name"] == "aggressive" and modes[1]["preset"] is None
    assert ui.auto_preset is None and not ui.auto_edit


def test_own_preset_ask_beats_the_safe_allowlist(tmp_path: Path):
    """`ask` means always ask: `ls` is on the safe allowlist, but a preset that asks for it gets a card (seen in
    real VS Code: the panel ran ls without asking)."""
    ui = _ui(tmp_path, {"name": "careful", "base": "default", "ask": ["ls"]})
    assert agent._auto_allowed(ui, "ls")  # safe allowlist alone would run it
    assert agent.preset_asks(ui, "ls") and agent.preset_asks(ui, "ls -la && pwd")
    assert not agent.preset_asks(ui, "pwd")
    ui.auto_edit = False  # outside Auto the preset does nothing
    assert not agent.preset_asks(ui, "ls")


def test_the_ask_list_sees_every_command(tmp_path: Path):
    ui = _ui(tmp_path, {"name": "hot", "base": "aggressive", "ask": ["pytest", "git push", "time", 'npm run "build:x"']})
    for cmd in ["pytest", "pytest > out.txt", "pytest>out.txt", "ls && pytest > out.txt", "ls\npytest", "ls & pytest", "(pytest)",
                "echo $(pytest)", 'echo "a $(pytest -q) b"', "echo `pytest`", "X=1 Y='a b' pytest", "timeout 60 pytest -q", "env X=1 pytest",
                "if true; then pytest; fi", "! pytest", "2>err.txt pytest", "ls 2>&1 | tail && git  push origin x > log",
                "'pytest' -q", "py\\\ntest", "ls # note\npytest", "echo 'a\nb'; pytest",
                "git commit -m fix\\ #12 && git push", "ls \\\n# it's\npytest", "ls | time wc -l", "time -p pytest", "nice -n 5 pytest",
                "timeout -k 5 10 pytest", "env -u A pytest", "ls && npm run 'build:x'", "cat <<EOF\nit's\nEOF\npytest", "ls |\npytest"]:
        assert agent.preset_asks(ui, cmd), cmd
        assert not agent.preset_runs(ui, cmd), cmd
    for cmd in ["ls", "echo pytest", "echo 'x; pytest'", 'echo "a; pytest"', "ls # pytest", "git pushx", "pytest-3 -q", "cat a 2>&1 | grep pytest",
                'git commit -m "$(date +%F) pytest fixes"', "command -v pytest"]:
        assert not agent.preset_asks(ui, cmd), cmd
