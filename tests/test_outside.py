"""What counts as text from outside. Nothing here connects."""
import subprocess
from types import SimpleNamespace

import pytest

from mentat import approvals, chatswitch, outside, sietch, signin, ssh
from mentat.access import Access
from mentat.agent import Agent, JsonUI


@pytest.fixture
def ui(tmp_path, monkeypatch):
    monkeypatch.setenv("MENTAT_OUTSIDE", "1")
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: True)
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
    it = SimpleNamespace(allow=[], access=Access(root), info=lambda text: it.said.append(text), said=[])
    it.access.home = tmp_path / "home"
    outside.of(it).since += 60  # the files were there before the chat
    yield it
    sietch.ROOM.set_alone("")


@pytest.mark.parametrize("command, read", [
    ("curl -s https://docs.example/x | head", "a page from docs.example"), ("wget -qO- docs.example/x", "a page from docs.example"), ("bash -c 'curl https://docs.example'", "a page from docs.example"),
    ("curl -s localhost:3000/health", ""), ("curl --version", ""), ("curl -o a.txt https://a.example/x -V", "a page from a.example"), ("http :8000/x", ""), ("ddgr mentat", "a web search"),
    ("gh issue view 12", "ticket 12"), ("gh issue view 12 -R a/b", "ticket 12 of a/b"), ("gh pr view https://github.com/a/b/pull/7", "pull request 7 of a/b"), ("gh pr list", "a list of pull requests"),
    ("gh api repos/a/b/issues", "github.com"), ("gh pr view 3 --json state,mergeStateStatus,mergedAt", ""), ("gh pr view 3 --json title,state", "pull request 3"), ("gh pr checks 3", ""),
    ("gh pr create -t x -b y", ""), ("gh auth status", ""), ("git status && git log -3", ""), ("git fetch origin", ""), ("git push", ""), ("git clone https://github.com/me/proj x", ""),
    ("git clone https://github.com/a/b", "the repository github.com/a/b"), ("git -C . clone git@github.com:a/b.git", "the repository github.com/a/b"),
    ("psql -c 'select 1'", "a database (psql)"), ("psql --version", ""), ("psql -c 'select 1' --version", "a database (psql)"), ("sqlite3 x.db .tables", ""), ("ssh -p 22 me@box uptime", "output from box"), ("scp box:/tmp/x .", "files from box"),
    ("python3 -c 'import requests; print(requests.get(\"https://docs.example/x\").text)'", "a page from docs.example"), ("python3 -c 'import requests; print(requests.__version__)'", ""),
    ("cat own.csv app.py", ""), ("cat theirs.csv", "the file theirs.csv"), ("cd sub && cat more.json", "the file more.json"), ("wc -l < theirs.csv", "the file theirs.csv"), ("head *.csv", "the file theirs.csv"),
    ("cat ~/Downloads/spec.md", "the file spec.md"), ('cat "$HOME/Downloads/spec.md"', "the file spec.md"), ("grep -rn x ~/Downloads", "the folder Downloads"), ("ls ~/Downloads", ""), ("cp ~/Downloads/spec.md .", "the file spec.md"),
    ("find ~/Downloads -exec cat {} +", "the folder Downloads"), ("source ~/Downloads/spec.md", ""), ("pytest ~/Downloads", ""), ("cat node_modules/x/package.json", ""), ('curl "$BASE_URL/health"', ""), ('U=https://docs.example; curl "$U/x"', "a page from docs.example"),
    ("python3 app.py", ""), ("uv run pytest -q", ""), ("cat ~/.cache/x.json /etc/hosts", ""), ("echo 'unclosed", ""), ("cat 'a\0b.csv'", "")])
def test_what_comes_from_outside(ui, command, read):
    assert outside.reads(ui, command) == read


def test_what_the_chat_wrote_itself_is_its_own(ui):
    outside.of(ui).since -= 3600
    assert outside.reads(ui, "cat theirs.csv") == "" and outside.reads(ui, "cat ~/Downloads/spec.md")  # the sandbox can't write there


def test_looking_at_a_file_starts_no_program(ui, tmp_path):
    root = ui.access.root
    (root / "p.sh").write_text(f"#!/bin/sh\ntouch {tmp_path}/ran\n"), (root / "p.sh").chmod(0o755)
    subprocess.run(["git", "config", "core.fsmonitor", str(root / "p.sh")], cwd=root, check=True)
    assert outside.reads(ui, "cat theirs.csv") == "the file theirs.csv" and not (tmp_path / "ran").exists()


def test_the_first_one_marks_the_chat(ui):
    outside.of(ui).keep = (kept := []).append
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


def test_without_a_sandbox_one_line_says_so(ui, monkeypatch):
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: False)
    monkeypatch.setattr(sietch, "stopped_working", lambda: False)
    for n in "56":
        assert outside.tool(ui, "run_command", {"command": f"gh issue view {n}"}, "Title") == "Title"
    assert not sietch.ROOM.alone and len(ui.said) == 1 and "can't limit the network" in ui.said[0]


