"""vscode-extension/incoming.js: an open file shows the lines that a pull would change."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

INCOMING = Path(__file__).resolve().parents[1] / "vscode-extension" / "incoming.js"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

# A small VS Code with one open file, and its git with one repository that is one commit behind.
FAKE = """
const Module = require("module"), load = Module._load, on = {}, commands = {}, ran = [], drawn = {};
const event = (name) => (f) => { on[name] = f; return { dispose() { delete on[name]; } }; };
const uri = (p, scheme = "file") => ({ scheme, fsPath: p, toString: () => scheme + ":" + p });
const text = Array.from({ length: 60 }, (_, i) => "line " + (i + 1));
const doc = { uri: uri("/w/a.py"), isDirty: false, get lineCount() { return text.length; }, lineAt: (i) => ({ text: text[i], range: { end: { line: i } } }) };
const editor = { document: doc, viewColumn: 2, setDecorations: (t, list) => { drawn[t.name] = list; } };
const group = { viewColumn: 2, tabs: [{ input: { uri: doc.uri } }], get activeTab() { return this.tabs[0]; } };
let types = 0;
const repo = { rootUri: uri("/w"), diffs: 0, base: "base", list: [{ status: 5, uri: doc.uri }, { status: 6, uri: uri("/w/gone.py") }], incoming: "", local: "",
  state: { HEAD: { commit: "h1", behind: 1, upstream: { remote: "origin", name: "main", commit: "u1" } }, mergeChanges: [], onDidChange: event("repo") },
  getMergeBase: async () => repo.base, diffWith: async () => repo.local,
  diffBetween: async (a, b, file) => { repo.diffs++; return file ? repo.incoming : repo.list; } };
