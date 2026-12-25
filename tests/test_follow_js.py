"""vscode-extension/follow.js: VS Code's editor shows each edit, but only while the person isn't using it."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

FOLLOW = Path(__file__).resolve().parents[1] / "vscode-extension" / "follow.js"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

# A small VS Code: one editor group, vscode.diff reuses its preview tab, and closing or typing tells the listeners.
FAKE = """
const Module = require("module"), fs = require("fs"), path = require("path"), listen = {};
const uri = (scheme, p) => ({ scheme, path: p, fsPath: p, toString: () => scheme + ":" + p });
const group = { viewColumn: 1, tabs: [], get activeTab() { return this.tabs.find((t) => t.isActive); } };
const open = (tab) => { group.tabs.forEach((t) => { t.isActive = false; }); group.tabs.push({ isActive: true, ...tab }); };
const close = (tab) => { group.tabs = group.tabs.filter((t) => t !== tab); if (group.tabs[0]) group.tabs.at(-1).isActive = true; listen.tabs({ closed: [tab] }); };
const vscode = {
  Uri: { file: (p) => uri("file", p), from: ({ scheme, path }) => uri(scheme, path) },
  Position: class { constructor(line) { this.line = line; } }, Range: class { constructor(a) { this.start = a; } },
  window: { tabGroups: { all: [group], activeTabGroup: group, close: async (tabs) => tabs.forEach(close), onDidChangeTabs: (f) => { listen.tabs = f; return { dispose() {} }; } } },
  workspace: { onDidChangeTextDocument: (f) => { listen.text = f; return { dispose() {} }; }, fs: { readFile: async (u) => fs.readFileSync(u.fsPath) } },
  commands: { executeCommand: async (name, original, modified, label, o) => {
    if (name === "vscode.open") {
      const there = group.tabs.find((t) => String(t.input.uri) === String(original));
      if (there) { group.tabs.forEach((t) => { t.isActive = t === there; }); return; }
      const old = modified.preview && group.tabs.find((t) => t.isPreview);
      if (old) close(old);
      open({ label: path.basename(original.path), isPreview: modified.preview, focus: !modified.preserveFocus, input: { uri: original } });
      return;
    }
    const same = group.tabs.find((t) => t.input.modified && [original, modified].join() === [t.input.original, t.input.modified].join());
    if (same) return;  // VS Code keeps the tab and its title
    const old = o.preview && group.tabs.find((t) => t.isPreview);
    if (old) close(old);  // VS Code reports this before the new tab is there
    open({ label, isPreview: o.preview, line: o.selection.start.line, focus: !o.preserveFocus, input: { original, modified } });
  } },
};
const load = Module._load;
Module._load = (name, ...rest) => (name === "vscode" ? vscode : load(name, ...rest));
const { Follow, counts } = require(process.argv[1]);
const texts = new Map(), said = [];
let full = false;
const f = new Follow({ scheme: "mentat-diff", blocked: () => full, post: (m) => said.push(m),
  provider: { set: (u, t) => texts.set(String(u), t), delete: (u) => texts.delete(String(u)), provideTextDocumentContent: (u) => texts.get(String(u)) || "" } });
