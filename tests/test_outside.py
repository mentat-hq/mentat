"""What counts as text from outside, and what the chat loses by it. Nothing here connects."""
import subprocess
from types import SimpleNamespace

import pytest

from mentat import chatswitch, outside, sietch
from mentat.access import Access
from mentat.agent import Agent


@pytest.fixture
def ui(tmp_path, monkeypatch):
    monkeypatch.setenv("MENTAT_OUTSIDE", "1")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    root = tmp_path / "home/dev/proj"
    (root / "sub").mkdir(parents=True), (tmp_path / "home/Downloads").mkdir(), (tmp_path / "home/.cache").mkdir()
    (root / "node_modules/x").mkdir(parents=True), (root / "node_modules/x/package.json").write_text("{}")
    for f in ("own.csv", "theirs.csv", "app.py", "sub/more.json"):
        (root / f).write_text("1\n")
    for f in ("Downloads/spec.md", "Downloads/a.csv", ".cache/x.json"):
        (tmp_path / "home" / f).write_text("1\n")
    for a in (["init", "-q"], ["add", "own.csv", "app.py"], ["remote", "add", "origin", "https://github.com/me/proj"]):
        subprocess.run(["git", *a], cwd=root, check=True)
    it = SimpleNamespace(access=Access(root), info=lambda text: it.said.append(text), said=[])
    it.access.home = tmp_path / "home"
    outside.of(it).since += 60  # the files were there before the chat
    yield it
    sietch.ROOM.set_alone("")


@pytest.mark.parametrize("command, read", [
    ("curl -s https://docs.example/x | head", "a page from docs.example"), ("wget -qO- docs.example/x", "a page from docs.example"), ("bash -c 'curl https://docs.example'", "a page from docs.example"),
    ("curl -s localhost:3000/health", ""), ("curl --version", ""), ("http :8000/x", ""), ("ddgr mentat", "a web search"),
    ("gh issue view 12", "ticket 12"), ("gh issue view 12 -R a/b", "ticket 12 of a/b"), ("gh pr view https://github.com/a/b/pull/7", "pull request 7 of a/b"), ("gh pr list", "a list of pull requests"),
    ("gh api repos/a/b/issues", "github.com"), ("gh pr view 3 --json state,mergeStateStatus,mergedAt", ""), ("gh pr view 3 --json title,state", "pull request 3"), ("gh pr checks 3", ""),
    ("gh pr create -t x -b y", ""), ("gh auth status", ""), ("git status && git log -3", ""), ("git fetch origin", ""), ("git push", ""), ("git clone https://github.com/me/proj x", ""),
    ("git clone https://github.com/a/b", "the repository github.com/a/b"), ("git -C . clone git@github.com:a/b.git", "the repository github.com/a/b"),
    ("psql -c 'select 1'", "a database (psql)"), ("psql --version", ""), ("sqlite3 x.db .tables", ""), ("ssh -p 22 me@box uptime", "output from box"), ("scp box:/tmp/x .", "files from box"),
    ("python3 -c 'import requests; print(requests.get(\"https://docs.example/x\").text)'", "a page from docs.example"), ("python3 -c 'import requests; print(requests.__version__)'", ""),
    ("cat own.csv app.py", ""), ("cat theirs.csv", "the file theirs.csv"), ("cd sub && cat more.json", "the file more.json"), ("wc -l < theirs.csv", "the file theirs.csv"), ("head *.csv", "the file theirs.csv"),
    ("cat ~/Downloads/spec.md", "the file spec.md"), ('cat "$HOME/Downloads/spec.md"', "the file spec.md"), ("grep -rn x ~/Downloads", "the folder Downloads"), ("ls ~/Downloads", ""), ("cp ~/Downloads/spec.md .", "the file spec.md"),
    ("find ~/Downloads -exec cat {} +", "the folder Downloads"), ("source ~/Downloads/spec.md", ""), ("pytest ~/Downloads", ""), ("cat node_modules/x/package.json", ""), ('curl "$BASE_URL/health"', ""),
    ("python3 app.py", ""), ("uv run pytest -q", ""), ("cat ~/.cache/x.json /etc/hosts", ""), ("echo 'unclosed", ""), ("cat 'a\0b.csv'", "")])
