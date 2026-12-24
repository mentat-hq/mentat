"""vscode-extension/chats.js: mentat's section in VS Code's Explorer."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

CHATS = Path(__file__).resolve().parents[1] / "vscode-extension" / "chats.js"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

FAKE = """
const Module = require("module"), ran = [], sent = [], acts = [], shown = [], kept = {}, on = {};
let broken = "", provider;
const vscode = { Uri: { joinPath: (...p) => p.join("/") },
  window: { registerWebviewViewProvider: (id, p) => { provider = p; return { dispose() {} }; } },
  commands: { executeCommand: async (...c) => { ran.push(c.join(" ")); if (c[0] === broken) throw new Error("no such command"); } } };
const load = Module._load;
Module._load = (name, ...rest) => (name === "vscode" ? vscode : load(name, ...rest));
const { Chats } = require(process.argv[1]);
const context = { extensionUri: "ext", subscriptions: [], globalState: { get: (k) => kept[k], update: async (k, v) => { kept[k] = v; } } };
context.workspaceState = context.globalState;
const chats = new Chats({ context, html: () => "page", onAct: (...a) => acts.push(a), onShown: (x) => shown.push(x) });
const view = { visible: true, webview: { postMessage: (m) => sent.push(m), onDidReceiveMessage: (f) => { on.say = f; } },
  onDidChangeVisibility: (f) => { on.eye = f; }, onDidDispose: (f) => { on.gone = f; } };
"""


def run(body):
    code = FAKE + "(async () => { console.log(JSON.stringify(await (async () => {" + body + "})())); })();"
    done = subprocess.run(["node", "-e", code, str(CHATS)], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_it_goes_to_the_top_once_and_then_stays_where_the_person_puts_it():
    first, again = run("await chats.place(); const n = ran.splice(0); await chats.place(); return [n, ran];")
    assert first[:2] == ["mentat.chats.focus", "setContext focusedView mentat.chats"]
    assert set(first[2:-1]) == {"views.moveViewUp"} and first[-1] == "setContext focusedView " and again == []


def test_a_vs_code_without_that_command_still_starts():
    assert run('broken = "views.moveViewUp"; await chats.place(); return ran.at(-1);') == "setContext focusedView "


def test_rows_from_before_the_section_was_opened_are_there_and_clicks_go_out():
    out = run("""chats.tell({ rows: [{ id: "a" }] }); provider.resolveWebviewView(view); on.say({ type: "webview_ready" });
      on.say({ type: "chats_act", act: "open", id: "x" }); on.say({ type: "chats_act", act: "new" }); return { sent, acts, next: kept["mentat.chatRows"].rows };""")
    assert out == {"sent": [{"rows": [{"id": "a"}]}], "acts": [["open", "x"], ["new", ""]], "next": [{"id": "a", "on": False}]}


def test_the_chat_hears_when_the_section_goes_and_comes():
    assert run("""provider.resolveWebviewView(view); view.visible = false; on.eye(); view.visible = true; on.eye(); on.gone();
      chats.tell({ rows: [] }); return [shown, chats.shown, sent];""") == [[True, False, True, False], False, []]
