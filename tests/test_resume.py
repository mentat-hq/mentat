"""The terminal's /resume: pick an older chat of the folder, as VS Code's Chat History does."""
import asyncio
import io
import json
import os
import sys
import time
from types import SimpleNamespace
from unittest import mock

import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from prompt_toolkit.utils import get_cwidth

from mentat import agent, cli, context, menu, plain, resume, termchat, tui


def _agent(tmp_path, ghost=False):
    return agent.Agent(tmp_path, "m", ui=agent.TerminalUI(color=False), session_file=tmp_path / "s.json",
                       incognito=ghost)


@pytest.fixture
def folder(tmp_path):
    """25 filed chats an hour apart, and the one the folder was left in."""
    a = _agent(tmp_path)
    for i in range(26):
        a.messages.append({"role": "user", "content": f"job {i} for\n the shop"})
        a.save_session()
        at = time.time() - (30 - i) * 3600
        os.utime(a.session_file, (at, at))
        if i < 25:
            a.reset()
    return tmp_path


def _said(a):
    return [m["content"] for m in a.messages[1:]]


def _type(a, monkeypatch, *lines):
    seen = []
    monkeypatch.setattr(a.ui, "info", seen.append)
    monkeypatch.setattr("sys.stdin", io.StringIO("\n".join(lines) + "\n"))
    plain.repl(a)
    return seen


def test_every_chat_is_listed_with_the_last_one_first(folder):
    rows = resume.Chats(_agent(folder)).rows()
    assert [r["title"] for r in rows] == [f"job {i} for the shop" for i in range(25, -1, -1)]


@pytest.mark.parametrize("ghost", [False, True])
def test_opening_an_older_chat_keeps_the_others(folder, monkeypatch, ghost):
    a = _agent(folder, ghost)
    a.messages.append({"role": "user", "content": "a secret"}) if ghost else None
    said = _type(a, monkeypatch, "/resume JOB 3 f")[0]
    assert ("ghost chat is over" in said) == ghost
    assert "resumed: job 3 for the shop (" in said and _said(a) == ["job 3 for\n the shop"] and not a.incognito
    left = [r["title"] for r in resume.Chats(a).rows()]
    assert len(left) == 25 and "job 25 for the shop" in left and "job 3 for the shop" not in left
    assert not any("secret" in f.read_text() for f in folder.rglob("*.json"))


def test_the_end_leaves_out_the_line_about_an_undo(tmp_path, monkeypatch):
    a = _agent(tmp_path)
    a.messages += [{"role": "user", "content": "fix the cart"}, {"role": "assistant", "content": "The cart adds up."},
                   {"role": "assistant", "content": "(the person undid the last edit: reverted cart.py)", "undone": True}]
    a.save_session()
    said = _type(_agent(tmp_path), monkeypatch, "/resume")[0]
    assert said.endswith("┃ fix the cart\nThe cart adds up.\n")


def test_plain_resume_is_the_last_chat_and_no_match_changes_nothing(folder, monkeypatch):
    a = _agent(folder)
    assert _type(a, monkeypatch, "/resume nothing like it") == ["no saved chat has 'nothing like it' in its title"]
    assert _said(a) == []
    _type(a, monkeypatch, "/resume")
    assert _said(a) == ["job 25 for\n the shop"]


def test_the_chat_the_folder_was_left_in_comes_first_also_when_it_is_old(folder, monkeypatch):
    a = _agent(folder)
    chats = resume.Chats(a)
    assert chats.open(chats.rows()[-1]["id"])
    b = _agent(folder)  # as `mentat -c`, which opens the same one
    assert resume.Chats(b).rows()[0]["title"] == "job 0 for the shop"
    _type(b, monkeypatch, "/resume")
    assert _said(b) == ["job 0 for\n the shop"]


def test_a_turn_that_was_never_saved_is_kept(folder):
    a = _agent(folder)
    a.messages.append({"role": "user", "content": "stopped half way"})
    chats = resume.Chats(a)
    assert chats.open(chats.rows()[0]["id"]) and _said(a) == ["job 25 for\n the shop"]
    assert "stopped half way" in [r["title"] for r in chats.rows()]