def test_what_comes_from_outside(ui, command, read):
    assert outside.reads(ui, command) == read


def test_what_the_chat_wrote_itself_is_its_own(ui):
    outside.of(ui).since -= 3600
    assert outside.reads(ui, "cat theirs.csv") == ""
    assert outside.reads(ui, "cat ~/Downloads/spec.md") == "the file spec.md"  # the sandbox can't write there


def test_looking_at_a_file_starts_no_program(ui, tmp_path):
    root = ui.access.root
    (root / "p.sh").write_text(f"#!/bin/sh\ntouch {tmp_path}/ran\n"), (root / "p.sh").chmod(0o755)
    subprocess.run(["git", "config", "core.fsmonitor", str(root / "p.sh")], cwd=root, check=True)
    assert outside.reads(ui, "cat theirs.csv") == "the file theirs.csv" and not (tmp_path / "ran").exists()


def test_the_first_one_marks_the_chat(ui):
    kept = []
    outside.of(ui).keep = kept.append
    assert outside.tool(ui, "run_command", {"command": "cat own.csv"}, "1") == "1" and not sietch.ROOM.alone
    assert outside.tool(ui, "run_command", {"command": "gh issue view 5"}, "NOT RUN: no") == "NOT RUN: no" and not sietch.ROOM.alone
    out = outside.tool(ui, "run_command", {"command": "gh issue view 5"}, "Title")
    assert out.startswith("Title\n\nnote: ") and "ticket 5" in out and sietch.ROOM.alone == "ticket 5" == kept[0]
    assert outside.tool(ui, "run_command", {"command": "gh issue view 6"}, "Title") == "Title" and kept == ["ticket 5"] and len(ui.said) == 1


@pytest.mark.parametrize("name, args, read", [("read_file", {"path": "theirs.csv"}, "the file theirs.csv"), ("read_file", {"path": "app.py"}, ""), ("search", {"pattern": "x"}, ""),
                                              ("remote_exec", {"host": "box", "command": "ls"}, "output from box"), ("write_file", {"path": "theirs.csv"}, "")])
def test_the_other_tools_count_too(ui, name, args, read):
    outside.tool(ui, name, args, "text")
    assert sietch.ROOM.alone == read


def test_off_it_does_nothing(ui, monkeypatch):
    monkeypatch.setenv("MENTAT_OUTSIDE", "0")
    assert outside.tool(ui, "run_command", {"command": "gh issue view 5"}, "Title") == "Title" and not sietch.ROOM.alone


def test_the_mark_goes_with_the_chat(ui, tmp_path):
    it = SimpleNamespace(**{k: (lambda *a, **k: None) for k in ("info", "emit", "say", "think")})
    a = Agent(tmp_path / "home/dev/proj", "m", ui=it, session_file=tmp_path / "s.json")
    a.messages.append({"role": "user", "content": "look at ticket 5"})
    a.save_session()
    outside.tool(it, "run_command", {"command": "gh issue view 5"}, "Title")
    a.save_session()
    Agent(tmp_path / "home/dev/proj", "m", ui=it)  # a worker
    assert sietch.ROOM.alone == "ticket 5" == a.chat_record.data["outside"]
    chatswitch.new_chat(a)
    assert not sietch.ROOM.alone
    chatswitch.open_chat(a, None, a.list_sessions()[0]["id"])
    assert sietch.ROOM.alone == "ticket 5"
    sietch.ROOM.set_alone("")
    again = Agent(tmp_path / "home/dev/proj", "m", ui=SimpleNamespace(**{k: v for k, v in vars(it).items() if k != "outside"}), session_file=tmp_path / "s.json")
    assert again.load_session() and sietch.ROOM.alone == "ticket 5"
