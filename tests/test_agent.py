"""Tests for mentat.agent (local-only coding agent)."""

from __future__ import annotations

import io
import os
import json
import re
import subprocess
import time
import zipfile
from pathlib import Path
from unittest import mock

import pytest

from mentat import agent, chatdates, cli, vscode
from mentat.chatswitch import STAYS


class FakeUI(agent.TerminalUI):
    def __init__(self, approve_edits: bool = True, approve_commands: bool = True,
                 answer: str = "yes", allow: list[str] | None = None):
        super().__init__(allow=allow, auto_edit=False, color=False)
        self._approve_edits = approve_edits
        self._approve_commands = approve_commands
        self._answer = answer
        self.diffs: list[tuple[str, str]] = []
        self.messages: list[str] = []

    def say(self, text: str) -> None:
        self.messages.append(text)

    def think(self, text: str) -> None:
        pass

    def info(self, text: str) -> None:
        self.messages.append(text)

    def approve_edit(self, path: str, diff: str, old: str | None = None, new: str | None = None) -> bool:
        self.diffs.append((path, diff))
        return self._approve_edits

    def approve_command(self, command: str) -> bool:
        return self._approve_commands

    def ask(self, question: str) -> str:
        return self._answer


# ---------- localhost guard ----------

@pytest.mark.parametrize("url", [
    "http://127.0.0.1:11434/api/chat",
    "http://localhost:11434/api/chat",
    "http://[::1]:11434/api/chat",
])
def test_local_only_allows_loopback(url: str):
    assert agent.local_only(url) == url


@pytest.mark.parametrize("url", [
    "https://ollama.com/library",
    "http://192.168.1.50:11434/api/chat",
    "http://example.com/",
    "not-a-url",
])
def test_local_only_refuses_non_localhost(url: str):
    with pytest.raises(PermissionError):
        agent.local_only(url)


def test_agent_source_has_no_non_localhost_urls():
    # Installer/download/docs modules allowed to name external URLs; core runtime modules must stay localhost-only.
    allow_external = {
        "sources.py", "vscode.py", "windows.py", "devchannel.py", "demo.py", "vsix.py",
        "ollama.py", "model_sources.py", "models.py", "dockerhub.py", "enginebuild.py", "release.py", "facts.py", "cli.py", "doctor.py", "setup.py",
    }
    src_dir = Path(agent.__file__).resolve().parent
    for py in sorted(src_dir.glob("*.py")):
        if py.name in allow_external:
            continue
        urls = re.findall(r"https?://[^\s'\"`)]+", py.read_text(errors="replace"))
        for url in urls:
            agent.local_only(url)


# ---------- path confinement ----------

def test_path_confinement(tmp_path: Path):
    ws = agent.Workspace(tmp_path.resolve(), FakeUI())
    assert ws.path("sub/a.py") == (tmp_path / "sub" / "a.py").resolve()
    with pytest.raises(PermissionError):
        ws.path("../outside.txt")
    with pytest.raises(PermissionError):
        ws.path("/etc/passwd")


# ---------- replace_in_file, rejection, undo ----------

def test_replace_in_file_requires_exact_single_match(tmp_path: Path):
    f = tmp_path / "app.py"
    f.write_text("x = 1\nx = 1\n")
    ws = agent.Workspace(tmp_path.resolve(), FakeUI(approve_edits=True))

    res0 = ws.replace_in_file("app.py", "missing", "y = 2")
    assert "0 times" in res0

    res2 = ws.replace_in_file("app.py", "x = 1", "x = 2")
    assert "2 times" in res2

    f.write_text("a = 1\nb = 2\n")
    res1 = ws.replace_in_file("app.py", "b = 2", "b = 3")
    assert res1.startswith("updated app.py")
    assert f.read_text() == "a = 1\nb = 3\n"

    # Whitespace-trimmed fallback succeeds when old has slight indentation drift
    f.write_text("def foo():\n    return 1\n")
    res_fuzzy = ws.replace_in_file("app.py", "def foo():\n  return 1", "def foo():\n    return 2")
    assert res_fuzzy.startswith("updated app.py")
    assert f.read_text() == "def foo():\n    return 2\n"


def test_read_file_caps_unbounded_reads(tmp_path: Path):
    f = tmp_path / "big.txt"
    f.write_text("\n".join(f"line {i}" for i in range(1, 501)) + "\n")
    ws = agent.Workspace(tmp_path.resolve(), FakeUI())
    out = ws.read_file("big.txt")
    assert "showing lines 1-300 of 500" in out


def test_loop_guard_breaks_repeated_identical_calls(tmp_path: Path):
    a = agent.Agent(tmp_path, "gpt-oss:20b", FakeUI())
    dup = {"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "list_files", "arguments": {"path": "."}}},
    ]}
    replies = iter([dup, dup, dup, {"role": "assistant", "content": "Done."}])
    a.chat = lambda: next(replies)  # type: ignore[method-assign]
    assert a.run("test") == "Done."
    assert any(m.get("role") == "user" and "several times with the same arguments" in m["content"]
               for m in a.messages)


def test_rejected_edit_leaves_file_unchanged(tmp_path: Path):
    f = tmp_path / "app.py"
    f.write_text("value = 1\n")
    ui = FakeUI(approve_edits=False)
    ws = agent.Workspace(tmp_path.resolve(), ui)

    res = ws.replace_in_file("app.py", "value = 1", "value = 2")
    assert "rejected" in res
    assert f.read_text() == "value = 1\n"
    assert len(ui.diffs) == 1
    assert ws.undo_last() is None


def test_undo_reverts_edit_and_creation(tmp_path: Path):
    f = tmp_path / "a.py"
    f.write_text('x = "old"\n')
    ws = agent.Workspace(tmp_path.resolve(), FakeUI(approve_edits=True))

    ws.replace_in_file("a.py", '"old"', '"new"')
    ws.write_file("b.py", 'y = "created"\n')
    assert (tmp_path / "b.py").exists()

    assert ws.undo_last() == "b.py"
    assert not (tmp_path / "b.py").exists()

    assert ws.undo_last() == "a.py"
    assert f.read_text() == 'x = "old"\n'


# ---------- plan mode ----------

def test_plan_mode_hides_and_blocks_write_tools(tmp_path: Path):
    f = tmp_path / "a.py"
    f.write_text("x = 1\n")
    a = agent.Agent(tmp_path, "gpt-oss:20b", FakeUI(), plan=True)
    assert "Edit mode can." in a.messages[0]["content"]
    a.set_plan(False)
    assert "Edit mode can." not in a.messages[0]["content"]
    a.set_plan(True)

    tool_names = {t["function"]["name"] for t in a.tools()}
    assert {"list_files", "read_file", "search", "ask_user"} <= tool_names
    assert not ({"replace_in_file", "write_file", "run_command"} & tool_names)

    res = a.call("replace_in_file", {"path": "a.py", "old": "x = 1", "new": "x = 2"})
    assert "no tool named replace_in_file" in res
    assert f.read_text() == "x = 1\n"

    a.set_plan(False)
    assert "replace_in_file" in {t["function"]["name"] for t in a.tools()}


# ---------- command allowlist ----------

def test_command_allowlist_blocks_chained_commands(monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    ui = agent.TerminalUI(allow=["pytest"], color=False)
    assert ui.approve_command("pytest -q") is True
    assert ui.approve_command("pytest && rm -rf /") is False
    assert ui.approve_command("rm -rf /") is False


# ---------- context trimming ----------

def test_trim_blanks_oldest_tool_outputs(tmp_path: Path):
    a = agent.Agent(tmp_path, "gpt-oss:20b", FakeUI(), context=400)
    for i in range(8):
        a.messages.append({"role": "tool", "tool_name": "read_file", "content": f"chunk-{i}-" + ("x" * 500)})
    a.trim()
    assert "(old output removed to save space)" in a.messages[1]["content"]
    assert a.messages[1]["content"].startswith("chunk-0-")
    # Recent tail is preserved
    assert a.messages[-1]["content"].startswith("chunk-7-")


# ---------- fake-chat agent loop ----------

def test_fake_chat_loop_reads_edits_and_finishes(tmp_path: Path):
    f = tmp_path / "calc.py"
    f.write_text("def add(a, b):\n    return a - b\n")
    ui = FakeUI(approve_edits=True)
    a = agent.Agent(tmp_path, "gpt-oss:20b", ui)

    replies = iter([
        {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "read_file", "arguments": {"path": "calc.py"}}},
        ]},
        {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "replace_in_file",
                          "arguments": {"path": "calc.py", "old": "return a - b", "new": "return a + b"}}},
        ]},
        {"role": "assistant", "content": "Fixed add() in calc.py."},
    ])
    a.chat = lambda: next(replies)  # type: ignore[method-assign]

    out = a.run("Fix the bug in calc.py")
    assert "Fixed add()" in out
    assert f.read_text() == "def add(a, b):\n    return a + b\n"


# ---------- CLI wiring ----------

def test_cli_agent_parser_and_defaults(tmp_path: Path):
    args = cli.build_parser().parse_args(["agent", "--dir", str(tmp_path), "--plan", "--once", "inspect"])
    assert args.command == "agent"
    assert args.plan is True
    assert args.once is True
    assert args.task == "inspect"

    with mock.patch.object(cli.engine, "start"), \
         mock.patch.object(cli, "detect", return_value=mock.Mock(vram_gb=16.0)), \
         mock.patch.object(cli.plain, "repl", return_value=0) as fake_repl:
        rc = cli.cmd_agent(args)
        assert rc == 0
        passed_agent = fake_repl.call_args.args[0]
        assert passed_agent.model == "qwen3.8:27b-q3"
        assert passed_agent.context == 26624  # 32k less the conductor's own slot
        assert passed_agent.plan is True


# ---------- JSON protocol & bundled .vsix ----------

def test_json_repl_approval_and_mode_flow(tmp_path: Path):
    f = tmp_path / "calc.py"
    f.write_text("x = 1\n")
    inp = io.StringIO(
        json.dumps({"type": "set_mode", "mode": "ask"}) + "\n"
        + json.dumps({"type": "set_mode", "mode": "edit"}) + "\n"
        + json.dumps({"type": "task", "text": "change x"}) + "\n"
        + json.dumps({"type": "approval", "id": 1, "approved": True}) + "\n"
        + json.dumps({"type": "diagnostics", "id": 2, "errors": ["line 1: Type error"]}) + "\n"
        + json.dumps({"type": "undo"}) + "\n"
        + json.dumps({"type": "quit"}) + "\n"
    )
    out = io.StringIO()
    ui = agent.JsonUI(inp=inp, out=out)
    a = agent.Agent(tmp_path, "gpt-oss:20b", ui)

    replies = iter([
        {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "replace_in_file",
                          "arguments": {"path": "calc.py", "old": "x = 1", "new": "x = 2"}}},
        ]},
        {"role": "assistant", "content": "Updated calc.py."},
    ])
    a.chat = lambda: next(replies)  # type: ignore[method-assign]

    assert agent.json_repl(a, inp=inp) == 0
    events = [json.loads(line) for line in out.getvalue().splitlines() if line.strip()]
    types = [e["type"] for e in events]
    assert "ready" in types
    assert "approve_edit" in types
    assert "done" in types
    assert f.read_text() == "x = 1\n"  # reverted by undo