def test_a_second_window_and_a_chat_without_a_record(folder):
    a, b = _agent(folder), _agent(folder)
    a.load_session()
    f = folder / "s.history" / f"{a.chat_record.data['id']}.json"
    f.write_text(json.dumps({"id": f.stem, "ts": 1, "messages": a.messages[1:]}))  # filed by the other window, too
    rows = resume.Chats(b).rows()
    assert len({r["id"] for r in rows}) == len(rows) == 26
    f.unlink()
    (folder / "s.chat.json").unlink()
    first = resume.Chats(b).rows()[0]
    assert first["title"] == "job 25 for the shop" and resume.Chats(b).open(first["id"])
    assert b.chat_record.data["id"] == first["id"]


def test_opening_a_chat_ends_what_the_other_allowed_and_shows_where_it_stood(folder, monkeypatch):
    f = next(p for p in (folder / "s.history").glob("*.json") if "job 7 " in p.read_text())
    data = json.loads(f.read_text())
    data["messages"] = [{"role": "user", "content": "[context]"}, {"role": "assistant", "content": "\n".join(f"line {i}" for i in range(20))}]
    f.write_text(json.dumps(data))
    a = _agent(folder)
    a.access.session_ok.add("x")
    said = _type(a, monkeypatch, "/resume job 7")[0]
    assert not a.access.session_ok
    assert said.endswith("┃ [context]\n…\n" + "\n".join(f"line {i}" for i in range(8, 20)) + "\n")


def test_status_shows_what_the_chat_holds(folder, monkeypatch):
    a = _agent(folder)
    f = next(p for p in (folder / "s.history").glob("*.json") if "job 7 " in p.read_text())
    chat = json.loads(f.read_text())
    monkeypatch.setenv("XDG_DATA_HOME", str(folder / "data"))
    context.Store(folder).save_item("plan.md", "# Plan")
    chat["chat"].update(pr="https://x/pull/7", saved=["plan.md", "removed.md"], pictures=[{"file": "a.png", "mid": ""}])
    f.write_text(json.dumps(chat))
    before, _, after = _type(a, monkeypatch, "/status", "/resume job 7", "/status")
    assert "\nchat " not in before and after.endswith("\nchat https://x/pull/7 · plan.md · 1 picture")


def test_the_menu_finds_and_opens_the_chat_itself_not_one_with_the_same_title(folder):
    """Real keys through the input box: two chats have the same title, and the older one is picked."""
    a = _agent(folder)
    f = min((folder / "s.history").glob("*.json"), key=lambda p: json.loads(p.read_text())["ms"])
    f.write_text(f.read_text().replace("job 0 for the shop", "job 24 for the shop"))
    chats = resume.Chats(a)

    async def pick():
        with create_pipe_input() as inp, create_app_session(input=inp, output=DummyOutput()):
            box = tui.InputBox(agent.modes_mod.Switch(a), "m", commands=["/resume"], chats=chats)
            task = asyncio.ensure_future(box.session.prompt_async("> "))
            for keys in ("/resume", "\r", "job 24", "\t", "\r"):
                inp.send_text(keys)
                await asyncio.sleep(0.15)
            assert "/resume job 24 for the shop" not in box.session.history.get_strings()
            return await asyncio.wait_for(task, 5), box.take_pick(), box.take_pick()
    line, sid, again = asyncio.run(pick())
    assert line == "/resume job 24 for the shop" and sid == f.stem and again is None
    chats.command(line[8:], sid)
    assert _said(a) == ["job 0 for\n the shop"]


@pytest.mark.parametrize("width", [20, 40, 80, 200])
def test_the_chat_list_fits_on_the_line(folder, width):
    class Switch:
        mode = "edit"
    m = menu.Menu(Switch(), resume.Chats(_agent(folder)).rows())
    for k in [*["right"] * 26, *"job 1", "tab", "esc"]:
        m.key(k)
        assert get_cwidth("".join(t for _, t in m.row(width))) < width
        assert get_cwidth("".join(t for _, t in m.status(width))) <= width
    assert m.key("esc") == "close"


def _start(folder, monkeypatch, capsys, *argv, tty=True, notify=None):
    """`mentat ARGS` in the folder: (exit code, what the chat was started with, what was printed)."""
    got, told = [], [] if notify is None else notify
    real = agent.Agent
    a = _agent(folder)
    monkeypatch.setattr(agent, "Agent", lambda **kw: a)
    monkeypatch.setattr(tui, "InputBox", mock.MagicMock())
    monkeypatch.setattr(termchat, "Chat", lambda *a: told.append(a[-1]) or SimpleNamespace(
        run=lambda task, last, name, said, once: got.append((last, name, task)) or 0))
    monkeypatch.setattr(cli, "_has_box", lambda args: tty)
    monkeypatch.setattr(cli.engine, "start", lambda *a, **k: None)
    monkeypatch.setattr(cli.llm, "local_models", lambda: [])
    monkeypatch.setattr(tui, "trust_check", lambda root: True)
    for f in (sys.stdin, sys.stdout):
        monkeypatch.setattr(f, "isatty", lambda: tty, raising=False)
    args = cli.build_parser().parse_args([cli.CHAT, "--dir", str(folder), "--model", "m", *argv])
    rc = cli.cmd_agent(args)
    monkeypatch.setattr(agent, "Agent", real)
    return rc, got, "".join(capsys.readouterr())


