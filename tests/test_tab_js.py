"""vscode-extension/tab.js: mentat as an editor tab, with Details beside it."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

TAB = Path(__file__).resolve().parents[1] / "vscode-extension" / "tab.js"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

# A small VS Code: groups of tabs, where a new panel is the one in use, and the commands run are kept in `ran`.
FAKE = """
const Module = require("module"), ran = [], made = [], back = {}, moved = [], after = {};
let grid = null, wide = 2000;
const group = (labels = []) => ({ tabs: labels.map((label, i) => ({ label, isActive: i === labels.length - 1 })), get viewColumn() { return columns().indexOf(this) + 1; } });
const left = [], columns = () => [...left, ...groups.all.filter((g) => !left.includes(g))];  // `all` is in the order of making, as in VS Code
const groups = { all: [], close: async (tabs) => groups.all.forEach((g) => { g.tabs = g.tabs.filter((t) => !tabs.includes(t)); }) };
const old = (type, at) => { const tab = { label: "old", input: { viewType: "mainThreadWebview-" + type } }; at.tabs.unshift(tab); return tab; };
groups.all.push(group());
const panel = (type, title, column) => {
  while (groups.all.length < column) groups.all.push(group());
  const gone = [], heard = [], at = columns()[column - 1], tab = { label: title, input: { viewType: "mainThreadWebview-" + type } };
  const p = { type, title, tab, visible: true, sent: [], shown: 0, get viewColumn() { return columns().findIndex((g) => g.tabs.includes(tab)) + 1; },
    webview: { postMessage: (m) => p.sent.push(m), onDidReceiveMessage: (f) => heard.push(f) },
    reveal: () => { p.shown++; }, onDidDispose: (f) => gone.push(f), dispose: () => { p.dead = true; at.tabs = at.tabs.filter((t) => t !== tab); gone.forEach((f) => f()); }, say: (m) => heard.forEach((f) => f(m)) };
  let on = false;
  Object.defineProperty(p, "active", { get() { if (p.dead) throw new Error("Webview is disposed"); return on; }, set(v) { on = v; } });
  at.tabs.push(tab);
  made.filter((x) => !x.dead).forEach((x) => { x.active = false; });
  p.active = true;
  made.push(p);
  return p;
};
const vscode = {
  ViewColumn: { One: 1 }, Uri: { joinPath: (...parts) => parts.join("/") },
  window: { tabGroups: groups, registerWebviewPanelSerializer: (type, s) => { back[type] = s; return { dispose() {} }; },
    createWebviewPanel: (type, title, show) => panel(type, title, show.viewColumn) },
  commands: { executeCommand: async (full, ...args) => {
    const name = full.replace("workbench.action.", "");
    ran.push([name, ...args]);
    if (name === "newGroupLeft") { left.unshift(group()); groups.all.push(left[0]); }
    if (name === "openEditorAtIndex") made.at(-1).visible = false;
    if (after[name]) after[name]();
    if (name === "vscode.getEditorLayout") { ran.pop(); return grid || { orientation: 0, groups: columns().map(() => ({ size: wide / columns().length })) }; }
  } },
};
const load = Module._load;
Module._load = (name, ...rest) => (name === "vscode" ? vscode : load(name, ...rest));
const { Tab } = require(process.argv[1]);
const heard = [], tab = new Tab({ extensionUri: "ext", html: (_, page) => page, onChat: (view) => moved.push(!!view), onDetails: (m) => heard.push(m.type) });
const names = () => ran.map((r) => r[0]);
"""


def run(body):
    code = FAKE + "(async () => { const out = await (async () => {" + body + "})(); console.log(JSON.stringify(out)); })();"
    done = subprocess.run(["node", "-e", code, str(TAB)], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_open_with_nothing_open_fills_the_editor_area():
    out = run("""await tab.open(); return { at: made.map((p) => [p.title, p.viewColumn, p.webview.html]), ran: names(), moved,
      size: ran.find((r) => r[0] === "vscode.setEditorLayout")[1].groups.map((g) => g.size), keyboard: made[0].shown };""")
    assert out["at"] == [["mentat", 1, "in-tab"], ["Details", 2, "details"]]
    assert out["ran"] == ["setContext", "pinEditor", "lockEditorGroup", "vscode.setEditorLayout", "pinEditor"]
    assert out["size"] == [0.62, 0.38] and out["moved"] == [True] and out["keyboard"] == 1


def test_open_files_stay_in_view_beside_it():
    out = run("""groups.all = [group(["a.py", "b.py"])]; await tab.open();
      return { at: made.map((p) => p.viewColumn), ran: names(), with: columns()[1].tabs.map((t) => t.label), file: ran.find((r) => r[0] === "openEditorAtIndex") };""")
    assert out["at"] == [1, 2] and out["ran"][:2] == ["focusFirstEditorGroup", "newGroupLeft"] and out["with"] == ["a.py", "b.py", "Details"]
    assert out["file"] == ["openEditorAtIndex", 2]  # b.py, now after the pinned Details


def test_two_columns_of_files_stay_as_they_are_to_the_right():
    out = run("""groups.all = [group(["a.py"]), group(["b.py"])]; await tab.open();
      return { all: columns().map((g) => g.tabs.map((t) => t.label)), ran: names() };""")
    assert out["all"] == [["mentat"], ["a.py", "Details"], ["b.py"]]


@pytest.mark.parametrize("when, never", [("pinEditor", "lockEditorGroup"), ("lockEditorGroup", "vscode.setEditorLayout")])
def test_closed_while_it_opens_leaves_other_editors_alone(when, never):
    out = run(f"after.{when} = () => made[0].dispose(); await tab.open(); return {{ ran: names(), made: made.length, on: tab.on }};")
    assert never not in out["ran"] and out["made"] == 1 and not out["on"]


def test_a_click_elsewhere_while_it_opens_is_not_pinned_or_locked():
    assert run("after.pinEditor = () => { made[0].active = false; }; await tab.open(); return names();").count("lockEditorGroup") == 0


def test_two_presses_at_once_make_one_mentat():
    assert run("await Promise.all([tab.open(), tab.open()]); return made.length;") == 2


def test_a_second_open_only_shows_it():
    assert run("await tab.open(); await tab.open(); return [made.length, made[0].shown];") == [2, 2]


def test_closing_mentat_closes_details_and_gives_the_chat_back():
    assert run("await tab.open(); made[0].dispose(); return [made[1].dead, tab.on, tab.group() || null, moved, ran.at(-1)];") == [
        True, False, None, [True, False], ["setContext", "mentat.tab", False]]


def test_details_hears_only_what_it_draws_and_comes_back_when_asked():
    out = run("""await tab.open(); const [, d] = made;
      for (const type of ["token", "mode", "details"]) tab.tell({ type });
      d.say({ type: "webview_ready" }); const sent = d.sent.map((m) => m.type);
      d.dispose(); tab.tell({ type: "mode" }); await tab.showDetails("context");
      made[2].say({ type: "webview_ready" });
      return { sent, heard, on: tab.on, again: made[2].sent.map((m) => m.tab || m.type) };""")
    assert out == {"sent": ["mode", "details", "details"], "heard": ["webview_ready", "webview_ready"], "on": True,
                   "again": ["details", "context"]}


def test_a_window_reload_gives_both_tabs_back():
    out = run("""await back["mentat.chat"].deserializeWebviewPanel(panel("mentat.chat", "mentat", 1));
      await back["mentat.details"].deserializeWebviewPanel(panel("mentat.details", "Details", 2));
      return [tab.on, moved, made.map((p) => p.webview.html), made.map((p) => !!p.webview.options.enableScripts), tab.beside];""")
    assert out == [True, [True], ["in-tab", "details"], [True, True], 2]


def test_a_tab_the_reload_has_not_brought_back_yet_is_replaced():
    """VS Code hands a tab over once it is looked at; until then a new one would stand beside it."""
    out = run("""await back["mentat.chat"].deserializeWebviewPanel(panel("mentat.chat", "mentat", 1));
      groups.all.push(group(["a.py"])); old("mentat.details", groups.all[1]); await tab.showDetails("cx");
      const late = panel("mentat.details", "Details", 2); await back["mentat.details"].deserializeWebviewPanel(late);
      return [groups.all[1].tabs.map((t) => t.label), late.dead, made[1].dead || false];""")
    assert out == [["a.py", "Details"], True, False]


def test_files_never_open_over_the_chat():
    out = run("""await tab.open(); const at = [tab.beside]; made[1].dispose(); groups.all.pop(); at.push(tab.beside, tab.group().tabs.length);
      tab._adoptDetails(panel("mentat.details", "Details", 1)); at.push(tab.beside); return at;""")
    assert out == [2, 2, 0, 2]  # Details closed with its group gone, then Details dragged to the chat's group


SIZES = "(function size(g) { return g.groups ? g.groups.map(size) : Math.round(g.size * 100); })(ran.find((r) => r[0] === 'vscode.setEditorLayout')[1])"


@pytest.mark.parametrize("before, sizes", [
    ('[group(["a.py"])]', [62, 38]), ('[group(["a.py"]), group(["b.py"])]', [50, 25, 25]),
    ('[group(), group(["a.py"])]', [62, 38]),  # an empty first column is mentat's place, no third one
    ('[group()]', [62, 38]), ('(wide = 900, [group(["a.py"])])', [56, 44]), ('(wide = 600, [group(["a.py"])])', [50, 50])])
def test_mentat_has_the_bigger_part(before, sizes):
    assert run(f"groups.all = {before}; await tab.open(); return {SIZES};") == sizes


@pytest.mark.parametrize("grid, right", [
    ('{ orientation: 1, groups: [{ size: 5 }, { size: 6 }] }', [{"groups": [{"size": 5}, {"size": 6}], "size": 0.38}]),
    ('{ orientation: 0, groups: [{ size: 2000, groups: [{ size: 5 }, { size: 6 }] }] }', [{"groups": [{"size": 5}, {"size": 6}], "size": 0.38}])])
def test_files_in_rows_keep_their_rows_to_the_right(grid, right):
    out = run(f"""grid = {grid}; groups.all = [group(["a.py"]), group(["b.py"])]; await tab.open();
      return ran.find((r) => r[0] === "vscode.setEditorLayout")[1];""")
    assert out["orientation"] == 0 and out["groups"][1:] == right


def test_a_pinned_file_in_view_stays_in_view():
    out = run("""groups.all = [group(["a.py", "b.py"])]; Object.assign(groups.all[0].tabs[0], { isPinned: true, isActive: true }); groups.all[0].tabs[1].isActive = false;
      await tab.open(); return ran.find((r) => r[0] === "openEditorAtIndex");""")
    assert out == ["openEditorAtIndex", 0]


@pytest.mark.parametrize("folder, tabs, loose", [("[]", '["COMMIT_EDITMSG"]', True), ('["x"]', '["a.py"]', False), ("[]", "[]", False), ("[]", '["Welcome"]', False)])
def test_a_window_for_one_loose_file_is_told_apart(folder, tabs, loose):
    assert run(f"vscode.workspace = {{ workspaceFolders: {folder} }}; groups.all = [group({tabs})]; return Tab.loose();") is loose


def test_a_reload_that_brings_the_tab_back_is_told_from_a_new_start():
    assert run("""const out = [Tab.returns()]; const t = old("mentat.chat", groups.all[0]); out.push(Tab.returns());
      groups.all[0].activeTab = t; return [...out, Tab.returns()];""") == [False, False, True]


def test_vs_codes_welcome_page_stays_covered():
    out = run("""groups.all = [group(["Welcome"])]; await tab.open(); return [columns().map((g) => g.tabs.map((t) => t.label)), names()];""")
    assert out[0] == [["mentat"], ["Welcome", "Details"]] and "openEditorAtIndex" not in out[1]


@pytest.mark.parametrize("env, loose, returns, did", [
    ("side", False, False, "side"), ("", True, False, "side"), ("", False, True, ""), ("", False, False, "tab")])
def test_start_picks_the_tab_the_side_bar_or_nothing(env, loose, returns, did):
    src = TAB.with_name("extension.js").read_text()
    body = src[src.index("  start() {"):src.index("  /** If the tab can't be made")]
    code = f"""let did = ""; const showOnce = () => {{ did = "side"; }}, Tab = {{ loose: () => {json.dumps(loose)}, returns: () => {json.dumps(returns)} }};
      let closed = 0; const seen = {{}}, runQuiet = (c) => {{ closed += c === "workbench.action.closeAuxiliaryBar"; }};
      class P {{ {body} _openTab() {{ did = "tab"; }} }} process.env.MENTAT_START = {json.dumps(env)};
      const p = new P(); p._context = {{ workspaceState: {{ get: (k) => seen[k], update: (k, v) => {{ seen[k] = v; }} }} }};
      p.start(); p.start(); process.stdout.write(did + closed);"""
    got = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=30, check=True).stdout
    assert got == did + ("1" if did == "tab" else "0")  # the side bar VS Code opened is closed once, not at every start


@pytest.mark.parametrize("closed, left", [("Details", ["mentat"]), ("mentat", [])])
def test_a_tab_closed_while_it_opens_breaks_nothing(closed, left):
    out = run(f"""after.pinEditor = () => made.filter((p) => p.title === {json.dumps(closed)} && !p.dead).forEach((p) => p.dispose());
      groups.all = [group(["a.py"])]; await tab.open(); return {{ left: made.filter((p) => !p.dead).map((p) => p.title), on: tab.on, keyboard: made[0].shown }};""")
    assert out["left"] == left and out["on"] is bool(left)
    assert out["keyboard"] >= 1 or not left
