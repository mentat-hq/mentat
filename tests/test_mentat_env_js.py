"""mentatEnv (vscode-extension/engine.js): VS Code started from the desktop has no ~/.local/bin, where uv is (#1308)."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from test_agent_stderr import JS

EXT = Path(__file__).resolve().parents[1] / "vscode-extension"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def node(code, env, *args):
    got = subprocess.run([shutil.which("node"), "-e", code, *args], env=env, capture_output=True, text=True, timeout=60)
    assert got.returncode == 0, got.stderr
    return json.loads(got.stdout)


def test_local_bin_is_first_on_the_path(tmp_path):
    cases = {
        "added": [{"PATH": "/usr/bin:/bin"}, "linux"],
        "whole": [{"PATH": "BIN2:/usr/bin"}, "linux"],
        "moved": [{"PATH": "/usr/bin:BIN:/bin"}, "linux"],
        "unset": [{}, "linux"],
        "empty": [{"PATH": ""}, "darwin"],
        "windows": [{"Path": "C:\\Windows;C:\\git"}, "win32"],
    }
    home = str(tmp_path)
    bin_ = f"{home}/.local/bin"
    text = json.dumps(cases).replace("BIN", bin_)
    code = (f"const e = require({json.dumps(str(EXT / 'engine.js'))}), out = {{}};"
            f"for (const [k, [base, os]] of Object.entries({text})) out[k] = e.mentatEnv({{ X: '1' }}, base, os);"
            "console.log(JSON.stringify(out));")
    got = node(code, {**os.environ, "HOME": home})
    assert got["added"] == {"PATH": f"{bin_}:/usr/bin:/bin", "X": "1"}
    assert got["whole"]["PATH"] == f"{bin_}:{bin_}2:/usr/bin"
    assert got["moved"]["PATH"] == f"{bin_}:/usr/bin:/bin"
    assert got["unset"]["PATH"] == got["empty"]["PATH"] == f"{bin_}:/usr/local/bin:/usr/bin:/bin"
    win = home.replace("/", "\\") + "\\.local\\bin"
    assert got["windows"] == {"Path": f"{win};C:\\Windows;C:\\git", "X": "1"}  # one key, as Windows spelled it


def test_try_pr_finds_a_uv_that_is_only_in_local_bin(tmp_path):
    bin_ = tmp_path / ".local" / "bin"
    bin_.mkdir(parents=True)
    (bin_ / "uv").write_text("#!/bin/sh\n")
    (bin_ / "mentat").write_text("""#!/bin/sh
command -v uv >/dev/null && echo '{"current": "found"}' || echo '{"error": "uv not found"}'
""")
    for f in bin_.iterdir():
        f.chmod(0o755)
    (tmp_path / "desktop").mkdir()  # the whole PATH of this VS Code: no uv in it
    env = {"HOME": str(tmp_path), "PATH": str(tmp_path / "desktop"), "MENTAT_MODEL_ENSURE": "off"}
    code = JS[:JS.index("provider._ensureProcess();")] + 'provider._mentatTry(["main"]).then((r) => { console.log(JSON.stringify(r)); process.exit(0); });'
    assert node(code, env, str(EXT / "extension.js")) == {"current": "found"}
