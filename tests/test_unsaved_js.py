"""vscode-extension/unsaved.js: your message waits until the project's unsaved files are on disk."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

EXT = Path(__file__).resolve().parents[1] / "vscode-extension"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

FAKE = """
const Module = require("module"), saved = [];
const doc = (path, how = () => true, more = {}) => ({ isDirty: true, uri: { scheme: "file", path, fsPath: path }, async save() { saved.push(path); const r = await how(); this.isDirty = false; return r; }, ...more });
const workspace = { textDocuments: [], notebookDocuments: [], asRelativePath: (uri) => uri.path.split("/").pop(), getWorkspaceFolder: (uri) => ({ project: { index: 0 }, second: { index: 1 } })[uri.path.split("/")[1]] };
require("fs").existsSync = (p) => !p.endsWith("deleted.py");
const load = Module._load;
Module._load = (name, ...rest) => (name === "vscode" ? { workspace } : load(name, ...rest));
const unsaved = require(process.argv[1] + "/unsaved.js"), show = (x) => console.log(JSON.stringify(x));
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
"""


def node(js: str):
    got = subprocess.run(["node", "-e", FAKE + "(async () => {" + js + "})()", str(EXT)], capture_output=True, text=True, timeout=30)
    assert got.returncode == 0, got.stderr
    return json.loads(got.stdout)


def test_only_unsaved_files_of_the_windows_folders_are_saved():
    assert node("""
      workspace.textDocuments = [doc("/project/a.py"), doc("/project/clean.py", undefined, { isDirty: false }), doc("/home/notes.txt"),
        doc("/second/a.py"), doc("/project/deleted.py"), doc("/project/x", undefined, { uri: { scheme: "untitled", path: "/project/x" } })];
      workspace.notebookDocuments = [doc("/project/n.ipynb")];
      const left = await unsaved.save();
      show([saved, left]);""") == [["/project/a.py", "/second/a.py", "/project/n.ipynb"], []]


def test_nothing_unsaved_means_no_wait():
    assert node('workspace.textDocuments = [doc("/home/notes.txt")]; show([unsaved.save() === undefined, saved]);') == [True, []]


def test_a_failed_or_endless_save_does_not_hold_the_message():
    assert node("""
      workspace.textDocuments = [doc("/project/a.py", () => { throw new Error("no"); }), doc("/project/b.py", () => new Promise(() => {}))];
      const at = Date.now();
      const left = await unsaved.save(50);
      show([left, Date.now() - at < 2000]);""") == [["a.py", "b.py"], True]


def test_what_is_sent_meanwhile_stays_behind_the_message_and_a_stop_of_the_agent_drops_both():
    src = (EXT / "extension.js").read_text()
    parts = [re.search(rf"^  {name}\(.*?^  }}\n", src, re.S | re.M).group(0) for name in ("_stopProcess", "_sendSaved", "_send")]
    assert node("const out = [], P = class {" + "".join(parts) + """
        _ensureProcess() { this._proc = { stdin: { write: (l) => out.push(JSON.parse(l).type) }, kill() {} }; } };
      const p = new P(), slow = () => wait(30);
      workspace.textDocuments = [doc("/project/a.py", slow)];
      p._sendSaved({ type: "task" });
      p._send({ type: "cancel" });
      const early = [out.length, !!p._proc];
      await wait(200);
      p._send({ type: "stats" });
      const got = [...out];
      workspace.textDocuments = [doc("/project/a.py", slow)];
      p._sendSaved({ type: "task" });
      p._stopProcess();
      await wait(200);
      show([early, got, out.length]);""") == [[0, True], ["task", "cancel", "stats"], 3]


def test_a_file_that_is_still_unsaved_is_named():
    send = re.search(r"^  _sendSaved\(.*?^  }\n", (EXT / "extension.js").read_text(), re.S | re.M).group(0)
    assert node("const out = [], p = new (class {" + send + """
        _ensureProcess() {} _send(m) { out.push(m.type); } _post(m) { out.push(m.text); } })();
      workspace.textDocuments = [doc("/project/a.py", () => { throw new Error("no"); })];
      p._sendSaved({ type: "task" });
      await wait(100);
      show(out);""") == ["Not saved: a.py. mentat reads the copy on disk.", "task"]


def in_extension(js: str):
    from test_agent_stderr import JS
    code = JS[:JS.index("provider._ensureProcess();")] + "(async () => {" + js + "process.exit(0); })().catch((e) => { console.error(e); process.exit(1); });"
    got = subprocess.run(["node", "-e", code, str(EXT / "extension.js")], capture_output=True, text=True, timeout=30)
    assert got.returncode == 0, got.stderr
    return json.loads(got.stdout)


def test_every_undo_and_a_message_edit_wait_for_the_save_but_not_during_a_run():
    """Under text you typed but didn't save, a restored file made your next save fail and left that text out of the undo."""
    assert in_extension("""
      const sent = [], file = { isDirty: true, uri: { scheme: "file", fsPath: process.argv[1] }, save: async () => { sent.push("saved"); file.isDirty = false; } };
      Object.assign(vscode.workspace, { textDocuments: [file], notebookDocuments: [], getWorkspaceFolder: () => ({}), asRelativePath: String });
      vscode.window.showQuickPick = async (rows) => rows.find((r) => r.action === "rollback");
      provider._send = (m) => sent.push(m.type);
      const page = (m) => () => provider._onWebviewMessage(m), out = [], ways = [() => provider.undoLast(), page({ type: "undo" }), page({ type: "rollback" }),
        page({ type: "edit_message", text: "again", mid: "m1" }), page({ type: "restore_checkpoint", sha: "0123abc" }), () => provider._showServerMenu()];
      for (const run of [false, true]) for (const go of ways) {
        file.isDirty = true; sent.length = 0; provider._taskRunning = run;
        await go(); await new Promise((r) => setTimeout(r, 30));
        out.push(sent.join(" "));
      }
      console.log(JSON.stringify(out));""") == [f"saved {m}" for m in WAYS] + WAYS


WAYS = ["undo", "undo", "rollback", "edit_message", "restore_checkpoint", "rollback"]


def test_the_panel_learns_where_a_later_worker_started_and_can_go_back_to_the_start():
    assert in_extension("""
      const sent = [], posted = []; provider._send = (m) => sent.push(m.sha); provider._post = (m) => posted.push(m); provider._taskRunning = true;
      provider._onAgentEvent({ type: "worktree", path: "/chat", branch: "one", base: "0123abc", adopted: true });
      for (const sha of ["start", "0123abc", "--hard"]) provider._onWebviewMessage({ type: "restore_checkpoint", sha });
      console.log(JSON.stringify([posted, sent]));""") == [[{"type": "worktree", "base": "0123abc"}], ["start", "0123abc"]]
