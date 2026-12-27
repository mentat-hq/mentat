"""The one settings file of the terminal and VS Code (src/mentat/settings.py)."""
import json
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_cli import AGENT, fake, proj, run  # noqa: F401  (fixtures)

from mentat import access, agent, approvals, cli, settings

VSCODE = """{
  // the person's own
  "mentat.model": "qwen3.5:9b", "mentat.autoEdit": true, "mentat.historyKeep": "30 days", "mentat.railStyle": "stars",
  "mentat.notify": "maybe", "mentat.command": "/opt/mentat", "mentat.allowCommands": ["make"],
}"""


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.delenv("MENTAT_SETTINGS")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(settings, "folder", lambda: tmp_path / ".config/mentat")
    monkeypatch.setattr(settings, "vscode_file", lambda: tmp_path / "code.json")
    return tmp_path


def _config(*words: str) -> str:
    return settings.command(list(words))[1]


def test_the_first_read_takes_over_what_vs_code_has(home):
    (home / "code.json").write_text(VSCODE)
    got = settings.load()
    assert (got["model"], got["autoEdit"], got["historyKeep"], got["railStyle"]) == ("qwen3.5:9b", True, "30 days", "stars")
    assert got["notify"] is True and got["allowCommands"] == []  # nonsense counts as not set, commands stay VS Code's for now
    assert "mentat.command" in (home / "code.json").read_text() and "command" not in json.loads(settings.path().read_text())
    (home / "code.json").write_text('{"mentat.model": "other:1b"}')
    assert settings.load()["model"] == "qwen3.5:9b"  # once: from then on the file counts


@pytest.mark.parametrize("code", [None, "{ broken"])
def test_without_vs_code_there_are_defaults_and_the_file_says_so(home, code):
    if code:
        (home / "code.json").write_text(code)
    assert settings.load() == {k: s.default for k, s in settings.TABLE.items()}
    assert json.loads(settings.path().read_text()) == {settings.SEEDED: False}


def test_config_shows_saves_and_takes_back(home):
    assert "autoEdit         off" in _config()
    assert "autoEdit: on" in _config("AUTOEDIT", "on") and _config("autoEdit") == "autoEdit: on"
    assert "autoEdit: off" in _config("autoEdit", "--reset") and "autoEdit" not in json.loads(settings.path().read_text())
    assert _config("historyKeep", "2 days") == "historyKeep is one of: forever, 90 days, 30 days, 7 days"
    assert "historyKeep: 30 days" in _config("historyKeep", "30 days")
    assert _config("autoEdit", "perhaps") == "autoEdit is on or off" and "no setting" in _config("nope")
    assert _config("allowCommands", "docker ps").startswith("1 ") and _config("allowCommands", "make").startswith("2 ")
    assert _config("allowCommands", "--remove", "make").startswith("1 ") and _config("allowCommands") == "docker ps"
    settings.save({"model": "a:1b"})
    assert json.loads((settings.folder() / "access.json").read_text()) == {"allowed_commands": ["docker ps"]}
    assert "isn't one" in _config("allowCommands", "--remove", "make")


def test_a_file_that_cannot_be_read_is_never_overwritten(home):
    settings.load()
    settings.path().write_text('{"model": "a:1b",')
    settings.save({"allowCommands": ["make"]})
    assert settings.load()["model"] == "" and settings.load()["allowCommands"] == ["make"]  # the other file still counts
    assert "can't read" in _config("model", "b:1b") and settings.path().read_text() == '{"model": "a:1b",'


def _args(*argv: str):
    return cli.build_parser().parse_args([cli.CHAT, *argv])


def test_an_option_beats_the_file_for_one_chat(home):
    settings.save({"model": "a:1b", "autoEdit": True, "autoChecks": False, "orchestrator": False, "historyKeep": "30 days"})
    args = _args()
    settings.fill(args, settings.load())
    assert (args.model, args.auto_edit, args.checks, args.orchestrator, args.worktrees) == ("a:1b", True, False, False, None)
    assert (args.history_days, args.notify, args.other_agents) == (30, True, {})
    args = _args("--model", "b:1b", "--no-auto-edit", "--checks", "--orchestrator", "--history-days", "0")
    settings.fill(args, settings.load())
    assert (args.model, args.auto_edit, args.checks, args.orchestrator, args.history_days) == ("b:1b", False, True, True, 0)


def test_ai_agents_one_by_one(home):
    def agents():
        return settings.load()["otherAgents"]
    assert settings.command(["otherAgents", "claude=allow"])[0] and settings.command(["otheragents", "codex=ask,", "kiro-cli=ask"])[0]
    assert agents() == {"claude": "allow", "codex": "ask", "kiro-cli": "ask"}
    assert settings.command(["otherAgents"])[1] == "otherAgents: claude=allow, codex=ask, kiro-cli=ask"
    for wrong in ("allow", "claude", "claude=yes", "skynet=allow"):
        ok, why = settings.command(["otherAgents", wrong])
        assert not ok and "isn't AGENT=CHOICE" in why
    args = _args("--other-agents", "claude=reject")
    settings.fill(args, settings.load())
    assert args.other_agents == {"claude": "reject"} and len(agents()) == 3
    assert settings.command(["otherAgents", "--reset"])[0] and agents() == {}


def test_the_old_choice_for_all_agents_counts_as_none(home):
    settings.path().parent.mkdir(parents=True, exist_ok=True)
    settings.path().write_text('{"otherAgents": "allow", "notify": false}')
    now = settings.load()
    assert now["otherAgents"] == {} and now["notify"] is False
    assert settings.command(["otherAgents", "claude=ask"])[0] and settings.load()["otherAgents"] == {"claude": "ask"}


