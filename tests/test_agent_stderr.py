"""What mentat prints on stderr is no failed task: the panel hears of it only when mentat stops."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# The extension with a stand-in VS Code and a stand-in agent process.
JS = """
const Module = require("module"), { EventEmitter } = require("events"), cp = require("child_process");
const off = () => ({ dispose() {} }), log = [], posted = [], load = Module._load;
let provider, proc;
cp.spawn = () => (proc = Object.assign(new EventEmitter(), { stdout: new EventEmitter(), stderr: new EventEmitter(), stdin: { write() {}, on() {} }, kill() {} }));
const uri = (p) => ({ toString: () => "file://" + p, fsPath: p });
const vscode = {
  ConfigurationTarget: { Global: 1 }, EventEmitter: class { constructor() { this.event = off; } fire() {} },
  Uri: { file: uri, parse: uri, joinPath: (b, ...p) => uri([b.fsPath, ...p].join("/")) },
  workspace: { workspaceFolders: [{ uri: uri("/tmp") }], getConfiguration: () => ({ get: (k, d) => d, inspect: () => ({}), update: async () => {} }),
    registerTextDocumentContentProvider: off, onDidChangeTextDocument: off, onDidSaveTextDocument: off, onDidChangeWorkspaceFolders: off, onDidChangeConfiguration: off },
  extensions: { getExtension: () => undefined },
  window: { registerWebviewPanelSerializer: off, registerWebviewViewProvider: (id, p) => { provider = p; return off(); }, tabGroups: { all: [], onDidChangeTabs: off },
    createOutputChannel: () => ({ append: (t) => log.push(t), appendLine: (t) => log.push(t), show() {}, dispose() {} }) },
  commands: { registerCommand: off, executeCommand: async () => {} },
};
process.env.MENTAT_START = "side";
Module._load = (name, ...rest) => (name === "vscode" ? vscode : load(name, ...rest));
require(process.argv[1]).activate({ subscriptions: [], workspaceState: { get: (k, d) => d, update() {} } });
provider._post = (m) => posted.push(m);
provider._view = {};
provider._ensureProcess();
provider._taskRunning = true;
proc.stderr.emit("data", Buffer.from("<unknown>:5: SyntaxWarning: invalid escape\\n"));
const during = [...posted];
const start = provider._ensureProcess;
provider._ensureProcess = () => {};
proc.stderr.emit("data", Buffer.from("Traceback\\nValueError: boom\\n"));
proc.emit("exit", 1, null);
const end = posted.at(-1);
start.call(provider);
provider._taskRunning = true;
proc.emit("error", new Error("ENOENT"));
console.log(JSON.stringify({ during, log: log.join(""), end, stuck: provider._taskRunning }));
process.exit(0);
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_warning_does_not_end_the_task_and_a_crash_says_why():
    got = subprocess.run(["node", "-e", JS, str(ROOT / "vscode-extension" / "extension.js")], capture_output=True, text=True, timeout=30)
    assert got.returncode == 0, got.stderr
    out = json.loads(got.stdout)
    assert out["during"] == []
    assert "SyntaxWarning" in out["log"]
    assert out["end"]["type"] == "cancelled" and "exit code 1: ValueError: boom" in out["end"]["text"]
    assert out["stuck"] is False  # an agent that can't start runs nothing, so New chat is on


def test_reading_a_command_prints_no_warning():
    code = ("import warnings\nfrom mentat import cli\n"
            "try: cli.main(['--version'])\nexcept SystemExit: pass\n"
            "warnings.warn_explicit('invalid escape sequence', SyntaxWarning, '<unknown>', 5)\n")  # as ast.parse gives it
    got = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, cwd=ROOT / "src")
    assert got.returncode == 0 and "SyntaxWarning" not in got.stderr, got.stderr
