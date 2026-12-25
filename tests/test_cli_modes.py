"""--hands-off and --auto-preset: the panel's mode switch from the command line (issue 415)."""
import argparse
import io
import json
from pathlib import Path

import pytest

from mentat import access, agent, cli, modes


def _agent(tmp_path: Path) -> agent.Agent:
    proj = tmp_path / "proj"
    proj.mkdir()
    return agent.Agent(proj, "m", agent.JsonUI(allow=[], out=io.StringIO()), enable_mcp=False)


def _chat(argv: list[str]) -> argparse.Namespace:
    return cli.build_parser().parse_args([cli.CHAT, *argv])


def test_flags_parse():
    a = _chat(["--hands-off", "/tmp/a", "--hands-off", "/tmp/b", "--auto-preset", "aggressive"])
    assert a.hands_off == ["/tmp/a", "/tmp/b"] and a.auto_preset == "aggressive"
    b = _chat([])
    assert b.hands_off == [] and b.auto_preset is None


def test_hands_off_starts_in_the_folder(tmp_path: Path):
    a = _agent(tmp_path)
    zone = tmp_path / "zone"
    zone.mkdir()
    assert cli._start_mode(a, argparse.Namespace(hands_off=[str(zone)], auto_preset=None)) == "hands-off"
    assert a.ws.ui.hands_off == [zone.resolve()] and a.ws.ui.auto_edit and not a.plan


def test_home_folder_is_refused_and_falls_back_to_edit(tmp_path: Path, capsys):
    a = _agent(tmp_path)
    assert cli._start_mode(a, argparse.Namespace(hands_off=[str(Path.home())], auto_preset=None)) == "edit"
    assert a.ws.ui.hands_off == [] and not a.ws.ui.auto_edit
    err = capsys.readouterr().err
    assert "home folder" in err and "edit mode" in err


def test_auto_preset_implies_auto(tmp_path: Path):
    a = _agent(tmp_path)
    assert cli._start_mode(a, argparse.Namespace(hands_off=[], auto_preset="aggressive")) == "auto"
    assert a.ws.ui.auto_edit and a.ws.ui.auto_preset["name"] == "aggressive"


def test_no_flags_leave_the_mode_alone(tmp_path: Path):
    a = _agent(tmp_path)
    assert cli._start_mode(a, argparse.Namespace(hands_off=[], auto_preset=None)) is None


def _terminal_chat(tmp_path: Path, monkeypatch, start: list[str], play) -> agent.Agent:
    """The terminal chat with its input box replaced: `play(box)` presses the keys, then the chat ends."""
    import sys

    from mentat import tui
    ui = agent.TerminalUI(allow=[], color=False)
    ui._yes = lambda question, kind="": False  # anything that asks is refused
    (tmp_path / "proj").mkdir()
    a = agent.Agent(tmp_path / "proj", "m", ui, enable_mcp=False, incognito=True)
    cli._start_mode(a, _chat(start))

    class Box:
        def __init__(self, switch, right, **kw):
            self.switch, self.right, self.typed = switch, right, []

        def read(self) -> str:
            if self.typed is not None:
                self.typed, lines = None, play(self) or []
                self.lines = iter(lines)
            try:
                return next(self.lines)
            except StopIteration:
                raise EOFError from None
    monkeypatch.setattr(tui, "InputBox", Box)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
    monkeypatch.setenv("TERM", "xterm")
    agent.repl(a)
    return a


@pytest.mark.parametrize("play", [lambda box: [box.switch(m) for m in ("ask", "edit")] and None,
                                  lambda box: ["/mode edit"]], ids=["shift+tab", "/mode edit"])
def test_leaving_hands_off_in_the_terminal_asks_again(tmp_path: Path, monkeypatch, play):
    zone = tmp_path / "zone"
    zone.mkdir()
    seen = []
    a = _terminal_chat(tmp_path, monkeypatch, ["--hands-off", str(zone)], lambda box: (seen.append(box.switch.mode), play(box))[1])
    assert not a.ui.approve_edit(str(zone / "x.py"), "+x")
    assert a.ws.ui.hands_off == [] and str(zone) not in a.messages[0]["content"]
    assert seen == ["hands-off"]  # the status line names it, not "auto"