def test_bundled_vsix_exists_and_has_no_outbound_urls():
    vsix = vscode.bundled_vsix()
    assert vsix.is_file()
    with zipfile.ZipFile(vsix) as zf:
        names = set(zf.namelist())
        assert "extension/package.json" in names
        assert "extension/extension.js" in names
        js = zf.read("extension/extension.js").decode("utf-8")
        # Only allowed URL is the repo URL in the error hint message; no fetch/http/https clients.
        assert "fetch(" not in js
        assert "require(\"http" not in js
        assert "require('http" not in js


def test_vscode_privacy_settings_disable_updates():
    assert vscode.PRIVACY_SETTINGS["telemetry.telemetryLevel"] == "off"
    assert vscode.PRIVACY_SETTINGS["update.mode"] == "none"
    assert vscode.PRIVACY_SETTINGS["extensions.autoCheckUpdates"] is False
    assert vscode.PRIVACY_SETTINGS["extensions.autoUpdate"] is False
    assert "workbench.secondarySideBar.defaultVisibility" not in vscode.PRIVACY_SETTINGS


def test_extension_js_badge_behavior():
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    ext_path = Path(__file__).resolve().parents[1] / "vscode-extension" / "extension.js"
    script = f"""
    const assert = require("assert");
    const Module = require("module");
    const origLoad = Module._load;
    let provider = null, vscode = null;
    const closedTabs = [];
    const posted = [];
    const diffTab = {{ input: {{ modified: {{ toString: () => "mentat-diff:/1/new/calc.py" }} }} }};
    Module._load = function (req) {{
      if (req === "vscode") return vscode = vscode || {{
        EventEmitter: class {{ constructor() {{ this.event = () => {{}}; }} fire() {{}} }},
        Uri: {{ file: (p) => ({{ toString: () => "file://" + p, fsPath: p }}), parse: (s) => ({{ toString: () => s }}),
               joinPath: (b, ...p) => ({{ toString: () => [b.toString(), ...p].join("/"), fsPath: [b.fsPath, ...p].join("/") }}) }},
        ConfigurationTarget: {{}}, extensions: {{ getExtension: () => undefined }}, workspace: {{ workspaceFolders: [{{ uri: {{ fsPath: "/tmp" }} }}], getConfiguration: () => ({{ get: (_, d) => d, inspect: () => ({{}}) }}), registerTextDocumentContentProvider: () => ({{ dispose() {{}} }}), onDidChangeTextDocument: () => ({{ dispose() {{}} }}), onDidSaveTextDocument: () => ({{ dispose() {{}} }}), onDidChangeWorkspaceFolders: () => ({{ dispose() {{}} }}), onDidChangeConfiguration: () => ({{ dispose() {{}} }}) }},
        window: {{
          activeTextEditor: {{
            document: {{ uri: {{ fsPath: "/tmp/calc.py" }}, getText: () => "return a - b" }},
            selection: {{ isEmpty: false, start: {{ line: 1 }}, end: {{ line: 1 }} }},
          }},
          tabGroups: {{ onDidChangeTabs: () => ({{ dispose() {{}} }}), all: [{{ tabs: [diffTab] }}], close: async (t) => {{ closedTabs.push(t); }} }},
          registerWebviewPanelSerializer: () => ({{ dispose() {{}} }}), registerWebviewViewProvider: (id, p) => {{ provider = p; return {{ dispose() {{}} }}; }},
        }},
        commands: {{ registerCommand: () => ({{ dispose() {{}} }}), executeCommand: async () => {{}} }},
      }};
      return origLoad.apply(this, arguments);
    }};
    process.env.MENTAT_START = "side"; require({json.dumps(str(ext_path))}).activate({{ subscriptions: [], globalState: {{ get: (_, d) => d, update() {{}} }}, workspaceState: {{ get: (_, d) => d }}, extensionUri: {{ toString: () => "file:///ext", fsPath: "/ext" }} }});
    let visCb = null, dispose = null;
    const view = {{ visible: false, badge: undefined, webview: {{ options: {{}}, html: "", cspSource: "vscode-resource:", asWebviewUri: (u) => u, onDidReceiveMessage: () => {{}}, postMessage: (m) => {{ posted.push(m); }} }}, onDidChangeVisibility: (cb) => {{ visCb = cb; }}, onDidDispose: (cb) => {{ dispose = cb; }} }};
    provider._ensureProcess = () => {{}};
    provider._send = () => {{}};
    provider.resolveWebviewView(view);
    const viewsJs = require("fs").readFileSync({json.dumps(str(ext_path.parent / "media" / "views.js"))}, "utf8");
    assert(view.webview.html.includes('src="file:///ext/media/views.js"'), view.webview.html.slice(0, 600));
    assert(view.webview.html.includes('href="file:///ext/media/panel.css"'));
    assert(view.webview.options.localResourceRoots[0].toString() === "file:///ext/media");
    assert(viewsJs.includes("renderMarkdown"));
    assert(view.webview.html.includes('src="file:///ext/media/markdown.js"'));
    assert(viewsJs.includes("diff-hunk"));
    assert(view.webview.html.includes("addFileBtn"));
    assert(view.webview.html.includes("addSelBtn"));
    assert(view.webview.html.includes("serverBtn"));
    const mdJs = require("fs").readFileSync({json.dumps(str(ext_path.parent / "media" / "markdown.js"))}, "utf8");
    const m = [null, mdJs];
    new Function(m[1]);  // syntax-check the webview JS
    const win = {{}};
    new Function("window", m[1])(win);
    const mdFn = win.mentatMd.renderMarkdown;
    const out = mdFn("## Title\\n\\n| A | B |\\n|---|---|\\n| 1 | 2 |\\n\\n**bold** and *em* and `a * b`\\n```py\\nx = 1\\n```");
    assert(out.includes("<h2>Title</h2>"), out);
    assert(out.includes("<table>"), out);
    assert(out.includes("<strong>bold</strong>"), out);
    assert(out.includes("<em>em</em>"), out);
    assert(out.includes("<code>a * b</code>"), out);
    assert(out.includes('class="code-block"'), out);
    assert(mdFn("```py\\nx = 1\\n", true).includes('class="code-block"'), "unclosed fence renders styled while streaming");
    const q = mdFn("> 1. build\\n\\nwhich first?\\n>= 2 runs");
    assert(q.startsWith('<div class="md-quote"><div class="li"') && q.endsWith("</div>which first?\\n&gt;= 2 runs"), q);
    provider._onAgentEvent({{ type: "done", text: "ok" }});
    assert.deepStrictEqual(view.badge, {{ value: 1, tooltip: "Mentat finished" }});
    view.visible = true; visCb();
    assert.strictEqual(view.badge, undefined);
    provider._onAgentEvent({{ type: "done", text: "ok" }});
    assert.strictEqual(view.badge, undefined);
    view.visible = false;
    provider._onAgentEvent({{ type: "approve_command", id: 1, command: "ls" }});
    assert.deepStrictEqual(view.badge, {{ value: 1, tooltip: "Mentat is waiting for your input" }});
    const notices = [], send = provider._send;  // closed: a notification instead of the badge, and no diff by itself
    vscode.window.showInformationMessage = async (text) => {{ notices.push(text); }};
    vscode.commands.executeCommand = async (c) => {{ if (c === "vscode.diff") notices.push(c); }};
    dispose();
    provider._onAgentEvent({{ type: "approve_edit", id: 7, path: "calc.py", old: "a", new: "b" }});
    provider._onAgentEvent({{ type: "error", text: "a check failed" }});  // no run: nothing to tell
    provider._taskRunning = true;
    provider._onAgentEvent({{ type: "error", text: "gone" }});
    provider._onAgentEvent({{ type: "done", text: "ok" }});
    provider._taskRunning = true;
    provider._onAgentEvent({{ type: "cancelled", text: "Stopped by the conductor" }});
    provider._onAgentEvent({{ type: "cancelled", idle: true }});
    assert.deepStrictEqual(notices, ["mentat is waiting for your answer.", "mentat stopped with an error.", "mentat has finished.", "mentat stopped."]);
    // another program in front: the desktop says it once, but no short run and no Stop
    vscode.window.state = {{ focused: false }};
    provider.resolveWebviewView(view);
    const told = (ago, ...evs) => {{
      posted.length = 0; provider._taskRunning = true; provider._began = Date.now() - ago * 1000;
      evs.forEach((ev) => provider._onAgentEvent(ev));
      return posted.filter((m) => m.type === "notify").map((m) => [m.text, m.ended]);
    }};
    assert.deepStrictEqual(told(1, {{ type: "ask", id: 9 }}, {{ type: "done" }}), [["mentat is waiting for your answer.", false]]);
    assert.deepStrictEqual(told(31, {{ type: "done" }}), [["mentat has finished.", true]]);
    assert.deepStrictEqual(told(31, {{ type: "error" }}), [["mentat stopped with an error.", true]]);
    assert.strictEqual(view.badge.tooltip, "Mentat stopped with an error");
    assert.deepStrictEqual(told(31, {{ type: "cancelled" }}, {{ type: "error" }}), []);
    assert.deepStrictEqual(told(31, {{ type: "cancelled", by: "mentat" }}), [["mentat stopped.", true]]);
    assert.deepStrictEqual(told(31, {{ type: "done" }}, {{ type: "steered" }}, {{ type: "error" }}).map((m) => m[0]), ["mentat has finished.", "mentat stopped with an error."]);
    const conf = vscode.workspace.getConfiguration;
    vscode.workspace.getConfiguration = () => ({{ get: (k, d) => (k === "notify" ? false : d), inspect: () => ({{}}) }});
    assert.deepStrictEqual(told(31, {{ type: "done" }}), []);
    vscode.workspace.getConfiguration = conf;
    vscode.window.state = {{ focused: true }};
    assert.deepStrictEqual(told(31, {{ type: "ask", id: 9 }}, {{ type: "done" }}), []);
    dispose();
    const sent = [];  // the next view attaches to the agent, once that has said it is ready
    provider._send = (m) => sent.push(m.type);
    provider.resolveWebviewView(view);
    provider._onWebviewMessage({{ type: "webview_ready" }});
    assert(!sent.includes("attach"));
    provider._onAgentEvent({{ type: "ready", model: "m" }});
    provider._onWebviewMessage({{ type: "webview_ready" }});
    assert(sent.includes("attach"));
    const keys = [], exec = vscode.commands.executeCommand;  // nothing leaves a chat while its worker runs
    vscode.commands.executeCommand = async (c, k, v) => {{ if (k === "mentat.running") keys.push(v); }};
    posted.length = sent.length = 0;
    provider._taskRunning = true; provider._workRoot = "/work";
    provider.newChat(); provider.newGhostChat();
    provider._onAgentEvent({{ type: "cleared", idle: true }});  // drawn again, not over
    assert.deepStrictEqual([sent, posted.map((m) => m.text || m.type), provider._workRoot], [[], [{STAYS!r}, {STAYS!r}, "cleared"], "/work"]);
    provider._onAgentEvent({{ type: "done", text: "ok" }});
    provider.newChat();
    assert.deepStrictEqual([sent, keys], [["clear"], [true, false]]);
    vscode.commands.executeCommand = exec;
    provider._send = send;
    provider._attachActiveContext(false);
    assert(posted[posted.length - 1].text.includes("In calc.py:"));
    provider._attachActiveContext(true);
    assert(posted[posted.length - 1].text.includes("lines 2-2"));
    provider._pendingDiffs.set(1, {{ oldUri: {{ toString: () => "mentat-diff:/1/old/calc.py" }}, newUri: {{ toString: () => "mentat-diff:/1/new/calc.py" }} }});
    provider._onWebviewMessage({{ type: "approval", id: 1, approved: true }});
    setTimeout(() => {{ assert.strictEqual(closedTabs.length, 1); }}, 20);
    let freed = 0;
    provider._freeGpu = () => {{ freed += 1; }};
    provider._menuAction("unload").then(() => assert.strictEqual(freed, 1));  // a rejection fails the script
    const did = [];
    provider._stopProcess = () => did.push("stop");
    provider._ensureProcess = () => did.push("start:" + provider._model);
    const changed = (taskRunning, incognito) => {{
      Object.assign(provider, {{ _proc: {{}}, _model: "old", _taskRunning: taskRunning, _incognito: incognito, _restartPending: false }});
      provider._modelChanged();
      return did.splice(0).join() + (provider._restartPending ? " later" : "") + provider._model;
    }};
    assert.strictEqual(changed(false, false), "stop,start: later");  // the setting's model, not the old one
    assert.strictEqual(changed(true, false), " later");
    assert.strictEqual(changed(false, true), " later");
    provider._proc = null;
    """
    res = subprocess.run([node, "-e", script], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr


def test_the_panel_says_the_agents_words_when_a_chat_must_stay():
    root = Path(__file__).parent.parent
    for f in ("vscode-extension/extension.js", "ui/src/panel/views/Composer.tsx"):
        assert f'"{STAYS}"' in (root / f).read_text()


def test_extension_allow_commands_list_and_migration():
    """mentat.allowCommands is a list; an old single-string value is migrated, and the panel's
    chip popover reads and writes that same list."""
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    ext_path = Path(__file__).resolve().parents[1] / "vscode-extension" / "extension.js"
    script = f"""
    const assert = require("assert");
    const Module = require("module");
    const origLoad = Module._load;
    const store = {{ allowCommands: "docker compose ps\\nmake test, make test" }};
    const updates = [];
    let provider = null;
    const cfg = {{
      get: (k, d) => (k in store ? store[k] : d),
      inspect: (k) => ({{ globalValue: store[k] }}),
      update: async (k, v, target) => {{ updates.push([k, v, target]); store[k] = v; }},
    }};
    Module._load = function (req) {{
      if (req === "vscode") return {{
        ConfigurationTarget: {{ Global: 1, Workspace: 2 }},
        EventEmitter: class {{ constructor() {{ this.event = () => {{}}; }} fire() {{}} }},
        Uri: {{ file: (p) => ({{ toString: () => "file://" + p, fsPath: p }}), parse: (s) => ({{ toString: () => s }}),
               joinPath: (b, ...p) => ({{ toString: () => [b.toString(), ...p].join("/"), fsPath: [b.fsPath, ...p].join("/") }}) }},
        extensions: {{ getExtension: () => undefined }}, workspace: {{ workspaceFolders: [{{ uri: {{ fsPath: "/tmp" }} }}], getConfiguration: () => cfg, registerTextDocumentContentProvider: () => ({{ dispose() {{}} }}), onDidChangeTextDocument: () => ({{ dispose() {{}} }}), onDidSaveTextDocument: () => ({{ dispose() {{}} }}), onDidChangeWorkspaceFolders: () => ({{ dispose() {{}} }}), onDidChangeConfiguration: () => ({{ dispose() {{}} }}) }},
        window: {{ registerWebviewPanelSerializer: () => ({{ dispose() {{}} }}), registerWebviewViewProvider: (id, p) => {{ provider = p; return {{ dispose() {{}} }}; }}, tabGroups: {{ all: [], onDidChangeTabs: () => ({{ dispose() {{}} }}) }} }},
        commands: {{ registerCommand: () => ({{ dispose() {{}} }}), executeCommand: async () => {{}} }},
      }};
      return origLoad.apply(this, arguments);
    }};
    process.env.MENTAT_START = "side"; require({json.dumps(str(ext_path))}).activate({{ subscriptions: [] }});
    (async () => {{
      await new Promise((r) => setTimeout(r, 10));
      assert.deepStrictEqual(updates[0], ["allowCommands", ["docker compose ps", "make test"], 1]);
      const posted = [];
      provider._view = {{ webview: {{ postMessage: (m) => posted.push(m) }} }};
      provider._proc = {{ killed: false }};
      await provider._saveAllowList(["uv  run pytest", "", "make test", "make test"]);
      assert.deepStrictEqual(store.allowCommands, ["uv run pytest", "make test"]);
      const last = posted[posted.length - 1];
      assert.deepStrictEqual(last, {{ type: "allow_list", items: ["uv run pytest", "make test"], pending: false }});
    }})().catch((e) => {{ console.error(e); process.exit(1); }});
    """
    res = subprocess.run([node, "-e", script], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr


def test_cli_update_ext_only_dry_run(monkeypatch, capsys):
    monkeypatch.setattr(cli.Runner, "run", lambda *a, **k: pytest.fail("nothing goes into VS Code"))
    assert cli.main(["update", "--ext-only", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "would add mentat to your apps" in out


def test_sysops_mode_defaults_to_plan_and_readonly_allowlist(tmp_path: Path):
    args = cli.build_parser().parse_args(["agent", "--dir", str(tmp_path), "--sysops"])
    with mock.patch.object(cli.engine, "start"), \
         mock.patch.object(cli.plain, "repl", return_value=0) as fake_repl:
        assert cli.cmd_agent(args) == 0
        passed = fake_repl.call_args.args[0]
        assert passed.plan is True
        assert passed.sysops is True
        assert "SYSOPS MODE" in passed.messages[0]["content"]
        assert "systemctl status" in passed.ui.allow


def test_post_edit_syntax_warning_and_replace_hint_and_repo_map(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MENTAT_EDIT_CHECK", "0")  # with edit checks on, the broken edit is undone (test_edittx.py)
    f = tmp_path / "calc.py"
    f.write_text("def add(a, b):\n    return a + b\n")
    (tmp_path / "app.ts").write_text("export function renderCart() {}\n")

    smap = agent.repo_map(tmp_path)
    assert "calc.py (3 lines): add:1" in smap
    assert "app.ts (2 lines): renderCart:1" in smap

    ws = agent.Workspace(tmp_path.resolve(), FakeUI(approve_edits=True))
    bad_edit = ws.write_file("calc.py", "def add(a, b):\n    return (\n")
    assert "Python SyntaxError" in bad_edit

    f.write_text("def add(a, b):\n    return a + b\n")
    miss = ws.replace_in_file("calc.py", "def add(x, y):", "def add(a, b):")
    assert "Closest matching lines" in miss
    assert "Use replace_lines(path, start, end, first_line, new) around line(s) [1], or read_file that exact range first." in miss


def test_agent_compact_resets_messages_with_summary(tmp_path: Path):
    a = agent.Agent(tmp_path, "gpt-oss:20b", FakeUI())
    a.messages.append({"role": "user", "content": "fix calc.py"})
    a.messages.append({"role": "assistant", "content": "fixed calc.py"})
    a.chat = lambda: {"role": "assistant", "content": "- Fixed calc.py"}  # type: ignore[method-assign]
    summary = a.compact()
    assert "Fixed calc.py" in summary
    assert len(a.messages) == 3  # system + summary user + ack assistant
    assert "Summary of earlier work" in a.messages[1]["content"]


def test_auto_compact_triggers_at_85_percent(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MENTAT_SWA_TRIM", "0")  # legacy mid-run compact() path (opt-out of #397 SWA trim)
    a = agent.Agent(tmp_path, "gpt-oss:20b", FakeUI(), context=1000)
    for i in range(6):
        a.messages.append({"role": "user" if i % 2 == 0 else "assistant", "content": f"msg {i}"})
    a.last_prompt_tokens = 900  # >= 85% of 1000
    calls = []

    def fake_chat():
        calls.append(len(a.messages))
        return {"role": "assistant", "content": "Summary" if len(calls) == 1 else "Final answer"}

    a.chat = fake_chat  # type: ignore[method-assign]
    out = a.run("next task")
    assert out == "Final answer"
    assert len(calls) == 2  # 1st call compacted, 2nd call answered on compacted history
    assert calls[1] < calls[0]


def test_rollback_turn_reverts_all_files_and_messages(tmp_path: Path):
    f1 = tmp_path / "a.py"
    f1.write_text("x = 1\n")
    a = agent.Agent(tmp_path, "gpt-oss:20b", FakeUI(approve_edits=True))
    replies = iter([
        {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "replace_in_file", "arguments": {"path": "a.py", "old": "x = 1", "new": "x = 2"}}},
            {"function": {"name": "write_file", "arguments": {"path": "b.py", "content": "y = 3\n"}}},
        ]},
        {"role": "assistant", "content": "Edited both files."},
    ])
    a.chat = lambda: next(replies)  # type: ignore[method-assign]
    a.run("edit two files")
    assert f1.read_text() == "x = 2\n"
    assert (tmp_path / "b.py").exists()

    msg = a.rollback_turn()
    assert "a.py" in msg and "b.py" in msg
    assert f1.read_text() == "x = 1\n"
    assert not (tmp_path / "b.py").exists()
    assert len(a.messages) == 1  # back to system prompt only


def test_session_save_load_and_clear(tmp_path: Path):
    sfile = tmp_path / "session.json"
    a1 = agent.Agent(tmp_path, "gpt-oss:20b", FakeUI(), session_file=sfile)
    a1.chat = lambda: {"role": "assistant", "content": "Hello from saved session."}  # type: ignore[method-assign]
    a1.run("hi")
    assert sfile.is_file()

    a2 = agent.Agent(tmp_path, "gpt-oss:20b", FakeUI(), session_file=sfile)
    assert a2.load_session() == 2
    assert a2.messages[-1]["content"] == "Hello from saved session."

    a2.reset()
    assert not sfile.exists()


def test_run_command_streams_output_and_images_attached(tmp_path: Path):
    ui = FakeUI(approve_commands=True)
    ws = agent.Workspace(tmp_path.resolve(), ui)
    out = ws.run_command("python3 -c 'print(\"hello-stream\")'")
    assert "exit code 0" in out
    assert "hello-stream" in out
    assert any("hello-stream" in m for m in ui.messages)

    a = agent.Agent(tmp_path, "qwen3.5:9b", FakeUI())
    a.chat = lambda: {"role": "assistant", "content": "I see the screenshot."}  # type: ignore[method-assign]
    assert a.run("check this", images=["AAAA"]) == "I see the screenshot."
    assert a.messages[1]["images"] == ["AAAA"]

    from mentat import plain
    with mock.patch("mentat.pictures.from_clipboard", return_value=("BBBB", "")):
        assert plain.repl(a, first_task="/paste fix alignment", once=True) == 0
    assert a.messages[-2]["content"] == "fix alignment"
    assert a.messages[-2]["images"] == ["BBBB"]


def test_specialist_profiles_ux_and_stats(tmp_path: Path):
    a = agent.Agent(tmp_path, "gpt-oss:20b", FakeUI(), profile="stats")
    assert "SPC/control charts" in a.messages[0]["content"]
    assert a.set_profile("ux") is True
    assert "UX/UI REVIEWER PROFILE" in a.messages[0]["content"]
    assert a.set_profile("nonexistent") is False

    # Test ask_specialist tool delegation
    a.consult_specialist = lambda p, q: f"[{p}] looks good"  # type: ignore[method-assign]
    assert a.call("ask_specialist", {"profile": "ux", "prompt": "review button"}) == "[ux] looks good"

    # Test open_preview allows localhost and blocks external URLs
    assert "opened preview" in a.call("open_preview", {"url": "http://127.0.0.1:3000"})
    assert "error:" in a.call("open_preview", {"url": "https://example.com"})


def test_session_history_archive_list_and_load(tmp_path):
    sfile = tmp_path / "sess.json"
    a = agent.Agent(tmp_path, "m", ui=FakeUI(), session_file=sfile)
    a.messages.append({"role": "user", "content": "First chat prompt"})
    a.messages.append({"role": "assistant", "content": "First reply"})
    a.save_session()

    # Starting a new chat archives the previous session
    a.reset(clear_saved=True)
    sessions = a.list_sessions()
    assert len(sessions) == 1
    assert sessions[0]["title"] == "First chat prompt"
    assert sessions[0]["turns"] == 1

    # Load it back
    restored = a.load_history_session(sessions[0]["id"])
    assert restored is not None
    assert restored[0]["content"] == "First chat prompt"
    assert restored[1]["content"] == "First reply"
    # Path traversal rejected
    assert a.load_history_session("../sess") is None

    # Opening a chat and leaving it again keeps its date and its place in the list
    now = chatdates.current(a)
    assert {k: now[k] for k in ("id", "ts", "title")} == {k: sessions[0][k] for k in ("id", "ts", "title")}
    a.reset(clear_saved=True)
    assert a.list_sessions() == sessions and chatdates.current(a) is None


def test_top_chats_ranks_open_chat_and_history(tmp_path):
    sfile = tmp_path / "sess.json"
    a = agent.Agent(tmp_path, "m", ui=FakeUI(), session_file=sfile)
    assert a.top_chats() == {"chats": [], "total": 0, "count": 0}
    a.messages += [{"role": "user", "content": "Big old chat"}, {"role": "assistant", "content": "x" * 4000}]
    a.save_session()
    a.reset(clear_saved=True)
    a.messages += [{"role": "user", "content": "Small new chat"}, {"role": "assistant", "content": "y" * 400}]
    top = a.top_chats()
    assert [c["title"] for c in top["chats"]] == ["Big old chat", "Small new chat"]
    assert [c["current"] for c in top["chats"]] == [False, True]
    assert top["count"] == 2 and top["total"] == sum(c["tokens"] for c in top["chats"])
    assert 1000 <= top["chats"][0]["tokens"] < 1100


def test_stats_for_nerds_json_repl(tmp_path):
    buf = io.StringIO()
    ui = agent.JsonUI(out=buf)
    a = agent.Agent(tmp_path, "gpt-oss:20b", ui=ui)
    agent.json_repl(a, inp=io.StringIO('{"type":"stats"}\n{"type":"quit"}\n'))
    events = [json.loads(line) for line in buf.getvalue().splitlines() if line.strip()]
    stats_evs = [e for e in events if e.get("type") == "stats"]
    assert len(stats_evs) == 1
    st = stats_evs[0]["stats"]
    assert st["model"] == "gpt-oss:20b"
    assert st["files_edited"] == 0
    assert isinstance(st["tok_s_history"], list)
    assert "historic" in st
    assert st["top_chats"]["count"] == 0


def test_set_mode_ask_edit_auto(tmp_path):
    buf = io.StringIO()
    ui = agent.JsonUI(out=buf)
    a = agent.Agent(tmp_path, "gpt-oss:20b", ui=ui)
    agent.json_repl(a, inp=io.StringIO('{"type":"set_mode","mode":"ask"}\n{"type":"set_mode","mode":"auto"}\n{"type":"quit"}\n'))
    assert a.plan is False
    assert ui.auto_edit is True


def test_project_context_loads_mentat_rules(tmp_path):
    (tmp_path / ".mentat").mkdir()
    (tmp_path / ".mentat" / "rules.md").write_text("Always use uv run pytest.")
    (tmp_path / ".kiro" / "steering").mkdir(parents=True)
    (tmp_path / ".kiro" / "steering" / "tech.md").write_text("FastAPI + React stack.")
    ctx = agent.project_context(tmp_path)
    assert "Always use uv run pytest." in ctx
    assert "FastAPI + React stack." in ctx


def test_shell_chain_guard_allows_quoted_pipe():
    assert agent._has_shell_chain('grep -E "readarr|jellyfin" docker-compose.yml') is False
    assert agent._has_shell_chain("grep -E 'a|b' file.txt") is False
    assert agent._has_shell_chain("grep foo bar | rm -rf /") is True
    assert agent._has_shell_chain('grep "$(rm -rf /)" file.txt') is True


@pytest.mark.parametrize("text", [
    "Wait, I'll assume a standard path for now.\n\nI'll begin by writing the new script.",
    "Let's start with Phase 1. I'm going to rewrite the `network/deploy.sh` script.",
    "Plan is clear. I will now create the config file.",
    "Next, I'll run the tests to confirm.",
])
def test_announces_action_detects_unfinished_promises(text: str):
    assert agent.announces_action(text)


@pytest.mark.parametrize("text", [
    "Fixed the bug in calc.py; all 4 tests pass.",
    "Which path should I use for CONFIG_ROOT?",
    "Done. Let me know if you want anything else.",
    "I'll begin by writing the script once you confirm the path. Does /srv/config work?",
    "",
])
def test_announces_action_ignores_summaries_and_questions(text: str):
    assert not agent.announces_action(text)


def test_reply_that_only_announces_an_action_is_nudged_to_continue(tmp_path: Path):
    a = agent.Agent(tmp_path, "gpt-oss:20b", FakeUI())
    replies = iter([
        {"role": "assistant", "content": "I'll begin by writing the new script."},
        {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "list_files", "arguments": {"path": "."}}}]},
        {"role": "assistant", "content": "Wrote it. Done."},
    ])
    a.chat = lambda: next(replies)  # type: ignore[method-assign]
    assert a.run("rewrite deploy.sh") == "Wrote it. Done."
    assert any(m.get("role") == "user" and m["content"] == agent.NUDGE for m in a.messages)


