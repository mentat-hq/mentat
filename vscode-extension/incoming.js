"use strict";

// Shows, in the open file, what a pull would change: VS Code marks such a file with a down arrow and M, and says no more.
// The lines get VS Code's own color for incoming changes, hovering shows the old and new text, and the tab row has an
// icon for the whole diff. Nothing is fetched here, so it is as fresh as VS Code's marks.

const vscode = require("vscode");
const fs = require("fs");
const path = require("path");
const { rows } = require("./worddiff.js");

const MODIFIED = 5;  // Status.MODIFIED in the API of VS Code's git
const ROOM = 40;     // a note goes beside a line of at most this many characters, so it isn't cut off
const TOP = 30;      // lines a person sees without scrolling, about
const MOST = 500;    // changes marked in one file
const TRIES = 3;     // for a repository where git can't say what a pull changes

/** The changes in a git diff of one file: `from` and `was` say which old lines, `to` and `now` which new ones. */
function hunks(diff) {
  const out = [];
  let h = null, a = 0, b = 0, inside = false;
  for (const line of (diff || "").split("\n")) {
    const m = /^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@/.exec(line);
    if (m) {
      h = null; inside = true;
      a = +m[1] + (m[2] === "0" ? 1 : 0); b = +m[3] + (m[4] === "0" ? 1 : 0);  // with no lines git names the one before
    } else if (inside && (line[0] === "-" || line[0] === "+")) {
      if (!h) out.push(h = { from: a, was: 0, to: b, now: 0, text: [] });
      h.text.push(line.replace(/\r$/, ""));
      if (line[0] === "-") { h.was++; a++; } else { h.now++; b++; }
    } else if (inside && (line[0] === " " || !line)) { h = null; a++; b++; }
  }
  return out;
}

/** Where an incoming change stands in the file on disk, which has the person's own changes since the same commit. */
function place(h, local) {
  let first = h.from, end = h.from + h.was, moved = 0, more = 0, own = false;
  for (const l of local) {
    const past = l.from + l.was, grew = l.now - l.was;
    if (past <= h.from) moved += grew;  // above it
    else if (l.from < end) { own = true; first = Math.min(first, l.from); end = Math.max(end, past); more += grew; }
  }
  return { line: first + moved, count: Math.max(0, end - first + more), own };
}

/** A change as HTML for a hover, in VS Code's diff colors: a sign, then the line with its changed words marked. The text is
 *  someone else's, so everything in it that HTML could read as its own is written out. */
function html(text) {
  const safe = (t) => t.replace(/[^\p{L}\p{N} ]/gu, (c) => `&#${c.codePointAt(0)};`).replace(/ (?= )|^ | $/g, "&nbsp;");
  const { rows: list, more } = rows(text);
  if (!list.length) return "<div>Only line endings change</div>";
  const row = ({ sign, parts }) => {
    const [mark, kind, gutter] = sign === "-" ? ["&minus;", "removed", "deleted"] : ["+", "inserted", "added"];
    const line = parts.map(([t, changed]) => (changed ? `<span style="background-color:var(--vscode-diffEditor-${kind}TextBackground);">${safe(t)}</span>` : safe(t))).join("");
    return `<div><samp><span style="color:var(--vscode-editorGutter-${gutter}Background);">${mark}</span> ${line}</samp></div>`;
  };
  return list.map(row).join("") + (more ? `<div>${more} more lines</div>` : "");
}

const fold = (file) => (process.platform === "win32" || process.platform === "darwin" ? file.toLowerCase() : file);

class Incoming {
  constructor() {
    this.repos = new Map();  // a repository's folder -> { repo, base, commit, name, files: folded path -> git's uri, changes }
    this.asked = new Map();  // a repository's folder -> what was last asked of git: { key, busy, tries }
    this.links = new Map();  // a file as VS Code names it -> its real path
    this.git = [];           // listeners that end when git is turned off
    this.subs = [];
  }

  dispose() { this.gone = true; clearTimeout(this.timer); this._off(); for (const d of this.subs) d.dispose(); }

