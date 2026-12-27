"""The code editor of mentat's page, in a real browser (scripts/uicheck/editor.mjs says what is checked)."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
CHROME = next((c for c in (os.environ.get("MENTAT_UICHECK_CHROME"), "/usr/bin/chromium", "/usr/bin/google-chrome",
                           "/opt/pw-browsers/chromium") if c and Path(c).is_file()), None)


@pytest.mark.skipif(os.name != "posix" or not CHROME or not shutil.which("node"), reason="needs node and a Chromium that is not a snap")
def test_the_editor_types_suggests_finds_and_keeps_the_cursor():
    r = subprocess.run(["node", ROOT / "scripts/uicheck/editor.mjs"], capture_output=True, text=True, timeout=180,
                       env={**os.environ, "MENTAT_UICHECK_CHROME": CHROME, "PYTHON": sys.executable})
    assert r.returncode == 0, r.stdout + r.stderr