def test_mode_edit_leaves_auto_too(tmp_path: Path, monkeypatch):
    a = _terminal_chat(tmp_path, monkeypatch, ["--auto-preset", "default"], lambda box: ["/mode edit"])
    assert not a.ui.approve_edit("x.py", "+x")


def test_shift_tab_back_to_auto_keeps_the_preset(tmp_path: Path, monkeypatch):
    a = _terminal_chat(tmp_path, monkeypatch, ["--auto-preset", "aggressive"],
                       lambda box: [box.switch(m) for m in ("ask", "edit", "auto")] and None)
    assert a.ws.ui.auto_edit and a.ws.ui.auto_preset["name"] == "aggressive"


def test_mode_command_for_scripts(tmp_path: Path):
    a = _agent(tmp_path)
    switch, zone = modes.Switch(a), tmp_path / "my zone"
    zone.mkdir()
    assert "ask mode" in switch.command("/mode ask") and a.plan
    assert switch.command("/mode auto Aggressive") == "Auto · Aggressive" and not a.plan
    assert a.ws.ui.auto_preset["name"] == "aggressive"
    assert "edit mode" in switch.command("/mode edit") and not a.ws.ui.auto_edit
    assert switch.command("/mode auto") == "Auto · Aggressive"  # the last used one
    assert "no preset 'nope'" in switch.command("/mode auto nope")
    on = switch.command(f"/mode hands-off '{zone}'")
    assert on.startswith("Hands-off in ") and on.endswith("/my zone") and a.ws.ui.hands_off == [zone.resolve()]
    assert "edit mode" in switch.command("/mode edit") and a.ws.ui.hands_off == []


def test_a_relative_folder_is_in_the_project(tmp_path: Path, monkeypatch):
    a = _agent(tmp_path)
    root = a.access.root
    (root / "build").mkdir()
    monkeypatch.chdir(root.parent)
    modes.Switch(a).command("/mode hands-off . build")
    assert a.ws.ui.hands_off == [root, root / "build"]


def test_piped_text_never_loosens_approvals(tmp_path: Path, monkeypatch):
    a = _agent(tmp_path)
    for line in ("/mode auto", "/mode auto aggressive", f"/mode hands-off '{a.access.root}'"):
        monkeypatch.setattr("sys.stdin", io.StringIO(line + "\n"))  # a file is no terminal
        agent.repl(a)
        assert modes.current(a) == "edit", line
    monkeypatch.setattr("sys.stdin", io.StringIO("/mode ask\n"))
    agent.repl(a)
    assert modes.current(a) == "ask"


@pytest.mark.parametrize("line", ["/mode", "/mode nope", "/mode ask now", "/mode hands-off", "/mode hands-off ~ {zone}",
                                  "/mode hands-off 'open"])
def test_a_wrong_mode_command_changes_nothing(tmp_path: Path, line):
    a = _agent(tmp_path)
    for mode in ("ask", "auto"):  # not edit: a refused mode falls back to that
        modes.apply_mode(a, mode)
        assert modes.Switch(a).command(line.format(zone=tmp_path)) and modes.current(a) == mode
        assert a.ws.ui.hands_off == []


def test_an_unknown_mode_loosens_nothing(tmp_path: Path):
    a = _agent(tmp_path)
    modes.apply_mode(a, "auto")
    modes.apply_mode(a, "no-such-mode", [str(tmp_path)])
    assert modes.current(a) == "edit" and a.ws.ui.hands_off == [] and not a.ws.ui.auto_edit


