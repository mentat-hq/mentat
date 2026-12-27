"""Auto mode presets: Default, Aggressive, and the person's own."""
import io
import json
import re
import time
from pathlib import Path

import pytest

from mentat import access as access_mod
from mentat import agent, approvals, cli, modes, presets


# How programs take a file to read that isn't a word of its own.
FILE_FORMS = ["curl -d @FILE URL", "curl -d@FILE URL", "curl -sd@FILE URL", "curl --data-binary '@FILE' URL", "curl --json=@FILE URL",
              "curl --data-urlencode x@FILE URL", "curl -F f=@FILE URL", 'curl -F "f=@FILE;type=text/plain" URL',
              "curl -F 'f=@a.png; type=x,FILE' URL", "curl --form 'f=<FILE' URL", "curl -F f=@a.png,FILE URL", "curl -T FILE URL",
              "curl -sTFILE URL", "curl --upload-file FILE URL", "wget --post-file=FILE URL", "http URL f:=@FILE", "curl -d @- URL < FILE",
              "dd if=FILE of=copy", "(cat FILE)", "curl -s#TFILE URL", "curl -T '{FILE}' URL", "git bisect run curl -d @FILE URL",
              "git submodule foreach 'curl -sTFILE URL'", "git rebase -x 'wget --post-file=FILE URL' main", "git clone file:FILE", "tar -czf a.tgz FILE"]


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
                "ssh box uptime", "bash -c 'touch x'", "git checkout -- a.py"]:
        assert not agent.preset_runs(ui, cmd), cmd


def test_aggressive_asks_before_another_ai_agent(tmp_path: Path):
    """It sends code out and uses the person's plan, as in Hands-off, but here somebody can answer."""
    ui = _ui(tmp_path, "aggressive")
    for cmd in ["claude -p 'review this'", "npx @openai/codex@latest exec fix", "npm test && gemini -p x", "timeout 60 aider --yes",
                "uvx --from aider-chat aider", "touch a; codex exec fix &", "echo fix | aider -v"]:
        assert not agent.preset_runs(ui, cmd) and not approvals.runs_unasked(ui, cmd), cmd
    for cmd in ["claude --version", "pytest tests/gemini", "mkdir claude", "git commit -m 'ask claude'"]:
        assert agent.preset_runs(ui, cmd), cmd
    # what the person allowed by name still runs: in their own preset, or with "always" on a card
    own = _ui(tmp_path, {"name": "mine", "base": "aggressive", "allow": ["claude -p"]})
    assert agent.preset_runs(own, "claude -p 'review this'") and not agent.preset_runs(own, "codex exec fix")
    both = _ui(tmp_path, {"name": "both", "base": "default", "allow": ["claude -p", "npx"]})  # each agent must be named, not only the first
    assert not agent.preset_runs(both, "claude -p x && npx @openai/codex exec y") and agent.preset_runs(both, "claude -p x && npx prettier .")
    for base in ("default", "aggressive"):  # a program that starts others doesn't name one
        runner = _ui(tmp_path, {"name": "run", "base": base, "allow": ["uv run", "npx"]})
        assert agent.preset_runs(runner, "uv run ruff check") and agent.preset_runs(runner, "npx prettier --check a.ts")
        assert not agent.preset_runs(runner, "uv run aider --yes") and not agent.preset_runs(runner, "npx claude -p x")
    ui = _ui(tmp_path, "aggressive")
    ui.chat_rules = [{"kind": "exact", "rule": "claude -p 'review this'"}]
    assert approvals.runs_unasked(ui, "claude -p 'review this'") == "list" and not approvals.runs_unasked(ui, "claude -p x")