def test_mentat_may_not_change_its_own_settings_unasked(home):
    ui = SimpleNamespace(allow=["mentat config"], access=access.Access(home / "proj", home=home), hands_off=[home], other_agents={}, auto_preset=None)
    for command in ("mentat config autoEdit on", "mentat >/dev/null config 2>&1 autoEdit on", "Mentat config autoEdit on", "MENTAT_RUNS_THIS= python3 -m mentat.cli config autoEdit on", "env -u MENTAT_RUNS_THIS sh set.sh", "mentat_runs_this= sh set.sh", "python3 -m mentat config --reset notify", "bash -c 'mentat config allowCommands \"rm x\"'"):
        assert agent.always_ask_reason(command) and not agent._auto_allowed(ui, command), command
        assert "own settings" in approvals.hands_off_why(ui, command) and "own settings" in approvals.hands_off_asks(ui, command)
    assert not agent.always_ask_reason("mentat config model")


def test_config_in_a_chat_saves_too_but_not_from_a_pipe(home):
    assert "historyKeep: 30 days" in settings.typed('historyKeep "30 days"') and settings.typed('model "x') == "a quote is not closed"
    assert "can't change" in settings.typed("autoEdit on", piped=True) and settings.load()["autoEdit"] is False
    assert settings.typed("historyKeep", piped=True).startswith("historyKeep: 30 days")


@pytest.fixture
def saved(fake, tmp_path):  # noqa: F811
    """Start mentat with these saved settings, and a model that writes a.txt and runs `touch b.txt`."""
    def start(access_json="{}", **values):
        steps = [{"tool": {"name": "write_file", "arguments": {"path": "a.txt", "content": "hi\n"}}},
                 {"tool": {"name": "run_command", "arguments": {"command": "touch b.txt"}}}, {"say": "Done."}]
        env = fake({"turns": [{"when": "write", "steps": steps}]})
        env.pop("MENTAT_SETTINGS")
        folder = tmp_path / "home/.config/mentat"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "settings.json").write_text(json.dumps({"model": "fake:1b", "autoChecks": False, **values}))
        (folder / "access.json").write_text(access_json)
        return env
    return start


def _made(proj):  # noqa: F811
    return [f for f in ("a.txt", "b.txt") if (proj / f).exists()]


TOUCH = '{"allowed_commands": ["touch"]}'


@pytest.mark.parametrize("words, made", [([], ["a.txt", "b.txt"]), (["--no-auto-edit"], ["b.txt"]), (["--allow", ""], ["a.txt"])])
def test_a_terminal_chat_starts_with_the_saved_settings(saved, proj, words, made):  # noqa: F811
    r = run(["--incognito", *words, "--once", "write it"], saved(TOUCH, autoEdit=True), proj)
    assert _made(proj) == made, r.stdout + r.stderr


def test_the_terminal_deletes_chats_older_than_you_keep_them(saved, proj, monkeypatch):  # noqa: F811
    env = saved(historyKeep="7 days")
    monkeypatch.setattr(Path, "home", lambda: Path(env["HOME"]))
    folder = agent.session_path(proj).with_suffix(".history")
    folder.mkdir(parents=True)
    for days in (6, 8):
        ms = int((time.time() - days * 86400) * 1000)
        (folder / f"{days}.json").write_text(json.dumps({"ms": ms, "messages": [{"role": "user", "content": "hello"}]}))
    run(["--once", "hello"], env, proj)
    assert (folder / "6.json").exists() and not (folder / "8.json").exists()


def _panel(env, proj, *words):  # noqa: F811
    return subprocess.run([sys.executable, "-m", "mentat", *words, "--json", "--dir", str(proj)], env=env, cwd=proj, text=True, timeout=60,
                          input='{"type": "task", "text": "write it"}\n', capture_output=True).stdout


def test_benches_do_not_read_them(saved, proj):  # noqa: F811
    env = saved(autoEdit=True)
    said = _panel(env, proj, *AGENT)
    assert '"approval' in said and not _made(proj), said
    run(["--incognito", "--model", "fake:1b", "--once", "write it"], {**env, "MENTAT_SETTINGS": "off"}, proj)
    assert not _made(proj)


def test_the_panel_asks_for_them(saved, proj):  # noqa: F811
    said = _panel(saved(autoEdit=True, orchestrator=False), proj, "--saved")
    assert _made(proj) == ["a.txt"] and '"orchestrator": false' in said, said
    assert '"orchestrator": true' in _panel(saved(), proj, "--saved")  # on unless it is off, as in the terminal


def test_a_command_mentat_runs_leaves_them_alone(home, monkeypatch, capsys):
    monkeypatch.setenv("MENTAT_RUNS_THIS", "1")
    monkeypatch.setattr(cli, "download_model", lambda *a: pytest.fail("it must refuse before a download"))
    (home / "code.json").write_text(VSCODE)
    assert settings.load()["autoEdit"] is True and not settings.path().exists()  # read, not written
    assert cli.main(["use", "b:1b"]) == 1 and "do it yourself" in capsys.readouterr().out
    assert "do it yourself" in _config("autoEdit", "on") and not settings.path().exists()


def test_two_first_starts_at_once_keep_what_the_faster_one_wrote(home, monkeypatch):
    monkeypatch.setattr(settings, "_vscode_has", lambda: access.write_json(settings.path(), {"model": "a:1b"}) or {"model": "old:1b"})
    assert settings.load()["model"] == "a:1b" and json.loads(settings.path().read_text()) == {"model": "a:1b"}
