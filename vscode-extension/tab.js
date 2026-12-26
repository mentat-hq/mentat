"use strict";

// mentat as a pinned editor tab (docs/plans/editor-beside.md). Its group is locked, so files, diffs, terminals and Details
// (Overview, Context, Hosts) open to its right, or to its left once the person has swapped the sides. With nothing there it has the whole width, and only a click of the person
// opens the right side: VS Code halves the space in one step (a share of our own came 90 ms later, as a second jump). Once
// it is open the chat keeps its size. The chat page keeps all state: Details only draws what it is sent.

const vscode = require("vscode");

const CHAT = "mentat.chat", DETAILS = "mentat.details", OURS = [CHAT, DETAILS, "mentat.worker"];
// What Details draws from. A run's own events stay with the chat, which sends its rows as "details".
const TOLD = new Set(["ready", "mode", "settings", "rail_style", "context", "context_changed", "hosts", "ssh_activity", "details", "details_show"]);
const quiet = (command, ...args) => vscode.commands.executeCommand(command, ...args).then(undefined, () => {});

/** The editor group in a column. VS Code lists its groups in the order they were made, not from left to right. */
const column = (n) => vscode.window.tabGroups.all.find((g) => g.viewColumn === n);
/** VS Code's own Welcome page is no open file. */
const isWelcome = (t) => !t.input && /^Welcome/.test(t.label);

/** The person's own columns and rows, as VS Code describes them. */
const layout = () => vscode.commands.executeCommand("vscode.getEditorLayout").then((l) => l, () => null);
/** Only columns side by side? */
const flat = (l) => Boolean(l && (l.groups.length < 2 || !l.orientation) && !l.groups.some((g) => g.groups && g.groups.length > 1));
const MOVE = "workbench.action.moveActiveEditorGroup";
const sum = (groups) => groups.reduce((n, g) => n + (g.size || 1), 0);
/** The editor area's width: that of its columns, else of the columns in its first row. */
const widthOf = (l) => (!l || !l.groups.length ? Infinity : l.orientation ? sum(l.groups[0].groups || [{ size: Infinity }]) : sum(l.groups));
/** Only columns, and the first one a single group? Then mentat can take it over when it is empty. */
const lone = (l) => Boolean(l && !l.orientation && l.groups.length && !l.groups[0].groups);
/** mentat on the left over the full height, and what was there to its right, in the same columns and rows. spare: the
 *  first column was empty and is mentat's now. */
function beside(was, spare, width) {
  const old = was && was.groups.length ? was : { orientation: 0, groups: [{}] };
  const cols = old.orientation ? [{ groups: old.groups }] : spare && old.groups.length > 1 ? old.groups.slice(1) : old.groups;
  const all = sum(cols);
  // One column of files gets 38%, in a narrow window up to half, so that it has 400 px; several share half.
  const share = cols.length > 1 ? 0.5 : Math.max(0.38, Math.min(0.5, 400 / width));
  return { orientation: 0, groups: [{ size: 1 - share }, ...cols.map((g) => ({ ...g, size: share * (g.size || 1) / all }))] };
}
const isOf = (t, type) => Boolean(t.input && String(t.input.viewType).endsWith(type));

async function until(test) {
  for (let i = 0; i < 10 && !test(); i++) await new Promise((r) => setTimeout(r, 30));
  return test();
}

class Tab {
  /** html(webview, page): the page to show. onChat(view or null): the chat moved into the tab or out of it. onDetails: its
   *  messages. onSides(sides): something opened beside the chat, went, or changed sides. onVisible(): the chat came into view or went behind another tab. swapped: get and set the person's side. */
  constructor({ extensionUri, html, onChat, onDetails, onSides, onVisible, swapped }) {
    Object.assign(this, { extensionUri, html, onChat, onDetails, onSides, onVisible, swapped });
    this.chat = this.details = null;
    // VS Code brings the chat back after a reload, in its place, and hands it over here. Details has nobody to take it back,
    // so VS Code doesn't save it: the right side opens only on a click, and mentat comes back over the whole width.
    this.subs = [vscode.window.registerWebviewPanelSerializer(CHAT, { deserializeWebviewPanel: (p) => this._back(p) })];
  }

  dispose() { for (const s of this.subs) s.dispose(); }

  get on() { return !!this.chat; }
  /** The tab is there, or being made: the side bar stays out of it. */
  get taken() { return this.on || Boolean(this.opening); }
  /** The chat's own column, 0 without it. The panel's own viewColumn comes later than VS Code's word that the groups changed. */
  get own() {
    const g = this.chat && vscode.window.tabGroups.all.find((x) => x.tabs.some((t) => isOf(t, CHAT)));
    return g ? g.viewColumn : this.chat ? this.chat.viewColumn || 1 : 0;
  }
  /** The column beside the chat, never the chat's own; for whatever opens there. */
  get beside() {
    const own = this.own, at = this.details && this.details.viewColumn;
    return at && at !== own ? at : own > 1 ? own - 1 : own + 1;  // the chat stands to the right once swapped
  }
  /** The editor group in that column; an empty one when it isn't there yet. */
  group() { return this.on ? column(this.beside) || { viewColumn: this.beside, tabs: [] } : undefined; }