def test_nudges_are_capped(tmp_path: Path):
    a = agent.Agent(tmp_path, "gpt-oss:20b", FakeUI())
    a.chat = lambda: {"role": "assistant", "content": "I'll begin by writing the new script."}  # type: ignore[method-assign]
    assert a.run("go") == "I'll begin by writing the new script."
    assert sum(1 for m in a.messages if m.get("content") == agent.NUDGE) == agent.MAX_NUDGES


def test_plan_mode_is_not_nudged(tmp_path: Path):
    a = agent.Agent(tmp_path, "gpt-oss:20b", FakeUI(), plan=True)
    a.chat = lambda: {"role": "assistant", "content": "1. Edit calc.py\n\nI'll start by fixing add()."}  # type: ignore[method-assign]
    a.run("plan it")
    assert not any(m.get("content") == agent.NUDGE for m in a.messages)


def test_a_plan_is_not_carried_out_because_the_mode_changed_under_it(tmp_path: Path):
    a = agent.Agent(tmp_path, "gpt-oss:20b", FakeUI(), plan=True)
    a.chat = lambda: a.set_plan(False) or {"role": "assistant", "content": "I'll start by fixing add()."}  # type: ignore[method-assign]
    a.run("plan it")
    assert not any(m.get("content") == agent.NUDGE for m in a.messages)