const edit = async (name, old, now, line = 1, more = {}, show = true) => { const file = path.resolve(name); fs.writeFileSync(file, now); await f.edit({ file, old, line, ...more }, show); };
const type = (name) => listen.text({ contentChanges: [1], document: { isDirty: true, uri: uri("file", path.resolve(name)) } });
const tabs = () => group.tabs.map((t) => t.label), eye = () => { const { type, ...m } = said.at(-1); return m; };
"""


def run(cwd, body):
    code = FAKE + "(async () => { const out = await (async () => {" + body + "})(); console.log(JSON.stringify(out)); })();"
    done = subprocess.run(["node", "-e", code, str(FOLLOW)], cwd=cwd, capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


ON, OFF, WAITING = {"on": True, "dot": False}, {"on": False, "dot": False}, {"on": False, "dot": True}


@pytest.mark.parametrize("was, now, expected", [
    ("", "a\nb\n", [2, 0]), ("a\nb\n", "", [0, 2]), ("a\nb", "a\nb\n", [0, 0]), ("a\r\nb\r\n", "a\nb\n", [0, 0]),
    ("a\nb\nc\n", "a\nx\nc\n", [1, 1]), ("a\nb\nc\nd\n", "b\nc\nx\nd\ny\n", [2, 1]), ("a\n", "a\n", [0, 0]),
])
def test_counts(tmp_path, was, now, expected):
    assert run(tmp_path, f"return counts({json.dumps(was)}, {json.dumps(now)});") == expected


def test_it_follows_and_compares_with_the_start_of_the_task(tmp_path):
    got = run(tmp_path, """
      const out = [eye()];
      await edit("a.py", "1\\n", "1\\n2\\n", 2); await edit("a.py", "1\\n2\\n", "1\\n2\\n3\\n", 3);
      out.push(tabs(), group.activeTab.line, group.activeTab.focus);
      await edit("b.py", "x\\n", "y\\n");
      out.push(tabs(), eye());
      f.reset(); out.push(eye());
      await edit("b.py", "y\\n", "y\\nz\\n"); out.push(tabs());
      return out;""")
    assert got == [{}, ["a.py +2 −0"], 2, False, ["b.py +1 −1"], ON, {}, ["b.py +1 −0"]]


def test_a_file_of_the_person_makes_it_wait_until_the_eye_is_clicked(tmp_path):
    got = run(tmp_path, """
      const out = [];
      open({ label: "mine", isPreview: true, input: { uri: 1 } });
      await edit("a.py", "1\\n", "2\\n"); out.push(tabs(), eye());
      await f.press(); out.push(tabs(), eye());
      await edit("b.py", "1\\n", "2\\n"); await edit("c.py", "1\\n", "2\\n"); out.push(tabs(), eye(), texts.size);
      return out;""")
    assert got == [["mine"], WAITING, ["mine", "a.py +1 −1"], ON, ["mine", "c.py +1 −1"], ON, 1]


def test_typing_in_the_diff_makes_it_wait(tmp_path):
    got = run(tmp_path, """
      const out = [];
      await edit("a.py", "1\\n", "2\\n"); type("other.py"); out.push(eye()); type("a.py"); out.push(eye());
      await edit("b.py", "1\\n", "2\\n"); out.push(tabs(), eye());
      return out;""")
    assert got == [ON, OFF, ["a.py +1 −1"], WAITING]


def test_closing_the_diff_or_clicking_the_eye_stops_it(tmp_path):
    got = run(tmp_path, """
      const out = [];
      await edit("a.py", "1\\n", "2\\n"); close(group.activeTab); out.push(eye());
      await edit("b.py", "1\\n", "2\\n"); out.push(tabs());
      await f.press(); out.push(tabs(), eye());
      await f.press(); out.push(eye());
      await edit("c.py", "1\\n", "2\\n"); out.push(tabs(), eye());
      return out;""")
    assert got == [OFF, [], ["b.py +1 −1"], ON, OFF, ["b.py +1 −1"], OFF]


def test_an_edit_in_edit_mode_only_keeps_the_first_text(tmp_path):
    got = run(tmp_path, """
      await edit("a.py", "1\\n", "1\\n2\\n", 1, {}, false); const out = [tabs(), eye()];
      await edit("a.py", "1\\n2\\n", "1\\n2\\n3\\n"); out.push(tabs());
      return out;""")
    assert got == [[], {}, ["a.py +2 −0"]]


def test_a_big_mentat_and_undone_edits_open_nothing(tmp_path):
    got = run(tmp_path, """
      full = true; await edit("a.py", "1\\n", "2\\n"); const out = [tabs(), eye()];
      full = false; f.reset(); await edit("a.py", "2\\n", "2\\n", 1, { undone: true }); out.push(tabs(), eye());
      return out;""")
    assert got == [[], WAITING, [], {}]


def test_a_new_file_opens_as_it_is(tmp_path):
    """Against nothing VS Code's diff starts with an empty red line."""
    got = run(tmp_path, """
      const out = [];
      await edit("new.py", "", "1\\n"); out.push(tabs(), eye());
      await edit("new.py", "1\\n", "1\\n2\\n"); out.push(tabs(), eye());
      await edit("a.py", "1\\n", "2\\n"); out.push(tabs(), eye());
      await edit("two.py", "", "1\\n"); out.push(tabs(), eye(), texts.size);
      close(group.activeTab); out.push(eye());
      return out;""")
    assert got == [["new.py"], ON, ["new.py"], ON, ["a.py +1 −1"], ON, ["two.py"], ON, 0, OFF]


def test_a_new_file_the_person_keeps_or_reopens_is_theirs(tmp_path):
    got = run(tmp_path, """
      const out = [];
      await edit("new.py", "", "1\\n"); group.activeTab.isPreview = false;
      await edit("a.py", "1\\n", "2\\n"); out.push(tabs(), eye());
      await f.press(); out.push(tabs(), eye());
      f.reset(); group.tabs.length = 0;
      await edit("two.py", "", "1\\n"); close(group.activeTab);
      open({ label: "two.py", isPreview: true, input: { uri: uri("file", path.resolve("two.py")) } }); f.reset();
      await edit("b.py", "1\\n", "2\\n"); out.push(tabs(), eye());
      return out;""")
    assert got == [["new.py"], WAITING, ["new.py", "a.py +1 −1"], ON, ["two.py"], WAITING]