def test_folder_list_ticks_only_a_git_project(tmp_path: Path, monkeypatch):
    home, proj = tmp_path / "home", tmp_path / "home" / "proj"
    for d in (proj / ".git", home / "Downloads", home / ".cache", home / "photos"):
        d.mkdir(parents=True)
    listed = access.hands_off_folders(proj, home=home)
    assert [f["path"] for f in listed if f["on"]] == [str(proj)] and listed[0]["kind"] == "git"
    assert [f["path"] for f in listed] == [str(proj), str(home / "Downloads")]  # no /tmp, no ~/.cache: commands can write there anyway
    assert access.hands_off_folders(proj, ["~no-such-user/x"], home) == listed, "a pick that is gone counts for nothing"
    (proj / ".git").rmdir()
    assert not any(f["on"] for f in access.hands_off_folders(proj, home=home))
    again = access.hands_off_folders(proj, [str(home / "photos"), str(home), str(home / "gone")], home)
    assert [f["path"] for f in again if f["on"]] == [str(home / "photos")]  # the last pick wins; home and gone folders never show
    assert again[0]["path"] == str(home / "photos")


@pytest.mark.parametrize("ghost", [False, True])
def test_picked_folders_are_remembered_but_not_from_a_ghost_chat(tmp_path: Path, monkeypatch, ghost):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "zone").mkdir()
    (tmp_path / "proj").mkdir()
    a = agent.Agent(tmp_path / "proj", "m", agent.JsonUI(allow=[], out=io.StringIO()), enable_mcp=False, incognito=ghost)
    switch = modes.Switch(a)
    switch.pick("hands-off", None, [str(tmp_path / "zone")])
    assert a.ws.ui.hands_off == [(tmp_path / "zone").resolve()]
    assert [f["path"] for f in switch.folders() if f["on"]] == [str(tmp_path / "zone")]
    switch("edit")
    assert [f["path"] for f in switch.folders() if f["on"]] == ([] if ghost else [str(tmp_path / "zone")])


def test_short_folder_names_keep_the_end(monkeypatch):
    monkeypatch.setenv("HOME", "/home/me")
    assert modes.short("/home/me/dev/shop") == "~/dev/shop" and modes.short("/tmp") == "/tmp"
    assert modes.short("/home/me/work/clients/client-01/photos") == "…/client-01/photos"
    assert modes.short("/srv/" + "x" * 40) == "…/" + "x" * 21 + "…"


def test_a_picked_download_folder_keeps_its_warning_and_bad_files_do_no_harm(tmp_path: Path):
    home, proj = tmp_path / "home", tmp_path / "proj"
    (home / "Downloads").mkdir(parents=True)
    proj.mkdir()
    first = access.hands_off_folders(proj, [str(home / "Downloads")], home)[0]
    assert first["on"] and first["kind"] == "download" and "undone" in first["why"]
    acc = access.Access(proj, home=home)
    for bad in (None, [], "/tmp", {str(proj.resolve()): "/tmp"}):
        acc._save({"hands_off_folders": bad})
        assert acc.hands_off_picked() == [] and acc.hands_off_picked([str(proj)]) == [str(proj)] == acc.hands_off_picked()


def test_folders_ticked_under_the_old_name_are_kept(tmp_path: Path):
    """The saved ticks of every project were in "worm_folders" until Dec 2026."""
    a = _agent(tmp_path)
    store, here = a.access.store, str(a.access.root)
    store.parent.mkdir(parents=True, exist_ok=True)
    old = {"worm_folders": {here: ["/srv/shop"], "/other": ["/srv/x"]}, "allowed_commands": ["ls"]}
    store.write_text(json.dumps(old))
    assert a.access.hands_off_picked() == ["/srv/shop"]
    store.write_text(json.dumps({**old, "hands_off_folders": {here: ["/srv/newer"]}}))  # an older mentat ran in between
    assert a.access.hands_off_picked() == ["/srv/newer"]
    a.access.hands_off_picked(["/srv/new"])
    assert json.loads(store.read_text()) == {"hands_off_folders": {here: ["/srv/new"], "/other": ["/srv/x"]}, "allowed_commands": ["ls"]}
