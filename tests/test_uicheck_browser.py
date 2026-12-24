"""The headless UI check closes its browser by asking it to, also after Ctrl+C (#797)."""
import json
import os
import re
import shutil
import signal
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
CHROME = next((c for c in (os.environ.get("MENTAT_UICHECK_CHROME"), "/usr/bin/chromium", "/usr/bin/google-chrome",
                           "/opt/pw-browsers/chromium") if c and Path(c).is_file()), None)
pytestmark = pytest.mark.skipif(os.name != "posix" or not CHROME or not shutil.which("node"),
                                reason="needs node and a Chromium that is not a snap")


def _start(tmp_path, steps):
    """The browser runs behind a script, so a kill never reaches it: like the snap on odin, only asking closes it."""
    seen = tmp_path / "args"
    chrome = tmp_path / "chrome"
    chrome.write_text(f'#!/bin/sh\necho "$@" > {seen}\n"{CHROME}" "$@"\n')
    chrome.chmod(0o755)
    recipe = tmp_path / "r.json"
    recipe.write_text(json.dumps({"name": "r", "model": {}, "steps": steps}))
    proc = subprocess.Popen(["node", str(ROOT / "scripts/uicheck/run.mjs"), str(recipe), "--theme", "dark",
                             "--out", str(tmp_path / "out")], cwd=ROOT, start_new_session=True,
                            env={**os.environ, "MENTAT_UICHECK_CHROME": str(chrome)},
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return proc, seen


def _left(profile):
    r = subprocess.run(["pgrep", "-f", "--", f"user-data-dir={profile}"], capture_output=True, text=True)
    return r.stdout.split()


def _profile(seen, deadline):
    while time.time() < deadline:
        found = re.search(r"--user-data-dir=(\S+)", seen.read_text()) if seen.exists() else None
        if found:
            return found.group(1)
        time.sleep(0.05)
    raise AssertionError("the browser never started")


@pytest.mark.parametrize("wait", [0, 3], ids=["while it starts", "during a run"])
def test_ctrl_c_leaves_no_browser(tmp_path, wait):
    proc, seen = _start(tmp_path, [{"sleep": 60000}])
    profile = _profile(seen, time.time() + 60)
    time.sleep(wait)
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
    assert _left(_profile(seen, time.time() + 1)) == [], out
