"""vscode-extension/problems.js: the errors VS Code finds in a file that mentat just edited, shown on screen or not."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

EXT = Path(__file__).resolve().parents[1] / "vscode-extension"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

FAKE = """
const Module = require("module"), listeners = new Set(), asked = [];
const doc = (text) => ({ isDirty: false, text, getText() { return this.text; } });
const at = (line, message, severity = 0) => ({ severity, message, range: { start: { line } } });
const ts = (line, text, category = "error") => ({ start: { line }, text, category });
let open, diags = [], syntax = [], types = [], validate, answer = async (what) => ({ body: what.startsWith("syntactic") ? syntax : types });
const vscode = {
  DiagnosticSeverity: { Error: 0 }, Uri: { file: (p) => ({ fsPath: p, toString: () => "file://" + p }) },
  workspace: { openTextDocument: async (uri) => { open.uri = uri; return open; }, getConfiguration: () => ({ get: () => validate }) },
  languages: { getDiagnostics: () => diags, onDidChangeDiagnostics: (f) => { listeners.add(f); return { dispose: () => listeners.delete(f) }; } },
  commands: { executeCommand: (name, what) => { asked.push(what); return answer(what); } },
};
const load = Module._load;
Module._load = (name, ...rest) => (name === "vscode" ? vscode : load(name, ...rest));
const { errors } = require(process.argv[1] + "/problems.js"), file = process.argv[2], show = (x) => console.log(JSON.stringify(x));
const say = (d) => { diags = d; for (const f of listeners) f({ uris: [open.uri] }); };
"""


@pytest.fixture
def node(tmp_path: Path):
    def run(js: str, name: str = "a.py", have: tuple = ()):
        for f in (name, *have):
            (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / f).write_bytes("\ufeffnew\r\n".encode())
        got = subprocess.run(["node", "-e", FAKE + "(async () => {" + js + "process.exit(0); })()", str(EXT), str(tmp_path / name)], capture_output=True, text=True, timeout=30)
        assert got.returncode == 0, got.stderr
        return json.loads(got.stdout)
    return run


def test_errors_of_the_old_text_are_never_told(node):
    assert node("""
      open = doc("old"); diags = [at(0, "stale")];
      setTimeout(() => say([at(4, "of the old text")]), 100);
      setTimeout(() => { open.text = "new\\n"; }, 200);
      setTimeout(() => say([at(1, "new one"), at(2, "a hint", 1)]), 400);
      show([await errors(file), listeners.size]);""") == [["line 2: new one"], 0]


def test_a_language_that_says_nothing_new_tells_nothing(node):
    assert node('open = doc("new\\n"); diags = [at(0, "from before the edit")]; show(await errors(file));') == []


def test_a_text_that_stays_another_one_tells_nothing(node):
    assert node('open = doc("old"); types = [ts(1, "x")]; show([await errors(file), asked]);', "a.ts") == [[], []]


def test_typescript_is_asked_itself(node):
    assert node("""
      open = doc("new\\n"); syntax = [ts(1, "a")]; types = [ts(2, "b".repeat(400)), ts(3, "c", "suggestion")];
      show(await errors(file));""", "a.tsx") == ["line 1: a", "line 2: " + "b" * 300]


TREE = ".mentat/worktrees/one/"


@pytest.mark.parametrize("name, have, told", [
    ("src/a.ts", (), ["a", "b"]),                                                      # uses no packages
    ("src/a.ts", (TREE + "package.json",), ["a"]),                                     # not installed
    ("src/a.ts", (TREE + "package.json", "node_modules/x/i.js"), ["a", "b"]),
    ("web/a.js", (TREE + "web/package.json", "node_modules/x/i.js"), ["a", "b"]),      # a workspace, packages at the top
    ("web/a.js", (TREE + "web/package.json", "web/node_modules/x/i.js", "node_modules/x/i.js"), ["a"]),
    ("src/a.py", (), [])])
def test_in_a_worktree_only_what_can_be_known_there(node, name, have, told):
    got = node('open = doc("new\\n"); syntax = [ts(1, "a")]; types = [ts(1, "b")]; diags = [at(0, "import not found")]; setTimeout(() => say(diags), 50); show([await errors(file), !!open.uri]);', TREE + name, have)
    assert got == [[f"line 1: {t}" for t in told], bool(told)]   # Python isn't even loaded


def test_typescript_that_is_off_or_missing_or_a_file_that_is_gone(node):
    assert node("""
      open = doc("new\\n"); types = [ts(1, "x")]; validate = false; setTimeout(() => say([at(0, "from Deno")]), 50);
      const off = await errors(file); validate = true;
      answer = async (what) => { if (what.startsWith("semantic")) throw new Error("no"); return { body: [ts(1, "a")] }; };
      show([off, await errors(file), await errors(file + ".gone")]);""", "a.ts") == [["line 1: from Deno"], ["line 1: a"], []]
