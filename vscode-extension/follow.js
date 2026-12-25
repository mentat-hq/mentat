"use strict";

// Shows each finished edit in VS Code's own diff editor, beside the chat (docs/plans/editor-beside.md).
// One rule: it uses the editor only while the person isn't using it. Otherwise the edit waits, with a dot on the eye.

const vscode = require("vscode");
const path = require("path");

const LIVE = "/live/";

/** [added, removed] lines between two texts, as the diff editor counts them (a line that moved counts as both). */
function counts(was, now) {
  const split = (t) => (t ? t.replace(/\r?\n$/, "").split(/\r?\n/) : []);
  let a = split(was), b = split(now), n = 0;
  while (n < a.length && n < b.length && a[n] === b[n]) n++;
  a = a.slice(n); b = b.slice(n);
  while (a.length && b.length && a[a.length - 1] === b[b.length - 1]) { a.pop(); b.pop(); }
  if (a.length * b.length > 4e6) return [b.length, a.length];  // too big to match line by line
  let row = new Uint32Array(b.length + 1);
  for (const x of a) {
    const next = new Uint32Array(b.length + 1);
    for (let j = 0; j < b.length; j++) next[j + 1] = x === b[j] ? row[j] + 1 : Math.max(row[j + 1], next[j]);
    row = next;
  }
  return [b.length - row[b.length], a.length - row[b.length]];
}

class Follow {
  /** provider: serves the old text under `scheme`. blocked(): no editor may open now. post: tells the panel about the eye.
   *  home(): the group beside mentat when mentat is a tab. */
  constructor({ provider, scheme, blocked, post, home }) {
    Object.assign(this, { provider, scheme, blocked, post, home });
    this.on = true;    // the eye, as the person left it
    this.shows = 0;    // diffs opened so far
    this.opening = 0;  // our own opening closes tabs too
    this.file = null;  // the new file we opened as it is, and whether as a preview: once the person keeps it, it is theirs
    this.reset();
    this.subs = [
      vscode.window.tabGroups.onDidChangeTabs((e) => { if (!this.opening && e.closed.some((t) => this._ours(t))) { this.file = null; this._hold(); } }),
      vscode.workspace.onDidChangeTextDocument(({ document: d, contentChanges }) => {
        if (this.last && contentChanges.length && d.isDirty && String(d.uri) === String(this.last.uri)) this._hold();
      }),
    ];
  }

  dispose() { for (const d of this.subs) d.dispose(); }

  /** A new task: files are compared with how they are now, and what the person did to the last diff no longer holds. */
  reset() {
    this.old = new Map();  // file -> its text when the task started
    this.last = null;      // the newest edit
    this.held = this.dot = false;
    this.tell();
  }

  /** The person closed our diff or typed in it: the rest of this task waits for the eye. */
  _hold() { this.held = true; this.tell(); }

  /** An "edit" event of the agent. show: this mode has no approval card that showed it already. */
  async edit(ev, show) {
    const uri = vscode.Uri.file(ev.file), key = String(uri);
    if (!this.old.has(key)) this.old.set(key, ev.old || "");
    if (ev.undone || !show) return;  // undone: the file is back as it was, and an open diff shows that by itself
    this.last = { uri, line: ev.line };
    const now = this.on && !this.held && !this.blocked() && this._free();
    this.dot = this.on && !now;
    this.tell();
    if (now) await this._show();
  }

  /** The eye was clicked: show what was missed and follow again, or stop following. */
  async press() {
    this.on = !this.on || this.held || this.dot;
    this.held = this.dot = false;
    this.tell();
    if (this.on && this.last) await this._show();
  }

  tell() { this.post(this.last ? { type: "follow", on: this.on && !this.held && !this.dot, dot: this.dot } : { type: "follow" }); }

  _ours(tab) {
    const { original: o, uri } = (tab && tab.input) || {};
    if (uri) return !!this.file && String(uri) === this.file.uri && tab.isPreview === this.file.preview;
    return !!o && o.scheme === this.scheme && o.path.startsWith(LIVE);
  }

  /** The group with our diff, else the one beside mentat's tab, else the one in use. */
  _group() { const g = vscode.window.tabGroups; return g.all.find((x) => x.tabs.some((t) => this._ours(t))) || (this.home && this.home()) || g.activeTabGroup; }

  /** Is that place empty, or does it hold our own diff? VS Code's start page and mentat's Details count as empty. */
  _free() { const t = this._group().activeTab; return !t || this._ours(t) || /mentat\.details$/.test((t.input && t.input.viewType) || "") || (!t.input && t.label === "Welcome"); }

  async _show() {
    const { last, old } = this, was = old.get(String(last.uri)), group = this._group();
    let now;
    try { now = Buffer.from(await vscode.workspace.fs.readFile(last.uri)).toString("utf8"); } catch { return; }  // gone again
    if (this.last !== last) return;  // a newer edit shows itself
    const at = new vscode.Position(Math.max(0, Math.min(last.line, now.split("\n").length) - 1), 0);
    const before = this.left, mine = group.tabs.filter((t) => this._ours(t)), key = String(last.uri);
    // As a preview tab it takes the place of our last one. The person's own preview tab is left alone.
    const preview = !group.tabs.some((t) => t.isPreview && !mine.includes(t));
    const options = { viewColumn: group.viewColumn, preserveFocus: true, preview, selection: new vscode.Range(at, at) };
    this.opening++;
    try {
      if (was) {
        const [added, removed] = counts(was, now);
        // A new address each time: VS Code keeps the title, and so the counts, of a diff it knows.
        this.left = vscode.Uri.from({ scheme: this.scheme, path: `${LIVE}${++this.shows}${last.uri.path}` });
        this.provider.set(this.left, was);
        await vscode.commands.executeCommand("vscode.diff", this.left, last.uri, `${path.basename(last.uri.fsPath)} +${added} −${removed}`, options);
      } else {
        // A new file opens as it is: against nothing VS Code's diff starts with an empty red line.
        const open = group.tabs.find((t) => t.input && String(t.input.uri) === key);
        this.left = null;
        await vscode.commands.executeCommand("vscode.open", last.uri, options);
        if (!mine.includes(open)) this.file = open ? null : { uri: key, preview };  // open already: the person's tab
      }
      const shown = (t) => (was ? String(t.input.original) === String(this.left) : String(t.input.uri) === key);
      const spare = vscode.window.tabGroups.all.flatMap((g) => g.tabs).filter((t) => (this._ours(t) || mine.includes(t)) && !t.isDirty && !shown(t));
      if (spare.length) await vscode.window.tabGroups.close(spare, true);
      if (was) this.file = null;
      if (before) this.provider.delete(before);
    } finally { this.opening--; }
  }
}

module.exports = { Follow, counts };
