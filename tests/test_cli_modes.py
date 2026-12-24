"""--shai-hulud and --auto-preset: the panel's mode switch from the command line (issue 415)."""
import argparse
import io
from pathlib import Path

import pytest

from mentat import agent, cli


def _agent(tmp_path: Path) -> agent.Agent:
    proj = tmp_path / "proj"
    proj.mkdir()
    return agent.Agent(proj, "m", agent.JsonUI(allow=[], out=io.StringIO()), enable_mcp=False)


def _chat(argv: list[str]) -> argparse.Namespace:
    return cli.build_parser().parse_args([cli.CHAT, *argv])


def test_flags_parse():
    a = _chat(["--shai-hulud", "/tmp/a", "--shai-hulud", "/tmp/b", "--auto-preset", "aggressive"])
    assert a.shai_hulud == ["/tmp/a", "/tmp/b"] and a.auto_preset == "aggressive"
    b = _chat([])
    assert b.shai_hulud == [] and b.auto_preset is None


def test_shai_hulud_starts_in_the_folder(tmp_path: Path):
    a = _agent(tmp_path)
    zone = tmp_path / "zone"
    zone.mkdir()
    assert cli._start_mode(a, argparse.Namespace(shai_hulud=[str(zone)], auto_preset=None)) == "shai-hulud"
    assert a.ws.ui.worm == [zone.resolve()] and a.ws.ui.auto_edit and not a.plan


def test_home_folder_is_refused_and_falls_back_to_edit(tmp_path: Path, capsys):
    a = _agent(tmp_path)
    assert cli._start_mode(a, argparse.Namespace(shai_hulud=[str(Path.home())], auto_preset=None)) == "edit"
    assert a.ws.ui.worm == [] and not a.ws.ui.auto_edit
    err = capsys.readouterr().err
    assert "home folder" in err and "edit mode" in err


def test_auto_preset_implies_auto(tmp_path: Path):
    a = _agent(tmp_path)
    assert cli._start_mode(a, argparse.Namespace(shai_hulud=[], auto_preset="aggressive")) == "auto"
    assert a.ws.ui.auto_edit and a.ws.ui.auto_preset["name"] == "aggressive"


def test_no_flags_leave_the_mode_alone(tmp_path: Path):
    a = _agent(tmp_path)
    assert cli._start_mode(a, argparse.Namespace(shai_hulud=[], auto_preset=None)) is None


def _terminal_chat(tmp_path: Path, monkeypatch, start: list[str], play) -> agent.Agent:
    """The terminal chat with its input box replaced: `play(box)` presses the keys, then the chat ends."""
    import sys

    from mentat import tui
    ui = agent.TerminalUI(allow=[], color=False)
    ui._yes = lambda question: False  # anything that asks is refused
    (tmp_path / "proj").mkdir()
    a = agent.Agent(tmp_path / "proj", "m", ui, enable_mcp=False, incognito=True)
    cli._start_mode(a, _chat(start))

    class Box:
        def __init__(self, mode, right, on_mode, **kw):
            self.mode, self.right, self.on_mode, self.typed = mode, right, on_mode, []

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


@pytest.mark.parametrize("play", [lambda box: [box.on_mode(m) for m in ("ask", "edit")] and None,
                                  lambda box: ["/act"]], ids=["shift+tab", "/act"])
def test_leaving_shai_hulud_in_the_terminal_asks_again(tmp_path: Path, monkeypatch, play):
    zone = tmp_path / "zone"
    zone.mkdir()
    seen = []
    a = _terminal_chat(tmp_path, monkeypatch, ["--shai-hulud", str(zone)], lambda box: (seen.append(box.mode), play(box))[1])
    assert not a.ui.approve_edit(str(zone / "x.py"), "+x")
    assert a.ws.ui.worm == [] and str(zone) not in a.messages[0]["content"]
    assert seen == ["shai-hulud"]  # the status line names it, not "auto"


def test_act_leaves_auto_too(tmp_path: Path, monkeypatch):
    a = _terminal_chat(tmp_path, monkeypatch, ["--auto-preset", "default"], lambda box: ["/act"])
    assert not a.ui.approve_edit("x.py", "+x")


def test_shift_tab_back_to_auto_keeps_the_preset(tmp_path: Path, monkeypatch):
    a = _terminal_chat(tmp_path, monkeypatch, ["--auto-preset", "aggressive"],
                       lambda box: [box.on_mode(m) for m in ("ask", "edit", "auto")] and None)
    assert a.ws.ui.auto_edit and a.ws.ui.auto_preset["name"] == "aggressive"