  /** Is something open beside the chat? */
  get split() { const g = this.on && column(this.beside); return Boolean(g && g.tabs.length); }

  /** What the page's swap button needs. Not offered with files stacked in rows: VS Code would move the chat into a row. */
  get sides() { return { split: this.split && !this.stacked, swapped: this.own > 1 }; }

  /** The code to the other side of the chat, with every column its width. The person's pick, so it stays. */
  async swap() {
    if (this.moving || !this.split || !flat(await layout()) || !this.on) return;
    this.moving = true;
    try {
      const to = this.own === 1;
      this.chat.reveal();
      if (!(await until(() => this.on && this.chat.active))) return;
      for (let n = vscode.window.tabGroups.all.length; n > 1 && this.on && this.chat.active; n--) await quiet(MOVE + (to ? "Right" : "Left"));
      this.swapped.set(to);
    } finally { this.moving = false; }
  }
  /** VS Code opens the first file always to the right: with the sides swapped it goes to the left at once. */
  async _moved() {
    const g = vscode.window.tabGroups, first = !this.opening && this.alone && g.all.length === 2;
    this.alone = g.all.length === 1;
    if (first) this._follow();
    this.tellSides();
    const stacked = !flat(await layout());
    if (stacked !== this.stacked) { this.stacked = stacked; this.tellSides(); }
  }
  /** The command moves the group in use, which can change while VS Code opens the file: so again until it took. */
  async _follow() {
    const g = vscode.window.tabGroups, wrong = () => this.own === 1 && g.all.length === 2 && this.swapped.get();
    for (let i = 0; i < 5 && wrong() && flat(await layout()); i++) {
      await quiet(MOVE + (g.activeTabGroup.viewColumn === 1 ? "Right" : "Left"));
      await until(() => !wrong());
    }
  }
  /** again: the page has just loaded and knows nothing. */
  tellSides(again) {
    const now = this.sides, key = JSON.stringify(now);
    if (again || key !== this.told) this.onSides(now);
    this.told = key;
  }

  open() { return this._open(() => this._build()); }

  /** VS Code starts extensions again without a reload when a second folder is added or the first one changes. It leaves our
   *  tabs on screen then, but hands them to nobody: a new chat takes the old one's place. Without one it stays closed. */
  replace() { return this._open(() => this._rebuild()); }

  async _open(build) {
    if (this.on) { this._keyboard(this.chat); return; }
    if (this.opening) return;
    this.opening = true;
    try { await build(); } finally { this.opening = false; }
  }

  /** VS Code is bringing the tab back after a reload: it is in view, so it is handed over by itself. */
  static returns() { return vscode.window.tabGroups.all.some((g) => g.activeTab && isOf(g.activeTab, CHAT)); }

  /** No folder, but a file: the window was opened for that file alone. */
  static loose() { return !(vscode.workspace.workspaceFolders || []).length && vscode.window.tabGroups.all.some((g) => g.tabs.some((t) => !isWelcome(t) && !isOf(t, CHAT) && !isOf(t, DETAILS))); }

  async _build() {
    await this._clear(CHAT);
    const welcome = vscode.window.tabGroups.all.flatMap((g) => g.tabs).filter(isWelcome);
    if (welcome.length) await vscode.window.tabGroups.close(welcome, true);  // it would stand to the right as if someone had opened it
    const groups = vscode.window.tabGroups.all, was = await layout(), first = column(1);
    const spare = !first || (!first.tabs.length && (groups.length === 1 || lone(was)));  // an empty first group is mentat's place already
    if (!spare) for (const c of ["focusFirstEditorGroup", "newGroupLeft"]) await quiet("workbench.action." + c);
    if (column(1) && column(1).tabs.length) throw new Error("a click came in between: this group isn't ours to lock");
    const chat = this._panel(CHAT, "mentat", { viewColumn: vscode.ViewColumn.One });
    this._adoptChat(chat);
    const open = () => this.chat === chat, run = this._runner(chat);
    await run("workbench.action.pinEditor");
    await run("workbench.action.lockEditorGroup");
    if (this.split) await run("vscode.setEditorLayout", beside(was, spare, widthOf(await layout())));
    if (open() && this.split && this.swapped.get() && this.own === 1) await this.swap();
    if (open()) this._keyboard(chat);
  }

  /** The new tab opens in the old one's column before that one closes, so columns, sizes and sides stay as they are. */
  async _rebuild() {
    const { all } = vscode.window.tabGroups, at = all.find((g) => g.tabs.some((t) => isOf(t, CHAT)));
    if (!at) return;
    const dead = all.flatMap((g) => g.tabs).filter((t) => OURS.some((type) => isOf(t, type)));
    const chat = this._panel(CHAT, "mentat", { viewColumn: at.viewColumn });
    this._adoptChat(chat);
    await vscode.window.tabGroups.close(dead, true).then(undefined, () => {});
    await this._runner(chat)("workbench.action.pinEditor");
    if (this.chat === chat) this._keyboard(chat);
  }

