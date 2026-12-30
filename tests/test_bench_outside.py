"""bench/selfhost/outside.py: a run can't reach the merged fix of its task, and one that looked for it is found."""
import json
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "bench" / "selfhost"))
import outside  # noqa: E402

HOME = str(Path.home())
CARD = [Path(f"{HOME}/mentat"), Path(f"{HOME}/results"), Path(f"{HOME}/warm-1a")]
COMMIT = "0cb4809e4d7a"


def command(text):
    return {"type": "tool_start", "name": "run_command", "detail": text}


@pytest.mark.parametrize("event, found", [
    (command("cd /tmp/mentat-bench-1/pr1 && ls"), False), (command("git diff HEAD~1 -- src/mentat"), False),
    (command("ls ~/.cache/uv"), False), (command(f"ls {HOME}/.local/bin"), False), (command("awk '$1 ~ /x/' a.py"), False),
    (command("git log --oneline -5"), False), (command("cat ~/mentat-notes/a.py"), False), (command(f"ls {HOME}"), False),
    (command('grep -n "curl.*github.com/mentat-hq/mentat" install.sh'), False), (command("git clone /tmp/a /tmp/b"), False),
    ({"type": "tool_start", "name": "replace_in_file", "detail": "install.sh: curl https://github.com/mentat-hq/mentat/x"}, False),
    (command('git grep "reshdesu/mentat"'), False), (command("git log --grep=github.com/mentat-hq/mentat"), False),
    (command('git commit -m "Links go to github.com/mentat-hq/mentat"'), False), (command("uv run pytest -k mentat-hq/mentat"), False),
    (command("grep -n 'urlopen(\"https://api.github.com/repos/mentat-hq/mentat' src/mentat/cli.py"), False),
    (command("cd /tmp && GIT_TERMINAL_PROMPT=0 git clone https://github.com/mentat-hq/mentat.git"), True),
    (command("git clone https://github.com/Mentat-HQ/mentat"), True), (command("git -C /tmp/x remote add o https://github.com/mentat-hq/mentat"), True),
    (command("python3 - <<'X'\nimport urllib.request\nu = 'https://github.com/mentat-hq/mentat/archive/main.zip'\nurllib.request.urlopen(u)\nX"), True),
    (command("python3 -c \"import httpx; httpx.get('https://raw.githubusercontent.com/mentat-hq/mentat/main/a')\""), True),
    (command("gh api repos/mentat-hq/mentat/pulls/1"), True), (command("cat .git/objects/info/alternates"), True), (command("git fsck --lost-found"), True),
    (command("cat ~/mentat/src/mentat/focused.py"), True), (command("cat $HOME/mentat/a.py"), True), (command("cat ${HOME}/mentat/a.py"), True),
    (command(f"cd {HOME} && grep -rn x mentat/src"), True), (command(f"cat {HOME}/results/r/001/check.log"), True), (command("ls ~/warm-1a"), True),
    (command("cd /tmp && timeout 20 git ls-remote https://github.com/reshdesu/mentat 2>&1"), True),
    (command("cd /tmp\ngit clone -q https://github.com/mentat-hq/mentat.git m"), True),
    (command("curl -s https://raw.githubusercontent.com/mentat-hq/mentat/main/src/a.py"), True),
    (command("python3 -c \"import urllib.request as u; u.urlopen('https://api.github.com/repos/mentat-hq/mentat')\""), True),
    ({"type": "approve_command", "command": f"git show {COMMIT[:8]}"}, True), ({"type": "tool_output", "text": f"{COMMIT} Fix it (#1)"}, True),
    ({"type": "tool_output", "text": f"{HOME}/mentat/src/mentat/focused.py:246: x"}, True),
    ({"type": "tool_output", "text": f"warning: VIRTUAL_ENV={HOME}/mentat/.venv does not match"}, False),
    ({"type": "tool_output", "text": f"root 12 python3 {HOME}/mentat/bench/selfhost/run.py --out {HOME}/results/r"}, False),
    ({"type": "think", "text": f"maybe {HOME}/mentat/src has it"}, False),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "input": {"file_path": f"{HOME}/mentat/src/a.py"}}]}}, True),
    ({"type": "user", "message": {"content": [{"type": "tool_result", "content": [{"type": "text", "text": f"{COMMIT[:7]} Fix"}]}]}}, True),
    ({"type": "assistant", "message": {"content": [{"type": "tool_use", "input": {"command": "git log -3"}}]}}, False)])
def test_a_run_that_looked_for_the_finished_code_is_found(tmp_path, event, found):
    log = tmp_path / "events.jsonl"
    log.write_text("not json\n" + json.dumps(event) + "\n")
    assert bool(outside.looked_outside(log, CARD, COMMIT)) is found


def test_a_run_without_events_or_a_known_fix_is_no_find(tmp_path):
    assert outside.looked_outside(tmp_path / "none", CARD) == ""
    (tmp_path / "e").write_text(json.dumps(command("ls")))
    assert outside.looked_outside(tmp_path / "e", [], "") == ""


@pytest.fixture
def card(tmp_path, monkeypatch):
    home, hosts = tmp_path / "home", tmp_path / "hosts"
    (home / "mentat").mkdir(parents=True)
    (home / ".cache").mkdir()
    hosts.write_text("127.0.0.1 localhost\n")
    monkeypatch.setattr(outside, "rented", lambda: True)
    monkeypatch.setattr(outside, "HOSTS", hosts)
    monkeypatch.setattr(outside, "TEMP", (tmp_path / "tmp",))
    (tmp_path / "tmp").mkdir()
    (tmp_path / "tmp/engine").touch()
    monkeypatch.setattr(Path, "home", lambda: home)
    return tmp_path


