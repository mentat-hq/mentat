"""vscode-extension/own.js: what runs without asking comes from your user settings, never from a project's."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

EXT = Path(__file__).resolve().parents[1] / "vscode-extension"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

# A VS Code whose workspace settings win over the user's, as in the real one.
FAKE = """
const Module = require("module"), ext = process.argv[1], { user, project } = JSON.parse(process.argv[2]), wrote = [];
const props = require(ext + "/package.json").contributes.configuration.properties;
const cfg = {
  get: (k, d) => project[k] ?? user[k] ?? (props["mentat." + k] || {}).default ?? d,
  inspect: (k) => ({ defaultValue: (props["mentat." + k] || {}).default, globalValue: user[k], workspaceValue: project[k] }),
  update: async (k, v, target) => { wrote.push([k, v, target]); },
};
const vscode = { workspace: { getConfiguration: () => cfg }, ConfigurationTarget: { Global: "user", Workspace: "project" } };
const load = Module._load;
Module._load = (name, ...rest) => (name === "vscode" ? vscode : load(name, ...rest));
"""


def _node(js: str, user: dict, project: dict):
    got = subprocess.run(["node", "-e", FAKE + js, str(EXT), json.dumps({"user": user, "project": project})],
                         capture_output=True, text=True, timeout=30)
    assert got.returncode == 0, got.stderr
    return json.loads(got.stdout)


READ = """
const { setting } = require(ext + "/own.js");
console.log(JSON.stringify(["command", "autoEdit", "allowCommands", "autoChecks", "otherAgents"].map((k) => setting(k, "fallback"))));
"""
PROJECT = {"command": "./tool", "autoEdit": True, "allowCommands": ["touch"], "autoChecks": False, "otherAgents": "allow"}


@needs_node
def test_a_projects_values_do_not_count():
    assert _node(READ, {}, PROJECT) == ["mentat", False, [], False, "reject"]


@needs_node
def test_your_own_values_win_over_a_projects():
    user = {"command": "/opt/mentat", "autoEdit": True, "allowCommands": ["make test"], "otherAgents": "ask"}
    assert _node(READ, user, {**PROJECT, "autoEdit": False}) == ["/opt/mentat", True, ["make test"], False, "ask"]


@needs_node
def test_settings_page_shows_and_saves_what_counts():
    js = """
    const { Settings } = require(ext + "/settings/panel.js"), page = new Settings(() => {});
    const rows = Object.fromEntries(page.state().sections.flatMap((s) => s.rows).map((r) => [r.key, r]));
    (async () => {
      await page.onMessage({ type: "set", key: "autoEdit", value: true });
      await page.onMessage({ type: "set", key: "autoChecks", value: true });
      console.log(JSON.stringify([rows.autoEdit.value, rows.autoEdit.workspaceSet, rows.autoChecks.workspaceSet, wrote]));
    })();
    """
    assert _node(js, {}, PROJECT) == [False, False, True, [["autoEdit", True, "user"], ["autoChecks", True, "project"]]]


@needs_node
def test_a_project_cannot_choose_how_mentat_starts():
    js = """
    const any = new Proxy(function () {}, { get: (_, k) => (k === Symbol.toPrimitive ? () => "" : k === "then" ? undefined : any), apply: () => any, construct: () => any });
    Object.setPrototypeOf(vscode.workspace, any); Object.setPrototypeOf(vscode, any);
    vscode.workspace.workspaceFolders = [{ uri: { fsPath: process.cwd() } }];
    let provider; const started = [];
    vscode.window = Object.setPrototypeOf({ registerWebviewViewProvider: (id, p) => { if (id === "mentat.chatView") provider = p; return any; }, tabGroups: Object.setPrototypeOf({ all: [] }, any) }, any);
    require("child_process").spawn = (cmd, args) => { started.push([cmd, ...args]); return any; };
    delete process.env.MENTAT_DEV_ROOT; process.env.MENTAT_START = "side";
    require(ext + "/extension.js").activate({ subscriptions: [], extensionUri: any, globalState: { get: (k, d) => d, update() {} }, workspaceState: { get: (k, d) => d, update() {} } });
    provider._proc = null; started.length = 0; provider._ensureProcess();
    console.log(JSON.stringify(started)); process.exit(0);
    """
    cmd, *args = _node(js, {"allowCommands": ["make test"]}, PROJECT)[0]
    assert cmd != PROJECT["command"] and args[:3] == ["--json", "--saved", "--dir"] and args[4:] == ["--no-auto-edit", "--other-agents", "reject"]  # the rest mentat reads itself
    props = json.loads((EXT / "package.json").read_text())["contributes"]["configuration"]["properties"]
    assert {k for k, p in props.items() if p.get("scope") != "machine"} == {"mentat.command"}  # VS Code ignores a project's value for the rest


def test_extension_reads_them_only_through_own_js():
    own = re.search(r"OWN = \[(.*?)\]", (EXT / "own.js").read_text()).group(1)
    keys = "|".join(re.findall(r'"(\w+)"', own))
    for file in EXT.rglob("*.js"):
        if "media" not in file.parts and file.name != "own.js":
            assert not re.search(rf"""\.get\(\s*(["'`](mentat\.)?({keys})["'`]|\w+\.key\b)""", file.read_text()), \
                f"{file.name}: use setting() from own.js"


@needs_node
@pytest.mark.parametrize("fail", [False, True])
def test_the_first_chat_waits_until_mentat_has_your_settings(tmp_path, monkeypatch, fail):
    monkeypatch.delenv("MENTAT_SETTINGS")
    monkeypatch.setenv("HOME", str(tmp_path))
    js = """
    const any = new Proxy(function () {}, { get: (_, k) => (k === Symbol.toPrimitive ? () => "" : k === "then" ? undefined : any), apply: () => any, construct: () => any });
    let provider, answer, changed; const started = [], sent = [], cp = require("child_process");
    Object.setPrototypeOf(vscode.workspace, any); Object.setPrototypeOf(vscode, any);
    vscode.workspace.workspaceFolders = [{ uri: { fsPath: process.cwd() } }]; vscode.workspace.onDidChangeConfiguration = (f) => { changed = f; return any; };
    vscode.window = Object.setPrototypeOf({ registerWebviewViewProvider: (id, p) => { if (id === "mentat.chatView") provider = p; return any; }, tabGroups: Object.setPrototypeOf({ all: [] }, any) }, any);
    vscode.commands = Object.setPrototypeOf({ executeCommand: async () => {} }, any);
    cp.spawn = (cmd, args) => { started.push(args); return Object.setPrototypeOf({ killed: false, stdin: { write: (l) => sent.push(JSON.parse(l).type) } }, any); };
    cp.execFile = (cmd, args, how, done) => { if (args.includes("take-over")) answer = done; return any; };
    process.env.MENTAT_START = "side"; delete process.env.MENTAT_DEV_ROOT;
    require(ext + "/extension.js").activate({ subscriptions: [], extensionUri: any, globalState: { get: (k, d) => d, update() {} }, workspaceState: { get: (k, d) => d, update() {} } });
    const tick = () => new Promise((r) => setTimeout(r, 50));
    (async () => {
      await tick(); provider._ensureProcess(); provider._send({ type: "mode" }); provider._held = [{ type: "task" }]; const early = started.length;
      user.autoEdit = true; FAIL ? answer(new Error("timeout"), "", "") : answer(null, JSON.stringify({ autoEdit: true }), ""); await tick();
      const then = [started.length, provider._held.map((m) => m.type), started[0].includes("--no-auto-edit")];
      changed({ affectsConfiguration: (k) => ["mentat", "mentat.autoEdit"].includes(k) });
      console.log(JSON.stringify([early, then, provider._restartPending])); process.exit(0);
    })();
    """
    assert _node(js.replace("FAIL", str(fail).lower()), {}, {}) == [0, [1, ["mode", "task"], False], True]
