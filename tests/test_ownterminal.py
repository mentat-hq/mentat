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


MINE = {"DISPLAY": ":9", "LANG": "C.UTF-8", "LC_TIME": "de_DE.UTF-8", "SSH_AUTH_SOCK": "/run/user/1/agent"}
NOT = ("LD_PRELOAD", "LD_LIBRARY_PATH", "BASH_ENV", "ENV", "NODE_OPTIONS", "GIT_EXEC_PATH", "GIT_SSH_COMMAND", "ZDOTDIR", "GTK_MODULES", "QT_PLUGIN_PATH", "XDG_CONFIG_HOME",
       "XDG_DATA_DIRS", "PROMPT_COMMAND", "MENTAT_X", "PYTHONPATH", "WSLENV")


def test_only_what_is_known_to_be_harmless_goes_along(desk):
    tmp, _, _ = desk
    env = {"PATH": f"{tmp}/a; b/bin:{tmp}/more/bin:{tmp}/env/bin:.:/usr/bin", "VIRTUAL_ENV": f"{tmp}/env", **MINE, **dict.fromkeys(NOT, "/x")}
    got = ownterminal.clean({**env, "HOME": "/x", "SHELL": "/x", "XAUTHORITY": f"{tmp}/a; b/x", "LC_ALL": "/x"}, [tmp / "a; b", tmp / "more"])
    me = ownterminal.pwd.getpwuid(os.getuid())
    assert got == {**MINE, "PATH": "/usr/bin", "HOME": me.pw_dir, "SHELL": me.pw_shell, "USER": me.pw_name, "LOGNAME": me.pw_name}


@pytest.mark.parametrize("session", [True, False])
def test_the_window_gets_none_of_mentats_environment(desk, monkeypatch, session):
    """The login session starts it where there is one."""
    tmp, _, _ = desk
    for name in ("xterm", *(["systemd-run"] if session else [])):
        (tmp / "bin" / name).write_text(f"#!/bin/sh\n/usr/bin/env -0 > '{tmp}/{name}.env'; pwd > '{tmp}/{name}.at'; printf '%s\\n' \"$@\" > '{tmp}/{name}.said'\n")
        (tmp / "bin" / name).chmod(0o755)
    for name in NOT:
        if not name.startswith("LD_"):
            monkeypatch.setenv(name, str(tmp / "a; b"))
    monkeypatch.setenv("LD_LIBRARY_PATH", str(tmp / "a; b"))
    ownterminal.start([tmp / "a; b"])
    ran = "systemd-run" if session else "xterm"
    until((tmp / f"{ran}.said").exists)
    names = {line.partition("=")[0] for line in (tmp / f"{ran}.env").read_text().split("\0")}
    assert "DISPLAY" in names and not names & set(NOT)
    said = (tmp / f"{ran}.said").read_text().splitlines()
    if session:
        assert not (tmp / "xterm.said").exists() and f"--working-directory={tmp / 'a; b'}" in said and "--setenv=DISPLAY=:9" in said and said[-2:] == ["--", str(tmp / "bin/xterm")]
        assert {s.split("=")[1] for s in said if s.startswith("--setenv=")} <= set(ownterminal.SCREEN)
    else:
        assert (tmp / "xterm.at").read_text().strip() == str(tmp / "a; b")


def test_a_dollar_in_the_folders_name_stays_one(desk, monkeypatch):
    tmp, add, _ = desk
    add("systemd-run"), add("kitty")
    ran = []
    monkeypatch.setattr(ownterminal.subprocess, "run", lambda words, **more: ran.append(words) or ownterminal.subprocess.CompletedProcess(words, 0))
    (tmp / "${USER}").mkdir()
    ownterminal.start([tmp / "${USER}"])
    assert ran[0][-1] == f"--directory={tmp}/$${{USER}}" and f"--working-directory={tmp}/${{USER}}" in ran[0]


def test_a_folder_that_leads_elsewhere_now_is_refused(desk, monkeypatch):
    tmp, add, said = desk
    add("xterm"), (tmp / "link").symlink_to(tmp / "a; b")
    monkeypatch.setattr(ownterminal.tui, "is_trusted", lambda f: f == tmp / "trusted")
    with pytest.raises(ValueError, match="leads to another"):
        ownterminal.start([tmp / "link"])
    ownterminal._last[0] = 0.0
    (tmp / "trusted").mkdir(), (tmp / "link").unlink(), (tmp / "link").symlink_to(tmp / "trusted")
    ownterminal.start([tmp / "link"])
    until(said)


def test_in_wsl_windows_opens_it_and_a_name_that_would_be_more_words_is_refused(desk, monkeypatch):
    tmp, _, _ = desk
    ran, envs = [], []
    monkeypatch.setenv("WSLENV", "BASH_ENV/p"), monkeypatch.setenv("BASH_ENV", "/x")
    monkeypatch.setattr(ownterminal, "detect_os", lambda: "wsl"), monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu-24.04")
    monkeypatch.setattr(ownterminal.starter, "_powershell", lambda script, line, env: ran.append(line) or envs.append(env))
    with pytest.raises(ValueError, match="sign"):
        ownterminal.start([tmp / "a; b"])
    ownterminal._last[0] = 0.0
    with pytest.raises(ValueError, match="sign"):
        ownterminal.start([ownterminal.Path("/home/sam/\u201d")])
    ownterminal._last[0] = 0.0
    ownterminal.start([ownterminal.Path("/home/sam/dev/shop")])
    assert ran == ["-d Ubuntu-24.04 --cd /home/sam/dev/shop"] and envs[0]["WSL_DISTRO_NAME"] == "Ubuntu-24.04" and not {"WSLENV", "BASH_ENV"} & set(envs[0])