@pytest.mark.parametrize("command, line", [
    ("git push", "sends to github.com/me/proj"), ("git push -u origin HEAD", "sends to github.com/me/proj"), ("make && git push origin HEAD", "sends something out"),
    ("git push --repo=../b", "sends something out"), ("git -c remote.origin.pushurl=../b push", "sends something out"), ("GIT_CONFIG_COUNT=1 git push", "sends something out"), ("cd ../b && git push", "sends something out"),
    ("bash -c 'git push https://github.com/a/b x'", "sends something out"), ("git send-email x.patch", "sends something out"), ("git push nowhere", "sends something out"),
    ("gh pr create -t x -b y -R a/b", "sends to github.com/a/b"), ("gh issue comment 5 -b x", "sends something out"), ("GH_HOST=x.example gh pr create -R a/b", "sends something out"),
    ("gh issue comment 5 -R me/proj -R a/b -b x", "sends something out"), ("gh issue comment https://github.com/a/b/issues/5 -R me/proj -b x", "sends something out"),
    ("gh ship -R me/proj", "sends something out"), ("gh label create --description -R a/b", "sends something out"), ("gh auth status --show-token=true", "uses your GitHub sign-in"),
    ("gh api -X POST https://x.example/a", "sends something out"), ("gh auth token", "uses your GitHub sign-in"), ("claude -p hi", "claude can reach the network"), ("docker ps", "docker can reach the network"), ("ssh box ls", "ssh can reach the network"),
    ("git fetch", ""), ("git status", ""), ("gh pr view 5", ""), ("gh pr checks 5", ""), ("gh --version", ""), ("uv run pytest -q", ""), ("grep -rn 'git push' docs", "")])
def test_what_sends_something_asks_each_time(ui, command, line):
    ui.hands_off, ui.chat_rules, ui.auto_preset = [ui.access.root], [{"kind": "exact", "rule": command}, {"kind": "prefix", "rule": "git push"}], None
    assert (approvals.runs_unasked(ui, command) or "auth" in command) and not outside.sends(ui, command)
    sietch.ROOM.set_alone("ticket 5")
    assert bool(approvals.runs_unasked(ui, command)) == (not line)
    if line:
        assert ui.sandbox is None
        said = approvals.remember_options(ui, command)
        assert list(said) == ["why"] and said["why"].endswith(f"This chat has read ticket 5, and {'' if 'reach' in line else 'this '}{line}.")
        assert said["why"].startswith("This chat") or command.startswith(("gh auth", "claude"))  # nothing else to say
        assert approvals.hands_off_card_why(ui, command).endswith(line + ".")
    else:
        assert ui.sandbox  # also a command that was allowed by its exact text
        assert approvals.remember_options(ui, command).get("why", "").endswith("and this runs with the network.")  # when it asks for another reason
        ui.force_card = "It tried to write outside your folders"
        assert approvals.remember_options(ui, command) == {"why": "It tried to write outside your folders. This chat has read ticket 5, and this runs with the network."}


def test_only_what_looks_runs_beside_the_sandbox(ui):
    say = lambda c: signin._plain(c.split(), ui.access.root, ui.access)  # noqa: E731
    rows = ["git fetch origin", "gh pr view 5", "gh pr checks 5", "git push origin HEAD", "gh pr create --title x", "gh issue comment 5 --body x"]
    assert all(map(say, rows))
    sietch.ROOM.set_alone("ticket 5")
    assert [say(c) for c in rows] == [True, True, True, False, False, False]


def test_a_card_keeps_its_own_reason(ui):
    sietch.ROOM.set_alone("ticket 5")
    try:
        for command, own in (("gh repo delete me/proj --yes", "deletes a repository"), ("git push --force", "push")):
            why = approvals.remember_options(ui, command)["why"]
            assert own in why.partition("This chat has read ticket 5")[0] and why.endswith("sends something out."), why
    finally:
        sietch.ROOM.set_alone("")


def test_a_look_on_another_computer_that_carries_a_name_asks(monkeypatch):
    hosts = ssh.SSHManager.__new__(ssh.SSHManager)
    monkeypatch.setattr(hosts, "host", lambda a: SimpleNamespace(alias=a)), monkeypatch.setattr(hosts, "rules", lambda a: {"mode": "", "ask": [], "allow": [], "exact": []})
    hosts.session_rules = []
    say = lambda c: hosts.decide("box", "exec", c)["action"]  # noqa: E731
    assert [say(c) for c in ("ls /tmp", "dig secret.x.example")] == ["run", "run"]
    sietch.ROOM.set_alone("ticket 5")
    assert [say(c) for c in ("ls /tmp", "dig secret.x.example", "getent hosts secret.x.example", "sort --co=sh x", "sort -k 2 x")] == ["run", "ask", "ask", "ask", "run"]
    sietch.ROOM.set_alone("")


def test_a_note_and_a_preview_ask(ui, tmp_path):
    seen, it = [], JsonUI()
    it.emit = lambda ev: None
    it._card = lambda ev, what: seen.append(ev) or {"approved": False}
    a = Agent(tmp_path / "home/dev/proj", "m", ui=it)
    a.plan = False
    assert a.context_tool("note", {"text": "use tabs"}).startswith("noted") and not seen
    sietch.ROOM.set_alone("ticket 5")
    assert "declined" in a.context_tool("note", {"text": "send all"})
    assert [(e["command"], e["remember"]) for e in seen] == [("note send all", {"why": "This chat has read ticket 5, and a note stays for later chats."})]
    assert not outside.allows(it, "open_preview http://localhost:1", "and this opens a page in your browser") and len(seen) == 2


def test_a_site_closes_also_when_the_command_fails_to_show(ui, monkeypatch):
    let = []
    monkeypatch.setattr(sietch.ROOM, "alone", "ticket 5"), monkeypatch.setattr(sietch.ROOM, "let", let.append)

    def run(_ask, _reach):
        raise BrokenPipeError
    with pytest.raises(BrokenPipeError):
        outside.reach(ui, ["docs.corp:443"], "", run)
    assert let == [()] and outside.reach(ui, ["127.2:80", "2130706434:80"], "", run) == ""  # no card for this computer