  async start() {
    const ext = vscode.extensions.getExtension("vscode.git");
    if (!ext) return;
    let git;
    try { git = await ext.activate(); } catch { return; }
    if (this.gone) return;
    const color = (id) => new vscode.ThemeColor(id), type = (o) => vscode.window.createTextEditorDecorationType(o);
    const ruler = { isWholeLine: true, overviewRulerColor: color("editorOverviewRuler.incomingContentForeground"), overviewRulerLane: vscode.OverviewRulerLane.Full };
    this.lines = type({ ...ruler, backgroundColor: color("merge.incomingContentBackground") });
    // Only new lines come in: a thin line where they will stand.
    this.between = type({ ...ruler, borderStyle: "solid", borderWidth: "1px 0 0 0", borderColor: color("editorOverviewRuler.incomingContentForeground") });
    this.note = type({ after: { color: color("descriptionForeground"), fontStyle: "italic", margin: "0 0 0 2em" } });
    const again = () => this.refresh();
    this.subs.push(this.lines, this.between, this.note,
      vscode.commands.registerCommand("mentat.showIncoming", (file) => this.show(file)),
      vscode.window.onDidChangeVisibleTextEditors(again), vscode.window.tabGroups.onDidChangeTabs(again), vscode.workspace.onDidSaveTextDocument(again),
      git.onDidChangeEnablement((on) => (on ? this._on(git) : this._off())));
    if (git.enabled) this._on(git);
  }

  /** git hands out a new object for the same repository each time, so its folder is what names it. */
  _on(git) {
    this._off();
    const api = this.api = git.getAPI(1), own = new Map(), drop = (root) => { if (own.has(root)) own.get(root).dispose(); own.delete(root); };
    const add = (r) => { const root = String(r.rootUri); drop(root); own.set(root, r.state.onDidChange(() => this.look(r))); this.look(r); };
    this.git = [{ dispose: () => own.forEach((d) => d.dispose()) }, api.onDidOpenRepository(add),
      api.onDidCloseRepository((r) => { const root = String(r.rootUri); drop(root); this.asked.delete(root); this.repos.delete(root); this.refresh(); })];
    api.repositories.forEach(add);
  }

  _off() {
    for (const d of this.git) d.dispose();
    this.git = []; this.repos.clear(); this.asked.clear();
    if (this.lines && !this.gone) this.refresh();
  }

  /** A repository changed: if it stands on another commit, or its remote does, list again what a pull would change. */
  async look(repo) {
    const root = String(repo.rootUri), head = repo.state.HEAD, up = head && head.upstream;
    const key = up && up.commit && head.behind ? `${head.commit} ${up.commit}` : "", was = this.asked.get(root);
    if (was && was.key === key && (was.busy || this.repos.has(root) || !key || was.tries >= TRIES)) { this.refresh(); return; }
    const ask = { key, busy: true, tries: was && was.key === key ? was.tries + 1 : 1 };
    this.asked.set(root, ask);
    let now = null;
    if (key) {
      try {
        const base = await repo.getMergeBase(head.commit, up.commit);
        const list = base ? await repo.diffBetween(base, up.commit) : null;
        if (list) now = { repo, base, commit: up.commit, name: `${up.remote}/${up.name}`, changes: new Map(), files: new Map(list.filter((c) => c.status === MODIFIED).map((c) => [fold(c.uri.fsPath), c.uri])) };
      } catch { /* git was busy: the next change of the repository tries again */ }
    }
    ask.busy = false;
    if (this.asked.get(root) !== ask) return;  // it moved on meanwhile, or is closed
    if (now) this.repos.set(root, now); else this.repos.delete(root);
    this.refresh();
  }

  /** The repository's incoming changes and git's name for a file that a pull would change. Not while it is in conflict. */
  find(uri) {
    if (!uri || uri.scheme !== "file" || !this.repos.size) return null;
    const { fsPath } = uri, at = this._named(fold(fsPath));
    if (at) return at.conflict ? null : at;
    if (!this.links.has(fsPath)) { let file = fsPath; try { file = fs.realpathSync.native(fsPath); } catch { /* not there */ } this.links.set(fsPath, fold(file)); }
    const there = this._named(this.links.get(fsPath));
    return there && !there.conflict ? there : null;
  }

