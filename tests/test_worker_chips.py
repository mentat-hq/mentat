"""Worker line + split view (#worker-chips): the conductor emits job_start (title + one-line ack) when it
starts a worker, and the worker's checklist tool emits its step list for the panel."""
import threading
from pathlib import Path

from mentat import agent
from mentat.orchestrator import Orchestrator, ack_line, job_title_for
from test_agent import FakeUI


class EmitUI(FakeUI):
    def __init__(self):
        super().__init__()
        self.events: list[dict] = []

    def emit(self, event: dict) -> None:
        self.events.append(event)


def test_job_title_and_ack_fallbacks():
    assert job_title_for("  fix the dots rail colour. ", "x") == "Fix the dots rail colour"
    assert job_title_for("", "\n\nmake the rail amber\nand more") == "Make the rail amber"
    long = job_title_for(None, "word " * 40)
    assert len(long) <= 61 and long.endswith("…")
    assert ack_line("") == "On it."
    assert ack_line("Looking at the rail now. Then I will plan it all out in detail.") == "Looking at the rail now."
    # Dec 17 gemma run: the "ack" was a four-line answer that the worker's report then repeated.
    assert ack_line("`calc.py` contains the core arithmetic logic, `test_calc.py` provides a suite of unit tests to "
                    "verify that logic, and the README provides documentation on how to use and run it.") == "On it."
    assert ack_line("The three files work together as a standard Python project structure:\n- `calc.py`: the core.") == "On it."


def test_submit_emits_job_start_before_the_worker_runs(tmp_path: Path):
    ui = EmitUI()
    started = threading.Event()

    def factory(root, model, **kw):
        w = agent.Agent(root, model, kw["ui"], enable_mcp=False)
        w.run = lambda brief, images=None: (started.set(), "done")[1]  # type: ignore[method-assign]
        return w

    def front(model, messages, tools):
        return {"message": {"role": "assistant", "content": "Looking at it now.",
                            "tool_calls": [{"function": {"name": "dispatch_worker",
                                                         "arguments": {"notes": "n", "title": "fix the rail"}}}]}}

    orch = Orchestrator(tmp_path, "m", ui=ui, enable_mcp=False, worker_factory=factory, chat_fn=front)
    done = threading.Event()
    reply, running = orch.submit("please fix the rail", on_done=lambda *a: done.set())
    assert reply is None and running
    assert done.wait(3) and started.is_set()
    kinds = [e["type"] for e in ui.events]
    assert kinds.index("job_start") < kinds.index("run_start")
    js = next(e for e in ui.events if e["type"] == "job_start")
    assert js == {"type": "job_start", "job": 1, "title": "Fix the rail", "ack": "Looking at it now."}


def test_checklist_tool_emits_steps_and_progress(tmp_path: Path):
    ui = EmitUI()
    a = agent.Agent(tmp_path, "m", ui, enable_mcp=False)
    assert "checklist" in {t["function"]["name"] for t in a.tools()}
    assert "give steps" in a.call("checklist", {"done": 1})
    out = a.call("checklist", {"steps": "1. Read the code\n- [ ] Change it\n\nRun checks"})
    assert out.startswith("ok (0/3 done)") and "Next: Read the code" in out
    assert ui.events[-1] == {"type": "checklist", "steps": ["Read the code", "Change it", "Run checks"], "done": 0}
    assert "All steps done" in a.call("checklist", {"done": 9})
    assert ui.events[-1]["done"] == 3
    assert not any(p.is_file() for p in tmp_path.iterdir())  # changes nothing in the project