  /** Runs commands on this panel only. */
  _runner(chat) {
    // These act on the editor in use. The chat's page takes the keyboard once it has loaded, so ours is brought back to
    // the front first, for up to 3 s in a slow window; another editor than ours is never pinned or locked. A closed
    // panel throws when asked whether it is active.
    const open = () => this.chat === chat;
    return async (...command) => {
      for (let i = 0; i < 10 && open() && !chat.active; i++) { chat.reveal(); await until(() => !open() || chat.active); }
      if (open() && chat.active) await quiet(...command);
    };
  }

  /** After a reload VS Code brings a tab back only once it is looked at. Until then it is in nobody's hands: a new one takes its place. */
  async _clear(type) {
    const old = vscode.window.tabGroups.all.flatMap((g) => g.tabs).filter((t) => isOf(t, type));
    if (old.length) await vscode.window.tabGroups.close(old, true);
  }

  /** VS Code brought the tab back after a reload. It keeps the options the tab was made with, so one from a version without
   *  Ctrl+F would never get it: a new one takes its place. */
  async _back(panel) {
    if (!this.on && !panel.options.enableFindWidget) await this.replace();
    else this._adoptChat(panel);
    await this._closeEmpty();
  }

  /** VS Code saves the columns apart from their tabs, so the one Details stood in comes back empty. */
  async _closeEmpty() {
    const g = this.on && column(this.beside);
    if (!g || g.tabs.length) return;
    await vscode.window.tabGroups.close(g, true).then(undefined, () => {});
    this.chat?.reveal();
  }

  async showDetails(tab) {
    if (!this.on) return;
    const msg = { type: "details_show", tab };
    if (this.details) { this.details.reveal(undefined, true); this.tell(msg); return; }
    await this._clear(DETAILS);
    if (!this.on || this.details) return;
    this.first = msg;
    this._adoptDetails(this._panel(DETAILS, "Details", { viewColumn: this.beside, preserveFocus: true }));
  }

  /** A message for the chat; Details gets those it draws from. */
  tell(msg) {
    if (msg.type === "details") this.rows = msg;
    if (this.details && TOLD.has(msg.type)) this.details.webview.postMessage(msg);
  }

  /** To the front, and the page takes the keyboard itself: now and then VS Code gives it only to the frame around the page. */
  _keyboard(panel) { panel.reveal(); panel.webview.postMessage({ type: "keyboard" }); }

  _options() { return { enableScripts: true, localResourceRoots: [vscode.Uri.joinPath(this.extensionUri, "media")] }; }

  _panel(type, title, show) {
    return vscode.window.createWebviewPanel(type, title, show, { ...this._options(), retainContextWhenHidden: true, enableFindWidget: true });
  }

  _dress(panel, page) {
    const icon = (theme) => vscode.Uri.joinPath(this.extensionUri, "media", `icon-${theme}.svg`);
    panel.iconPath = { light: icon("light"), dark: icon("dark") };
    panel.webview.options = this._options();
    panel.webview.html = this.html(panel.webview, page);
  }

  _adoptChat(panel) {
    if (this.chat) { panel.dispose(); return; }  // one mentat at a time
    this.chat = panel;
    this._clear(DETAILS).catch(() => {});  // saved by a version before this one
    quiet("setContext", "mentat.tab", true);
    this.alone = vscode.window.tabGroups.all.length === 1;
    const { onDidChangeTabGroups, onDidChangeTabs } = vscode.window.tabGroups;
    const subs = [onDidChangeTabGroups, onDidChangeTabs].map((on) => on(() => this._moved()));
    subs.push(panel.onDidChangeViewState(() => this.onVisible()));
    panel.onDidDispose(() => {
      for (const s of subs) s.dispose();
      this.chat = this.rows = null;
      quiet("setContext", "mentat.tab", false);
      if (this.details) this.details.dispose(); else this._clear(DETAILS);
      this.onChat(null);
      this.tellSides();
    });
    this.onChat({ webview: panel.webview, get visible() { return panel.visible; }, show: () => panel.reveal() });
    // A page that is still loading can't take the keyboard, so it is asked again once it is up. No reveal() here: it would
    // take the keyboard from VS Code's find box.
    panel.webview.onDidReceiveMessage((msg) => { if (msg.type === "webview_ready" && panel.active && !this.opening) panel.webview.postMessage({ type: "keyboard", late: true }); });
    this._dress(panel, "in-tab");
  }

  _adoptDetails(panel) {
    this.details = panel;
    panel.onDidDispose(() => { if (this.details === panel) this.details = null; });
    panel.webview.onDidReceiveMessage((msg) => {
      if (msg.type === "webview_ready") for (const m of [this.rows, this.first]) if (m) panel.webview.postMessage(m);
      if (msg.type === "webview_ready") this.first = null;
      this.onDetails(msg);
    });
    this._dress(panel, "details");
  }
}

module.exports = { Tab };
