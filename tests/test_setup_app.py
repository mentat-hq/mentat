"""What setup, update, doctor and uninstall say and do about mentat's page (cli.setup_app). Nothing real is touched."""
import sys
from types import SimpleNamespace

import pytest

if not sys.platform.startswith("linux"):
    pytest.skip("mentat's page runs on Linux and WSL", allow_module_level=True)

from mentat import cli, engine, starter
from mentat.system import Runner


@pytest.fixture
def pc(monkeypatch):
    it = SimpleNamespace(entry=False, boots=[], declined=False, taken={}, running=None, gone="", saved={}, typed=[])

    def install(wsl):
        it.entry = True
        return ["in your apps"]

    def boot(on=None):
        if on is not None:
            it.boots.append(on)
            it.gone = ""
        return bool(it.boots)
    for name, fake in {"install": install, "installed": lambda wsl: it.entry, "boot": boot, "declined": lambda: it.declined, "gone": lambda: it.gone,
                       "running": lambda: it.running, "who_has": lambda port, wsl: it.taken.get(port), "suggest": lambda: 7676,
                       "tab_only": lambda: False,
                       "remove": lambda wsl: ["out of your apps"]}.items():
        monkeypatch.setattr(starter, name, fake)
    monkeypatch.setattr(cli.settings, "save", it.saved.update)
    monkeypatch.setattr("builtins.input", lambda prompt: it.typed.pop(0))
    return it


def test_the_app_goes_in_and_starts_with_the_computer(pc, capsys):
    cli.setup_app(Runner(), SimpleNamespace(os="linux"))
    assert pc.entry and pc.boots == [True] and pc.saved == {} and "mentat web --boot off" in capsys.readouterr().out
    pc.boots, pc.declined = [], True  # they turned it off: an update leaves it off
    cli.setup_app(Runner(), SimpleNamespace(os="linux"))
    pc.declined = False
    cli.setup_app(Runner(), SimpleNamespace(os="wsl"))
    assert pc.boots == []


def test_an_update_says_only_what_is_new_or_wrong(pc, capsys, monkeypatch):
    cli.setup_app(Runner(), SimpleNamespace(os="linux"), quiet=True)
    assert "in your apps" not in (said := capsys.readouterr().out) and "mentat web --boot off" in said  # the start is new
    cli.setup_app(Runner(), SimpleNamespace(os="linux"), quiet=True)
    assert capsys.readouterr().out == "" and pc.boots == [True, True]  # still repaired
    monkeypatch.setattr(starter, "installed", lambda wsl: False)
    cli.setup_app(Runner(), SimpleNamespace(os="linux"), quiet=True)
    assert "[warn] in your apps" in capsys.readouterr().out
    assert cli._where(SimpleNamespace(os="linux")) == ""


def test_setup_says_when_there_is_only_a_tab(pc, capsys, monkeypatch):
    monkeypatch.setattr(starter, "tab_only", lambda: True)
    cli.setup_app(Runner(), SimpleNamespace(os="linux"))
    assert "a window of its own" in capsys.readouterr().out
    cli.setup_app(Runner(), SimpleNamespace(os="linux"), quiet=True)
    cli.setup_app(Runner(), SimpleNamespace(os="wsl"))
    assert "a window of its own" not in capsys.readouterr().out


def test_a_dry_run_and_other_systems_change_nothing(pc, capsys):
    assert cli.main(["setup", "--app-only", "--dry-run"]) == 0 and "would add mentat to your apps" in capsys.readouterr().out
    cli.setup_app(Runner(), SimpleNamespace(os="windows"))
    assert not pc.entry and pc.boots == []


@pytest.mark.parametrize("ask, typed, port", [(False, [], 7676), (True, [""], 7676), (True, ["x", "80", "6767", "8123"], 8123)])
def test_a_port_that_is_taken_gets_a_suggestion(pc, capsys, ask, typed, port):
    pc.taken, pc.typed = {6767: "Spotify"}, list(typed)
    cli.setup_app(Runner(), SimpleNamespace(os="linux"), ask=ask)
    assert pc.saved == {"webPort": port} and pc.typed == []
    out = capsys.readouterr().out
    assert "Spotify uses port 6767" in out and f"uses port {port}" in out


def test_mentats_own_page_on_the_port_is_no_clash(pc):
    pc.taken, pc.running = {6767: "mentat"}, 6767
    cli.setup_app(Runner(), SimpleNamespace(os="linux"))
    assert pc.saved == {}


def test_doctor_looks_at_the_app_and_its_port(pc, capsys):
    assert cli._doctor_app(False, fix=False) == 1 and "mentat doctor --fix" in capsys.readouterr().out
    assert cli._doctor_app(False, fix=True) == 0
    pc.taken = {6767: "Spotify"}
    assert cli._doctor_app(True, fix=False) == 0 and "port 7676 is free" in capsys.readouterr().out
    pc.taken[7676] = ""
    assert cli._doctor_app(False, fix=False) == 1 and "Spotify uses 6767, another program uses 7676" in capsys.readouterr().out
    pc.running = 7676
    assert cli._doctor_app(False, fix=False) == 0 and "answers on port 7676" in capsys.readouterr().out


