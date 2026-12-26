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
const heardGroups = [], hear = (f) => { heardGroups.push(f); return { dispose() {} }; };
const groups = { onDidChangeTabGroups: hear, onDidChangeTabs: hear, get activeTabGroup() { const on = made.find((p) => !p.dead && p.active); return groups.all.find((g) => on && g.tabs.includes(on.tab)) || groups.all.at(-1); }, all: [], close: async (tabs) => groups.all.forEach((g) => { g.tabs = g.tabs.filter((t) => !tabs.includes(t)); }) };
const old = (type, at) => { const tab = { label: "old", input: { viewType: "mainThreadWebview-" + type } }; at.tabs.unshift(tab); return tab; };
groups.all.push(group());
const panel = (type, title, column) => {
  while (groups.all.length < column) groups.all.push(group());
  const gone = [], heard = [], at = columns()[column - 1], tab = { label: title, input: { viewType: "mainThreadWebview-" + type } };
  const p = { type, title, tab, options: { enableFindWidget: true }, visible: true, sent: [], shown: 0, get viewColumn() { return columns().findIndex((g) => g.tabs.includes(tab)) + 1; },
    webview: { postMessage: (m) => p.sent.push(m), onDidReceiveMessage: (f) => heard.push(f) },
    reveal: () => { p.shown++; }, onDidChangeViewState: (f) => { p.look = f; return { dispose() {} }; }, onDidDispose: (f) => gone.push(f), dispose: () => { p.dead = true; at.tabs = at.tabs.filter((t) => t !== tab); gone.forEach((f) => f()); }, say: (m) => heard.forEach((f) => f(m)) };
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
    if (name.startsWith("moveActiveEditorGroup")) {  // the group in use changes places with its neighbour
      const all = columns(), i = all.indexOf(groups.activeTabGroup), j = i + (name.endsWith("Right") ? 1 : -1);
      if (all[j]) { [all[i], all[j]] = [all[j], all[i]]; left.splice(0, left.length, ...all); }
    }
    if (after[name]) after[name]();
    if (name === "vscode.getEditorLayout") { ran.pop(); return grid || { orientation: 0, groups: columns().map(() => ({ size: wide / columns().length })) }; }
  } },
};
const load = Module._load;
Module._load = (name, ...rest) => (name === "vscode" ? vscode : load(name, ...rest));
const { Tab } = require(process.argv[1]);
let right = false;
const heard = [], sides = [], looks = [], tab = new Tab({ extensionUri: "ext", html: (_, page) => page, onChat: (view) => moved.push(!!view), onDetails: (m) => heard.push(m.type),
  onSides: (s) => sides.push(s), onVisible: () => looks.push(tab.chat.visible), swapped: { get: () => right, set: (on) => { right = on; } } });