const git = { enabled: true, onDidChangeEnablement: event("enabled"), getAPI: () => ({ repositories: [repo], onDidOpenRepository: event("open"), onDidCloseRepository: event("close"), toGitUri: (u, ref) => ref + ":" + u.fsPath }) };
const vscode = {
  ThemeColor: class { constructor(id) { this.id = id; } }, OverviewRulerLane: { Full: 7 },
  Range: class { constructor(...a) { this.at = a; } },
  MarkdownString: class { constructor() { this.value = ""; } appendMarkdown(t) { this.value += t; } appendCodeblock(t) { this.value += t + "|"; } },
  Uri: { file: (p) => uri(p) },
  extensions: { getExtension: () => ({ activate: async () => git }) },
  commands: { registerCommand: (n, f) => { commands[n] = f; return { dispose() {} }; }, executeCommand: async (...a) => { ran.push(a); } },
  workspace: { onDidSaveTextDocument: event("save") },
  window: { visibleTextEditors: [editor], activeTextEditor: editor, createTextEditorDecorationType: () => ({ name: ["lines", "between", "note"][types++], dispose() {} }),
    onDidChangeVisibleTextEditors: event("editors"), tabGroups: { all: [group], onDidChangeTabs: event("tabs") } },
};
Module._load = (name, ...rest) => (name === "vscode" ? vscode : load(name, ...rest));
const { Incoming, hunks, place } = require(process.argv[1]);
const settle = () => new Promise((ok) => setTimeout(ok, 160));
const rows = (kind) => (drawn[kind] || []).map((d) => [d.range.at[0] + 1, d.range.at[2] + 1]);
const notes = () => (drawn.note || []).map((d) => [d.range.at[0].line + 1, d.renderOptions.after.contentText]);
const icon = () => Object.keys(ran.filter((r) => r[1] === "mentat.incoming").at(-1)[2]);
const started = async () => { const i = new Incoming(); await i.start(); await settle(); return i; };
"""
CHANGE = "diff --git a/a.py b/a.py\\n--- a/a.py\\n+++ b/a.py\\n@@ -4,2 +4,3 @@\\n-line 4\\n-line 5\\n+new 4\\n+new 5\\n+new 6\\n"


def run(body):
    code = FAKE + "(async () => { const out = await (async () => {" + body + "})(); console.log(JSON.stringify(out)); })();"
    done = subprocess.run(["node", "-e", code, str(INCOMING)], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.mark.parametrize("local,want", [
    ("", [4, 2, False]),
    ("@@ -1,0 +2,1 @@\\n+mine\\n", [5, 2, False]),              # a line added above
    ("@@ -1,2 +1,0 @@\\n-line 1\\n-line 2\\n", [2, 2, False]),   # two taken out above
    ("@@ -9 +9,3 @@\\n-line 9\\n+a\\n+b\\n+c\\n", [4, 2, False]),  # below it
    ("@@ -5 +5,2 @@\\n-line 5\\n+a\\n+b\\n", [4, 3, True]),       # one of its lines
    ("@@ -3,2 +3,1 @@\\n-line 3\\n-line 4\\n+a\\n", [3, 2, True]),  # reaches in from above
    ("@@ -4,2 +3,0 @@\\n-line 4\\n-line 5\\n", [4, 0, True]),     # its lines are gone
])
def test_a_change_is_found_where_the_persons_own_edits_moved_it(local, want):
    assert run(f'const p = place(hunks("{CHANGE}")[0], hunks("{local}")); return [p.line, p.count, p.own];') == want


def test_changes_apart_are_separate_and_new_lines_stand_before_the_next_one():
    out = run(r'''return hunks("@@ -1,5 +1,6 @@\n-a\n+b\n same\n-c\n+d\n\\ No newline at end of file\n@@ -8,0 +10,2 @@\n+x\n+y\n").map((h) => [h.from, h.was, h.to, h.now]);''')
    assert out == [[1, 1, 1, 1], [3, 1, 3, 1], [9, 0, 10, 2]]
    assert run(r'''return hunks("@@ -1,3 +1,3 @@\n-a\n+b\n\n-c\n+d\n").map((h) => h.from);''') == [1, 3]  # diff.suppressBlankEmpty


def test_the_lines_a_note_and_the_icon_and_the_diff_against_the_common_commit():
    out = run(f'''repo.incoming = "{CHANGE}"; await started(); await commands["mentat.showIncoming"]("/w/a.py");
      return [rows("lines"), notes(), icon(), drawn.lines[0].hoverMessage.value, ran.at(-1)];''')
    assert out[:3] == [[[4, 5]], [[4, "changes on pull, hover"]], ["/w/a.py"]]
    assert out[3].startswith('<div><samp><span style="color:var(--vscode-editorGutter-deletedBackground);">&minus;</span> <span style="background-color:') and out[3].count("<div>") == 5
    assert out[3].partition("\n\n")[2] == "[Open full diff](command:mentat.showIncoming?%5B%22%2Fw%2Fa.py%22%5D)"
    assert out[4] == ["vscode.diff", "base:/w/a.py", "u1:/w/a.py", "a.py (origin/main)", {"preview": True}]


def test_a_change_far_down_is_named_on_top_and_only_new_lines_get_a_thin_line():
    out = run(r'''repo.incoming = "@@ -49,0 +50 @@\n+new\n"; await started(); return [rows("lines"), rows("between"), notes()];''')
    assert out == [[], [[50, 50]], [[50, "changes on pull, hover"], [1, "a pull changes line 50"]]]


def test_nothing_in_a_diff_in_a_conflict_or_after_the_pull():
    out = run(f'''repo.incoming = "{CHANGE}"; const i = await started(), seen = [rows("lines").length];
      group.tabs[0].input = {{ original: uri("/w/a.py", "git"), modified: doc.uri }}; on.tabs(); await settle(); seen.push(rows("lines").length);
      group.tabs[0].input = {{ uri: doc.uri }}; repo.state.mergeChanges = [{{ uri: doc.uri }}]; on.repo(); await settle(); seen.push(rows("lines").length, icon().length);
      repo.state.mergeChanges = []; on.repo(); await settle(); seen.push(rows("lines").length, icon().length);
      repo.state.HEAD = {{ commit: "u1", behind: 0, upstream: repo.state.HEAD.upstream }}; on.repo(); await settle(); seen.push(rows("lines").length, icon().length); return seen;''')
    assert out == [1, 0, 0, 0, 1, 1, 0, 0]


def test_unsaved_text_keeps_its_marks_and_a_save_draws_them_again():
    out = run(f'''repo.incoming = "{CHANGE}"; await started(); doc.isDirty = true; repo.local = "@@ -1,0 +2 @@\\n+mine\\n"; on.repo(); await settle();
      const kept = rows("lines"); doc.isDirty = false; on.save(); await settle(); return [kept, rows("lines")];''')
    assert out == [[[4, 5]], [[5, 6]]]


def test_a_failed_look_is_tried_again_and_git_can_be_turned_off_and_on():
    out = run(f'''repo.incoming = "{CHANGE}"; repo.base = undefined; await started(); const seen = [icon().length];
      repo.base = "base"; on.repo(); await settle(); seen.push(icon().length);
      on.enabled(false); await settle(); seen.push(icon().length, rows("lines").length, "repo" in on);
      on.enabled(true); await settle(); seen.push(icon().length); on.close({{ ...repo }}); await settle(); seen.push(icon().length, "repo" in on); return seen;''')
    assert out == [0, 1, 0, 0, False, 1, 0, False]


def test_git_is_asked_once_while_it_works_and_gives_up_on_a_repository_it_cannot_compare():
    out = run(f'''repo.incoming = "{CHANGE}"; let bases = 0; repo.getMergeBase = async () => {{ bases++; return repo.base; }};
      const i = new Incoming(); await i.start(); for (let n = 0; n < 5; n++) on.repo(); await settle(); on.tabs(); await settle(); const seen = [bases, repo.diffs, rows("lines").length];
      repo.base = undefined; repo.state.HEAD = {{ ...repo.state.HEAD, commit: "h2" }}; for (let n = 0; n < 9; n++) {{ on.repo(); await new Promise((ok) => setTimeout(ok, 5)); }} return [...seen, bases];''')
    assert out == [1, 2, 1, 4]


def words(*text):
    """The hover's rows of a change, with [changed words] marked, and how many lines it leaves out."""
    code = "const got = require(process.argv[1]).rows(JSON.parse(process.argv[2])); console.log(JSON.stringify([got.rows.map((r) => r.sign + ' ' + r.parts.map(([t, c]) => (c ? `[${t}]` : t)).join('')), got.more]));"
    done = subprocess.run(["node", "-e", code, str(INCOMING.with_name("worddiff.js")), json.dumps(text)], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.mark.parametrize("text,want", [
    (['-{"max": 3126}', '+{"max": 2923}'], ['- {"max": [3126]}', '+ {"max": [2923]}']),
    (["-- **A:** WIP stays on branches (no drafts).", "+- **A:** WIP: branches, no drafts."],
     ["- - **A:** WIP[ stays on] branches [(]no drafts[)].", "+ - **A:** WIP[:] branches[,] no drafts."]),
    (["+    a", "+      b"], ["+ [a]", "+ [  b]"]),                                      # only new, without the shared indent
    (["-gone"], ["- [gone]"]),
    (["-The whole sentence.", "+Nothing stayed."], ["- [The whole sentence.]", "+ [Nothing stayed.]"]),
    (["-one two", "-red blue", "+one three", "+all new here", "+red green"],
     ["- one [two]", "+ one [three]", "+ [all new here]", "- red [blue]", "+ red [green]"]),  # each old line beside its new one
    (["-  });", "-  return total(a, b);", "+  return total(a, b, c);"], ["- [});]", "- return total(a, b);", "+ return total(a, b[, c]);"]),
    (["-import os", "-import subprocess", "+import subprocess  # nosec", "+import sys"],
     ["- [import os]", "- import subprocess", "+ import subprocess[  # nosec]", "+ [import sys]"]),  # the most like it, not the first
    (["-\tx = 1", "+    x = 1"], ["- [    ]x = 1", "+ [    ]x = 1"]),                    # a tab for spaces
    (["-same", "+same"], []),                                                             # only the line ending
])
def test_only_the_changed_words_are_marked(text, want):
    assert words(*text) == [want, 0]


def test_a_change_at_the_end_of_a_long_line_is_shown_and_the_cut_is_marked():
    (old, new), _ = words("-" + "word " * 300 + "old", "+" + "word " * 300 + "new")
    assert old.startswith("- … word ") and old.endswith("word [old]") and new.endswith("word [new]") and len(old) < 40
    (row,), _ = words("+" + "x" * 5000)
    assert "…" in row and len(row) < 200
    (row, _), _ = words(*(s + "".join(f"same{n} {s}{n} " for n in range(60)) for s in "-+"))
    assert row.endswith("…") and len(row) < 900


def test_many_lines_end_with_how_many_are_left_out():
    got, more = words(*(f"+line {n}" for n in range(30)))
    assert len(got) == 11 and more == 19
    got, more = words(*(f"-old line {n}" for n in range(500)), *(f"+new line {n}" for n in range(500)))
    assert got[-1][0] == "+" and len(got) + more == 1000  # no old line without its new one


def test_text_from_the_remote_is_never_read_as_html_or_a_link():
    out = run(r"""const { html } = require(process.argv[1]); return html(["+<img src=x> [a](command:b) `c` &amp; \u00e9"]);""")
    assert "<img" not in out and "](" not in out and "`" not in out and "&amp;" not in out and "&#60;img" in out