def test_doctor_repairs_a_start_whose_program_is_gone(pc, capsys):
    pc.entry, pc.boots, pc.gone = True, [True], "/gone/mentat"
    assert cli._doctor_app(False, fix=False) == 1 and "/gone/mentat" in (said := capsys.readouterr().out) and "doctor --fix" in said
    assert "starts with the computer: yes" not in said
    assert cli._doctor_app(False, fix=True) == 0 and pc.boots == [True, True] and "starts with the computer: yes" in capsys.readouterr().out
    pc.boots, pc.gone = [], "/gone/mentat"  # turned off: nothing to repair, and it stays off
    assert cli._doctor_app(False, fix=True) == 0 and pc.boots == []


def test_doctor_on_windows_passes_its_options_on(monkeypatch, capsys):
    monkeypatch.setattr(cli, "detect", lambda: cli.Machine("windows", None, None, 16))
    monkeypatch.setattr(cli.windows, "select_distro", lambda: "Ubuntu")
    monkeypatch.setattr(cli.windows, "distros", lambda: ["Ubuntu"])
    monkeypatch.setattr(cli.windows, "wsl_probe", lambda: "")
    assert cli.main(["doctor", "--fix"]) == 0 and "mentat doctor --fix" in capsys.readouterr().out
    assert cli.main(["doctor"]) == 0 and "--fix" not in capsys.readouterr().out


def test_off_and_on(pc, monkeypatch, capsys):
    assert cli.main(["web", "--boot", "off"]) == 0 and cli.main(["web", "--boot", "on"]) == 0 and pc.boots == [False, True]
    monkeypatch.setenv("MENTAT_RUNS_THIS", "1")
    assert cli.main(["web", "--boot", "on"]) == 1 and pc.boots == [False, True] and "a command that mentat runs" in capsys.readouterr().out


@pytest.fixture
def window(pc, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setattr(cli, "detect_os", lambda: "linux")
    monkeypatch.setattr(cli.demo, "DEFAULT_PATH", tmp_path / "mentat-demo")
    it = SimpleNamespace(asked=[], opened=[], stayed=[], where=None, starts=True)

    def ask(folders=()):
        it.asked.append(list(folders))
        return "http://m1.localhost:6767/#x\n" + (it.where or ", ".join(map(str, folders)))
    for name, fake in {"ask": ask, "start": lambda: it.starts, "open_window": lambda address, wsl: it.opened.append(address) or True,
                       "stay": lambda: it.stayed.append(1)}.items():
        monkeypatch.setattr(starter, name, fake)
    return it


def test_the_icon_opens_a_window_and_asks_nothing(window, monkeypatch, capsys, tmp_path):
    monkeypatch.chdir(tmp_path)  # the home folder is no project
    assert cli.main(["web", "--app"]) == 0 and window.asked == [[]] and window.opened == ["http://m1.localhost:6767/#x"]
    (tmp_path / "work").mkdir()
    assert cli.main(["web", "--app", "--dir", "work"]) == 1 and "trust" in capsys.readouterr().out and len(window.opened) == 1
    monkeypatch.setattr(cli, "detect_os", lambda: "wsl")
    assert cli.main(["web", "--app"]) == 0 and window.stayed == [1]
    window.starts = False
    assert cli.main(["web", "--app"]) == 1 and "mentat web" in capsys.readouterr().out and len(window.opened) == 2


def test_the_demo_opens_in_the_page(window, capsys, tmp_path):
    shop = (tmp_path / "mentat-demo").resolve()
    assert cli.main(["demo"]) == 0 == cli.main(["demo"]) and window.asked == [[shop], [shop]] and "TRY.md" in capsys.readouterr().out
    window.where = "/work"  # a run is going on there
    assert cli.main(["demo"]) == 0 and "busy in /work" in capsys.readouterr().out
    assert cli.main(["demo", "--no-open"]) == 0 and len(window.opened) == 3


def test_a_folder_that_only_has_the_demos_name_is_not_trusted(window, capsys, tmp_path):
    (tmp_path / "mentat-demo").mkdir()
    (tmp_path / "mentat-demo" / "theirs.py").touch()
    assert cli.main(["demo"]) == 0 and window.asked == [] and "In a terminal" in capsys.readouterr().out


def test_uninstall_takes_the_app_out(pc, monkeypatch, capsys):
    monkeypatch.setattr(cli.offline, "turn_off", lambda r, keep: None)
    monkeypatch.setattr(engine, "uninstall", lambda: None)
    assert cli.main(["uninstall", "--yes", "--dry-run"]) == 0 and "out of your apps" not in capsys.readouterr().out
    assert cli.main(["uninstall", "--yes"]) == 0 and "out of your apps" in capsys.readouterr().out