def test_length_cutoff_is_continued(tmp_path: Path):
    a = agent.Agent(tmp_path, "gpt-oss:20b", FakeUI())
    replies = iter([
        {"role": "assistant", "content": "Here is the first half", "done_reason": "length"},
        {"role": "assistant", "content": " and the rest.", "done_reason": "stop"},
    ])
    a.chat = lambda: next(replies)  # type: ignore[method-assign]
    assert a.run("explain") == " and the rest."
    assert all("done_reason" not in m for m in a.messages)
    assert any(m.get("content") == agent.CONTINUE_CUT for m in a.messages)


def test_system_prompt_says_it_runs_on_the_host_not_a_sandbox(tmp_path: Path):
    a = agent.Agent(tmp_path, "gpt-oss:20b", FakeUI())
    sys_prompt = a.messages[0]["content"]
    assert "not in a sandbox" in sys_prompt and "SSH keys" in sys_prompt
    assert "Act, don't narrate" in sys_prompt


# ---------- loop detection ----------

def _call(name: str, **args) -> dict:
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": name, "arguments": args}}]}


def _loop_agent(tmp_path: Path, replies: list[dict], results=None) -> agent.Agent:
    a = agent.Agent(tmp_path, "m", FakeUI(approve_edits=True))
    it = iter(replies)
    a.chat = lambda: next(it)  # type: ignore[method-assign]
    if results is not None:
        res = iter(results)
        a.call = lambda name, args: next(res)  # type: ignore[method-assign]
    return a


def _nudges(a: agent.Agent) -> int:
    return sum(1 for m in a.messages if m.get("role") == "user" and "several times with the same" in m["content"])