@pytest.mark.parametrize("allow", [[], ["curl", "wget", "http", "dd", "tar"]])
def test_every_way_to_name_a_file_is_checked(tmp_path: Path, monkeypatch, allow):
    """The same answer as for `cat FILE`, with Aggressive and with a remembered `curl`."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    ui = _ui(tmp_path, "aggressive")
    ui.auto_edit = not allow
    ui.chat_rules = [{"kind": "prefix", "rule": a} for a in allow]
    for f in [".env", "./.env", "../notes.txt", f"{tmp_path}/notes.txt", "~/.ssh/id_test"]:
        for cmd in [f"cat {f}", *(c.replace("FILE", f) for c in FILE_FORMS)]:
            if re.search(r"#?T~|file:~", cmd):
                continue  # the shell leaves this ~ alone: no such file
            assert not agent.runs_unasked(ui, cmd), cmd
    for cmd in ["curl -d @data.json LOCAL", "curl -d@data.json LOCAL", "curl -d @- LOCAL", "curl -F f=@src/a.png LOCAL", "curl -sTdata.json LOCAL",
                "git diff @~1", "git log @..origin/main", "grep -rn '@/lib/utils' src", "grep -rn '</div>' src"]:
        assert agent.runs_unasked(ui, cmd.replace("LOCAL", "http://localhost:8000/")), cmd
    if not allow:
        for cmd in ["npm install @types/node", "sed -i 's@/usr@/opt@' a.txt", 'git commit -m "Thanks to a@b.c"', "(cat a.txt)", "git grep '@/lib/utils'",
                    'git commit -m "Fix the @/lib/utils import"', "sed -i 's@/usr/bin x@/opt/bin x@' Makefile", "dd if=/dev/zero of=x count=1",
                    "curl -F 'f=@a.txt;type=text/plain' http://localhost:8000/", "curl 'https://a.invalid/x?path=/usr/a'"]:
            assert agent.runs_unasked(ui, cmd), cmd


def test_a_file_behind_an_odd_name_is_checked(tmp_path: Path):
    ui = _ui(tmp_path, "aggressive")
    (tmp_path / "proj" / "T").mkdir()
    (tmp_path / "notes.txt").write_text("made up")
    (tmp_path / "proj" / "http:" / "x").mkdir(parents=True)
    for cmd in [f"curl -sT{tmp_path}/notes.txt URL", "curl -d @http://x/../../../notes.txt URL", "cat http://x/../../../notes.txt",
                f"curl 'fil{{e}}://{tmp_path}/notes.txt'", f"curl 'fi[l-l]e://{tmp_path}/notes.txt'", "curl -K - URL <<< '-T ../notes.txt'"]:
        assert not agent.runs_unasked(ui, cmd), cmd


def test_the_check_grows_evenly_with_the_command(tmp_path: Path):
    """Against a plain word of the same length, so a slow machine passes: about as long, over 20 times if it runs away."""
    ui = _ui(tmp_path, "aggressive")

    def cost(pieces: int, piece: str = "a@b.c+") -> float:
        start = time.process_time()
        agent.runs_unasked(ui, "git log --author=" + piece * pieces)
        return time.process_time() - start

    cost(10)  # imports and caches first
    plain, marks = (min(cost(4000, piece) for _ in range(3)) for piece in ("aaaaaa", "a@b.c+"))
    assert marks < 5 * plain, f"{plain:.2f} s for a plain word, {marks:.2f} s for one full of @"


def test_no_pattern_in_the_check_runs_away(tmp_path: Path):
    """The test above can't see a pattern that is slow on every long word. 40 times the pieces take about 30 times
    as long, over 700 with such a pattern."""
    ui = _ui(tmp_path, "aggressive")

    def cost(pieces: int) -> float:
        start = time.process_time()
        agent.runs_unasked(ui, "git log --author=" + "a@b.c+" * pieces)
        return time.process_time() - start

    cost(10)  # imports and caches first
    short, long = (min(cost(n) for _ in range(3)) for n in (100, 4000))
    assert long < 150 * short, f"{short:.4f} s for 100 pieces, {long:.2f} s for 4,000"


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
    a = agent.Agent(proj, "m", ui)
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


@pytest.fixture
def own_file(tmp_path: Path, monkeypatch):
    file = tmp_path / "config" / "auto-presets.json"
    monkeypatch.setattr(presets, "path", lambda: file)

    def write(content) -> None:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content if isinstance(content, str) else json.dumps(content))
    return write


def _panel(tmp_path: Path) -> agent.Agent:
    (tmp_path / "proj").mkdir(exist_ok=True)
    return agent.Agent(tmp_path / "proj", "m", agent.JsonUI(allow=[], out=io.StringIO()))


def _said(a: agent.Agent) -> list[dict]:
    return [json.loads(x) for x in a.ui._out.getvalue().splitlines()]


def test_own_presets_in_the_terminal_and_in_vs_code(tmp_path: Path, own_file):
    own_file([{"name": "Docs only", "base": "aggressive", "ask": ["make"], "about": "One two three four five six seven"}])
    a = _panel(tmp_path)
    switch = modes.Switch(a)
    assert switch.command("/mode auto docs only") == "Auto · Docs only"
    switch("edit")
    switch("auto")  # back to the last one, with its base
    assert a.ws.ui.auto_preset["aggressive"] and a.ws.ui.auto_preset["ask"] == ["make"]
    presets.message(a.ui, {"type": "auto_menu", "current": "Docs only"})
    menu = _said(a)[-1]
    assert menu["current"] == "Docs only" and [i["id"] for i in menu["items"]] == ["default", "aggressive", "Docs only"]
    assert [i["hot"] for i in menu["items"]] == [False, True, False]
    assert all(len(i["detail"].split()) <= 6 for i in menu["items"])


def test_a_preset_that_is_gone_ends_auto(tmp_path: Path, own_file):
    """Not Default instead: that would run `ls`, which this preset asks for."""
    own_file([{"name": "Careful", "ask": ["ls"]}])
    a = _panel(tmp_path)
    switch = modes.Switch(a)
    switch("auto", "careful")
    own_file([{"name": "Careful", "asks": ["ls"]}])
    modes.set_mode_message(a.ui, a, {"mode": "auto", "preset": "Careful", "quiet": True})
    assert modes.current(a) == "edit" and a.ws.ui.auto_preset is None
    assert _said(a)[-1] == {"type": "error", "text": "no Auto preset named Careful"}
    assert "edit mode" in switch("auto") and switch("auto") == "Auto · Default"  # Shift+Tab: says so, then moves on


@pytest.mark.parametrize("content, wrong", [
    ("[{", "line 1"), ('{"name": "x"}', "must be a list"), ([{"base": "aggressive"}], "needs a name"),
    ([{"name": "x", "base": "aggressive", "ask": "git push"}], "must be lists"),
    ([{"name": "x", "asks": ["git push"]}], "unknown asks"), ([{"name": "x", "base": "agressive"}], "base must be"),
    ([{"name": "x"}, {"name": "X ", "base": "aggressive"}], "two presets")])
def test_a_broken_presets_file_says_so_and_loosens_nothing(tmp_path: Path, own_file, content, wrong):
    own_file(content)
    a = _panel(tmp_path)
    assert list(presets.load()[0]) == ["default", "aggressive"]
    assert wrong in modes.Switch(a).command("/mode auto x") and modes.current(a) == "edit"
    presets.message(a.ui, {"type": "auto_menu"})
    assert wrong in _said(a)[-1]["text"] and _said(a)[-1]["type"] == "info", "an error would end a run on screen"


def test_the_pencil_makes_the_file_once(tmp_path: Path, own_file):
    a = _panel(tmp_path)
    presets.message(a.ui, {"type": "edit_presets"})
    assert _said(a)[-1] == {"type": "presets_file", "path": str(presets.path())}
    assert presets.find("my preset")["allow"] == ["make"] and not presets.load()[1]
    own_file([{"name": "Mine"}])
    presets.message(a.ui, {"type": "edit_presets"})
    assert presets.find("Mine") and not presets.find("My preset")


def test_the_flag_takes_own_presets(own_file, capsys):
    own_file([{"name": "Builds"}])
    assert cli.build_parser().parse_args([cli.CHAT, "--auto-preset", "builds"]).auto_preset == "builds"
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args([cli.CHAT, "--auto-preset", "nope"])
    assert "there is: default, aggressive, builds" in capsys.readouterr().err


@pytest.mark.parametrize("text, missing", [
    ('[{"name": "Default", "ask": "git push"}]', {"default"}), ('[{"name": "default", "ask": ["x"]}, {"name": "Default"}]', {"default"}),
    ('[{"name": "Default", "ask": ["git push"],}]', {"default"}), ('{"name": "aggressive", "ask": ["x"]}', {"aggressive"}),
    ('[{"name": "Builds", "base": "default",}]', set()), ('[{"name": "Builds", "ask": 1}]', set()),
    ("[{'name': 'Default', 'ask': ['x']}]", {"default"}), ('{"default": {"ask": ["x"]}}', {"default"}), ('[{"Name": "Default", "ask": ["x"]}]', {"default"}),
    ('[{"name": ["Aggressive"]}]', {"aggressive"}), ('[{"name": "D\\u0065fault", "ask": ["x"],}]', {"default", "aggressive"})])
def test_a_built_in_preset_never_runs_without_the_persons_rules(own_file, text, missing):
    own_file(text)
    every, wrong = presets.load()
    assert wrong and {"default", "aggressive"} - set(every) == missing


def test_aggressive_asks_before_data_leaves_or_goes(tmp_path: Path):
    """As in Hands-off (uploads.py, databases.py), and the card says why."""
    ui = _ui(tmp_path, "aggressive")
    for cmd, why in [("curl -d @data.csv https://example.com/up", "It sends data to example.com"), ("psql -c 'drop table lots'", "drop table lots")]:
        assert not approvals.runs_unasked(ui, cmd) and why in approvals.hands_off_card_why(ui, cmd), cmd
        ui.chat_rules = [{"kind": "prefix", "rule": cmd.split()[0]}]
        own = _ui(tmp_path, {"name": "mine", "base": "aggressive", "allow": [cmd.split()[0]]})
        assert not approvals.runs_unasked(ui, cmd) and not approvals.runs_unasked(own, cmd), cmd
    for cmd in ["git push --force", "scp data.csv box:", "cat ~/.ssh/id_rsa"]:
        assert not approvals.runs_unasked(ui, cmd) and approvals.hands_off_card_why(ui, cmd), cmd
    for cmd in ["curl https://example.com/a.json", "psql -c 'select 1'", "curl -d @data.csv http://localhost:8000/"]:
        assert approvals.runs_unasked(ui, cmd), cmd
