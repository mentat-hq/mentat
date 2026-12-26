"""The headless UI check closes its browser by asking it to, also after Ctrl+C (#797)."""
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
CHROME = next((c for c in (os.environ.get("MENTAT_UICHECK_CHROME"), "/usr/bin/chromium", "/usr/bin/google-chrome",
                           "/opt/pw-browsers/chromium") if c and Path(c).is_file()), None)
pytestmark = pytest.mark.skipif(os.name != "posix" or not CHROME or not shutil.which("node"),
                                reason="needs node and a Chromium that is not a snap")


def _start(tmp_path, steps, killable=False):
    """Unless killable, the browser runs behind a script, so a kill never reaches it: like Chromium as a snap, only asking
    closes it."""
    seen = tmp_path / "args"
    chrome = tmp_path / "chrome"
    run = "exec " if killable else ""
    chrome.write_text(f'#!/bin/sh\necho "$@" > {seen}\n{run}"{CHROME}" "$@"\n')
    chrome.chmod(0o755)
    recipe = tmp_path / "r.json"
    recipe.write_text(json.dumps({"name": "r", "model": {}, "steps": steps}))
    proc = subprocess.Popen(["node", str(ROOT / "scripts/uicheck/run.mjs"), str(recipe), "--theme", "dark",
                             "--out", str(tmp_path / "out")], cwd=ROOT, start_new_session=True,
                            env={**os.environ, "MENTAT_UICHECK_CHROME": str(chrome)},
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return proc, seen


def _left(profile):
    """The browser's processes that are still there 5 s after the check ended (its helpers end just after it)."""
    end = time.time() + 5
    while True:
        r = subprocess.run(["pgrep", "-af", "--", f"user-data-dir={profile}"], capture_output=True, text=True)
        if not r.stdout or time.time() > end:
            return r.stdout.splitlines()
        time.sleep(0.1)


def _arg(seen, name, secs=60):
    end = time.time() + secs
    while time.time() < end:
        found = re.search(rf"--{name}=(\S+)", seen.read_text()) if seen.exists() else None
        if found:
            return found.group(1)
        time.sleep(0.05)
    raise AssertionError("the browser never started")


def _wait_open(port, secs=60):
    """A cold browser on a busy CI machine can take 30 s to open its port, and can't be asked anything before that."""
    end = time.time() + secs
    while time.time() < end:
        try:
            socket.create_connection(("127.0.0.1", int(port)), 1).close()
            return
        except OSError:
            time.sleep(0.05)
    raise AssertionError("the browser never opened its port")


@pytest.mark.parametrize("started", [False, True], ids=["while it starts", "during a run"])
def test_ctrl_c_leaves_no_browser(tmp_path, started):
    proc, seen = _start(tmp_path, [{"sleep": 60000}], killable=not started)
    profile = _arg(seen, "user-data-dir")
    if started:
        _wait_open(_arg(seen, "remote-debugging-port"))
    os.kill(proc.pid, signal.SIGINT)  # only the check itself: a terminal would also signal the browser
    out, _ = proc.communicate(timeout=30)
    left = _left(profile)
    subprocess.run(["pkill", "-9", "-f", "--", f"user-data-dir={profile}"])
    assert proc.returncode == 130, out
    assert left == [], out
    assert "still running" not in out


def test_a_finished_check_leaves_no_browser(tmp_path):
    proc, seen = _start(tmp_path, [{"sleep": 1}])
    out, _ = proc.communicate(timeout=120)
    assert "/1 passed" in out
    assert _left(_arg(seen, "user-data-dir")) == [], out
