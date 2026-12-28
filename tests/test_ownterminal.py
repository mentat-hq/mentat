"""The button to the person's own terminal (src/mentat/ownterminal.py)."""
import json
import os
import sys
import time

import pytest

from mentat import ownterminal, terminal
from mentat.webstate import State
from mentat import webhost
from test_webhost import until


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """A computer with these programs, each of which writes down how it was started."""
    monkeypatch.setattr(terminal.Terminal, "ON", True)
    monkeypatch.setattr(ownterminal, "PLACES", str(tmp_path / "bin")), monkeypatch.setattr(ownterminal, "_last", [0.0])
    monkeypatch.setattr(ownterminal, "detect_os", lambda: "linux")
    monkeypatch.setenv("DISPLAY", ":9"), monkeypatch.setenv("XDG_CURRENT_DESKTOP", "ubuntu:GNOME")
    (tmp_path / "bin").mkdir(), (tmp_path / "a; b").mkdir()

    def add(name):
        (tmp_path / "bin" / name).write_text(f"#!{sys.executable}\nimport json, os, sys\nopen({str(tmp_path / 'said')!r}, 'a').write(json.dumps([os.path.basename(sys.argv[0]), sys.argv[1:], os.getcwd()]) + '\\n')\n")
        (tmp_path / "bin" / name).chmod(0o755)

    def said():
        return [json.loads(line) for line in (tmp_path / "said").read_text().splitlines()] if (tmp_path / "said").exists() else []

    return tmp_path, add, said


def test_it_opens_once_in_the_projects_folder_whatever_the_page_sends(desk, monkeypatch):
    tmp, add, said = desk
    add("gnome-terminal")
    host = webhost.Host([tmp / "a; b"], lambda m: None, [sys.executable, "-c", "input()"], State(tmp / "state.json"))
    try:
        for _ in range(3):
            host.on_message({"type": "term_own", "folder": "/", "command": "touch x"})
        until(said)
        time.sleep(0.3)
        assert said() == [["gnome-terminal", [f"--working-directory={tmp / 'a; b'}"], str(tmp / "a; b")]]
    finally:
        host.close()


def test_the_desktops_own_one_comes_first_and_only_from_the_systems_folders(desk, monkeypatch):
    tmp, add, _ = desk
    assert not ownterminal.there()
    (tmp / "venv").mkdir(), (tmp / "venv/xterm").write_text("#!/bin/sh\n"), (tmp / "venv/xterm").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp / 'venv'}:{os.environ['PATH']}")
    assert not ownterminal.there()
    for name in ("xterm", "alacritty", "konsole"):
        add(name)
    at = str(tmp / "bin")
    assert ownterminal.command(tmp, {}) == [f"{at}/konsole", "--workdir", str(tmp)]
    (tmp / "bin/konsole").unlink()
    assert ownterminal.command(tmp, {"XDG_CURRENT_DESKTOP": "KDE"}) == [f"{at}/alacritty", "--working-directory", str(tmp)]
    (tmp / "bin/alacritty").unlink()
    assert ownterminal.command(tmp, {}) == [f"{at}/xterm"] and ownterminal.there()
    monkeypatch.delenv("DISPLAY"), monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setattr(ownterminal.starter, "screen", lambda: {})
    assert not ownterminal.there()


def test_what_mentats_own_start_put_there_stays_out(desk):
    tmp, _, _ = desk
    env = {"PATH": f"{tmp}/a; b/bin:{tmp}/env/bin:.:/usr/bin", "VIRTUAL_ENV": f"{tmp}/env", "MENTAT_X": "1", "PYTHONPATH": "x", "DISPLAY": ":9"}
    assert ownterminal.clean(env, tmp / "a; b") == {"PATH": "/usr/bin", "DISPLAY": ":9"}


def test_in_wsl_windows_opens_it_and_a_name_that_would_be_more_words_is_refused(desk, monkeypatch):
    tmp, _, _ = desk
    ran = []
    monkeypatch.setattr(ownterminal, "detect_os", lambda: "wsl"), monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu-24.04")
    monkeypatch.setattr(ownterminal.starter, "_powershell", lambda script, line: ran.append(line))
    with pytest.raises(ValueError, match="sign"):
        ownterminal.start(tmp / "a; b")
    ownterminal._last[0] = 0.0
    with pytest.raises(ValueError, match="sign"):
        ownterminal.start(ownterminal.Path("/home/sam/\u201d"))
    ownterminal._last[0] = 0.0
    ownterminal.start(ownterminal.Path("/home/sam/dev/shop"))
    assert ran == ["-d Ubuntu-24.04 --cd /home/sam/dev/shop"]