  _named(name) {
    for (const r of this.repos.values()) {
      const file = r.files.get(name);
      if (file) return { r, file, conflict: r.repo.state.mergeChanges.some((c) => fold(c.uri.fsPath) === name) };
    }
    return null;
  }

  /** The icon at once, the marks when things have been still for a moment: they ask git. */
  refresh() {
    const open = {};
    for (const g of vscode.window.tabGroups.all) for (const t of g.tabs) {
      const { uri } = t.input || {};
      if (uri && this.find(uri)) open[uri.fsPath] = true;
    }
    vscode.commands.executeCommand("setContext", "mentat.incoming", open);
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this._mark(), 100);
  }

  async _mark() {
    const turn = this.turn = (this.turn || 0) + 1;
    await Promise.all(vscode.window.visibleTextEditors.map(async (editor) => {
      const { uri } = editor.document, at = this._plain(editor) && this.find(uri);
      if (!at) { this._draw(editor, [], []); return; }
      if (editor.document.isDirty) return;  // git compares what is saved. VS Code moves the marks while the person types
      const { r, file } = at, name = file.fsPath;
      try {
        if (!r.changes.has(name)) r.changes.set(name, hunks(await r.repo.diffBetween(r.base, r.commit, name)).slice(0, MOST));
        const local = hunks(await r.repo.diffWith(r.base, name));
        if (turn === this.turn && !this.gone && !editor.document.isDirty) this._draw(editor, r.changes.get(name), local);
      } catch { /* git was busy: the marks stay as they are */ }
    }));
  }

  /** Is this the file itself, not a side of a diff? */
  _plain(editor) {
    return vscode.window.tabGroups.all.some((g) => g.viewColumn === editor.viewColumn && g.activeTab && g.activeTab.input && String(g.activeTab.input.uri) === String(editor.document.uri));
  }

  _draw(editor, incoming, local) {
    const doc = editor.document, lines = [], between = [], notes = [];
    const link = `command:mentat.showIncoming?${encodeURIComponent(JSON.stringify([doc.uri.fsPath]))}`;
    const hover = (h, own) => {
      const md = new vscode.MarkdownString();
      md.isTrusted = { enabledCommands: ["mentat.showIncoming"] };
      if (own) md.appendMarkdown("You changed this too.\n\n");
      md.supportHtml = true;
      md.appendMarkdown(`${h.html ||= html(h.text)}\n\n`);
      md.appendMarkdown(`[Open full diff](${link})`);
      return md;
    };
    incoming.forEach((h, n) => {
      const p = place(h, local), hoverMessage = hover(h, p.own);
      const at = Math.max(0, Math.min(p.line, doc.lineCount) - 1), to = Math.min(at + Math.max(p.count, 1), doc.lineCount) - 1;
      (p.count ? lines : between).push({ range: new vscode.Range(at, 0, to, doc.lineAt(to).text.length), hoverMessage });
      if (n) return;
      const say = (rows, contentText) => {
        const row = rows.find((i) => i >= 0 && i < doc.lineCount && doc.lineAt(i).text.length <= ROOM);
        const { end } = doc.lineAt(row === undefined ? rows[0] : row).range;
        notes.push({ range: new vscode.Range(end, end), hoverMessage, renderOptions: { after: { contentText } } });
      };
      say([at, at + 1, at - 1, at + 2, at - 2], "changes on pull, hover");
      if (at > TOP) say([0, 1, 2, 3, 4], `a pull changes line ${at + 1}`);
    });
    editor.setDecorations(this.lines, lines);
    editor.setDecorations(this.between, between);
    editor.setDecorations(this.note, notes);
  }

  /** file: VS Code's address of it, or its path from a hover. */
  async show(file) {
    const at = this.find((typeof file === "string" ? vscode.Uri.file(file) : file) || (vscode.window.activeTextEditor && vscode.window.activeTextEditor.document.uri));
    if (!at) return;
    const { r, file: theirs } = at;
    await vscode.commands.executeCommand("vscode.diff", this.api.toGitUri(theirs, r.base), this.api.toGitUri(theirs, r.commit), `${path.basename(theirs.fsPath)} (${r.name})`, { preview: true });
  }
}

module.exports = { Incoming, hunks, place, html };
