"""vscode-extension/files.js: the files full screen reads."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

FILES = Path(__file__).resolve().parents[1] / "vscode-extension" / "files.js"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def js(cwd, expr):
    code = f"const f = require({json.dumps(str(FILES))}); Promise.resolve({expr}).then((x) => console.log(JSON.stringify(x)))"
    return json.loads(subprocess.run(["node", "-e", code], cwd=cwd, check=True, capture_output=True, text=True, timeout=30).stdout)


def test_only_short_text_is_read(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "bin").write_bytes(b"a\0b")
    (tmp_path / "long").write_text("\n" * 20000)
    (tmp_path / "crlf").write_bytes(b"a\r\nb\r\n")
    assert js(tmp_path, '["bin", "long", "app", "gone", "crlf"].map(f.readText)') == [None, None, None, None, "a\nb"]
