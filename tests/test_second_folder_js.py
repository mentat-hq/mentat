"""vscode-extension/extension.js: how a file is named to the agent when it is in the project, or outside it."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

EXT = Path(__file__).resolve().parents[1] / "vscode-extension"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def named(root, ctx, files):
    """What the starter's prompt says about `files`: the open one, or VS Code's problems in them."""
    src = (EXT / "extension.js").read_text()
    method = src[src.index("  _named(file) {"):src.index("  /* Context page (src/mentat/context.py)")]
    starter = src[src.index("function starterContext("):src.index("// mentat.historyKeep")]
    code = f"""const path = require("path"), files = require({json.dumps(str(EXT / "files.js"))}), uris = {json.dumps(files)}.map((fsPath) => ({{ fsPath }}));
      const problem = {{ severity: 0, message: "bad", range: {{ start: {{ line: 2 }} }} }};
      const vscode = {{ DiagnosticSeverity: {{ Error: 0, Warning: 1 }}, window: {{ activeTextEditor: {{ document: {{ uri: uris[0] }} }} }},
        languages: {{ getDiagnostics: () => uris.map((u) => [u, [problem]]) }} }};
      const folders = {{ open: () => [{json.dumps(root)}], linked: () => ({{}}) }};
      class P {{ {method} }} P.prototype._root = () => {json.dumps(root)}; P.prototype._worksIn = folders.open; P.prototype._projects = () => ({{}}); const p = new P();
      {starter} process.stdout.write(starterContext({json.dumps(ctx)}, "Go.", (uri) => p._named(uri.fsPath)));"""
    return subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=30, check=True).stdout


@pytest.mark.parametrize("file, name", [
    ("/w/etl/src/a.py", "src/a.py"), ("/w/frontend/src/main.js", "/w/frontend/src/main.js"), ("/w/etl-old/a.py", "/w/etl-old/a.py")])
def test_the_open_file_is_found_from_the_project(file, name):
    assert named("/w/etl", "file", [file]) == f"Go.\n\nActive file: {name}"


def test_problems_name_a_file_outside_the_project_by_its_whole_path():
    assert named("/w/etl", "problems", ["/w/etl/a.py", "/w/frontend/b.js"]) == "Go.\n\nProblems:\na.py:3: error: bad\n/w/frontend/b.js:3: error: bad"