def test_rerunning_tests_with_changing_results_is_not_a_loop(tmp_path: Path):
    run = _call("run_command", command="pytest -q")
    a = _loop_agent(tmp_path, [run, run, run, run, {"role": "assistant", "content": "ok"}],
                    results=["3 failed", "2 failed", "1 failed", "all passed"])
    assert a.run("fix") == "ok" and _nudges(a) == 0


def test_rereading_a_file_after_each_edit_is_not_a_loop(tmp_path: Path):
    (tmp_path / "f.py").write_text("x = 0\n")
    seq = []
    for i in range(3):
        seq += [_call("read_file", path="f.py"),
                _call("replace_in_file", path="f.py", old=f"x = {i}", new=f"x = {i + 1}")]
    a = _loop_agent(tmp_path, seq + [{"role": "assistant", "content": "done"}])
    assert a.run("bump") == "done" and _nudges(a) == 0
    assert (tmp_path / "f.py").read_text() == "x = 3\n"


def test_same_call_same_result_three_times_gets_one_nudge(tmp_path: Path):
    ls = _call("list_files", path=".")
    a = _loop_agent(tmp_path, [ls, ls, ls, {"role": "assistant", "content": "ok, stopping"}])
    assert a.run("x") == "ok, stopping" and _nudges(a) == 1


def test_still_repeating_after_the_nudge_stops_the_turn(tmp_path: Path):
    ls = _call("list_files", path=".")
    a = _loop_agent(tmp_path, [ls] * 10)
    out = a.run("x")
    assert out.startswith("Stopped: `list_files` kept giving the same result") and _nudges(a) == 1
    assert sum(1 for m in a.messages if m.get("role") == "tool") == 5  # 3, nudge, 2 more, stop


def test_alternating_cycle_is_caught(tmp_path: Path):
    a_, b_ = _call("list_files", path="."), _call("search", pattern="zzz")
    a = _loop_agent(tmp_path, [a_, b_, a_, b_, a_, b_, {"role": "assistant", "content": "k"}])
    a.run("x")
    assert _nudges(a) == 1


def test_different_arguments_are_not_a_loop(tmp_path: Path):
    for i in range(3):
        (tmp_path / f"f{i}.py").write_text("pass\n")
    seq = [_call("read_file", path=f"f{i}.py") for i in range(3)] * 2
    a = _loop_agent(tmp_path, seq + [{"role": "assistant", "content": "k"}])
    a.run("x")
    assert _nudges(a) == 0


def test_project_context_reads_mentat_rules_and_agents_md(tmp_path):
    (tmp_path / ".mentat").mkdir()
    (tmp_path / ".mentat" / "rules.md").write_text("Use uv.")
    (tmp_path / "AGENTS.md").write_text("Read HANDOFF.md first.")
    ctx = agent.project_context(tmp_path)
    assert "Use uv." in ctx and "Read HANDOFF.md first." in ctx


def test_engineering_rules_default_and_user_file(tmp_path, monkeypatch):
    monkeypatch.setattr(agent.Path, "home", lambda: tmp_path)
    rules = agent.engineering_rules()
    assert "Never create git worktrees" in rules and "Warnings are never ignored" in rules
    assert not any(ln.startswith("#") for ln in rules.splitlines())
    path = agent.ensure_user_rules()
    assert path == tmp_path / ".config" / "mentat" / "rules.md" and path.read_text() == agent.DEFAULT_RULES
    path.write_text("# my rules\n1. Always use tabs.\n")
    assert agent.engineering_rules() == "1. Always use tabs."
    agent.ensure_user_rules()  # existing file is kept
    assert "tabs" in path.read_text()
    path.write_text("# only comments\n\n")
    assert "Never create git worktrees" in agent.engineering_rules()
    agent.ensure_user_rules(reset=True)
    assert path.read_text() == agent.DEFAULT_RULES


def test_rules_in_system_prompt_and_reload(tmp_path, monkeypatch):
    monkeypatch.setattr(agent.Path, "home", lambda: tmp_path / "home")
    buf = io.StringIO()
    ui = agent.JsonUI(out=buf)
    (tmp_path / "proj").mkdir()
    a = agent.Agent(tmp_path / "proj", "m", ui=ui)
    assert "Never create git worktrees" in a.messages[0]["content"]
    agent.json_repl(a, inp=io.StringIO('{"type":"open_rules"}\n{"type":"quit"}\n'))
    path = tmp_path / "home" / ".config" / "mentat" / "rules.md"
    assert path.is_file() and '"type": "rules_file"' in buf.getvalue()
    path.write_text("1. Say hello first.\n")
    agent.json_repl(a, inp=io.StringIO('{"type":"reload_rules"}\n{"type":"quit"}\n'))
    assert "Say hello first." in a.messages[0]["content"]
    assert "Never create git worktrees" not in a.messages[0]["content"]


def test_commit_trailer_added_once():
    who = "mentat (gemma4:12b) <mentat@local>"
    out = agent.add_commit_trailer('git add app.py && git commit -m "Add x"', who)
    assert out == "git add app.py && git commit --trailer 'Co-Authored-By: mentat (gemma4:12b) <mentat@local>' -m \"Add x\""
    assert agent.add_commit_trailer(out, who) == out
    assert agent.add_commit_trailer("git status", who) == "git status"
    made_up = 'git commit -m "x" -m "Co-Authored-By: mentat (worker) <noreply@mentat.local>"'
    out = agent.add_commit_trailer(made_up, who)
    assert f"--trailer 'Co-Authored-By: {who}'" in out and out.count("--trailer") == 1


def test_commit_trailer_in_real_commit(tmp_path):
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "core.hooksPath", "/dev/null"], cwd=tmp_path, check=True)
    (tmp_path / "a.txt").write_text("x")
    ui = agent.JsonUI(out=io.StringIO(), allow=["git"])
    a = agent.Agent(tmp_path, "gemma4:12b", ui=ui)
    seen = []
    ui.approve_command = lambda c: seen.append(c) or True
    r = a.ws.run_command('git add a.txt && git commit -q -m "Add a"')
    assert r.startswith("exit code 0"), r
    assert "--trailer" in seen[0]  # the person approves the command with the trailer in it
    msg = subprocess.run(["git", "log", "-1", "--format=%B"], cwd=tmp_path, capture_output=True, text=True).stdout
    assert "Co-Authored-By: mentat (gemma4:12b) <mentat@local>" in msg
    assert "mentat adds the test results" in a.messages[0]["content"]  # PR text: the harness adds attribution


def test_no_attribution(tmp_path):
    a = agent.Agent(tmp_path, "m", ui=agent.JsonUI(out=io.StringIO()), attribution=False)
    assert a.ws.attribution == "" and "Generated with mentat" not in a.messages[0]["content"]


def test_warning_note():
    assert "never ignored" in agent.warning_note("app.py:4: DeprecationWarning: old")
    assert "never ignored" in agent.warning_note("npm WARN deprecated x")
    assert agent.warning_note("5\n3") == ""


def test_session_image_persistence_and_prune(tmp_path):
    """Pasted images are stored content-addressed on disk, restored on reload, and pruned when over cap."""
    import base64

    sess = tmp_path / "sessions" / "proj.json"
    img1 = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"A" * 128).decode("ascii")
    img2 = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"B" * 128).decode("ascii")

    a = agent.Agent(tmp_path, "m", ui=agent.JsonUI(out=io.StringIO()))
    a.session_file = sess
    a.messages.append({"role": "user", "content": "still doesn't load", "images": [img1, img1]})
    a.messages.append({"role": "assistant", "content": "Checking."})
    a.save_session()

    raw_saved = json.loads(sess.read_text())
    assert raw_saved[0]["images"][0].startswith("file:")
    # Duplicate image is deduplicated to the same file on disk
    img_files = list((sess.parent / "images").glob("*.img"))
    assert len(img_files) == 1

    # Reload into a fresh Agent and verify base64 image + visible messages are restored
    b = agent.Agent(tmp_path, "m", ui=agent.JsonUI(out=io.StringIO()))
    b.session_file = sess
    assert b.load_session() == 2
    assert b.messages[1]["images"] == [img1, img1]
    vis = b._visible_messages()
    assert vis[0]["images"] == [img1, img1]

    # Pruning respects _IMAGE_CACHE_MAX_BYTES
    b._IMAGE_CACHE_MAX_BYTES = 160
    b.messages.append({"role": "user", "content": "second", "images": [img2]})
    b.save_session()
    remaining = list((sess.parent / "images").glob("*.img"))
    assert len(remaining) == 1


def _chat(a, text):
    a.messages.append({"role": "user", "content": text})
    a.messages.append({"role": "assistant", "content": "ok"})
    a.save_session()


def test_incognito_chat_saves_nothing(tmp_path):
    sfile = tmp_path / "sess.json"
    a = agent.Agent(tmp_path, "m", ui=FakeUI(), session_file=sfile)
    _chat(a, "normal chat")
    assert a.set_incognito(True) is True
    # going incognito files the normal chat in history and starts blank
    assert [s["title"] for s in a.list_sessions()] == ["normal chat"]
    assert not sfile.exists()
    _chat(a, "secret chat")
    assert not sfile.exists()
    a.reset()  # New chat while incognito: still incognito, nothing archived
    assert a.incognito is True
    _chat(a, "another secret")
    assert a.set_incognito(False) is True
    assert [s["title"] for s in a.list_sessions()] == ["normal chat"]
    assert all("secret" not in p.read_text() for p in tmp_path.rglob("*.json"))
    assert a.set_incognito(False) is False


