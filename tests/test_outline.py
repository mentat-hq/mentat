"""outline tool, replace_lines and the code map (issue #67)."""

from __future__ import annotations

from pathlib import Path

from mentat import agent, outline
from test_agent import FakeUI

JS = '''const vscode = require("vscode");

function activate(context) {
  const p = new Provider();
}

class Provider {
  constructor() {
    this.x = 1;
  }

  async _onMessage(msg) {
    if (msg.type === "a") {
      return 1;
    }
  }

  _getHtml() {
    return `<!DOCTYPE html>
<html><head>
<style>
''' + "\n".join(f"  .c{i} {{ color: red; }}" for i in range(10)) + '''
</style>
</head><body>
<script>
  function render(state) {
    const s = "}";
    return s;
  }
''' + "\n".join(f"  // filler {i}" for i in range(20)) + '''
</script>
</body></html>`;
  }
}

module.exports = { activate };
'''

PY = '''import os


class Agent:
    def run(self):
        return 1

    def _run(self):
        return 2


def helper():
    pass
'''


def test_outline_js_finds_classes_methods_and_template_region():
    out = outline.outline("ext.js", JS)
    lines = JS.splitlines()
    assert "function activate" in out
    assert "class Provider" in out
    assert "method _onMessage" in out and "method _getHtml" in out
    assert "template literal (HTML page)" in out
    assert "CSS" in out and "JS" in out
    assert "function render" in out and "(in template)" in out
    assert "method if" not in out  # keywords aren't methods
    start = lines.index("class Provider {") + 1
    end = len(lines) - 2  # closing brace of the class
    assert f"{start}-{end}" in out and lines[end - 1] == "}"


def test_outline_python_and_range_filter():
    out = outline.outline("a.py", PY)
    assert "4-9" in out and "class Agent" in out
    assert "method run" in out and "def helper" in out
    only = outline.outline("a.py", PY, start=8, end=20)
    assert "class Agent" not in only and "method _run" in only and "def helper" in only


def test_outline_tool_and_read_file_hint(tmp_path: Path):
    (tmp_path / "big.js").write_text(JS + "\n".join(f"// {i}" for i in range(600)))
    ws = agent.Workspace(tmp_path.resolve(), FakeUI())
    assert "class Provider" in ws.outline("big.js")
    assert "call outline(path='big.js')" in ws.read_file("big.js")
    names = {t["function"]["name"] for t in agent.READ_TOOLS + agent.WRITE_TOOLS}
    assert {"outline", "replace_lines"} <= names


def test_replace_lines_guard_and_shift(tmp_path: Path):
    f = tmp_path / "a.py"
    f.write_text("a = 1\nb = 2\nc = 3\nd = 4\n")
    ws = agent.Workspace(tmp_path.resolve(), FakeUI())
    ws.ensure_branch = lambda: (True, "")  # type: ignore[method-assign]
    stale = ws.replace_lines("a.py", 2, 2, "c = 3", "x = 9")
    assert stale.startswith("error: nothing written") and "line(s) [3]" in stale
    assert f.read_text() == "a = 1\nb = 2\nc = 3\nd = 4\n"
    ok = ws.replace_lines("a.py", 2, 3, "  2 b = 2", "b = 20\nb2 = 21\nc = 30")
    assert ok.startswith("updated") and "moved by +1" in ok
    assert f.read_text() == "a = 1\nb = 20\nb2 = 21\nc = 30\nd = 4\n"
    ws.replace_lines("a.py", 2, 3, "b = 20", "")
    assert f.read_text() == "a = 1\nc = 30\nd = 4\n"
    assert "out of range" in ws.replace_lines("a.py", 9, 9, "x", "y")


def test_replace_in_file_names_missing_symbol(tmp_path: Path):
    (tmp_path / "ext.js").write_text(JS)
    ws = agent.Workspace(tmp_path.resolve(), FakeUI())
    miss = ws.replace_in_file("ext.js", "  openSettings() {\n    this._getSettingsHtml();", "x")
    assert "openSettings, _getSettingsHtml does not exist" in miss and "outline(path='ext.js')" in miss
    real = ws.replace_in_file("ext.js", "  _getHtml() {\n  nope", "x")
    assert "does not exist" not in real


def test_repo_map_puts_big_source_files_first_with_methods(tmp_path: Path):
    for i in range(30):
        (tmp_path / "bench").mkdir(exist_ok=True)
        (tmp_path / "bench" / f"b{i}.py").write_text("".join(f"def f{k}():\n    pass\n" for k in range(12)))
    ext = tmp_path / "vscode-extension"
    ext.mkdir()
    (ext / "extension.js").write_text(JS + "\n".join(f"// {i}" for i in range(600)))
    smap = agent.repo_map(tmp_path)
    first = smap.splitlines()[2]
    assert first.startswith("  vscode-extension/extension.js (") and "BIG" in first
    assert "class Provider:" in first and "_getHtml:" in first and "template literal (HTML page)" in first
    assert len(smap) < 3300


def test_replace_lines_drops_short_read_file_numbers(tmp_path: Path):
    """Dec 18 (PR 215 review): '   55 \\n   56 READ_TOOLS = [' went into agent.py with its numbers."""
    f = tmp_path / "a.py"
    f.write_text("".join(f"x{i} = {i}\n" for i in range(1, 55)) + "\n\nREAD_TOOLS = [\n]\n")
    ws = agent.Workspace(tmp_path.resolve(), FakeUI())
    ws.ensure_branch = lambda: (True, "")  # type: ignore[method-assign]
    out = ws.replace_lines("a.py", 55, 57, "   55 ", "   55 \n   56 READ_TOOLS = [")
    assert out.startswith("updated"), out
    assert f.read_text().endswith("x54 = 54\n\nREAD_TOOLS = [\n]\n")
    g = tmp_path / "list.txt"
    g.write_text("fruit\nnone\n")
    assert ws.replace_lines("list.txt", 2, 2, "none", "7 apples").startswith("updated")  # not its line number
    assert g.read_text() == "fruit\n7 apples\n"