def test_extension_opens_worker_split_and_relays_replies():
    """extension.js: a reply typed in the panel's own worker view (worker_steer) becomes a steer message; the optional
    "Open in editor" (open_worker) makes one editor-area webview beside the chat, events are relayed to it, a reply
    typed there becomes a steer message (only while a task runs), and closing it tells the chat."""
    import json
    import shutil
    import subprocess

    import pytest
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    ext = Path(__file__).resolve().parents[1] / "vscode-extension" / "extension.js"
    script = f"""
    const assert = require("assert");
    const Module = require("module");
    const origLoad = Module._load;
    let provider = null; const panels = [];
    const uri = (s) => ({{ toString: () => s, fsPath: s }});
    Module._load = function (req) {{
      if (req === "vscode") return {{
        EventEmitter: class {{ constructor() {{ this.event = () => {{}}; }} fire() {{}} }},
        ViewColumn: {{ Beside: -2 }},
        Uri: {{ file: (p) => uri(p), parse: (s) => uri(s), joinPath: (b, ...p) => uri([b.toString(), ...p].join("/")) }},
        ConfigurationTarget: {{}}, workspace: {{ workspaceFolders: [{{ uri: {{ fsPath: "/tmp" }} }}], getConfiguration: () => ({{ get: (_, d) => d, inspect: () => ({{}}) }}),
          registerTextDocumentContentProvider: () => ({{ dispose() {{}} }}), onDidChangeTextDocument: () => ({{ dispose() {{}} }}), onDidSaveTextDocument: () => ({{ dispose() {{}} }}),
          onDidChangeWorkspaceFolders: () => ({{ dispose() {{}} }}), onDidChangeConfiguration: () => ({{ dispose() {{}} }}) }},
        window: {{ tabGroups: {{ all: [], onDidChangeTabs: () => ({{ dispose() {{}} }}) }},
          registerWebviewPanelSerializer: () => ({{ dispose() {{}} }}), registerWebviewViewProvider: (id, p) => {{ provider = p; return {{ dispose() {{}} }}; }},
          createWebviewPanel: (type, title, show, opts) => {{
            const p = {{ type, title, show, opts, posted: [], revealed: 0, reveal() {{ this.revealed++; }},
              webview: {{ html: "", cspSource: "vscode-resource:", asWebviewUri: (u) => u,
                onDidReceiveMessage: (cb) => {{ p.onMsg = cb; }}, postMessage: (m) => {{ p.posted.push(m); }} }},
              onDidDispose: (cb) => {{ p.dispose = cb; }} }};
            panels.push(p); return p;
          }},
        }},
        commands: {{ registerCommand: () => ({{ dispose() {{}} }}), executeCommand: async () => {{}} }},
      }};
      return origLoad.apply(this, arguments);
    }};
    process.env.MENTAT_START = "side"; require({json.dumps(str(ext))}).activate({{ subscriptions: [], extensionUri: uri("file:///ext") }});
    const sent = [], chat = [];
    provider._ensureProcess = () => {{}};
    provider._send = (m) => sent.push(m);
    provider._view = {{ webview: {{ postMessage: (m) => chat.push(m) }} }};
    const job = {{ meta: {{ id: 1, title: "Fix the rail", status: "working", steps: [] }}, events: [{{ type: "say", text: "hi" }}] }};
    provider._onWebviewMessage({{ type: "open_worker", job }});
    assert.strictEqual(panels.length, 1);
    const p = panels[0];
    assert.strictEqual(p.type, "mentat.worker");
    assert.strictEqual(p.title, "Fix the rail");
    assert.strictEqual(p.show.viewColumn, -2);
    assert(p.opts.enableScripts && p.opts.retainContextWhenHidden);
    for (const f of ["worker/views.js", "worker.css", "markdown.js", "panel.css"]) assert(p.webview.html.includes("file:///ext/media/" + f), f);
    assert(/script-src 'nonce-/.test(p.webview.html));
    p.onMsg({{ type: "worker_ready" }});
    assert.strictEqual(p.posted[0].type, "load");
    assert.strictEqual(p.posted[0].job.events.length, 1);
    provider._onWebviewMessage({{ type: "worker_event", job: 1, meta: job.meta, ev: {{ type: "tool_start", name: "read_file" }} }});
    provider._onWebviewMessage({{ type: "worker_event", job: 2, meta: job.meta, ev: {{ type: "say", text: "other job" }} }});
    assert.strictEqual(p.posted.length, 2);
    assert.strictEqual(p.posted[1].ev.name, "read_file");
    p.onMsg({{ type: "worker_reply", job: 1, text: "also the light theme" }});
    assert.strictEqual(sent.length, 0, "no task running: the reply is not sent");
    provider._taskRunning = true;
    p.onMsg({{ type: "worker_reply", job: 1, text: " also the light theme " }});
    assert.strictEqual(sent[0].type, "steer");
    assert.strictEqual(sent[0].text, "also the light theme");
    assert.deepStrictEqual(chat[0], {{ type: "worker_reply", job: 1, text: "also the light theme" }});
    provider._onWebviewMessage({{ type: "worker_steer", job: 1, text: " from the panel " }});
    assert.strictEqual(sent[1].type, "steer");
    assert.strictEqual(sent[1].text, "from the panel");
    assert.deepStrictEqual(chat[1], {{ type: "worker_reply", job: 1, text: "from the panel" }});
    provider._onWebviewMessage({{ type: "open_worker", job: {{ meta: {{ id: 2, title: "Other" }}, events: [] }} }});
    assert.strictEqual(panels.length, 1, "one split pane, reused");
    assert.strictEqual(p.revealed, 1);
    assert.strictEqual(p.title, "Other");
    p.dispose();
    assert.deepStrictEqual(chat[chat.length - 1], {{ type: "split_closed" }});
    provider._onWebviewMessage({{ type: "open_worker", job }});
    assert.strictEqual(panels.length, 2, "a closed pane opens again");
    console.log("ok");
    """
    out = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0 and "ok" in out.stdout, out.stderr[-2000:]