def test_delete_clear_and_prune_history(tmp_path):
    sfile = tmp_path / "sess.json"
    a = agent.Agent(tmp_path, "m", ui=FakeUI(), session_file=sfile)
    for t in ("one", "two", "three"):
        _chat(a, t)
        a.reset()
        time.sleep(0.002)
    ids = {s["title"]: s["id"] for s in a.list_sessions()}
    assert a.delete_sessions([ids["two"], "../sess", "x"]) == 1
    assert [s["title"] for s in a.list_sessions()] == ["three", "one"]
    # every chat is kept, and one that is only opened and left again keeps its place
    b = agent.Agent(tmp_path, "m", ui=FakeUI(), session_file=tmp_path / "full.json")
    for n in range(25):
        _chat(b, f"chat {n}")
        b.reset()
        time.sleep(0.002)
    b.load_history_session(b.list_sessions()[-1]["id"])
    _open = chatdates.current(b)["title"]
    _chat_ids = len(b.list_sessions())
    b.reset()
    assert _open == "chat 0" and _chat_ids == 24 and b.list_sessions()[-1]["title"] == "chat 0"
    b.history_days = 7
    b.load_history_session(b.list_sessions()[0]["id"])
    os.utime(b.session_file, (time.time() - 10 * 86400,) * 2)
    b.reset()
    assert len(b.list_sessions()) == 25
    # age out: make "one" 10 days old
    hdir = sfile.parent / "sess.history"
    old = int((time.time() - 10 * 86400) * 1000)
    (hdir / f"{ids['one']}.json").write_text(json.dumps({"id": ids["one"], "ts": old // 1000, "ms": old, "messages": [{"role": "user", "content": "one"}]}))
    a.history_days = 7
    assert [s["title"] for s in a.list_sessions()] == ["three"]
    wdir = agent.worker_log_dir(sfile)
    wdir.mkdir()
    (wdir / "w.json").write_text("{}")
    a.clear_history()
    assert a.list_sessions() == [] and not list(wdir.iterdir())


def test_json_repl_incognito_and_delete(tmp_path):
    sfile = tmp_path / "sess.json"
    buf = io.StringIO()
    ui = agent.JsonUI(out=buf)
    a = agent.Agent(tmp_path, "m", ui=ui, session_file=sfile)
    _chat(a, "keep me")
    a.reset()
    _chat(a, "drop me")
    a.reset()
    sid = next(s["id"] for s in a.list_sessions() if s["title"] == "drop me")
    cmds = [{"type": "set_incognito", "on": True}, {"type": "delete_sessions", "ids": [sid]},
            {"type": "set_incognito", "on": False}, {"type": "quit"}]
    agent.json_repl(a, inp=io.StringIO("".join(json.dumps(c) + "\n" for c in cmds)))
    events = [json.loads(line) for line in buf.getvalue().splitlines() if line.strip()]
    assert [e["on"] for e in events if e["type"] == "incognito"] == [True, False]
    assert events[0]["incognito"] is False
    sess = [e for e in events if e["type"] == "sessions"]
    assert [s["title"] for s in sess[-1]["sessions"]] == ["keep me"]


def test_kv_cache_prefix_options_and_chunked_trim(tmp_path):
    """#83 stable system prefix, #84 unified Ollama options, #85 chunked tool-output masking."""
    from mentat import llm

    # #83: project_context omits volatile git status so system prompt stays byte-identical
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "dirty.txt").write_text("hi")
    ctx = agent.project_context(tmp_path)
    assert "Git status:" not in ctx
    assert "dirty.txt" in agent.git_status_note(tmp_path)

    # #84: unified Ollama options
    assert llm.chat_options() == {"num_ctx": llm.DEFAULT_NUM_CTX}
    assert llm.chat_options(16384, temperature=0) == {"num_ctx": 16384, "temperature": 0}

    # #85: chunked trim drops from >75% to <=55% in one pass instead of trimming 1 item per turn
    a = agent.Agent(tmp_path, "m", ui=agent.JsonUI(out=io.StringIO()), context=1000)
    for i in range(10):
        a.messages.append({"role": "tool", "content": f"line{i}\n" + ("x" * 300)})
    for i in range(6):
        a.messages.append({"role": "user", "content": f"recent {i}"})
    a.trim()
    masked = sum(1 for m in a.messages if "(old output removed to save space)" in str(m.get("content", "")))
    assert masked >= 3  # trimmed a full chunk, not just 1 message


def test_typed_tool_errors_and_fresh_worker_retry(tmp_path):
    """#86 typed tool errors (fix-arg/stop/retry) and #87 fresh-worker retry after failed repair loop."""
    from mentat.orchestrator import Orchestrator

    a = agent.Agent(tmp_path, "m", ui=agent.JsonUI(out=io.StringIO()))
    assert "error: [fix-arg]" in a.call("no_such_tool", {})
    assert "error: [fix-arg]" in a.call("read_file", {})
    assert "error: [stop]" in a.call("open_preview", {"url": "https://example.com"})

    # #87: Orchestrator spawns one fresh worker when the first worker returns "NOT finished: checks still fail..."
    calls = []

    class FakeWorker:
        def __init__(self, reply):
            self._reply = reply
            self.actions = []
            self.ws = type("W", (), {"undo": []})()
            self.was_cancelled = False

        def run(self, brief, images=None):
            calls.append(brief)
            return self._reply

    replies = iter(["NOT finished: checks still fail after 3 repair tries (pytest).", "Fixed and passing."])
    orch = Orchestrator(
        tmp_path,
        "m",
        ui=agent.JsonUI(out=io.StringIO()),
        chat_fn=lambda m, msgs, tools: {"message": {"tool_calls": [{"function": {"name": "dispatch_worker", "arguments": {"notes": "fix"}}}]}},
        worker_factory=lambda *args, **kw: FakeWorker(next(replies)),
    )
    out = orch.run("fix the bug")
    assert out == "Fixed and passing."
    assert len(calls) == 2
    assert "Previous worker left failing checks:" in calls[1]


def test_async_orchestrator_answers_while_worker_runs(tmp_path):
    """#62: Orchestrator replies immediately while a background worker is mid-run."""
    import threading
    from mentat.orchestrator import Orchestrator

    gate = threading.Event()
    started = threading.Event()
    done_ev = threading.Event()
    results = []

    class SlowWorker:
        def __init__(self):
            self.actions = []
            self.ws = type("W", (), {"undo": []})()
            self.was_cancelled = False

        def run(self, brief, images=None):
            started.set()
            gate.wait(timeout=5)
            return "Worker finished refactoring."

    def fake_chat(model, msgs, tools):
        last = msgs[-1]["content"]
        if "what is going on" in last:
            return {"message": {"content": "The worker is currently refactoring the module."}}
        return {"message": {"tool_calls": [{"function": {"name": "dispatch_worker", "arguments": {"notes": "refactor"}}}]}}

    orch = Orchestrator(
        tmp_path,
        "m",
        ui=agent.JsonUI(out=io.StringIO()),
        chat_fn=fake_chat,
        worker_factory=lambda *args, **kw: SlowWorker(),
    )

    reply1, running1 = orch.submit("refactor module", on_done=lambda s, c, a: (results.append(s), done_ev.set()))
    assert reply1 is None and running1 is True
    assert started.wait(timeout=2)

    # While worker is blocked on `gate`, orchestrator answers immediately!
    reply2, running2 = orch.submit("what is going on?")
    assert reply2 == "The worker is currently refactoring the module."
    assert running2 is True

    gate.set()
    assert done_ev.wait(timeout=2)
    assert results == ["Worker finished refactoring."]


def test_postmortem_harness_checks(tmp_path):
    """#63: YAML validation, post-edit diff snippet, and whitespace-only git diff detection."""
    a = agent.Agent(tmp_path, "m", ui=FakeUI())
    # Tab indentation in YAML triggers warning
    res = a.ws.write_file("cfg.yml", "session:\n\tdomain: loki.lab\n")
    assert "warning: YAML error" in res

    # Post-edit diff snippet shown on update
    res2 = a.ws.replace_in_file("cfg.yml", "\tdomain: loki.lab", "  domain: loki.lab")
    assert "Diff:" in res2 and "+  domain: loki.lab" in res2

    # Whitespace-only git diff detection
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@local"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "cfg.yml"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=tmp_path, check=True)
    assert agent._is_whitespace_only_diff(tmp_path) is False
    (tmp_path / "cfg.yml").write_text("session:\n    domain: loki.lab\n")
    assert agent._is_whitespace_only_diff(tmp_path) is True
    (tmp_path / "cfg.yml").write_text("session:\n  domain: other.local\n")
    assert agent._is_whitespace_only_diff(tmp_path) is False


def test_agents_md_fits_what_mentat_reads():
    """#139: project_context only passes the first 3000 characters of AGENTS.md to the model; anything after
    that was invisible to mentat (it was 3600 on Dec 17)."""
    root = Path(__file__).resolve().parent.parent
    text = (root / "AGENTS.md").read_text()
    assert len(text) <= 3000, f"AGENTS.md is {len(text)} characters; mentat only reads 3000"
    assert ".local/share/mentat/sessions" in text  # where its own logs live


def test_lessons_file_fits_and_is_loaded():
    """.mentat/rules.md holds lessons from mentat's own logged mistakes; it only helps if mentat sees all of it."""
    from mentat.agent import project_context
    root = Path(__file__).resolve().parent.parent
    text = (root / ".mentat" / "rules.md").read_text()
    assert len(text) <= 3000, f".mentat/rules.md is {len(text)} characters; mentat only reads 3000"
    ctx = project_context(root)
    assert text.strip().splitlines()[-1] in ctx


def test_command_env_drops_mentats_own_src_from_pythonpath(tmp_path, monkeypatch):
    # Seen when mentat fixed #10 under the benchmark driver: PYTHONPATH=<harness>/src leaked into the worker's
    # pytest, which then tested the harness's code instead of the worktree's.
    own = str(agent._OWN_SRC)
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join([own, "/other/lib"]))
    assert agent.command_env()["PYTHONPATH"] == "/other/lib"
    monkeypatch.setenv("PYTHONPATH", own)
    assert "PYTHONPATH" not in agent.command_env()
    stripped = agent.command_env({"PYTHONPATH": "/x", "A": "1"})
    stripped.pop("PYTEST_XDIST_AUTO_NUM_WORKERS", None)
    assert stripped == {"PYTHONPATH": "/x", "A": "1", "MENTAT_RUNS_THIS": "1"}
    ws_agent = agent.Agent(tmp_path, "fake:x", ui=agent.JsonUI(out=io.StringIO(), allow=["python3"]))
    monkeypatch.setattr(ws_agent.ws.ui, "approve_command", lambda c: True)  # without bwrap, inline code asks
    monkeypatch.setenv("PYTHONPATH", own)
    r = ws_agent.ws.run_command('python3 -c "import os; print(os.environ.get(\'PYTHONPATH\', \'none\'))"')
    assert r.rstrip().endswith("none"), r


def test_command_env_strips_mentat_runtime_vars(monkeypatch):
    monkeypatch.setenv("MENTAT_SOME_SWITCH", "on")
    monkeypatch.setenv("MENTAT_MAX_CTX", "8192")
    monkeypatch.setenv("KEEP_ME", "yes")
    env = agent.command_env()
    assert [k for k in env if k.startswith("MENTAT_")] == ["MENTAT_RUNS_THIS"]
    assert env["KEEP_ME"] == "yes"
    stripped = agent.command_env({"MENTAT_SOME_SWITCH": "1", "A": "1"})
    stripped.pop("PYTEST_XDIST_AUTO_NUM_WORKERS", None)
    assert stripped == {"A": "1", "MENTAT_RUNS_THIS": "1"}


def test_command_env_caps_xdist_workers_by_ram(monkeypatch):
    from mentat import workspace

    def _mock_meminfo(avail_gb: float, cpus: int):
        kb = int(avail_gb * 1024 * 1024)
        real_read_text = Path.read_text

        def fake_read_text(self, *args, **kwargs):
            if str(self) == "/proc/meminfo":
                return f"MemTotal:       {kb * 2} kB\nMemAvailable:   {kb} kB\n"
            return real_read_text(self, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", fake_read_text)
        monkeypatch.setattr(os, "cpu_count", lambda: cpus)

    # Low RAM (2 GB on 16-core host) -> caps to 1
    _mock_meminfo(2, 16)
    assert workspace.command_env({"A": "1"})["PYTEST_XDIST_AUTO_NUM_WORKERS"] == "1"

    # Medium RAM (12 GB on 24-core host) -> caps to 8
    _mock_meminfo(12, 24)
    assert workspace.command_env({"A": "1"})["PYTEST_XDIST_AUTO_NUM_WORKERS"] == "8"

    # High RAM (64 GB on 8-core host) -> caps to 8 (CPU count)
    _mock_meminfo(64, 8)
    assert workspace.command_env({"A": "1"})["PYTEST_XDIST_AUTO_NUM_WORKERS"] == "8"

    # Explicit PYTEST_XDIST_AUTO_NUM_WORKERS already in env -> preserved unchanged
    assert workspace.command_env({"PYTEST_XDIST_AUTO_NUM_WORKERS": "4"})["PYTEST_XDIST_AUTO_NUM_WORKERS"] == "4"

    # Missing /proc/meminfo -> does not crash, leaves env unset
    real_read_text = Path.read_text

    def missing_read_text(self, *args, **kwargs):
        if str(self) == "/proc/meminfo":
            raise FileNotFoundError("/proc/meminfo")
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", missing_read_text)
    assert "PYTEST_XDIST_AUTO_NUM_WORKERS" not in workspace.command_env({"A": "1"})


def test_compact_quiet_replaces_prior_summary_instead_of_snowballing(tmp_path, monkeypatch):
    a = agent.Agent(tmp_path, "fake:x", ui=FakeUI(), auto_checks=False)
    a.messages.append({"role": "user", "content": "Original task text."})
    a._task_idx = len(a.messages) - 1
    summaries = iter(["- first summary", "- second summary"])
    monkeypatch.setattr(a, "chat", lambda: {"content": next(summaries)})

    a.messages.append({"role": "assistant", "content": "step 1"})
    a.compact(quiet=True)
    assert "- first summary" in a.messages[a._task_idx]["content"]

    a.messages.append({"role": "assistant", "content": "step 2"})
    a.compact(quiet=True)
    text = a.messages[a._task_idx]["content"]
    assert text.startswith("Original task text.\n\n(Context was compacted.")
    assert "- second summary" in text
    assert "- first summary" not in text
    assert text.count("(Context was compacted.") == 1


TOOLS = [{"function": {"name": n, "parameters": {"properties": p}}} for n, p in (
    ("search", {"query": {"type": "string"}, "limit": {"type": "integer"}}),
    ("read_file", {"path": {"type": "string"}}),
    ("write_file", {"path": {"type": "string"}, "content": {"type": "string"}}))]


def test_tool_calls_written_as_text_are_read():
    import pytest
    from mentat.toolfmt import CutOffCall, text_tool_calls
    xml = "Looking.\n<tool_call>\n<function=search>\n<parameter=query>\nturn-dot\n</parameter>\n<parameter=limit>\n5\n</parameter>\n</function>\n</tool_call>"
    calls, rest = text_tool_calls(xml, TOOLS)
    assert calls == [{"function": {"name": "search", "arguments": {"query": "turn-dot", "limit": 5}}}] and rest == "Looking."
    js = '<tool_call>{"name": "read_file", "arguments": "{\\"path\\": \\"a.py\\"}"}</tool_call>'
    assert text_tool_calls(js, TOOLS)[0][0]["function"]["arguments"] == {"path": "a.py"}
    # file content keeps its text and newlines, whatever it looks like
    w = "<function=write_file>\n<parameter=path>\nx.json\n</parameter>\n<parameter=content>\n{\"a\": 1}\n\n</parameter>\n</function>"
    assert text_tool_calls(w, TOOLS)[0][0]["function"]["arguments"]["content"] == '{"a": 1}\n'
    for cut in ("<tool_call>\n<function=search>",  # the Dec 19 nemotron replies
                "<function=write_file>\n<parameter=content>\ndef g():\n    ret",
                '<TOOLCALL>[{"name": "search", "argu'):
        with pytest.raises(CutOffCall):
            text_tool_calls(cut, TOOLS)
    prose = "The format is `<function=search>` and it works. All done."
    assert text_tool_calls(prose, TOOLS) == ([], prose)  # a mention is not a call
    assert text_tool_calls("<function=nope>\n</function>", TOOLS)[0] == []  # a tool it doesn't have stays text
    assert text_tool_calls("plain answer", TOOLS) == ([], "plain answer")


def test_a_think_capped_reply_is_asked_again(tmp_path: Path):
    a = agent.Agent(tmp_path, "nemotron-3-nano:4b", FakeUI())
    replies = iter([
        {"role": "assistant", "content": "", "thinking": "x" * 100, "think_capped": True},
        {"role": "assistant", "content": "Done."},
    ])
    a.chat = lambda: next(replies)  # type: ignore[method-assign]
    assert a.run("fix it") == "Done."
    assert sum(1 for m in a.messages if m.get("content") == agent.EMPTY_NOTE) == 1
    assert not any("think_capped" in m or m.get("thinking") for m in a.messages)


def test_think_capped_retries_are_capped(tmp_path: Path):
    a = agent.Agent(tmp_path, "nemotron-3-nano:4b", FakeUI())
    a.chat = lambda: {"role": "assistant", "content": "", "thinking": "x", "think_capped": True}  # type: ignore[method-assign]
    a.run("go")
    assert sum(1 for m in a.messages if m.get("content") == agent.EMPTY_NOTE) == agent.MAX_EMPTY


def test_nemotron_9b_toolcall_lists_are_read():
    from mentat.agent import text_tool_calls
    t = 'ok <TOOLCALL>[{"name": "read_file", "arguments": {"path": "a.py"}}, {"name": "search", "arguments": {"query": "x"}}]</TOOLCALL>'
    calls, rest = text_tool_calls(t, TOOLS)
    assert [c["function"]["name"] for c in calls] == ["read_file", "search"] and rest == "ok"


def test_loop_guard_per_tool_nudges_and_edit_reset():
    lg = agent.LoopGuard()
    # 3 identical read_file calls -> nudge for read_file.
    for _ in range(3):
        lg.record("read_file", {"path": "a.py"}, "content", edits=0)
    assert lg.check() == "nudge" and lg.nudged is True

    # Getting stuck on a DIFFERENT tool (replace_in_file) still gets its own nudge instead of instant stop.
    for _ in range(3):
        lg.record("replace_in_file", {"path": "a.py", "old": "x", "new": "y"}, "error: 0 times", edits=0)
    assert lg.check() == "nudge" and lg.what == "`replace_in_file`"

    # Repeating that nudged tool twice more stops.
    for _ in range(2):
        lg.record("replace_in_file", {"path": "a.py", "old": "x", "new": "y"}, "error: 0 times", edits=0)
    assert lg.check() == "stop"

    # Once a file edit lands (edits increases), nudged tools reset so future loops get a fresh nudge.
    lg.record("write_file", {"path": "a.py"}, "updated a.py", edits=1)
    assert lg.check() == "" and lg.nudged is False
    for _ in range(3):
        lg.record("read_file", {"path": "a.py"}, "new content", edits=1)
    assert lg.check() == "nudge"

    # Setter remains backwards-compatible with strategy-swap reset (`loops.nudged = False`).
    lg.nudged = False
    assert lg.nudged is False

    # Undo lowers edits count -> _last_edits syncs down so the next real edit still clears nudges.
    lg2 = agent.LoopGuard()
    for _ in range(3):
        lg2.record("read_file", {"path": "a.py"}, "v2", edits=2)
    assert lg2.check() == "nudge" and lg2.nudged is True
    lg2.record("read_file", {"path": "b.py"}, "v1", edits=1)  # undo dropped edits from 2 -> 1
    assert lg2.check() == "" and lg2.nudged is True           # undo alone does not clear nudges
    lg2.record("write_file", {"path": "a.py"}, "ok", edits=2)  # new edit raises 1 -> 2
    assert lg2.check() == "" and lg2.nudged is False          # cleared!


def test_loop_guard_preserves_exact_nudged_hash_across_edits():
    lg = agent.LoopGuard()
    for _ in range(3):
        lg.record("run_command", {"command": "agent --help"}, "usage: agent", edits=0)
    assert lg.check() == "nudge" and lg.nudged is True

    # Advancing edits clears lg.nudged, but repeating the exact nudged call+output twice stops.
    lg.record("write_file", {"path": "a.py"}, "ok", edits=1)
    assert lg.check() == "" and lg.nudged is False

    lg.record("run_command", {"command": "agent --help"}, "usage: agent", edits=1)
    assert lg.check() == ""
    lg.record("run_command", {"command": "agent --help"}, "usage: agent", edits=1)
    assert lg.check() == "stop" and lg.what == "`run_command`"

    # A different run_command (or same args with new output) at edits=1 still gets "nudge".
    lg2 = agent.LoopGuard()
    for _ in range(3):
        lg2.record("run_command", {"command": "agent --help"}, "usage: agent", edits=0)
    assert lg2.check() == "nudge"
    lg2.record("write_file", {"path": "a.py"}, "ok", edits=1)
    assert lg2.check() == ""
    for _ in range(3):
        lg2.record("run_command", {"command": "agent --version"}, "1.0", edits=1)
    assert lg2.check() == "nudge"

    # Explicitly setting lg.nudged = False clears _nudged_keys too.
    lg.nudged = False
    for _ in range(3):
        lg.record("run_command", {"command": "agent --help"}, "usage: agent", edits=1)
    assert lg.check() == "nudge"


def test_post_compaction_resets_last_read_key_and_loop_guard(tmp_path: Path, monkeypatch):
    """#605: after self.compact(quiet=True), same_read must not block re-reading the file that
    compaction just erased, and LoopGuard state starts fresh."""
    (tmp_path / "f.py").write_text("x = 1\n")
    monkeypatch.setenv("MENTAT_SWA_TRIM", "0")
    a = agent.Agent(tmp_path, "m", FakeUI(approve_edits=True), context=100000, auto_checks=False)
    a.ws.branch_guard = False
    # Seed >6 messages so needs_compact triggers on turn 2 once last_prompt_tokens >= 85% of context.
    for i in range(6):
        a.messages.append({"role": "user" if i % 2 == 0 else "assistant", "content": f"old {i}"})

    read_call = _call("read_file", path="f.py")
    turn = 0

    def fake_chat():
        nonlocal turn
        turn += 1
        if turn == 1:
            a.last_prompt_tokens = 90000  # triggers compact() at start of turn 2 (after turn 1's read_file)
            return read_call
        if turn == 2:
            return read_call  # exact same read_file right after compaction must NOT hit same_read!
        return {"role": "assistant", "content": "done"}

    compacts = []

    def fake_compact(quiet=False):
        compacts.append((quiet, turn))
        a.messages = [a.messages[0], {"role": "user", "content": "compacted summary"}]
        a._task_idx = 1
        a.last_prompt_tokens = 100
        return "compacted"

    monkeypatch.setattr(a, "chat", fake_chat)
    monkeypatch.setattr(a, "compact", fake_compact)

    out = a.run("inspect f.py")
    assert out == "done"
    assert compacts == [(True, 1)]  # compacted right after turn 1's read_file, before turn 2
    tool_outputs = [m["content"] for m in a.messages if m.get("role") == "tool"]
    assert len(tool_outputs) == 1
    assert "Already read" not in tool_outputs[0]
    assert "x = 1" in tool_outputs[0]


def test_retry_while_compacting_asks_for_the_summary_again(tmp_path: Path, monkeypatch):
    """The conductor's retry reached the summary call and ended the run with an empty "error:"."""
    (tmp_path / "f.py").write_text("x = 1\n")
    monkeypatch.setenv("MENTAT_SWA_TRIM", "0")
    a = agent.Agent(tmp_path, "m", FakeUI(approve_edits=True), context=100000, auto_checks=False)
    a.ws.branch_guard = False
    for i in range(6):
        a.messages.append({"role": "user" if i % 2 == 0 else "assistant", "content": f"old {i}"})
    summaries = []

    def fake_chat():
        if a.condensing:
            summaries.append(a.messages[-1]["content"])
            if len(summaries) == 1:
                raise agent.RetryStep()
            return {"role": "assistant", "content": "- f.py read"}
        if not summaries:
            a.last_prompt_tokens = 90000
            return _call("read_file", path="f.py")
        return {"role": "assistant", "content": "done"}

    monkeypatch.setattr(a, "chat", fake_chat)
    assert a.run("inspect f.py") == "done"
    assert len(summaries) == 2 and summaries[0] == summaries[1]
    assert not any(m["content"] == summaries[0] for m in a.messages)  # asked twice, left in the chat never


def test_same_read_suggests_search_and_range(tmp_path: Path, monkeypatch):
    (tmp_path / "f.py").write_text("x = 1\n")
    monkeypatch.setenv("MENTAT_SWA_TRIM", "0")
    a = agent.Agent(tmp_path, "m", FakeUI(approve_edits=True), context=100000, auto_checks=False)
    a.ws.branch_guard = False
    read_call = _call("read_file", path="f.py")
    replies = iter([read_call, read_call, {"role": "assistant", "content": "done"}])
    monkeypatch.setattr(a, "chat", lambda: next(replies))

    assert a.run("inspect f.py") == "done"
    tool_outputs = [m["content"] for m in a.messages if m.get("role") == "tool"]
    assert len(tool_outputs) == 2
    assert tool_outputs[1] == (
        "Already read f.py above with no changes since. "
        "If what you need was past where the output was cut, use "
        "search(pattern, path='f.py') or read_file with start and end; "
        "otherwise make your edit or reply now."
    )


def test_fat_target_note_detects_image_writers_and_ignores_others(tmp_path: Path):
    from mentat import churn

    def fake_fs(d: Path) -> str:
        s = str(d)
        if s.startswith("/mnt/fat"):
            return "vfat"
        if s.startswith("/mnt/msdos"):
            return "msdos"
        if s.startswith("/mnt/exfat"):
            return "exfat"
        return "ext4"

    for cmd, expected_dir in [
        ("fallocate -l 4G /mnt/fat/minix.img", "/mnt/fat"),
        ("sudo truncate -s 8G /mnt/msdos/disk.img", "/mnt/msdos"),
        ("truncate --size=4G /mnt/exfat/disk.img", "/mnt/exfat"),
        ("qemu-img create -f raw /mnt/fat/disk.img 10G", "/mnt/fat"),
        ("dd if=/dev/zero of=/mnt/fat/disk.img bs=1M count=4096", "/mnt/fat"),
        ("cd /mnt/fat && fallocate -l 4G rel.img", "/mnt/fat"),
    ]:
        note = churn.fat_target_note(cmd, root=tmp_path, fstype_fn=fake_fs)
        assert note == (
            f"NOT RUN: {expected_dir} is FAT (no sparse files, 4 GB file limit), so this would hang until timeout. "
            "Use qemu-img create -f qcow2 on an ext4 location, or reformat the target as ext4 if the person allowed it."
        ), cmd

    # Allowed: ext4 target, non-size truncate, qemu-img info, grep/echo mentioning the words.
    for cmd in [
        "fallocate -l 4G /var/tmp/minix.img",
        "truncate -c /mnt/fat/disk.img",
        "qemu-img info /mnt/fat/disk.img",
        "grep fallocate README.md",
        "echo 'dd if=/dev/zero of=/mnt/fat/x'",
    ]:
        assert churn.fat_target_note(cmd, root=tmp_path, fstype_fn=fake_fs) == "", cmd


def test_agent_blocks_fat_target_and_records_trip(tmp_path: Path, monkeypatch):
    from mentat import churn

    monkeypatch.setenv("MENTAT_SWA_TRIM", "0")
    fat_dir = tmp_path / "fat_usb"
    fat_dir.mkdir()
    monkeypatch.setattr(churn, "_fs_type", lambda d: "vfat" if d == fat_dir else "ext4")

    a = agent.Agent(tmp_path, "m", FakeUI(approve_edits=True), context=100000, auto_checks=False)
    a.ws.branch_guard = False
    called = []
    monkeypatch.setattr(a, "call", lambda name, args: called.append((name, args)) or "exit code 0")

    # Target inside a non-existent subdir walks up to fat_dir.
    cmd = f"fallocate -l 4G {fat_dir}/sub/minix.img"
    replies = iter([_call("run_command", command=cmd), {"role": "assistant", "content": "ok"}])
    monkeypatch.setattr(a, "chat", lambda: next(replies))

    assert a.run("create disk image") == "ok"
    assert called == []
    tool_outputs = [m["content"] for m in a.messages if m.get("role") == "tool"]
    assert len(tool_outputs) == 1 and tool_outputs[0].startswith(f"NOT RUN: {fat_dir} is FAT")
    assert a.trace.guards.get("fat_target") == 1


def test_build_repeat_guard_and_agent_append_once(tmp_path: Path, monkeypatch):
    from mentat import churn

    g = churn.BuildRepeatGuard()
    fail_a = "exit code 2\nline 1\nerror: missing elf32 toolchain"
    fail_b = "exit code 2\ndifferent error"
    assert g.check("make build", "exit code 0\nerror: missing elf32 toolchain") == ""
    assert g.check("make build", "exit code 1\n   \n") == ""
    assert g.check("make build", fail_a) == ""
    assert g.check("make other", fail_a) == ""
    assert g.check("make build", fail_b) == ""
    note = g.check("make build", "exit code 2\nother preamble\nerror: missing elf32 toolchain")
    assert note == (
        "This build fails the same way on this host. Before patching the toolchain, "
        "check for a prebuilt image or release, or ask the person."
    )
    assert g.check("make build", fail_a) == ""  # once per task

    monkeypatch.setenv("MENTAT_SWA_TRIM", "0")
    a = agent.Agent(tmp_path, "m", FakeUI(approve_edits=True), context=100000, auto_checks=False)
    a.ws.branch_guard = False
    long_fail = "exit code 2\n" + ("x" * (agent.MAX_TOOL_OUTPUT + 200)) + "\nerror: missing elf32 toolchain"
    monkeypatch.setattr(a, "call", lambda name, args: long_fail)
    cmd_call = _call("run_command", command="make iso")
    replies = iter([cmd_call, cmd_call, cmd_call, {"role": "assistant", "content": "asking"}])
    monkeypatch.setattr(a, "chat", lambda: next(replies))

    assert a.run("build minix iso") == "asking"
    tool_outputs = [m["content"] for m in a.messages if m.get("role") == "tool"]
    assert len(tool_outputs) == 3
    assert churn.BUILD_REPEAT_NOTE not in tool_outputs[0]
    assert tool_outputs[1].endswith(churn.BUILD_REPEAT_NOTE)  # survives MAX_TOOL_OUTPUT truncation
    assert churn.BUILD_REPEAT_NOTE not in tool_outputs[2]
    assert a.trace.guards.get("build_repeat") == 1


def test_chat_once_caps_num_predict_and_think_cap_triggers_with_partial_content(tmp_path: Path, monkeypatch):
    """#605: _chat_once sends capped num_predict and aborts runaway thinking even if partial content streamed."""
    import fake_llama

    seen_bodies: list[dict] = []

    class _Handler(fake_llama.Handler):
        def do_POST(self):  # noqa: N802
            seen_bodies.append(self.body())
            self.start()
            try:
                self.chunk({"message": {"content": "Hmm, "}})
                self.chunk({"message": {"thinking": "t" * 60}})
                self.chunk({"message": {"thinking": "t" * 60}})
                self.chunk({"message": {"content": "never reached"}, "done": True})
            except OSError:
                pass

    srv = fake_llama.serve(monkeypatch, _Handler)
    try:
        monkeypatch.setattr(agent, "_gpu_util", lambda: None)
        monkeypatch.setenv("MENTAT_THINK_CAP", "50")
        monkeypatch.delenv("MENTAT_WORKER_OPTIONS", raising=False)

        a = agent.Agent(tmp_path, "m", FakeUI(), context=32768, auto_checks=False)
        a.messages.append({"role": "user", "content": "hi"})
        reply = a._chat_once()
        assert reply.get("think_capped") is True
        assert seen_bodies and seen_bodies[0]["max_tokens"] == 9600
    finally:
        srv.shutdown()


def test_diff_from_undo_compares_the_first_saved_version_with_now(tmp_path):
    from mentat.workspace import diff_from_undo
    f, new = tmp_path / "a.py", tmp_path / "b.py"
    f.write_text("x = 3\n")
    new.write_text("y = 1\n")
    out = diff_from_undo(tmp_path, [(f, "x = 1\n"), (f, "x = 2\n"), (new, None)])
    assert "-x = 1" in out and "+x = 3" in out and "x = 2" not in out and "+++ b/b.py" in out
    assert diff_from_undo(tmp_path, [(f, "x = 1\n")], max_chars=10).endswith("...(diff cut)")


def test_the_chat_hears_who_stopped_a_run():
    """A stop the person asked for is no news to them, the conductor's own is (the desktop notification)."""
    from types import SimpleNamespace

    from mentat import requestchat
    for why, cancelled, by in (("", True, None), ("asked in chat", True, None), ("it got stuck", True, "mentat"), ("it got stuck", False, None)):
        sent = []
        agent = SimpleNamespace(messages=[], save_session=lambda: None, clear_inflight=lambda: None, ui=SimpleNamespace(emit=sent.append))
        requestchat.RequestInChat(agent, SimpleNamespace(stop_reason=why, finished=False), {"content": "go"}).done("over", cancelled, [])
        assert sent[-1].get("by") == by
