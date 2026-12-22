"""--shai-hulud and --auto-preset: the panel's mode switch from the command line (issue 415)."""
import argparse
import io
from pathlib import Path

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
