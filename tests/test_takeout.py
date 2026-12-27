"""takeout.py on homes as VS Code leaves them (scripts/takeout_home.py, its files checked against VS Code 1.151)."""

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from mentat import settings, takeout, webstate

spec = importlib.util.spec_from_file_location("takeout_home", Path(__file__).parents[1] / "scripts/takeout_home.py")
homes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(homes)
KINDS = ["linux", "wsl", "code-server"]


SIDES, PHONE = takeout._sides, takeout._phone


@pytest.fixture
def home(tmp_path, monkeypatch):
    for name in ("WSL_DISTRO_NAME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "MENTAT_SETTINGS", "MENTAT_RUNS_THIS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(takeout, "_sides", SIDES)
    monkeypatch.setattr(takeout, "_phone", PHONE)
    home = tmp_path.resolve() / "h"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", f"{home}/bin:/usr/bin:/bin")
    monkeypatch.setattr(settings, "folder", lambda: home / ".config/mentat")
    monkeypatch.setattr(takeout.shutil, "which", lambda name: str(p) if (p := home / "bin" / name).exists() else None)
    real = subprocess.run  # there is no /mnt/c here
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: real(*a, **{**k, "cwd": None if k.get("cwd") == "/mnt/c" else k.get("cwd")}))
    return home


def _make(home, kind, monkeypatch):
    if kind == "wsl":
        monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu")
    return homes.make(home, kind)


def _files(home):
    return {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}


@pytest.mark.parametrize("kind", KINDS)
def test_everything_moves_and_then_the_extension_goes(home, kind, monkeypatch):
    _make(home, kind, monkeypatch)
    before = _files(home)
    assert takeout.run(kind == "wsl", dry=True)[0].startswith("Only a look") and _files(home) == before
    assert len(takeout.left(kind == "wsl")) == (3 if kind == "wsl" else 2)
    said = "\n".join(takeout.run(kind == "wsl"))
    assert homes.check(home) == [], said
    assert "stays in VS Code" not in said and "Still there" not in said
    calls = (home / "bin/calls").read_text().splitlines()
    assert len(calls) == (3 if kind == "wsl" else 2) and all("--uninstall-extension mentat.mentat-agent" in c for c in calls)
    if kind == "linux":
        assert calls[1] == "code --profile mentat dev --uninstall-extension mentat.mentat-agent-dev"
    if kind != "code-server":
        assert "/srv/x (auto)" in said
    assert "pinned only in the dev copy: review" in said and "swapped" in said and "infra" not in said
    after = _files(home)
    assert takeout.run(kind == "wsl") == [] == takeout.left(kind == "wsl") and _files(home) == after


def test_what_the_page_and_the_settings_file_have_already_wins(home, monkeypatch):
    _make(home, "linux", monkeypatch)
    page, etl = webstate.State(), home / "work/etl"
    page.project(etl, mode="edit", last=5)
    page.mark("pinnedStarters", "mine", True)
    settings.folder().mkdir(parents=True)
    settings.path().write_text('{"_fromVSCode": true, "model": "own:1b"}')  # seeded before its commands were
    takeout.run(False)
    assert page.project(etl) == {"mode": "edit", "last": 5} and page.names("pinnedStarters") == ["mine", "tests"]
    assert settings.load()["model"] == "own:1b" and settings.load()["allowCommands"] == ["make test", "echo // no comment"]


@pytest.mark.parametrize("broken", ["settings.json", "globalStorage/state.vscdb", "workspaceStorage/a1/state.vscdb", "workspaceStorage/a1/workspace.json"])
def test_with_something_unreadable_the_extension_stays(home, broken, monkeypatch):
    _make(home, "linux", monkeypatch)
    file = home / ".config/Code/User" / broken
    good = file.read_bytes()
    file.write_bytes(b"{ broken")
    said = takeout.run(False)
    assert "stays in VS Code" in said[-1] and str(file) in said[-1]
    assert not (home / "bin/calls").exists() and len(takeout.left(False)) == 2
    file.write_bytes(good)
    takeout.run(False)
    assert homes.check(home) == []


def test_without_the_code_program_only_mentats_own_folders_go(home, monkeypatch):
    _make(home, "linux", monkeypatch)
    (home / "bin/code").unlink()
    ext, away = home / ".vscode/extensions", home / "elsewhere"
    shutil.move(ext / "mentat.mentat-agent-dev-0.2.900", away)
    (ext / "mentat.mentat-agent-dev-0.2.900").symlink_to(away)
    said = "\n".join(takeout.run(False))
    assert "is a link" in said and away.is_dir() and not (ext / "mentat.mentat-agent-0.2.900").exists()
    assert (ext / "mentat.mentat-agent-theme-0.2.900").is_dir() and (ext / "other.thing-0.2.900").is_dir()


def test_a_failing_uninstall_is_said_and_a_command_mentat_runs_does_nothing(home, monkeypatch):
    _make(home, "linux", monkeypatch)
    monkeypatch.setenv("MENTAT_RUNS_THIS", "1")
    before = _files(home)
    assert "stays in VS Code" in takeout.run(False)[-1] and _files(home) == before
    monkeypatch.delenv("MENTAT_RUNS_THIS")
    (home / "bin/code").write_text("#!/bin/sh\necho no >&2\nexit 1\n")
    assert [x for x in takeout.run(False) if x.startswith("Still there")] == [
        "Still there: mentat.mentat-agent in VS Code. no", "Still there: mentat.mentat-agent-dev in VS Code, profile mentat dev. no"]


def test_without_vs_code_nothing_happens(home):
    assert takeout.run(False) == [] and list(home.iterdir()) == []


def test_the_script_makes_and_checks_the_same_home(tmp_path):
    def script(*more):
        return subprocess.run([sys.executable, spec.origin, str(tmp_path / "x"), *more], capture_output=True, text=True, check=False)
    assert json.loads(script().stdout)["settings"]["model"] == "qwen3.5:9b"
    assert script("--check").returncode == 1


def test_the_phones_page_with_vs_code_goes_too(home, monkeypatch):
    ran = []
    code = [1, 0]
    monkeypatch.setattr(subprocess, "run", lambda cmd, **k: ran.append(cmd) or subprocess.CompletedProcess(cmd, code.pop(0), "", "no bus"))
    units = home / ".config/systemd/user"
    (units / "mentat-web.service.wants").mkdir(parents=True)
    for name in ("mentat-web.service", "mentat-web-auth.service"):
        (units / name).write_text("[Unit]\n")
    assert "phone" in takeout._phone(dry=True)[0] and not ran and len(list(units.iterdir())) == 3
    assert "still runs: no bus" in takeout._phone(dry=False)[0] and len(list(units.iterdir())) == 3
    assert "tailscale serve" in takeout._phone(dry=False)[0] and not list(units.iterdir())
    assert ran[0][:4] == ["systemctl", "--user", "disable", "--now"] and takeout._phone(dry=False) == []
