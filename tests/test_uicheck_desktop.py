"""The page's checks never reach the person's desktop: no notice, no window (scripts/uicheck/engine_env.mjs, page_start.mjs).
Stand-ins write down each call: systemctl, which names the real desktop to whoever finds the session, and notify-send."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux") or not shutil.which("node"), reason="needs node, and mentat's page runs on Linux and WSL")
ASK = """
import { anyPort, pageHome } from "./scripts/uicheck/page_start.mjs";
const [home, project] = process.argv.slice(1);
console.log(JSON.stringify([pageHome(process.cwd(), home, project, {}, "http://127.0.0.1:1"), anyPort(project)[1]]));
"""
SEND = "from mentat import starter, webnotify; print(webnotify.send('mentat', 'is waiting', {wsl}), starter.has_screen(starter.screen()))"


@pytest.fixture
def desk(tmp_path):
    """The person's session, what a check adds to its environment, and what runs in the check's own process first."""
    bin_, session, project = (tmp_path / x for x in ("bin", "session", "project"))
    for d in (bin_, session, project):
        d.mkdir()
    for name, does in {"systemctl": f'[ "$XDG_RUNTIME_DIR" = "{session}" ] || exit 1\necho DISPLAY=:0\necho DBUS_SESSION_BUS_ADDRESS=unix:path={session}/bus',
                       "notify-send": f'echo notice >> "{tmp_path}/calls"', "powershell.exe": f'echo windows >> "{tmp_path}/calls"'}.items():
        (bin_ / name).write_text(f"#!/bin/sh\n{does}\n")
        (bin_ / name).chmod(0o755)
    said = subprocess.run(["node", "--input-type=module", "-e", ASK, tmp_path / "home", project], cwd=ROOT, capture_output=True, text=True, timeout=30, check=True)
    env, first = json.loads(said.stdout)
    mine = {**os.environ, "PATH": f"{bin_}:/usr/bin:/bin", "XDG_RUNTIME_DIR": str(session), "PYTHONPATH": str(ROOT / "src")}

    def run(code, more):
        done = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env={**mine, **more}, capture_output=True, text=True, timeout=30, check=True)
        calls = tmp_path / "calls"
        got = calls.read_text().split() if calls.exists() else []
        calls.unlink(missing_ok=True)
        return done.stdout.split(), got
    return run, env, first


@pytest.mark.parametrize("screen", [{}, {"DISPLAY": ":0", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/x"}, {"WAYLAND_DISPLAY": "wayland-0"}])
def test_a_check_sends_no_notice_and_has_no_screen(desk, screen):
    run, env, _ = desk
    code = SEND.format(wsl=False)
    if "WAYLAND_DISPLAY" not in screen:  # that one names no bus, so nothing is sent either way
        assert run(code, screen) == (["True", "True"], ["notice"])  # the stand-ins work: without the check's environment it gets there
    assert run(code, {**screen, **env}) == (["False", "False"], [])


def test_a_check_under_wsl_does_not_reach_windows(desk):
    run, env, first = desk
    code = SEND.format(wsl=True)
    start = first.rindex("runpy.run_module(")  # here the page would start
    assert run(code, env)[1] == ["windows"]
    assert run(first[:start] + code, env)[1] == []