def test_no_notify_reaches_the_chat(folder, monkeypatch, capsys):
    told = []
    for argv in ([], ["--no-notify"]):
        _start(folder, monkeypatch, capsys, *argv, notify=told)
    assert told == [True, False]


@pytest.mark.parametrize("argv, last, name, task", [
    (["-c"], True, None, None), (["-c", "go on"], True, None, "go on"), (["--continue", "go on"], True, None, "go on"),
    (["-r"], False, "", None), (["-r", " "], False, "", None), (["-r", "job"], False, "job", None),
    (["--resume", "job 3 f", "go on"], False, "job 3 f", "go on"), ([], False, None, None)])
def test_c_takes_a_message_and_r_a_name_first(folder, monkeypatch, capsys, argv, last, name, task):
    assert _start(folder, monkeypatch, capsys, *argv)[:2] == (0, [(last, name, task)])


@pytest.mark.parametrize("argv, why", [
    (["-r", "check the tests too"], 'mentat -c "MESSAGE"'), (["-r", "job", "go on"], "26 chats have 'job'"),
    (["go on", "-r"], "shows a list"), (["-r", "--once"], "shows a list"),
    (["-c", "--incognito"], "ghost chat")])
def test_a_message_never_goes_to_another_chat(folder, monkeypatch, capsys, argv, why):
    rc, started, out = _start(folder, monkeypatch, capsys, *argv)
    assert (rc, started) == (1, []) and why in out


def test_nothing_to_open(folder, tmp_path_factory, monkeypatch, capsys):
    assert "needs a terminal" in _start(folder, monkeypatch, capsys, "-r", tty=False)[2]
    rc, started, out = _start(tmp_path_factory.mktemp("new"), monkeypatch, capsys, "-c", "go on")
    assert (rc, started) == (1, []) and "no saved chat" in out
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args([cli.CHAT, "-c", "-r"])
    args = cli.build_parser().parse_args([cli.CHAT, "--json", "--resume"])
    assert cli._cannot_start_with(args, args.last, args.resume) == ""


@pytest.mark.parametrize("start, chat", [({"last": True}, 25), ({"name": "job 3 f"}, 3)])
def test_a_message_goes_to_the_chat_that_was_opened(folder, monkeypatch, start, chat):
    a, sent = _agent(folder), []
    monkeypatch.setattr(a, "run", lambda task, images=None: sent.append((task, _said(a))))
    monkeypatch.setattr(a.ui, "info", lambda text: None)
    plain.repl(a, first_task="go on", once=True, **start)
    assert sent == [("go on", [f"job {chat} for\n the shop"])]
    monkeypatch.setattr(resume.Chats, "open", lambda self, sid: False)
    b = _agent(folder)
    monkeypatch.setattr(b, "run", lambda task, images=None: sent.append("wrong chat"))
    assert plain.repl(b, first_task="go on", once=True, **start) == 1 and len(sent) == 1


def test_an_exact_title_wins(folder):
    assert [c["title"] for c in resume.Chats(_agent(folder)).find("Job 2 for the  shop")] == ["job 2 for the shop"]
    rows = [{"id": "1", "title": "Add cart tests"}, {"id": "2", "title": "Cart"}]
    assert resume.Chats(None).find("cart", rows)[0]["id"] == "2"


@pytest.mark.parametrize("argv, conductor, worktrees", [
    ([], True, True), (["--no-worktrees"], True, False), (["--no-orchestrator"], False, None), (["--orchestrator", "--worktrees"], True, True)])
def test_the_terminal_chat_has_the_conductor(folder, monkeypatch, capsys, argv, conductor, worktrees):
    made, real = [], cli._conductor
    monkeypatch.setattr(cli, "_conductor", lambda *a, **k: made.append(real(*a, **k)) or made[-1])
    assert _start(folder, monkeypatch, capsys, *argv)[0] == 0
    assert bool(made) == conductor and (not made or made[0].worktrees == worktrees)
