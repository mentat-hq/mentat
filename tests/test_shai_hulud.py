"""Shai-Hulud mode: no approvals, but only inside the folders the person picked."""
import io
import json
from pathlib import Path

from mentat import access as access_mod
from mentat import agent


def _ui(tmp_path: Path, zones=("proj", "dl")) -> agent.TerminalUI:
    for d in ("proj", "dl", "other"):
        (tmp_path / d).mkdir(exist_ok=True)
    ui = agent.TerminalUI(allow=agent.default_allow(), color=False)
    ui.access = access_mod.Access(tmp_path / "proj", home=tmp_path / "home")
    ui.worm = [(tmp_path / z).resolve() for z in zones]
    return ui


def test_commands_inside_the_folders_run(tmp_path: Path):
    ui = _ui(tmp_path)
    dl = tmp_path / "dl"
    for cmd in ["rm -rf build", f"rm -rf {dl}/old", f"mv notes.txt {dl}/", "git push origin topic",
                "npm install", f"ls {dl}/*.zip | wc -l", "python3 scripts/build.py --out=dist",
                "find . -name '*.o' -delete", "curl -o x.tgz https://example.com/x.tgz", "make 2>&1 | tail -5"]:
        assert agent.worm_command_ok(ui, cmd), cmd


def test_anything_reaching_outside_still_asks(tmp_path: Path):
    ui = _ui(tmp_path)
    other = tmp_path / "other"
    for cmd in ["rm -rf ~", "rm -rf /", "rm -rf ..", f"rm -rf {other}", "rm -rf $HOME", "rm -rf `echo ~`",
                "cd .. && rm -rf proj", "cat list | xargs rm -rf", "bash -c 'rm -rf ~'", "python3 -c 'import os'",
                "sudo rm -rf build", "scp x odin:/tmp/", "rsync -a --delete . odin:backup", f"ls {tmp_path}/*",
                "rm -rf ~/.ssh", "echo hi > ~/.bashrc", "cat <<EOF > x\nhi\nEOF", "env X=1 rm -rf ~"]:
        assert not agent.worm_command_ok(ui, cmd), cmd


def test_off_when_no_folders(tmp_path: Path):
    ui = _ui(tmp_path, zones=())
    assert not agent.worm_command_ok(ui, "ls")
    assert not agent.in_worm(ui, "src/x.py")


def test_edits_and_reads_inside_only(tmp_path: Path):
    ui = _ui(tmp_path)
    assert agent.in_worm(ui, "src/x.py")
    assert agent.in_worm(ui, str(tmp_path / "dl" / "a.txt"))
    assert not agent.in_worm(ui, str(tmp_path / "other" / "a.txt"))
    assert ui.approve_access(str(tmp_path / "dl" / "a"), "outside", ["once", "always"]) == "once"


def test_home_and_system_folders_refused(tmp_path: Path):
    home = tmp_path / "home"
    (home / "Downloads").mkdir(parents=True)
    assert access_mod.worm_folder_refusal(home, home=home)
    assert access_mod.worm_folder_refusal(tmp_path, home=home)  # contains home
    assert access_mod.worm_folder_refusal("/", home=home)
    assert access_mod.worm_folder_refusal("/usr", home=home)
    assert access_mod.worm_folder_refusal(tmp_path / "missing", home=home)
    assert access_mod.worm_folder_refusal(home / "Downloads", home=home) == ""


def test_set_mode_message(tmp_path: Path, monkeypatch):
    proj = tmp_path / "proj"
    proj.mkdir()
    out = io.StringIO()
    ui = agent.JsonUI(allow=[], out=out)
    a = agent.Agent(proj, "m", ui, enable_mcp=False)
    lines = [json.dumps({"type": "set_mode", "mode": "shai-hulud", "folders": [str(proj), "/", str(Path.home())]}),
             json.dumps({"type": "quit"})]
    agent.json_repl(a, inp=io.StringIO("\n".join(lines) + "\n"))
    assert ui.worm == [proj.resolve()] and ui.auto_edit
    evs = [json.loads(x) for x in out.getvalue().splitlines() if x.strip()]
    mode = [e for e in evs if e.get("type") == "mode"][-1]
    assert mode["mode"] == "shai-hulud" and mode["folders"] == [str(proj.resolve())]
    assert any(e.get("type") == "error" and "home folder" in e["text"] for e in evs)


def test_mode_note_and_system_prompt(tmp_path: Path):
    """The notice is a mode line for the person; the model learns the folders from its system prompt."""
    proj = tmp_path / "proj"
    proj.mkdir()
    out = io.StringIO()
    ui = agent.JsonUI(allow=[], out=out)
    a = agent.Agent(proj, "m", ui, enable_mcp=False)
    lines = [json.dumps({"type": "set_mode", "mode": "shai-hulud", "folders": [str(proj)]}), json.dumps({"type": "quit"})]
    agent.json_repl(a, inp=io.StringIO("\n".join(lines) + "\n"))
    evs = [json.loads(x) for x in out.getvalue().splitlines() if x.strip()]
    notes = [e for e in evs if e.get("type") == "mode_note"]
    assert notes and notes[-1]["mode"] == "shai-hulud" and notes[-1]["text"] == "Shai-Hulud loose in 1 folder"
    assert notes[-1]["folders"] == [str(proj.resolve())]  # shown on hover
    assert not any(e.get("type") == "info" and "Shai-Hulud" in e.get("text", "") for e in evs)
    assert "SHAI-HULUD MODE" in a.messages[0]["content"] and str(proj.resolve()) in a.messages[0]["content"]
    out.truncate(0), out.seek(0)
    agent.json_repl(a, inp=io.StringIO(json.dumps({"type": "set_mode", "mode": "edit"}) + "\n" + json.dumps({"type": "quit"}) + "\n"))
    evs = [json.loads(x) for x in out.getvalue().splitlines() if x.strip()]
    assert any(e.get("type") == "mode_note" and "back under the sand" in e["text"] for e in evs)
    assert "SHAI-HULUD MODE" not in a.messages[0]["content"]