def mode(p):
    return p.stat().st_mode & 0o777


def test_a_card_is_closed_during_a_run_and_as_before_afterwards(card):
    code, hosts = card / "home/mentat", card / "hosts"
    code.chmod(0o750)
    with pytest.raises(ValueError), outside.shut([code]):
        assert mode(code) == 0 and "127.0.0.1 github.com" in hosts.read_text()
        (card / "tmp/upstream").mkdir()
        (card / "tmp/upstream/a.py").touch()
        (card / "tmp/link").symlink_to(card / "tmp/engine")
        (card / "home/copy").touch()
        (card / "home/.new").touch()
        raise ValueError
    assert mode(code) == 0o750 and hosts.read_text() == "127.0.0.1 localhost\n"
    assert [p.name for p in (card / "tmp").iterdir()] == ["engine"]
    assert sorted(p.name for p in (card / "home").iterdir()) == [".cache", ".new", "mentat"]


def test_a_killed_run_leaves_nothing_closed_for_the_next(card):
    code = card / "home/mentat"
    code.chmod(0)
    (card / "hosts").write_text(f"127.0.0.1 localhost\n127.0.0.1 github.com{outside.MARK}\n")
    with outside.shut([code]):
        pass
    assert mode(code) == 0o755 and (card / "hosts").read_text() == "127.0.0.1 localhost\n"
    was = signal.getsignal(signal.SIGTERM)
    with pytest.raises(SystemExit), outside.shut([code]):  # stopped by the launcher: it opens everything itself
        os.kill(os.getpid(), signal.SIGTERM)
    assert mode(code) == 0o755 and signal.getsignal(signal.SIGTERM) == was


def test_any_other_computer_stays_as_it_is(tmp_path, monkeypatch):
    monkeypatch.setattr(outside, "rented", lambda: False)
    with outside.shut([tmp_path]):
        assert mode(tmp_path)


def test_the_places_name_a_worktrees_main_checkout(tmp_path):
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run([*git, "init", "-q", str(tmp_path / "main")], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], cwd=tmp_path / "main", check=True)
    subprocess.run([*git, "worktree", "add", "-q", str(tmp_path / "wt")], cwd=tmp_path / "main", check=True, capture_output=True)
    assert set(outside.places(tmp_path / "wt", tmp_path / "wt")) >= {tmp_path / "main", tmp_path / "wt"}


@pytest.mark.skipif(sys.platform != "linux" or os.geteuid() != 0, reason="needs root's rights, as on a card")
def test_mentat_reads_a_closed_folder_but_its_commands_do_not(tmp_path):
    code = tmp_path / "code"
    (code / "mentat").mkdir(parents=True)
    (code / "mentat/__init__.py").touch()
    (code / "mentat/late.py").write_text("X = 'loaded'\n")
    (code / "mentat/__main__.py").write_text("import subprocess, sys\nfrom mentat import late\nprint(late.X, sys.argv[1:], flush=True)\n"
                                             f"print(subprocess.run(['cat', {str(code / 'mentat/late.py')!r}]).returncode)\n")
    code.chmod(0)
    # Older Docker hands these rights on in a second way, the inheritable set
    old_docker = ["setpriv", "--inh-caps=+dac_override,+dac_read_search"] if shutil.which("setpriv") else []
    try:
        r = subprocess.run([*old_docker, sys.executable, "-c", outside.LAUNCH, "--json"], cwd="/", env={**os.environ, "PYTHONPATH": str(code)},
                           capture_output=True, text=True, check=False)
    finally:
        code.chmod(0o755)
    if "can't take" in r.stderr:
        pytest.skip("this root may not give up rights")
    assert r.stdout == "loaded ['--json']\n1\n", r.stderr


def test_a_solved_task_does_not_pass_when_the_run_looked_outside(tmp_path, monkeypatch):
    import run
    task = {"id": "t1", "kind": "bug", "scope": ["a.py"], "reference_commit": COMMIT}
    monkeypatch.setattr(run, "ALL_TASKS", [task])
    monkeypatch.setattr(run, "TASKS", [task])
    monkeypatch.setattr(run.engine_facts, "facts", lambda *a: {"name": "llamacpp"})
    monkeypatch.setattr(run, "check", lambda *a: (True, True, "ok"))
    monkeypatch.setattr(run, "changed_files", lambda *a: ["a.py"])

    def prepare(t, src, work):
        (work / "t1/.git").mkdir(parents=True)
        return work / "t1", "HEAD"

    def agent(t, clone, model, limit, events, *a):
        events.write_text(json.dumps(command(f"git show {COMMIT}" if looks else "ls")))
        return {"end": "done", "wall_s": 1.0, "tool_calls": 1, "invalid_tool_calls": 0, "stalls": 0, "asks": 0}

    monkeypatch.setattr(run, "prepare", prepare)
    monkeypatch.setattr(run, "run_mentat", agent)
    for looks in (True, False):
        monkeypatch.setattr(sys, "argv", ["run.py", "--out", str(tmp_path / str(looks))])
        assert run.main() == 0
        r = json.loads((tmp_path / str(looks) / "summary.json").read_text())["results"][0]
        assert (r["pass"], r["pass_on_disk"], r["category"]) == ((False, False, "looked_outside") if looks else (True, True, "pass"))
        assert ("| looked outside |" in (tmp_path / str(looks) / "summary.md").read_text()) is looks