const names = () => ran.map((r) => r[0]);
"""


def run(body):
    code = FAKE + "(async () => { const out = await (async () => {" + body + "})(); console.log(JSON.stringify(out)); })();"
    done = subprocess.run(["node", "-e", code, str(TAB)], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_open_with_nothing_open_fills_the_editor_area():
    out = run("""await tab.open(); return { at: made.map((p) => [p.title, p.viewColumn, p.webview.html]), ran: names(), moved, split: tab.split, keyboard: made[0].shown };""")
    assert out["at"] == [["mentat", 1, "in-tab"]] and not out["split"]  # nothing to its right
    assert out["ran"] == ["setContext", "pinEditor", "lockEditorGroup"] and out["moved"] == [True] and out["keyboard"] == 1


def test_open_files_stay_in_view_beside_it():
    out = run("""groups.all = [group(["a.py", "b.py"])]; await tab.open();
      return { at: made.map((p) => p.viewColumn), ran: names(), with: columns()[1].tabs.map((t) => t.label), split: tab.split };""")
    assert out["at"] == [1] and out["ran"][:2] == ["focusFirstEditorGroup", "newGroupLeft"] and out["with"] == ["a.py", "b.py"] and out["split"]


def test_two_columns_of_files_stay_as_they_are_to_the_right():
    out = run("""groups.all = [group(["a.py"]), group(["b.py"])]; await tab.open();
      return { all: columns().map((g) => g.tabs.map((t) => t.label)), ran: names() };""")
    assert out["all"] == [["mentat"], ["a.py"], ["b.py"]]


@pytest.mark.parametrize("when, never", [("pinEditor", "lockEditorGroup"), ("lockEditorGroup", "vscode.setEditorLayout")])
def test_closed_while_it_opens_leaves_other_editors_alone(when, never):
    out = run(f"groups.all = [group(['a.py'])]; after.{when} = () => made[0].dispose(); await tab.open(); return {{ ran: names(), made: made.length, on: tab.on }};")
    assert never not in out["ran"] and out["made"] == 1 and not out["on"]


def test_a_click_elsewhere_while_it_opens_is_not_pinned_or_locked():
    assert run("after.pinEditor = () => { made[0].active = false; }; await tab.open(); return names();").count("lockEditorGroup") == 0


def test_two_presses_at_once_make_one_mentat():
    assert run("await Promise.all([tab.open(), tab.open()]); return made.length;") == 1


def test_a_second_open_only_shows_it():
    assert run("await tab.open(); await tab.open(); return [made.length, made[0].shown];") == [1, 2]


def test_closing_mentat_closes_details_and_gives_the_chat_back():
    assert run("await tab.open(); await tab.showDetails('ov'); made[0].dispose(); return [made[1].dead, tab.on, tab.group() || null, moved, ran.at(-1)];") == [
        True, False, None, [True, False], ["setContext", "mentat.tab", False]]


def test_details_hears_only_what_it_draws_and_comes_back_when_asked():
    out = run("""await tab.open(); await tab.showDetails("ov"); const [, d] = made;
      for (const type of ["token", "mode", "details"]) tab.tell({ type });
      d.say({ type: "webview_ready" }); const sent = d.sent.map((m) => m.type);
      d.dispose(); tab.tell({ type: "mode" }); await tab.showDetails("context");
      made[2].say({ type: "webview_ready" });
      return { sent, heard, on: tab.on, again: made[2].sent.map((m) => m.tab || m.type) };""")
    assert out == {"sent": ["mode", "details", "details", "details_show"], "heard": ["webview_ready", "webview_ready"], "on": True,
                   "again": ["details", "context"]}


def test_a_window_reload_gives_the_chat_back_without_details():
    """VS Code saves only tabs that somebody takes back. One that an older version saved is closed."""
    out = run("""groups.all.push(group(["a.py"])); old("mentat.details", groups.all[1]);
      await back["mentat.chat"].deserializeWebviewPanel(panel("mentat.chat", "mentat", 1));
      return [tab.on, moved, made.map((p) => p.webview.html), Object.keys(back), groups.all[1].tabs.map((t) => t.label)];""")
    assert out == [True, [True], ["in-tab"], ["mentat.chat"], ["a.py"]]


def test_a_tab_from_a_version_without_ctrl_f_is_made_anew_in_its_place():
    """VS Code keeps the options a tab was made with, over every reload."""
    out = run("""groups.all = [group(["a.py"]), group()]; const p = panel("mentat.chat", "mentat", 2); p.options = {};
      await back["mentat.chat"].deserializeWebviewPanel(p);
      return [made.length, tab.chat === made[1], groups.all.map((g) => g.tabs.map((t) => t.label)), groups.all[1].tabs[0] === made[1].tab, names()];""")
    assert out == [2, True, [["a.py"], ["mentat"]], True, ["setContext", "pinEditor"]]


def test_the_empty_column_details_leaves_after_a_reload_is_closed_and_no_other():
    out = run("""const shut = [], close = groups.close; groups.close = async (x) => { if (x.tabs) shut.push(x.viewColumn); else await close(x); };
      const back2 = async (...cols) => { groups.all.splice(0, 9, group(), ...cols.map((c) => group(c))); const p = panel("mentat.chat", "mentat", 1);
        await back["mentat.chat"].deserializeWebviewPanel(p); p.dispose(); return shut.splice(0); };
      return [await back2([]), await back2(["a.py"]), await back2(["a.py"], []), await back2()];""")
    assert out == [[2], [], [], []]


def test_files_never_open_over_the_chat():
    out = run("""await tab.open(); await tab.showDetails("ov"); const at = [tab.beside]; made[1].dispose(); groups.all.pop(); at.push(tab.beside, tab.group().tabs.length);
      tab._adoptDetails(panel("mentat.details", "Details", 1)); at.push(tab.beside); return at;""")
    assert out == [2, 2, 0, 2]  # Details closed with its group gone, then Details dragged to the chat's group


def test_swap_puts_the_code_on_the_other_side_and_new_files_follow():
    out = run("""groups.all = [group(["a.py"]), group(["b.py"])]; await tab.open(); const at = [tab.chat.viewColumn, tab.beside];
      await tab.swap(); at.push(tab.chat.viewColumn, tab.beside, right); const s = tab.sides; await tab.swap(); at.push(tab.chat.viewColumn, tab.beside, right); return [at, s];""")
    assert out == [[1, 2, 3, 2, True, 1, 2, False], {"split": True, "swapped": True}]


def test_a_swapped_chat_gets_its_first_file_to_the_left():
    out = run("""right = true; await tab.open(); const at = [tab.chat.viewColumn, tab.split]; tab.chat.active = false; groups.all.push(group(["a.py"]));
      heardGroups[0](); await new Promise((r) => setTimeout(r, 50)); at.push(tab.chat.viewColumn, tab.beside); await tab._moved(); return [at, names().filter((n) => /^move/.test(n)), sides.at(-1)];""")
    assert out == [[1, False, 2, 1], ["moveActiveEditorGroupLeft"], {"split": True, "swapped": True}]


def test_a_swapped_start_and_nothing_to_swap():
    out = run("""await tab.swap(); right = true; groups.all = [group(["a.py"])]; await tab.open(); return [tab.chat.viewColumn, tab.beside, right];""")
    assert out == [2, 1, True]


def test_no_swap_with_files_in_rows_or_a_tab_closed_meanwhile():
    out = run("""groups.all = [group(["a.py"]), group(["b.py"])]; await tab.open(); grid = { orientation: 0, groups: [{}, { groups: [{}, {}] }] };
      await tab._moved(); const at = [tab.sides.split]; await tab.swap(); at.push(tab.chat.viewColumn, right);
      grid = null; await tab._moved(); at.push(tab.sides.split); const p = tab.swap(); tab.chat.dispose(); await p; return [at, right, names().filter((n) => /^move/.test(n)), sides.at(-1)];""")
    assert out == [[False, 1, False, True], False, [], {"split": False, "swapped": False}]


SIZES = "(function size(g) { return g.groups ? g.groups.map(size) : Math.round(g.size * 100); })(ran.find((r) => r[0] === 'vscode.setEditorLayout')[1])"


@pytest.mark.parametrize("before, sizes", [
    ('[group(["a.py"])]', [62, 38]), ('[group(["a.py"]), group(["b.py"])]', [50, 25, 25]),
    ('[group(), group(["a.py"])]', [62, 38]),  # an empty first column is mentat's place, no third one
    ('(wide = 900, [group(["a.py"])])', [56, 44]), ('(wide = 600, [group(["a.py"])])', [50, 50])])
def test_mentat_has_the_bigger_part(before, sizes):
    assert run(f"groups.all = {before}; await tab.open(); return {SIZES};") == sizes


@pytest.mark.parametrize("grid, right", [
    ('{ orientation: 1, groups: [{ size: 5 }, { size: 6 }] }', [{"groups": [{"size": 5}, {"size": 6}], "size": 0.38}]),
    ('{ orientation: 0, groups: [{ size: 2000, groups: [{ size: 5 }, { size: 6 }] }] }', [{"groups": [{"size": 5}, {"size": 6}], "size": 0.38}])])
def test_files_in_rows_keep_their_rows_to_the_right(grid, right):
    out = run(f"""grid = {grid}; groups.all = [group(["a.py"]), group(["b.py"])]; await tab.open();
      return ran.find((r) => r[0] === "vscode.setEditorLayout")[1];""")
    assert out["orientation"] == 0 and out["groups"][1:] == right


@pytest.mark.parametrize("folder, tabs, loose", [("[]", '["COMMIT_EDITMSG"]', True), ('["x"]', '["a.py"]', False), ("[]", "[]", False), ("[]", '["Welcome"]', False)])
def test_a_window_for_one_loose_file_is_told_apart(folder, tabs, loose):
    assert run(f"vscode.workspace = {{ workspaceFolders: {folder} }}; groups.all = [group({tabs})]; return Tab.loose();") is loose


def test_a_reload_that_brings_the_tab_back_is_told_from_a_new_start():
    assert run("""const out = [Tab.returns()]; const t = old("mentat.chat", groups.all[0]); out.push(Tab.returns());
      groups.all[0].activeTab = t; return [...out, Tab.returns()];""") == [False, False, True]


def test_tabs_left_by_a_restart_of_the_extensions_make_room_for_a_live_chat_in_the_same_column():
    out = run("""groups.all = [group(["a.py"]), group()]; old("mentat.details", groups.all[0]); old("mentat.chat", groups.all[1]);
      await tab.replace(); const all = columns().map((g) => g.tabs.map((t) => t.label));
      return [all, tab.on, made.length, names(), (await tab.replace(), made.length)];""")
    assert out == [[["a.py"], ["mentat"]], True, 1, ["setContext", "pinEditor"], 1]  # no column was added, moved or resized


def test_a_chat_that_was_closed_stays_closed_when_the_extensions_restart():
    assert run("await tab.replace(); return [made.length, tab.taken];") == [0, False]


def test_vs_codes_welcome_page_makes_room():
    out = run("""groups.all = [group(["Welcome"])]; await tab.open(); return [columns().map((g) => g.tabs.map((t) => t.label)), names()];""")
    assert out == [[["mentat"]], ["setContext", "pinEditor", "lockEditorGroup"]]


@pytest.mark.parametrize("env, loose, returns, window, did", [
    ("side", False, False, "", "side"), ("", True, False, "", "side"), ("", False, True, "", ""), ("", False, False, "", "tab"),
    ("", False, True, "seen", "replace"), ("", False, False, "seen", "replace")])
def test_start_picks_the_tab_the_side_bar_or_nothing(env, loose, returns, window, did):
    src = TAB.with_name("extension.js").read_text()
    body = src[src.index("  start() {"):src.index("  /** A click in mentat's section")]
    code = f"""let did = ""; const showOnce = () => {{ did = "side"; }}, Tab = {{ loose: () => {json.dumps(loose)}, returns: () => {json.dumps(returns)} }};
      let closed = 0, windows = ["seen"]; const vscode = {{ env: {{ get sessionId() {{ return {json.dumps(window)} || "new" + windows.length; }} }} }}, seen = {{}}, runQuiet = (c) => {{ closed += c === "workbench.action.closeAuxiliaryBar"; }};
      class P {{ {body} async _openTab(how = "tab") {{ if (this._starting || !order) throw new Error("the section isn't in its place yet"); did = how; this._tab.on = true; }} }} process.env.MENTAT_START = {json.dumps(env)};
      const p = new P(); p._context = {{ globalState: {{ get: () => windows, update: (_, v) => {{ windows = v; }} }}, workspaceState: {{ get: (k) => seen[k], update: (k, v) => {{ seen[k] = v; }} }} }};
      let placed = 0, back = 0, order = 0; p._chats = {{ place: async () => {{ await 0; order++; return !placed++; }}, wait: async () => {{}} }}; p._tab = {{ on: {json.dumps(returns)}, open: () => {{ back++; }} }};
      p.start(); p.start(); setTimeout(() => process.stdout.write(did + closed + " " + placed + back));"""
    got = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=30, check=True).stdout
    assert got == did + ("1" if did == "tab" else "0") + (" 00" if did == "side" else " 20" if did else " 21")  # a tab that VS Code brings back gets the keyboard again; the side bar VS Code opened is closed once, not at every start


def test_mentat_closed_while_it_opens_breaks_nothing():
    assert run("after.pinEditor = () => made[0].dispose(); groups.all = [group(['a.py'])]; await tab.open(); return tab.on;") is False


def test_the_chats_page_is_told_to_take_the_keyboard():
    out = run("""await tab.open(); const built = made[0].sent.map((m) => m.type); made[0].say({ type: "webview_ready" }); await tab.open();
      return [built, made[0].sent.length];""")
    assert out == [["keyboard"], 3]  # built, loaded, and asked for again: VS Code alone may stop at the frame around the page


def test_a_page_that_is_up_late_leaves_the_find_box_the_keyboard():
    out = run("""await tab.open(); const p = made[0], shown = p.shown; p.say({ type: "webview_ready" }); return [p.shown === shown, p.sent.at(-1)];""")
    assert out == [True, {"type": "keyboard", "late": True}]  # reveal() would pull the keyboard out of VS Code's find box


def test_the_chat_says_when_it_goes_behind_another_tab():
    out = run("""await tab.open(); made[0].visible = false; made[0].look(); made[0].visible = true; made[0].look(); return looks;""")
    assert out == [False, True]
