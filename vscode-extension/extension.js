"use strict";

// Mentat local-only VS Code extension.
// Zero runtime dependencies, zero network code: spawns `mentat --json` over stdin/stdout.

const vscode = require("vscode");
const cp = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");
const crypto = require("crypto");
const { Settings } = require("./settings/panel");
const engine = require("./engine");
const files = require("./files");
// Turn rail look and worm shaping, shared with the Settings page's preview (media/rail.*).
const { buildPanelHtml, buildWorkerHtml } = require("./webview");
// Same list as access.py _SYSTEM_DIRS: Shai-Hulud may never be given one of these as a whole.
const WORM_SYSTEM_DIRS = new Set(["/bin", "/boot", "/dev", "/etc", "/home", "/lib", "/lib64", "/opt", "/proc", "/root", "/run",
  "/sbin", "/srv", "/sys", "/usr", "/var", "/mnt", "/media", "/snap", "/Users", "/System", "/Library", "/Applications", "/private"]);

/** A tooltip of six words at most (UI rule: details go in short tooltips). '' for empty text. */
function shortTip(t) {
  const w = String(t || "").trim().split(/\s+/).filter(Boolean);
  return w.length > 6 ? w.slice(0, 6).join(" ") + "…" : w.join(" ");
}

// Local GPU memory via nvidia-smi (no network). Returns null when unavailable.
function readVram() {
  try {
    const out = cp.execFileSync("nvidia-smi",
      ["--query-gpu=name,memory.used,memory.total,utilization.gpu", "--format=csv,noheader,nounits"],
      { encoding: "utf8", timeout: 1500, windowsHide: true });
    const [name, used, total, util] = out.split("\n")[0].split(",").map((x) => x.trim());
    const u = Number(used), t = Number(total);
    if (!t) return null;
    return { name, used_mb: u, total_mb: t, util_pct: Number(util) || 0 };
  } catch (_) {
    return null;
  }
}

const DIFF_SCHEME = "mentat-diff";

class DiffContentProvider {
  constructor() {
    this._contents = new Map();
    this._onDidChange = new vscode.EventEmitter();
    this.onDidChange = this._onDidChange.event;
  }

  set(uri, text) {
    this._contents.set(uri.toString(), text);
    this._onDidChange.fire(uri);
  }

  delete(uri) {
    this._contents.delete(uri.toString());
  }

  provideTextDocumentContent(uri) {
    return this._contents.get(uri.toString()) ?? "";
  }
}

/* F5 dev mode: the "Run mentat extension" launch config sets MENTAT_DEV_ROOT to the repo, so the dev
   window runs the agent from the working tree (python3 -m mentat, PYTHONPATH=src) instead of the
   installed CLI. Normal installs never set it. MENTAT_DEV_PYTHON overrides the interpreter. */
function devAgent() {
  const root = String(process.env.MENTAT_DEV_ROOT || "").trim();
  if (!root) return null;
  const src = path.join(root, "src");
  if (!fs.existsSync(path.join(src, "mentat", "cli.py"))) return null;
  return { python: String(process.env.MENTAT_DEV_PYTHON || "python3").trim() || "python3", src };
}

/* Dev channel: `mentat try` installs a PR (or main) as the extension mentat.mentat-agent-dev in the
   VS Code profile "mentat dev", with channel.json next to this file naming its own CLI (a venv, never
   prod's ~/.local/bin/mentat). Prod installs have no channel.json. */
function readChannel() {
  try {
    const c = JSON.parse(fs.readFileSync(path.join(__dirname, "channel.json"), "utf8"));
    return c && c.channel === "dev" ? c : null;
  } catch (_) {
    return null;
  }
}
const CHANNEL = readChannel();

/* A dev window that was already open keeps running the old build after an install from the prod window. When it
   comes forward and state.json names another build, reload it, once per build so it can never loop. */
function reloadOnNewBuild(context) {
  if (!CHANNEL || !CHANNEL.cli) return;
  const file = path.resolve(CHANNEL.cli, "..", "..", "..", "..", "state.json");  // DEV_DIR/<sha>/venv/bin/mentat
  const check = async () => {
    if (!vscode.window.state.focused) return;
    let sha = "";
    try { sha = JSON.parse(fs.readFileSync(file, "utf8")).sha || ""; } catch (_) { return; }
    if (!sha || sha === CHANNEL.sha || context.workspaceState.get("mentat.devReloadedFor") === sha) return;
    await context.workspaceState.update("mentat.devReloadedFor", sha);
    vscode.commands.executeCommand("workbench.action.reloadWindow");
  };
  context.subscriptions.push(vscode.window.onDidChangeWindowState(check));
  check();
}

/* The prod CLI runs `mentat try`: a PR's own CLI may predate it. */
function prodMentat() {
  if (process.env.MENTAT_TRY_CLI) return process.env.MENTAT_TRY_CLI;  // the real VS Code check's stub (never installs)
  const localBin = path.join(os.homedir(), ".local", "bin", "mentat");
  return fs.existsSync(localBin) ? localBin : "mentat";
}

function resolveMentatCommand(configured) {
  if (CHANNEL && CHANNEL.cli && fs.existsSync(CHANNEL.cli)) return CHANNEL.cli;
  if (configured && configured !== "mentat") return configured;
  const localBin = path.join(os.homedir(), ".local", "bin", "mentat");
  if (fs.existsSync(localBin)) return localBin;
  return configured || "mentat";
}

/* The CLI that belongs to this panel, as [program, first arguments, environment]: a dev checkout, a channel's, or prod's. */
function mentatCli() {
  const env = { ...process.env };
  const localBinDir = path.join(os.homedir(), ".local", "bin");
  if (env.PATH && !env.PATH.includes(localBinDir)) env.PATH = `${localBinDir}${path.delimiter}${env.PATH}`;
  const dev = devAgent();
  if (dev) env.PYTHONPATH = dev.src + (env.PYTHONPATH ? path.delimiter + env.PYTHONPATH : "");
  const cmd = vscode.workspace.getConfiguration("mentat").get("command", "mentat");
  return dev ? [dev.python, ["-m", "mentat"], env] : [resolveMentatCommand(cmd), [], env];
}
engine.setMentat(mentatCli);

/* mentat.allowCommands is a string array (0.1.173+). Older configs hold one string, one command per
   line or comma-separated; migrateAllowCommands rewrites those. Commas split too because the CLI's
   --allow-add takes a comma list. */
function parseAllowCommands(raw) {
  const parts = Array.isArray(raw) ? raw : String(raw || "").split(/[\n,]/);
  const out = [];
  for (const p of parts) {
    const c = String(p).trim().replace(/\s+/g, " ");
    if (c && !out.includes(c)) out.push(c);
  }
  return out;
}

class MentatViewProvider {
  constructor(context, diffProvider) {
    this._context = context;
    this._diffProvider = diffProvider;
    this._view = null;
    this._proc = null;
    this._buf = "";
    this._pendingDiffs = new Map();
    this._settings = new Settings((msg) => this._post({ type: "settings", msg }));
    // The mode picked in this window, Shai-Hulud's folders included. An agent restart (settings picked up before a
    // send, a crash) puts it back; only a window reload falls back to the saved, safe mode (#299).
    this._liveMode = null;
    this._outChannel = vscode.window.createOutputChannel ? vscode.window.createOutputChannel("mentat") : null;
  }

  resolveWebviewView(webviewView) {
    this._view = webviewView;
    this._webviewReady = false;
    webviewView.webview.options = { enableScripts: true, localResourceRoots: [vscode.Uri.joinPath(this._context.extensionUri, "media")] };
    webviewView.webview.html = this._getHtml(webviewView.webview);

    webviewView.webview.onDidReceiveMessage((msg) => this._onWebviewMessage(msg));
    webviewView.onDidChangeVisibility(() => {
      if (webviewView.visible) webviewView.badge = undefined;
    });
    webviewView.onDidDispose(() => { if (this._view === webviewView) this._webviewReady = false; this._stopProcess(); });

    this._ensureProcess();
    if (!this._modelsChecked) { this._modelsChecked = true; ensureDefaultModels(this); }
  }

  /* Hosts view terminal button: an interactive ssh in the editor area (can be split, dragged out or maximised;
     the remote side follows its size). The agent builds the argv: same ssh config, same
     ControlMaster socket as mentat (a live session opens at once), and the host keys trusted on a card.
     A second click on the same host shows its open tab instead of stacking new ones. */
  _openHostTerminal(ev) {
    const alias = String(ev.alias || "");
    const argv = Array.isArray(ev.argv) ? ev.argv.map(String) : [];
    if (!/^[\w.@:-]{1,128}$/.test(alias) || argv[0] !== "ssh" || argv[argv.length - 1] !== alias) return;
    const name = "ssh " + alias;
    const open = vscode.window.terminals.find((t) => t.name === name && t.exitStatus === undefined);
    if (open) { open.show(); return; }
    // Like the worker chat's pop-out: beside the file being edited (a split), or filling the editor area when
    // nothing is open, and it takes focus, ready to type in. VS Code doesn't tell extensions the window size, so
    // this doesn't guess "full screen": double-click the tab to maximise it, or drag it to its own window.
    const term = vscode.window.createTerminal({
      name, shellPath: argv[0], shellArgs: argv.slice(1), iconPath: new vscode.ThemeIcon("remote"),
      location: { viewColumn: vscode.window.activeTextEditor ? vscode.ViewColumn.Beside : vscode.ViewColumn.Active, preserveFocus: false },
    });
    term.show();
  }

  /* GPU queue (odin): ~/.cache/mentat/gpu_queue.py --json says who holds the GPU lock and who waits.
     Installed by scripts/gpu-wait.sh --install; where it is missing the panel hides its GPU icon. */
  _gpuQueue() {
    const override = String(process.env.MENTAT_GPU_QUEUE || "").trim();
    if (override === "off") return;  // the real VS Code check: its recipes play the host's GPU queue answers
    const script = override || path.join(os.homedir(), ".cache", "mentat", "gpu_queue.py");
    if (!fs.existsSync(script)) { this._post({ type: "gpu_queue", available: false }); return; }
    cp.execFile("python3", [script, "--json"], { timeout: 10000 }, (err, stdout) => {
      let snap = null;
      try { snap = err ? null : JSON.parse(String(stdout || "")); } catch (_) { snap = null; }
      this._post({ type: "gpu_queue", available: true, snap });
    });
  }

  newChat() {
    this._send({ type: "clear" });
    this._post({ type: "cleared", fresh: true });
  }

  undoLast() {
    this._send({ type: "undo" });
  }

  serverMenu() {
    this._showServerMenu();
  }

  showHistory() {
    this._awaitingSessions = true;
    this._send({ type: "list_sessions" });
  }

  /** The mentat icon in the editor bar. full: mentat is already open in the secondary side bar, so it fills the window. */
  async open(full) {
    await runQuiet("mentat.chatView.focus");
    if (!full) return;
    await runQuiet("workbench.action.maximizeAuxiliaryBar");
    if (this._view && !this._view.visible) await runQuiet("workbench.action.restoreAuxiliaryBar");  // it is on the other side after all
  }

  /** Settings is a page of the panel. key: the row to show, e.g. "model" or "action:try_pr". */
  async openSettings(key) {
    this._settingsKey = key;
    await runQuiet("mentat.chatView.focus");
    if (this._webviewReady) this._showSettings();  // else as soon as the panel is up
  }
  _showSettings() {
    if (this._settingsKey !== undefined) this._post({ type: "open_settings", key: this._settingsKey });
    this._settingsKey = undefined;
  }

  newGhostChat() {
    this.setIncognito(true);
    this._post({ type: "cleared", fresh: true });
  }

  /** Start (or leave) an incognito chat: no session file, no history entry, no worker transcripts. */
  setIncognito(on) {
    this._ensureProcess();
    this._send({ type: "set_incognito", on: Boolean(on) });
  }

  _postStarters() {
    const root = this._workspaceRoot();
    const seen = new Set();
    const items = [];
    for (const [dir, src] of [
      [path.join(root, ".mentat", "starters"), "repo"],
      [path.join(root, ".claude", "commands"), "repo"],
      [path.join(root, ".github", "prompts"), "repo"],
      [path.join(os.homedir(), ".mentat", "starters"), "user"],
    ]) {
      for (const it of loadStarterFiles(dir, src)) {
        if (!seen.has(it.id)) { seen.add(it.id); items.push(it); }
      }
    }
    this._post({ type: "starters", items, hidden: this._context.globalState.get("mentat.hiddenStarters", []),
      pinned: this._context.globalState.get("mentat.pinnedStarters", []) });
  }

  /** mentat menu > Starters: add (creates a markdown file), pin, hide, edit. Files stay the source of truth. */
  async _starterMenu(items) {
    const gs = this._context.globalState;
    const addItem = { label: "$(add) Add starter", description: "new prompt file", add: true };
    const btn = (icon, tooltip) => ({ iconPath: new vscode.ThemeIcon(icon), tooltip });
    const build = () => {
      const hidden = gs.get("mentat.hiddenStarters", []), pinned = gs.get("mentat.pinnedStarters", []);
      return [addItem, { label: "", kind: vscode.QuickPickItemKind.Separator }, ...items.map((c) => {
        const isPinned = c.pin || pinned.includes(c.id), isHidden = hidden.includes(c.id);
        const buttons = [btn(isPinned ? "pinned" : "pin", isPinned ? "Unpin" : "Pin"), btn(isHidden ? "eye-closed" : "eye", isHidden ? "Show" : "Hide")];
        if (c.file) buttons.push(btn("edit", "Edit file"));
        return { label: (isPinned ? "$(pinned) " : "") + c.label, description: "/" + c.id + " · " + (c.source || "default") + (isHidden ? " · hidden" : ""),
          detail: c.hint || undefined, buttons, starter: c };
      })];
    };
    const qp = vscode.window.createQuickPick();
    qp.title = "Starters";
    qp.placeholder = "Pin, hide or edit · max 8 shown, pinned first";
    qp.items = build();
    qp.onDidTriggerItemButton(async (e) => {
      const c = e.item.starter, tip = e.button.tooltip;
      if (tip === "Edit file") { qp.hide(); this._openStarterFile(c.file); return; }
      const key = tip === "Pin" || tip === "Unpin" ? "mentat.pinnedStarters" : "mentat.hiddenStarters";
      const on = tip === "Pin" || tip === "Hide";
      const list = gs.get(key, []).filter((x) => x !== c.id);
      if (on) list.push(c.id);
      if (tip === "Unpin" && c.pin) vscode.window.showInformationMessage(`"${c.label}" is pinned in its file (pin: true).`);
      await gs.update(key, list);
      const active = qp.activeItems[0] && qp.activeItems[0].starter && qp.activeItems[0].starter.id;
      qp.items = build();
      const again = qp.items.find((it) => it.starter && it.starter.id === active);
      if (again) qp.activeItems = [again];
      this._postStarters();
    });
    qp.onDidAccept(() => {
      const it = qp.selectedItems[0];
      qp.hide();
      if (it && it.add) this._addStarter();
      else if (it && it.starter && it.starter.file) this._openStarterFile(it.starter.file);
    });
    qp.onDidHide(() => qp.dispose());
    qp.show();
  }

  async _addStarter() {
    const where = await vscode.window.showQuickPick([
      { label: "This project", description: ".mentat/starters", dir: path.join(this._workspaceRoot(), ".mentat", "starters") },
      { label: "All projects", description: "~/.mentat/starters", dir: path.join(os.homedir(), ".mentat", "starters") },
    ], { placeHolder: "Where should the starter live?" });
    if (!where) return;
    const label = await vscode.window.showInputBox({ prompt: "Starter name (2 words max)", placeHolder: "e.g. Deploy check",
      validateInput: (v) => (!v.trim() ? "Name it" : v.trim().split(/\s+/).length > 2 ? "2 words max" : null) });
    if (!label) return;
    const id = label.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "") || "starter";
    const file = path.join(where.dir, id + ".md");
    if (!fs.existsSync(file)) {
      fs.mkdirSync(where.dir, { recursive: true });
      fs.writeFileSync(file, `---\nlabel: ${label.trim()}\nicon: spark\nhint: \npin: false\n---\nWrite the prompt mentat should run here.\n`);
    }
    this._postStarters();
    this._openStarterFile(file);
  }

  _openStarterFile(file) {
    vscode.workspace.openTextDocument(file).then((doc) => vscode.window.showTextDocument(doc), () => {});
  }

  _historyKeepChanged() {
    const days = historyKeepDays(vscode.workspace.getConfiguration("mentat").get("historyKeep", "forever"));
    this._send({ type: "set_history_days", days });
  }

  showRules() {
    this._awaitingRules = true;
    this._send({ type: "list_rules" });
  }

  async _pickRules(rules) {
    if (!rules.length) {
      vscode.window.showInformationMessage("No remembered command approvals. Use 'Always' or 'This chat' on a command card.");
      return;
    }
    const where = { chat: "this chat", project: "this project", global: "all projects (older)" };
    const trashBtn = { iconPath: new vscode.ThemeIcon("trash"), tooltip: "Remove approval" };
    const qp = vscode.window.createQuickPick();
    qp.title = "Approved commands";
    qp.placeholder = "Click the trash icon on a rule to remove it (Esc to close)";
    qp.items = rules.map((r) => ({
      label: (r.kind === "prefix" ? "$(symbol-key) " + r.rule + " ..." : "$(terminal) " + r.rule.split("\n")[0].slice(0, 90)),
      description: (r.kind === "prefix" ? "any command starting with this" : "this exact command") + " · " + (where[r.scope] || r.scope),
      buttons: [trashBtn],
      rule: r,
    }));
    qp.onDidTriggerItemButton((e) => {
      const r = e.item.rule;
      this._send({ type: "revoke_rule", scope: r.scope, kind: r.kind, rule: r.rule });
      qp.items = qp.items.filter((it) => it !== e.item);
      vscode.window.setStatusBarMessage(`$(trash) Removed approval: ${r.rule.split("\n")[0].slice(0, 50)}`, 3000);
      if (!qp.items.length) qp.hide();
    });
    qp.onDidHide(() => qp.dispose());
    qp.show();
  }

  /** The Auto preset to send: a built-in name, or the person's own object from mentat.autoPresets. */
  _autoPreset() {
    const name = this._context.workspaceState.get("mentat.autoPreset", "default");
    const own = (vscode.workspace.getConfiguration("mentat").get("autoPresets", []) || [])
      .find((p) => p && typeof p === "object" && String(p.name || "") === name);
    return own || (name === "aggressive" ? "aggressive" : "default");
  }

  /** Auto presets for the popover on the Auto button. */
  _autoMenu() {
    const cur = this._context.workspaceState.get("mentat.autoPreset", "default");
    const own = (vscode.workspace.getConfiguration("mentat").get("autoPresets", []) || [])
      .filter((p) => p && typeof p === "object" && String(p.name || "").trim());
    const items = [
      { id: "default", label: "Default", detail: "Asks before risky commands" },
      { id: "aggressive", label: "Aggressive", hot: true, detail: "Runs project commands without asking" },
      ...own.map((p) => ({ id: String(p.name), label: String(p.name), own: true,
        // Tooltips stay short (six words at most): the preset's own words, cut to six, else what it builds on.
        detail: shortTip(p.about) || `Your preset, based on ${p.base === "aggressive" ? "Aggressive" : "Default"}` })),
    ];
    this._post({ type: "auto_menu", items, current: cur });
  }

  async _setAutoPreset(id) {
    if (id === "__edit") {
      vscode.commands.executeCommand("workbench.action.openSettingsJson", { revealSetting: { key: "mentat.autoPresets", edit: true } });
      return;
    }
    await this._context.workspaceState.update("mentat.autoPreset", String(id || "default"));
    await this._context.workspaceState.update("mentat.mode", "auto");
    this._liveMode = { mode: "auto" };
    this._send({ type: "set_mode", mode: "auto", preset: this._autoPreset() });
  }

  /** The set_mode message for the mode this window is in: the live pick, else the saved mode (null for edit). */
  _modeMsg() {
    const live = this._liveMode;
    if (live && live.mode === "shai-hulud") return { type: "set_mode", mode: live.mode, folders: live.folders };
    const m = live ? live.mode : this._context.workspaceState.get("mentat.mode", "edit");
    if (!m || (!live && m === "edit")) return null;
    return m === "auto" ? { type: "set_mode", mode: m, preset: this._autoPreset() } : { type: "set_mode", mode: m };
  }

  /** Why Shai-Hulud can't have this folder ('' when it can). Mirrors access.py worm_folder_refusal. */
  _wormRefusal(r) {
    const home = fs.realpathSync(os.homedir());
    if (r === home || home.startsWith(r + path.sep)) return "your home folder or contains it";
    if (r === path.parse(r).root || WORM_SYSTEM_DIRS.has(r)) return "a whole system folder";
    return "";
  }

  /** Folder suggestions for the Shai-Hulud popover: the project (ticked when it is a git repo, so changes can be
   * undone), Downloads and temp folders, ~/.cache unticked, and what was picked before. Never home or system folders. */
  _wormMenu() {
    const home = fs.realpathSync(os.homedir());
    const root = this._workspaceRoot();
    const saved = this._context.workspaceState.get("mentat.wormFolders", null);
    const cands = [];
    // kind picks the row's icon in the panel; why is its tooltip.
    const add = (p, kind, why, on) => {
      let r;
      try { r = fs.realpathSync(p); if (!fs.statSync(r).isDirectory()) return; } catch { return; }
      if (this._wormRefusal(r) || cands.some((c) => c.path === r)) return;
      cands.push({ path: r, kind, why, on: saved ? saved.includes(r) : on });
    };
    const isGit = fs.existsSync(path.join(root, ".git"));
    add(root, isGit ? "git" : "folder", isGit ? "This project (git, undoable)" : "This project (no git, no undo)", isGit);
    add(path.join(home, "Downloads"), "download", "Downloads", true);
    add(os.tmpdir(), "temp", "Temp", true);
    add("/tmp", "temp", "Temp", true);
    add("/var/tmp", "temp", "Temp", true);
    add(path.join(home, ".cache"), "cache", "App caches, shared with other apps", false);
    (saved || []).forEach((p) => add(p, "folder", "Added before", true));
    this._post({ type: "worm_menu", items: cands, home });
  }

  async _wormAddFolder() {
    const uris = await vscode.window.showOpenDialog({ canSelectFolders: true, canSelectFiles: false, canSelectMany: true,
      openLabel: "Let Shai-Hulud act here" });
    const items = [], refused = [];
    for (const u of uris || []) {
      let r;
      try { r = fs.realpathSync(u.fsPath); } catch { continue; }
      const why = this._wormRefusal(r);
      if (why) refused.push(`${r}: ${why}`); else items.push({ path: r, kind: "folder", why: "Added", on: true });
    }
    this._post({ type: "worm_added", items, refused });
  }

  _workspaceRoot() {
    const folders = vscode.workspace.workspaceFolders;
    return folders && folders.length > 0 ? folders[0].uri.fsPath : os.homedir();
  }

  /* Context page (src/mentat/context.py): the agent owns the store; here only VS Code things happen
     (picking a file to pin, opening an item). Paths come from the agent's last reply, never from the webview. */
  async _contextMsg(msg) {
    const op = String(msg.op || "");
    const fwd = (m) => { this._ensureProcess(); this._send({ type: "context", ...m }); };
    if (op === "get") return fwd({ op });
    if (op === "note") return fwd({ op, text: String(msg.text || "").slice(0, 300) });
    if (op === "unpin" || op === "unnote") return fwd({ op, index: Number(msg.index) | 0 });
    if (op === "unsave") return fwd({ op, name: String(msg.name || "").slice(0, 200) });
    if (op === "pin" && msg.path) {  // the agent checks the path is inside the project folder
      const m = { op, path: String(msg.path).slice(0, 1000) };
      if (Number.isInteger(msg.start) && msg.start > 0) { m.start = msg.start; m.end = Number.isInteger(msg.end) ? msg.end : msg.start; }
      return fwd(m);
    }
    if (op === "pin_pick") {
      const ed = vscode.window.activeTextEditor, root = this._workspaceRoot();
      const items = [];
      if (ed && ed.document.uri.scheme === "file") {
        const rel = path.relative(root, ed.document.uri.fsPath);
        if (rel && !rel.startsWith("..") && !path.isAbsolute(rel)) {
          items.push({ label: "$(file) " + rel, description: "Active file", pin: { path: rel } });
          const sel = ed.selection;
          if (sel && !sel.isEmpty) {
            const a = sel.start.line + 1, b = sel.end.line + (sel.end.character === 0 && sel.end.line > sel.start.line ? 0 : 1);
            items.push({ label: "$(list-selection) " + rel + " " + a + "–" + b, description: "Selected lines", pin: { path: rel, start: a, end: b } });
          }
        }
      }
      items.push({ label: "$(folder-opened) Choose file or folder…", pick: true });
      const it = await vscode.window.showQuickPick(items, { placeHolder: "Pin for mentat" });
      if (!it) return;
      if (it.pin) return fwd({ op: "pin", ...it.pin });
      const uris = await vscode.window.showOpenDialog({ canSelectFiles: true, canSelectFolders: true, canSelectMany: false,
        defaultUri: vscode.Uri.file(root), openLabel: "Pin" });
      if (uris && uris[0]) fwd({ op: "pin", path: uris[0].fsPath });
      return;
    }
    if (op !== "open" || !this._ctx) return;
    const c = this._ctx;
    let file = "", line = 0;
    if (msg.what === "rules") {
      const r = (c.rules || [])[Number(msg.index) | 0];
      if (r && !r.path) { this._send({ type: "open_rules" }); return; }
      file = r ? r.path : "";
    } else if (msg.what === "pin") {
      const p = (c.pins || [])[Number(msg.index) | 0];
      if (p) { file = path.join(c.root, p.path); line = p.start || 0; }
    } else if (msg.what === "saved") {
      const it = (c.saved || []).find((x) => x.name === String(msg.name || ""));
      if (it) file = path.join(c.dir, "saved", path.basename(it.name));
    }
    if (!file || !fs.existsSync(file)) return;
    const uri = vscode.Uri.file(file);
    const folder = path.relative(this._workspaceRoot(), file).split(path.sep).join("/");
    if (this._fullScreen && fs.statSync(file).isDirectory() && files.inside(this._workspaceRoot(), folder)) {
      this._post({ type: "files", root: "", changed: [], dirs: {}, reveal: folder });
      return;
    }
    if (fs.statSync(file).isDirectory()) { vscode.commands.executeCommand("revealInExplorer", uri); return; }
    if (/\.(png|jpe?g|gif|webp)$/i.test(file)) { vscode.commands.executeCommand("vscode.open", uri); return; }
    if (this._readInside(file, line)) return;
    const doc = await vscode.workspace.openTextDocument(uri).then((d) => d, () => null);
    if (!doc) return;
    const opts = { preview: true };
    if (line) { const pos = new vscode.Position(line - 1, 0); opts.selection = new vscode.Range(pos, pos); }
    vscode.window.showTextDocument(doc, opts);
  }

  _ensureProcess() {
    if (this._proc && !this._proc.killed) return;
    const cfg = vscode.workspace.getConfiguration("mentat");
    const cmd = resolveMentatCommand(cfg.get("command", "mentat"));
    const model = (this._model || cfg.get("model", "") || "").trim();
    const autoEdit = Boolean(cfg.get("autoEdit", false));
    const useOrchestrator = Boolean(cfg.get("orchestrator", true));
    const extraAllow = parseAllowCommands(cfg.get("allowCommands", []));
    this._restartPending = false;
    const root = this._workspaceRoot();

    const args = ["--json", "--dir", root];
    if (model) args.push("--model", model);
    if (autoEdit) args.push("--auto-edit");
    if (useOrchestrator) args.push("--orchestrator");
    if (!cfg.get("attribution", true)) args.push("--no-attribution");
    if (!cfg.get("autoChecks", true)) args.push("--no-checks");
    if (useOrchestrator && cfg.get("workerWorktrees", true)) args.push("--worktrees");
    if (this._incognito) args.push("--incognito");
    const keepDays = historyKeepDays(cfg.get("historyKeep", "forever"));
    if (keepDays > 0) args.push("--history-days", String(keepDays));
    const reviewer = String(cfg.get("reviewer", "auto") || "auto").trim();
    if (reviewer !== "auto") args.push("--reviewer", reviewer);
    if (extraAllow.length > 0) {
      // Added to the defaults (--allow would replace them, and then git status, ls... all ask again)
      args.push("--allow-add", extraAllow.join(","));
    }

    const env = { ...process.env, MENTAT_EXT_VERSION: this._extVersion() };
    const localBinDir = path.join(os.homedir(), ".local", "bin");
    if (env.PATH && !env.PATH.includes(localBinDir)) {
      env.PATH = `${localBinDir}${path.delimiter}${env.PATH}`;
    }

    this._buf = "";
    const dev = devAgent();
    if (dev) env.PYTHONPATH = dev.src + (env.PYTHONPATH ? path.delimiter + env.PYTHONPATH : "");
    const proc = dev
      ? cp.spawn(dev.python, ["-m", "mentat", ...args], { cwd: root, env, stdio: ["pipe", "pipe", "pipe"] })
      : cp.spawn(cmd, args, { cwd: root, env, stdio: ["pipe", "pipe", "pipe"] });
    this._proc = proc;

    proc.stdout.on("data", (chunk) => {
      this._buf += chunk.toString("utf8");
      let idx;
      while ((idx = this._buf.indexOf("\n")) !== -1) {
        const line = this._buf.slice(0, idx).trim();
        this._buf = this._buf.slice(idx + 1);
        if (!line) continue;
        try {
          this._onAgentEvent(JSON.parse(line));
        } catch {
          this._post({ type: "info", text: line });
        }
      }
    });

    proc.stderr.on("data", (chunk) => {
      const text = chunk.toString("utf8").trim();
      if (text) this._post({ type: "error", text });
    });

    proc.on("error", (err) => {
      this._post({
        type: "error",
        text: `Could not start '${cmd}': ${err.message}. Run 'uv tool install --force git+https://github.com/mentat-hq/mentat' in WSL/Linux.`,
      });
      if (this._proc === proc) this._proc = null;
    });

    proc.on("exit", (code, signal) => {
      // A restart spawns the new agent before the old one exits: only clear our own handle.
      const ours = this._proc === proc;
      if (ours) this._proc = null;
      if (ours && this._taskRunning) {
        // Died mid-task (crash, OOM, killed): never leave the panel spinning. Say so, then start a fresh
        // agent, which restores the chat and notes where the task stopped (edits stay on disk).
        this._taskRunning = false;
        this._post({ type: "cancelled", text: `mentat's agent stopped unexpectedly (${signal || "exit code " + code}) `
          + "in the middle of the task. Edits it already made are kept. Restarting it now; say \"continue\" to pick up where it stopped." });
        setTimeout(() => this._ensureProcess(), 800);
        return;
      }
      if (code && code !== 0) {
        this._post({ type: "info", text: `agent exited (code ${code})` });
      }
    });
  }

  _stopProcess() {
    this._taskRunning = false;
    if (this._proc && !this._proc.killed) {
      this._proc.kill("SIGTERM");
    }
    this._proc = null;
  }

  _send(obj) {
    this._ensureProcess();
    if (this._proc && this._proc.stdin && !this._proc.killed) {
      this._proc.stdin.write(JSON.stringify(obj) + "\n");
    }
  }

  _post(obj) {
    if (this._view) this._view.webview.postMessage(obj);
  }

  async _openDiff(reqId, relPath, oldText, newText) {
    const root = this._workspaceRoot();
    const absPath = path.join(root, relPath);
    const oldUri = fs.existsSync(absPath)
      ? vscode.Uri.file(absPath)
      : vscode.Uri.parse(`${DIFF_SCHEME}:/${reqId}/old/${encodeURIComponent(relPath)}`);
    if (!fs.existsSync(absPath)) {
      this._diffProvider.set(oldUri, oldText || "");
    }
    const newUri = vscode.Uri.parse(`${DIFF_SCHEME}:/${reqId}/new/${encodeURIComponent(relPath)}`);
    this._diffProvider.set(newUri, newText || "");
    this._pendingDiffs.set(reqId, { oldUri, newUri, relPath });
    // Any editor that opens ends full screen, and the card in the chat shows the change already.
    if (!this._fullScreen) await vscode.commands.executeCommand("vscode.diff", oldUri, newUri, `Mentat proposed: ${relPath}`);
  }

  async _closeDiffTab(modifiedUri) {
    if (!vscode.window.tabGroups) return;
    const target = modifiedUri.toString();
    for (const group of vscode.window.tabGroups.all) {
      for (const tab of group.tabs) {
        if (tab.input && tab.input.modified && tab.input.modified.toString() === target) {
          await vscode.window.tabGroups.close(tab, true);
        }
      }
    }
  }

  _attachActiveContext(selectionOnly) {
    const editor = vscode.window.activeTextEditor;
    if (!editor) {
      this._post({ type: "info", text: "No active editor open." });
      return;
    }
    const root = this._workspaceRoot();
    const rel = path.relative(root, editor.document.uri.fsPath) || editor.document.uri.fsPath;
    if (selectionOnly && !editor.selection.isEmpty) {
      const s = editor.selection.start.line + 1;
      const e = editor.selection.end.line + 1;
      const code = editor.document.getText(editor.selection);
      this._post({ type: "insert_input", text: `In ${rel} (lines ${s}-${e}):\n\`\`\`\n${code}\n\`\`\`\n` });
    } else {
      this._post({ type: "insert_input", text: `In ${rel}: ` });
    }
  }

  askSelection() {
    vscode.commands.executeCommand("mentat.chatView.focus");
    this._attachActiveContext(true);
  }

  /** In full screen a file is read inside mentat, since any editor that opens ends it. False: show it in the editor. */
  _readInside(file, line, change) {
    this._fileAsk = null;  // an answer still on its way is for a file no longer wanted
    const diff = change && change.diff, gone = diff && !fs.existsSync(file);
    const text = !this._fullScreen || !this._view || !this._view.visible ? null : gone ? "" : files.readText(file);
    if (text === null) return false;
    const rel = path.relative(this._workspaceRoot(), file).split(path.sep).join("/");
    this._post({ type: "file", file: file.split(path.sep).join("/"), path: rel.startsWith("..") || path.isAbsolute(rel) ? file : rel, line: Number(line) || 0, text, diff });
    this._fileShown = { file, line, change };
    return true;
  }

  /** The files list in full screen: what it shows, and a file picked in it. */
  async _files(msg) {
    const project = this._workspaceRoot();
    if (msg.op === "list") {
      const ask = this._listAsk = {}, got = await files.list(project, msg.branch, msg.dirs || []);
      if (ask !== this._listAsk) return;  // a newer list is on its way
      this._filesRoot = got.root;
      this._post({ type: "files", ...got, root: got.root.split(path.sep).join("/") });
      return;
    }
    const again = msg.op === "again" && this._fileShown;
    if (again && !again.change) { this._readInside(again.file, again.line); return; }
    const root = again ? again.change.root : this._filesRoot, rel = again ? again.change.rel : String(msg.path);
    if (!root || !files.inside(root, rel) || (msg.op === "again" && !again)) return;
    const ask = this._fileAsk = {}, file = path.join(root, rel);
    const change = again || msg.op === "diff" ? { root, rel, diff: await files.diff(root, rel) } : undefined;
    if (msg.op !== "read" && ask !== this._fileAsk) return;  // another file was picked meanwhile
    if (!this._readInside(file, 0, change) && !again && fs.existsSync(file) && fs.statSync(file).isFile()) vscode.commands.executeCommand("vscode.open", vscode.Uri.file(file));
  }

  async _openFile(relPath, line, inEditor) {
    if (!relPath) return;
    const absPath = path.isAbsolute(relPath) ? relPath : path.join(this._workspaceRoot(), relPath);
    if (!fs.existsSync(absPath) || (!inEditor && this._readInside(absPath, line))) return;
    try {
      const doc = await vscode.workspace.openTextDocument(vscode.Uri.file(absPath));
      const ln = Math.max(0, (Number(line) || 1) - 1);
      const pos = new vscode.Position(ln, 0);
      await vscode.window.showTextDocument(doc, { selection: new vscode.Range(pos, pos), preview: true });
    } catch {}
  }

  async _pickImage() {
    const uris = await vscode.window.showOpenDialog({
      canSelectMany: true,
      filters: { Images: ["png", "jpg", "jpeg", "webp", "gif"] },
      openLabel: "Attach screenshot",
    });
    if (!uris || uris.length === 0) return;
    for (const uri of uris) {
      try {
        const b64 = fs.readFileSync(uri.fsPath).toString("base64");
        this._post({ type: "attach_image", b64, name: path.basename(uri.fsPath) });
      } catch (err) {
        this._post({ type: "error", text: `Could not read image: ${err.message}` });
      }
    }
  }

  async _pickFile() {
    const uris = await vscode.workspace.findFiles("**/*", "**/{.git,node_modules,.venv,__pycache__,dist,build}/**", 200);
    if (!uris || uris.length === 0) {
      this._post({ type: "info", text: "No files found in workspace." });
      return;
    }
    const root = this._workspaceRoot();
    const items = uris.map((u) => path.relative(root, u.fsPath) || u.fsPath).sort();
    const picked = await vscode.window.showQuickPick(items, { placeHolder: "Attach a file to your prompt" });
    if (picked) {
      this._post({ type: "insert_input", text: `In ${picked}: ` });
    }
  }

  _sendRepoHints() {
    const root = this._workspaceRoot();
    cp.execFile("git", ["status", "--porcelain"], { cwd: root, timeout: 1500 }, (err, stdout) => {
      const lines = err ? [] : stdout.split(/\r?\n/).filter((l) => l.trim());
      this._post({ type: "repo_hints", dirtyCount: lines.length });
    });
  }

  _extVersion() {
    return (this._context && this._context.extension && this._context.extension.packageJSON && this._context.extension.packageJSON.version) || "0.1.0";
  }

  async _showServerMenu() {
    const pick = await vscode.window.showQuickPick([
      { label: "$(history) History", description: "past chats", action: "history" },
      { label: "$(eye-closed) New ghost chat", description: "nothing saved", action: "incognito" },
      { label: "$(list-unordered) Starters...", description: "add, pin, hide", action: "starters" },
      { label: "$(discard) Rollback", description: "last turn", action: "rollback" },
      { label: "$(pulse) Stats for Nerds", description: "speed, VRAM", action: "stats" },
      { label: "$(output) Worker log", description: "last run", action: "worker_log" },
      { label: `$(server) ${engine.label()}...`, description: "GPU, models", action: "ollama" },
      { label: "$(gear) Settings...", description: "rules, permissions", action: "settings" },
      { label: "$(beaker) Try PR", description: CHANNEL ? CHANNEL.label : "dev profile", action: "try_pr" },
      { label: "$(cloud-download) Update mentat", description: CHANNEL ? "back to main" : `v${this._extVersion()}`, action: "update" },
    ], { placeHolder: `mentat v${this._extVersion()} · ${CHANNEL ? `dev · ${CHANNEL.label}` : devAgent() ? "dev (working tree)" : "local"}` });
    if (pick) await this._menuAction(pick.action);
  }

  _freeGpu() {
    engine.unload().then(
      (gone) => this._post({ type: "info", text: gone ? "The GPU is free. The model loads again with your next message." : "The GPU was already free." }),
      (err) => this._post({ type: "error", text: `Could not free the GPU: ${err.message}` }));
  }

  /** mentat.model changed: the setting wins over the name the running agent gave. An idle chat takes it at once, so
   *  the line under the box is right. A running turn keeps its model, and a ghost chat keeps it until it ends. */
  _modelChanged() {
    this._model = "";
    this._markRestart();
    if (!this._restartPending || this._taskRunning || this._incognito) return;
    this._stopProcess();
    this._ensureProcess();
  }

  /** A model of the person's own that isn't on this machine: `mentat use` downloads it, with a progress notification. */
  _downloadModel(target) {
    const cfg = vscode.workspace.getConfiguration("mentat");
    const cmd = resolveMentatCommand(cfg.get("command", "mentat"));
    const env = { ...process.env };
    const localBinDir = path.join(os.homedir(), ".local", "bin");
    if (env.PATH && !env.PATH.includes(localBinDir)) {
      env.PATH = `${localBinDir}${path.delimiter}${env.PATH}`;
    }
    vscode.window.withProgress(
      { location: vscode.ProgressLocation.Notification, title: `Downloading ${target}`, cancellable: true },
      (progress, token) => new Promise((resolve) => {
        const proc = cp.spawn(cmd, ["use", target], { env, stdio: ["ignore", "pipe", "pipe"] });
        let lastPct = 0;
        let tail = "";
        const onData = (buf) => {
          const s = buf.toString("utf8").replace(/\x1b\[[0-9;?]*[a-zA-Z]/g, "");
          tail = (tail + s).slice(-400);
          const matches = s.match(/(\d{1,3})%/g);
          if (matches) {
            const pct = Math.min(100, parseInt(matches[matches.length - 1], 10));
            const inc = pct > lastPct ? pct - lastPct : 0;
            progress.report({ increment: inc, message: `${pct}%` });
            lastPct = pct;
          } else if (/verifying|writing|success/i.test(s)) {
            progress.report({ message: "verifying..." });
          }
        };
        proc.stdout.on("data", onData);
        proc.stderr.on("data", onData);
        token.onCancellationRequested(() => { try { proc.kill(); } catch {} });
        proc.on("close", (code) => {
          resolve();
          if (token.isCancellationRequested) {
            vscode.window.setStatusBarMessage(`Cancelled download of ${target}.`, 4000);
            return;
          }
          if (code !== 0) {
            vscode.window.showErrorMessage(`Could not download ${target}: ${tail.trim().slice(-240)}`);
            return;
          }
          this._modelChanged();
          vscode.window.setStatusBarMessage(`$(check) Downloaded ${target}.`, 4000);
        });
      })
    );
  }

  /** Runs one mentat menu action; also used by the Settings page's Project and Ollama rows. */
  async _menuAction(action) {
    const pick = { action };
    if (pick.action === "ollama") {
      const o = await vscode.window.showQuickPick([
        { label: "$(clear-all) Free the GPU", description: "until your next message", action: "unload" },
        { label: "$(trash) Remove model...", description: "free disk", action: "remove_model" },
        { label: `$(play) Start ${engine.label()}`, action: "start" },
        { label: `$(debug-stop) Stop ${engine.label()}`, action: "stop" },
      ], { placeHolder: engine.label() });
      if (o) await this._menuAction(o.action);
      return;
    }
    if (pick.action === "allowed_commands") {
      this.openAllowedCommands();
    } else if (pick.action === "rules") {
      this.showRules();
      return;
    }
    if (pick.action === "agent_rules") {
      const r = await vscode.window.showQuickPick([
        { label: "$(edit) Edit rules", description: "opens your rules file; saving applies it", reset: false },
        { label: "$(discard) Reset to defaults", description: "replace your rules file with the built-in list", reset: true },
      ], { placeHolder: "Rules the agent follows in every chat" });
      if (r) this._send({ type: r.reset ? "reset_rules" : "open_rules" });
      return;
    }
    if (pick.action === "add_folder") {
      const uris = await vscode.window.showOpenDialog({ canSelectFolders: true, canSelectFiles: false, canSelectMany: false, openLabel: "Let mentat read this folder" });
      if (uris && uris[0]) this._send({ type: "add_read_folder", path: uris[0].fsPath });
      return;
    }
    if (pick.action === "trust_env") {
      const t = await vscode.window.showQuickPick([
        { label: "Mask values", description: "the model sees KEY=•••• (default)", on: false },
        { label: "Trust this project", description: "the model sees real .env and direnv values", on: true },
      ], { placeHolder: ".env and direnv values in this project" });
      if (t) this._send({ type: "trust_env", on: t.on });
      return;
    }
    if (pick.action === "starters") {
      this._awaitingStarterList = true;
      this._post({ type: "starters_menu_request" }); // the webview answers with its full list (defaults + files)
      return;
    }
    if (pick.action === "incognito") {
      this.newGhostChat();
      return;
    }
    if (pick.action === "history") {
      this._awaitingSessions = true;
      this._send({ type: "list_sessions" });
      return;
    }
    if (pick.action === "profile") {
      const prof = await vscode.window.showQuickPick([
        { label: "coder", description: "General software engineering (TS/React, Python, SQL)" },
        { label: "ux", description: "UI/UX reviewer (layout, contrast, responsiveness, CSS)" },
        { label: "stats", description: "Statistical & manufacturing engineering (SPC, Cpk, ANOVA, DOE, Gage R&R)" },
        { label: "sysops", description: "Linux server administration & read-only diagnostics" },
      ], { placeHolder: "Choose Mentat specialist profile" });
      if (prof) this._send({ type: "set_profile", profile: prof.label });
    } else if (pick.action === "compact") {
      this._send({ type: "compact" });
    } else if (pick.action === "init") {
      this._post({ type: "run_init" });
    } else if (pick.action === "rollback") {
      this._send({ type: "rollback" });
    } else if (pick.action === "stats") {
      this._send({ type: "stats" });
    } else if (pick.action === "worker_log") {
      this._send({ type: "open_worker_log" });
    } else if (pick.action === "remove_model") {
      let rows;
      try {
        rows = (await engine.list()).map((m) => ({ label: m.name, description: m.size }));
      } catch (err) {
        vscode.window.showErrorMessage(`Could not list ${engine.label()}'s models: ${err.message}`);
        return;
      }
      if (!rows.length) {
        vscode.window.showInformationMessage("No local models installed.");
        return;
      }
      const chosen = await vscode.window.showQuickPick(rows, { placeHolder: "Select a local model to delete (frees disk space)" });
      if (!chosen) return;
      const ok = await vscode.window.showWarningMessage(`Delete local model ${chosen.label}?`, { modal: true }, "Delete");
      if (ok !== "Delete") return;
      engine.remove(chosen.label).then(
        () => vscode.window.showInformationMessage(`Removed ${chosen.label}.`),
        (err) => vscode.window.showErrorMessage(`Could not remove ${chosen.label}: ${err.message}`));
    } else if (pick.action === "unload") {
      this._freeGpu();
    } else if (pick.action === "start" || pick.action === "stop") {
      engine.power(pick.action).then(
        (said) => vscode.window.setStatusBarMessage(said.trim(), 6000),
        (err) => vscode.window.showErrorMessage(`Could not ${pick.action} llama.cpp: ${err.message}`));
    } else if (pick.action === "settings") {
      vscode.commands.executeCommand("mentat.openSettings");
    } else if (pick.action === "update") {
      await this._runUpdate();
    } else if (pick.action === "try_pr") {
      await this._tryPr();
    }
  }

  /* Run the prod CLI's `mentat try ... --json` and resolve with its one JSON line. A title shows a
     notification while it runs; without one it runs quietly (the Settings page shows its own state). */
  _mentatTry(args, title, timeout = 600000) {
    const run = () => new Promise((resolve) => {
      const child = cp.execFile(prodMentat(), ["try", ...args, "--json"], { timeout, windowsHide: true }, (err, stdout, stderr) => {
        let res = null;
        try { res = JSON.parse(String(stdout || "").trim().split("\n").pop()); } catch (_) { res = null; }
        if (!res) {
          const detail = String(stderr || (err && err.message) || "no output").trim();
          res = { error: err && err.killed ? "GitHub took too long, try again" : /invalid choice/.test(detail) ? "update mentat first" : detail.slice(-300) };
        }
        resolve(res);
      });
      // Nothing reads stdin: an open pipe let a `gh` prompt wait forever ("Loading PRs" never ended)
      if (child.stdin) child.stdin.end();
    });
    return title ? vscode.window.withProgress({ location: vscode.ProgressLocation.Notification, title }, run) : run();
  }

  /* Try PR lives in Settings > Tools: the page lists open PRs with green CI (or Back to main) in place,
     no quick pick at the top of the window. The chat menu's Try PR opens that row with the list open. */
  _tryPr() {
    vscode.commands.executeCommand("mentat.openSettings", "action:try_pr");
  }

  /** Open PRs with green CI and what the dev profile runs now: {prs, current} or {error}, within 20 s.
      dev: this window is the "mentat dev" one. */
  async _tryPrList() {
    return { ...(await this._mentatTry(["--list"], undefined, 20000)), dev: Boolean(CHANNEL) };
  }

  /** Install a PR (or "main") into the "mentat dev" profile. From prod, a dev window opens; inside the
      dev window, it reloads. Resolves with the CLI's result ({current} or {error}). */
  async _tryPrInstall(ref) {
    const args = [ref];
    if (!CHANNEL) args.push("--open");  // the CLI picks a demo folder: the prod one would only focus this window
    const res = await this._mentatTry(args, `Installing ${ref === "main" ? "main" : "PR " + ref}...`);
    if (res.error) {
      vscode.window.showErrorMessage(`Try PR: ${res.error}`);
      return res;
    }
    if (CHANNEL) {
      vscode.commands.executeCommand("workbench.action.reloadWindow");
    } else {
      vscode.window.setStatusBarMessage(`$(beaker) mentat dev: ${res.current.label}`, 6000);
    }
    return res;
  }

  async _runUpdate() {
    if (CHANNEL) {
      const res = await this._mentatTry(["main"], "Back to main...");
      if (res.error) vscode.window.showErrorMessage(`Back to main: ${res.error}`);
      else vscode.commands.executeCommand("workbench.action.reloadWindow");
      return;
    }
    const cfg = vscode.workspace.getConfiguration("mentat");
    const cmd = resolveMentatCommand(cfg.get("command", "mentat"));
    const env = { ...process.env };
    const localBinDir = path.join(os.homedir(), ".local", "bin");
    if (env.PATH && !env.PATH.includes(localBinDir)) {
      env.PATH = `${localBinDir}${path.delimiter}${env.PATH}`;
    }
    await vscode.window.withProgress(
      { location: vscode.ProgressLocation.Notification, title: "Updating mentat..." },
      () => new Promise((resolve) => {
        // Models are left to the reloaded window (ensureDefaultModels shows their progress, no 180 s limit)
        cp.execFile(cmd, ["update"], { env: { ...env, MENTAT_MODEL_ENSURE: "off" }, timeout: 180000 }, async (err, stdout, stderr) => {
          resolve();
          if (err) {
            const detail = (stderr || stdout || err.message || "").trim().slice(-300);
            vscode.window.showErrorMessage(`mentat update failed: ${detail}`);
            return;
          }
          if (/already up to date/i.test(stdout || "")) {
            vscode.window.setStatusBarMessage("$(check) mentat is already up to date.", 4000);
            return;
          }
          vscode.window.showInformationMessage("mentat updated — reloading VS Code...");
          setTimeout(() => {
            vscode.commands.executeCommand("workbench.action.reloadWindow");
          }, 800);
        });
      })
    );
  }

  _replyDiagnostics(reqId, relPath) {
    const absPath = path.join(this._workspaceRoot(), relPath);
    const uri = vscode.Uri.file(absPath);
    // Give VS Code language servers (TS/Pyright/ESLint) a brief moment to refresh diagnostics
    setTimeout(() => {
      let errors = [];
      try {
        if (vscode.languages && vscode.languages.getDiagnostics) {
          const diags = vscode.languages.getDiagnostics(uri) || [];
          errors = diags
            .filter((d) => d.severity === 0)
            .slice(0, 10)
            .map((d) => `line ${d.range.start.line + 1}: ${d.message}`);
        }
      } catch {}
      this._send({ type: "diagnostics", id: reqId, errors });
    }, 450);
  }

  async _pickSession(sessions) {
    if (!sessions.length) {
      vscode.window.showInformationMessage("No previous chat sessions for this workspace yet.");
      return;
    }
    const toItem = (s) => {
      const when = s.ts ? new Date(s.ts * 1000).toLocaleString() : "";
      const turns = `${s.turns || 1} turn${s.turns === 1 ? "" : "s"}`;
      return { label: s.title || "Untitled chat", description: `${turns}${when ? " · " + when : ""}`, id: s.id, buttons: [delBtn] };
    };
    const delBtn = { iconPath: new vscode.ThemeIcon("trash"), tooltip: "Delete chat" };
    const selectBtn = { iconPath: new vscode.ThemeIcon("checklist"), tooltip: "Select chats" };
    const clearBtn = { iconPath: new vscode.ThemeIcon("clear-all"), tooltip: "Clear all" };
    const qp = vscode.window.createQuickPick();
    qp.title = "Chat history";
    qp.placeholder = "Resume a chat · trash icon deletes";
    qp.items = sessions.map(toItem);
    qp.buttons = [selectBtn, clearBtn];
    let selecting = false;
    const drop = (ids) => {
      if (!ids.length) return;
      this._send({ type: "delete_sessions", ids });
      qp.items = qp.items.filter((it) => !ids.includes(it.id));
      vscode.window.setStatusBarMessage(`$(trash) Deleted ${ids.length} chat${ids.length === 1 ? "" : "s"}`, 3000);
      if (!qp.items.length) qp.hide();
    };
    qp.onDidTriggerItemButton((e) => drop([e.item.id]));
    qp.onDidTriggerButton(async (b) => {
      if (b === selectBtn) {
        // Multi-select: tick chats, Enter deletes them.
        selecting = !selecting;
        qp.canSelectMany = selecting;
        qp.placeholder = selecting ? "Tick chats, Enter deletes" : "Resume a chat · trash icon deletes";
        qp.items = qp.items.map((it) => ({ ...it }));
      } else if (b === clearBtn) {
        const n = qp.items.length;
        qp.hide();
        const ok = await vscode.window.showWarningMessage(`Delete all ${n} past chat${n === 1 ? "" : "s"}?`, { modal: true }, "Delete");
        if (ok === "Delete") {
          this._send({ type: "clear_history" });
          vscode.window.setStatusBarMessage("$(trash) Chat history cleared", 3000);
        }
      }
    });
    qp.onDidAccept(() => {
      if (selecting) {
        drop(qp.selectedItems.map((it) => it.id));
        qp.selectedItems = [];
        return;
      }
      const chosen = qp.selectedItems[0] || qp.activeItems[0];
      qp.hide();
      if (chosen) { this._post({ type: "close_settings" }); this._send({ type: "load_session", id: chosen.id }); }
    });
    qp.onDidHide(() => qp.dispose());
    qp.show();
  }

  _onAgentEvent(ev) {
    if (ev.type === "host_terminal") { this._openHostTerminal(ev); return; }
    if (ev.type === "ssh_job_end" && !(this._view && this._view.visible)) {
      const ok = ev.state === "done" && ev.exit === 0;
      const what = String(ev.what || "").slice(0, 60);
      const msg = `mentat: job on ${ev.host} ${ok ? "finished" : ev.state === "done" ? "failed (exit " + ev.exit + ")" : "stopped"}: ${what}`;
      (ok ? vscode.window.showInformationMessage(msg) : vscode.window.showWarningMessage(msg));
    }
    if (ev.type === "done" || ev.type === "cancelled" || ev.type === "error") this._taskRunning = false;
    if (ev.type === "cancelled") {
      for (const [id, d] of this._pendingDiffs) {
        this._closeDiffTab(d.newUri).catch(() => {});
        this._diffProvider.delete(d.newUri);
        this._pendingDiffs.delete(id);
      }
    }
    if ((ev.type === "cancelled" || ev.type === "done" || ev.type === "error") && this._stopTimer) {
      clearTimeout(this._stopTimer);
      this._stopTimer = null;
    }
    if (ev.type === "open_path" && ev.path) {
      if (this._readInside(ev.path)) return;
      vscode.workspace.openTextDocument(ev.path).then((doc) => vscode.window.showTextDocument(doc, { preview: true }), () => {});
      return;
    }
    if (ev.type === "rules_file" && ev.path) {
      this._rulesPath = ev.path;
      vscode.workspace.openTextDocument(ev.path).then((doc) => vscode.window.showTextDocument(doc), () => {});
      if (ev.reset) vscode.window.showInformationMessage("mentat rules reset to the built-in list.");
      return;
    }
    if (ev.type === "context" && ev.context) this._ctx = ev.context;
    if (ev.type === "rules" && this._awaitingRules) {
      this._awaitingRules = false;
      this._pickRules(ev.rules || []);
      return;
    }
    if (ev.type === "ready" && ev.model) {
      this._model = ev.model;
      this._settings.setAgentVersion(ev.version);
      // A new agent starts in its default mode: give it this window's mode. quiet: no second "loose in" chat line.
      const mm = this._modeMsg();
      if (mm) {
        this._send({ ...mm, quiet: true });
        ev = { ...ev, mode: mm.mode, plan: mm.mode === "ask" };
      }
      this._lastReady = ev;
    }
    if (ev.type === "mode" && ev.mode && this._lastReady) {
      this._lastReady = { ...this._lastReady, mode: ev.mode, plan: Boolean(ev.plan) };  // a reloaded panel shows it
    }
    if (ev.type === "restored") {
      this._lastRestored = ev;
    }
    if (ev.type === "cleared") {
      this._lastRestored = null;
    }
    if (ev.type === "rewound") {
      // A reloaded panel shows the chat as rewound, not the turns that were dropped.
      this._lastRestored = Array.isArray(ev.messages) && ev.messages.length ? { type: "restored", messages: ev.messages } : null;
    }
    if (ev.type === "incognito") {
      this._incognito = Boolean(ev.on);
      if (this._lastReady) this._lastReady = { ...this._lastReady, incognito: this._incognito };
      if (!this._incognito && this._restartPending) this._stopProcess(); // apply settings held back
    }
    if (ev.type === "check_diagnostics") {
      this._replyDiagnostics(ev.id, ev.path);
      return;
    }
    if (ev.type === "open_preview" && ev.url) {
      vscode.commands.executeCommand("simpleBrowser.show", ev.url);
      return;
    }
    if (ev.type === "sessions") {
      if (this._awaitingSessions) {
        this._awaitingSessions = false;
        this._pickSession(ev.sessions || []);
        return;
      }
      // Otherwise the webview asked (is there a past chat?); fall through to post it.
    }
    if (ev.type === "stats" && ev.stats && !ev._augmented) {
      const base = ev;
      engine.loaded().then((loaded) => {
        this._onAgentEvent({ ...base, _augmented: true,
          stats: { ...base.stats, ext_version: this._extVersion(), vram: readVram(), loaded } });
      });
      return;
    }
    const log = this._incognito ? null : this._outChannel;  // VS Code keeps the channel as a file: nothing of a ghost chat
    if (ev.type === "tool_start" && log) {
      log.appendLine(`\n$ ${ev.detail || ev.name || ""}`);
    } else if (ev.type === "tool_output" && log) {
      const clean = String(ev.text || "").replace(/\x1b\[[0-9;?]*[A-Za-z]/g, "").replace(/\r/g, "");
      if (clean) log.append(clean.endsWith("\n") ? clean : clean + "\n");
    }
    if (ev.type === "approve_edit") {
      this._openDiff(ev.id, ev.path, ev.old, ev.new).catch(() => {});
    }
    if (this._view && !this._view.visible) {
      if (ev.type === "done") {
        this._view.badge = { value: 1, tooltip: "Mentat finished" };
      } else if (ev.type === "approve_edit" || ev.type === "approve_command" || ev.type === "approve_access" || ev.type === "ask") {
        this._view.badge = { value: 1, tooltip: "Mentat is waiting for your input" };
      }
    }
    this._post(ev);
  }

  _onWebviewMessage(msg) {
    if (msg.type === "webview_ready") {
      if (this._lastReady) this._post(this._lastReady);
      if (this._lastRestored) this._post(this._lastRestored);
      this._sendRepoHints();
      this._postStarters();
      this._webviewReady = true;
      this._showSettings();
      return;
    }
    if (msg.type === "open_worker") {
      this._openWorker(msg.job);
      return;
    }
    if (msg.type === "worker_steer") {
      // A reply typed in the worker transcript inside the panel: goes to the running worker at its next step.
      const text = String(msg.text || "").trim();
      if (!text || !this._taskRunning) return;
      this._send({ type: "steer", id: "w" + Date.now(), text, via: "worker" });
      this._post({ type: "worker_reply", job: msg.job, text });
      return;
    }
    if (msg.type === "worker_event") {
      this._relayWorker(msg);
      return;
    }
    if (msg.type === "get_allow") {
      this._postAllowList();
      return;
    }
    if (msg.type === "set_allow" && Array.isArray(msg.items)) {
      this._saveAllowList(msg.items);
      return;
    }
    if (msg.type === "settings") {
      this._settings.onMessage(msg.msg || {});
      return;
    }
    if (msg.type === "task") {
      // pick up changed settings between turns; an incognito chat lives only in the running agent,
      // so its restart waits until the chat leaves incognito.
      if (this._restartPending && !this._incognito) this._stopProcess();
      const payload = { type: "task", text: starterContext(msg.ctx, msg.text) };
      if (Array.isArray(msg.images) && msg.images.length > 0) payload.images = msg.images;
      if (typeof msg.mid === "string" && /^[a-z0-9]{1,64}$/i.test(msg.mid)) payload.mid = msg.mid;
      this._taskRunning = true;
      this._send(payload);
    } else if (msg.type === "approval") {
      const diff = this._pendingDiffs.get(msg.id);
      if (diff) {
        this._closeDiffTab(diff.newUri).catch(() => {});
        this._diffProvider.delete(diff.newUri);
        this._pendingDiffs.delete(msg.id);
      }
      const reply = { type: "approval", id: msg.id, approved: Boolean(msg.approved) };
      if (typeof msg.choice === "string") reply.choice = msg.choice;
      if (typeof msg.secret === "string" && msg.secret.length <= 1024) reply.secret = msg.secret;  // ssh/sudo password card: straight to the agent, never logged
      if (msg.remember === "chat" || msg.remember === "project") reply.remember = msg.remember;
      this._send(reply);
    } else if (msg.type === "attach_context") {
      this._attachActiveContext(Boolean(msg.selectionOnly));
    } else if (msg.type === "pick_file") {
      this._pickFile();
    } else if (msg.type === "pick_image") {
      this._pickImage();
    } else if (msg.type === "attach_diff") {
      cp.execFile("git", ["diff", "--stat"], { cwd: this._workspaceRoot(), timeout: 5000 }, (err, stat) => {
        if (err || !stat.trim()) {
          this._post({ type: "info", text: "No uncommitted git diff found." });
          return;
        }
        cp.execFile("git", ["diff"], { cwd: this._workspaceRoot(), timeout: 5000, maxBuffer: 256 * 1024 }, (_e, diff) => {
          const snippet = (diff || stat).trim().slice(0, 6000);
          this._post({ type: "insert_input", text: "Review my current git diff:\n```diff\n" + snippet + "\n```\n" });
        });
      });
    } else if (msg.type === "open_output") {
      if (this._outChannel) this._outChannel.show(true);
    } else if (msg.type === "open_file") {
      this._openFile(msg.path, msg.line, msg.editor);
    } else if (msg.type === "run_in_terminal" && msg.command) {
      const term = vscode.window.terminals.find((t) => t.name === "mentat") || vscode.window.createTerminal("mentat");
      term.show();
      term.sendText(String(msg.command));
    } else if (msg.type === "server_menu") {
      this._showServerMenu();
    } else if (msg.type === "answer") {
      this._send({ type: "answer", id: msg.id, text: String(msg.text || "") });
    } else if (msg.type === "set_plan") {
      this._send({ type: "set_plan", plan: Boolean(msg.plan) });
    } else if (msg.type === "set_mode") {
      const m = String(msg.mode || "edit");
      if (m === "shai-hulud") {
        // Never saved as the workspace mode: a reload or restart comes back in the last safe mode.
        const folders = (Array.isArray(msg.folders) ? msg.folders : []).map(String).filter((f) => {
          try { return !this._wormRefusal(fs.realpathSync(f)); } catch { return false; }
        });
        if (!folders.length) { this._wormMenu(); return; }
        this._context.workspaceState.update("mentat.wormFolders", folders);
        this._liveMode = { mode: m, folders };
        this._send({ type: "set_mode", mode: m, folders });
        return;
      }
      this._context.workspaceState.update("mentat.mode", m);
      this._liveMode = { mode: m };
      this._send(this._modeMsg());
    } else if (msg.type === "auto_menu") {
      this._autoMenu();
    } else if (msg.type === "set_auto_preset") {
      this._setAutoPreset(msg.id);
    } else if (msg.type === "worm_menu") {
      this._wormMenu();
    } else if (msg.type === "worm_add_folder") {
      this._wormAddFolder();
    } else if (msg.type === "gpu_queue") {
      this._gpuQueue();
    } else if (msg.type === "context") {
      this._contextMsg(msg);
    } else if (process.env.MENTAT_HOSTS === "off" && /^host(s|_rule|_disconnect|_terminal|_stop)$/.test(msg.type)) {
      // the real VS Code check: its recipes play the hosts list, so the runner's own ~/.ssh/config never shows
    } else if (msg.type === "hosts") {
      this._ensureProcess();
      this._send({ type: "hosts" });
    } else if ((msg.type === "host_rule" || msg.type === "host_disconnect" || msg.type === "host_terminal") && /^[\w.@:-]{1,128}$/.test(String(msg.alias || ""))) {
      const m = { type: msg.type, alias: String(msg.alias) };
      if (msg.type === "host_rule") m.mode = ["normal", "read-only", "ask"].includes(msg.mode) ? msg.mode : "normal";
      this._send(m);
    } else if (msg.type === "host_stop" && /^[0-9a-z]{6,16}$/.test(String(msg.id || ""))) {
      this._send({ type: "host_stop", id: String(msg.id) });
    } else if (msg.type === "undo") {
      this._send({ type: "undo" });
    } else if (msg.type === "edit_message" && String(msg.text || "").trim()) {
      // Edit a sent message: the agent stops the work, rewinds the chat and the files, then the panel resends.
      const m = { type: "edit_message", text: String(msg.text), code: ["ask", "rollback", "keep"].includes(msg.code) ? msg.code : "ask" };
      if (typeof msg.mid === "string" && /^[a-z0-9]{1,64}$/i.test(msg.mid)) m.mid = msg.mid;
      if (Number.isInteger(msg.index) && msg.index >= 0) m.index = msg.index;
      this._send(m);
    } else if (msg.type === "restore_checkpoint" && /^[0-9a-f]{7,64}$/.test(String(msg.sha || ""))) {
      this._send({ type: "restore_checkpoint", sha: String(msg.sha) });
    } else if (msg.type === "update") {
      this._runUpdate();
    } else if (msg.type === "clear" || msg.type === "compact" || msg.type === "rollback" || msg.type === "stats" || msg.type === "list_sessions") {
      this._send({ type: msg.type });
    } else if (msg.type === "load_session" && msg.id) {
      this._send({ type: "load_session", id: String(msg.id) });
    } else if (msg.type === "starters_menu" && Array.isArray(msg.items) && this._awaitingStarterList) {
      this._awaitingStarterList = false;
      this._starterMenu(msg.items);
    } else if (msg.type === "get_starters") {
      this._postStarters();
    } else if (msg.type === "hide_starter" && msg.id) {
      const hidden = this._context.globalState.get("mentat.hiddenStarters", []);
      if (!hidden.includes(String(msg.id))) hidden.push(String(msg.id));
      Promise.resolve(this._context.globalState.update("mentat.hiddenStarters", hidden)).then(() => this._postStarters());
      vscode.window.setStatusBarMessage("Starter hidden · mentat menu › Starters", 4000);
    } else if (msg.type === "set_incognito") {
      this.setIncognito(Boolean(msg.on));
    } else if (msg.type === "delete_sessions" && Array.isArray(msg.ids)) {
      this._send({ type: "delete_sessions", ids: msg.ids.map(String) });
    } else if (msg.type === "left_side") {
      this._context.globalState.update("mentat.leftHidden", Boolean(msg.hidden));
    } else if (msg.type === "full_screen") {
      this._fullScreen = Boolean(msg.on);
    } else if (msg.type === "panel_focus") {
      vscode.commands.executeCommand("setContext", "mentat.chatFocused", Boolean(msg.on));
    } else if (msg.type === "files") {
      this._files(msg).catch((err) => this._post({ type: "info", text: `Could not read the files: ${err.message}` }));
    } else if (msg.type === "show_history") {
      this.showHistory();
    } else if (msg.type === "stop") {
      // Ask the agent to cancel the run (keeps the chat and the process). Kill only if it doesn't answer.
      if (!this._proc) { this._post({ type: "cancelled", idle: true }); return; }
      this._send({ type: "cancel" });
      clearTimeout(this._stopTimer);
      this._stopTimer = setTimeout(() => {
        this._stopTimer = null;
        this._stopProcess();
        this._post({ type: "cancelled", text: "Stopped (the agent didn't respond, so it was restarted)." });
        this._ensureProcess();
      }, 5000);
    } else if (msg.type === "retry") {
      this._send({ type: "retry" });
    } else if ((msg.type === "steer" || msg.type === "unsteer") && msg.id !== undefined) {
      const out = { type: msg.type, id: msg.id };
      if (msg.type === "steer") {
        out.text = String(msg.text || "");
        if (Array.isArray(msg.images) && msg.images.length) out.images = msg.images;
      }
      this._send(out);
    } else if (msg.type === "show_rules") {
      this.showRules();
    } else if (msg.type === "show_diff") {
      const diff = this._pendingDiffs.get(msg.id);
      if (diff) {
        vscode.commands.executeCommand("vscode.diff", diff.oldUri, diff.newUri, `Mentat proposed: ${diff.relPath}`);
      }
    }
  }

  async openAllowedCommands() {
    if (!this._view) await vscode.commands.executeCommand("mentat.chatView.focus");
    else this._view.show(true);
    this._post({ type: "open_allow" });
    this._postAllowList();
  }

  _postAllowList() {
    const items = parseAllowCommands(vscode.workspace.getConfiguration("mentat").get("allowCommands", []));
    this._post({ type: "allow_list", items, pending: Boolean(this._restartPending) });
  }

  async _saveAllowList(list) {
    const items = parseAllowCommands(list);
    const cfg = vscode.workspace.getConfiguration("mentat");
    const before = parseAllowCommands(cfg.get("allowCommands", [])).join("\n");
    try {
      await cfg.update("allowCommands", items, vscode.ConfigurationTarget.Global);
    } catch (err) {
      vscode.window.showErrorMessage(`Could not save allowed commands: ${err.message}`);
    }
    // The agent reads the list at startup, so restart it before the next message (never mid-turn).
    if (items.join("\n") !== before) this._markRestart();
    this._postAllowList();
  }

  _markRestart() {
    if (this._proc) this._restartPending = true;
  }

  _getHtml(webview) {
    const nonce = crypto.randomBytes(16).toString("hex");
    const rawRail = normalizeRailStyle(vscode.workspace.getConfiguration("mentat").get("railStyle"));
    const railCls = (rawRail === "sandworm" ? "rail-worm rail-head" : rawRail === "dots" ? "rail-dots" : "rail-line")
      + (this._context.globalState.get("mentat.leftHidden", false) ? " fs-noleft" : "");
    const media = (f) => webview.asWebviewUri(vscode.Uri.joinPath(this._context.extensionUri, "media", f)).toString();
    const csp = `default-src 'none'; img-src data:; style-src ${webview.cspSource} 'unsafe-inline'; script-src 'nonce-${nonce}';`;
    return buildPanelHtml({
      nonce,
      railCls,
      csp,
      paletteCssUri: media("palette.css"),
      railCssUri: media("rail.css"),
      cssUri: media("panel.css"),
      settingsCssUri: media("settings.css"),
      railJsUri: media("rail.js"),
      mdJsUri: media("markdown.js"),
      workerCssUri: media("worker.css"),
      viewsJsUri: media("views.js"),
    });
  }

  // ---- Worker transcript beside the chat (split view). The chat panel owns the worker's events; this host
  // only opens the editor-area page, relays events to it, and turns replies typed there into steer messages.
  _openWorker(job) {
    if (!job || !job.meta) return;
    this._workerJob = { meta: job.meta, events: Array.isArray(job.events) ? job.events.slice() : [] };
    if (!this._workerPanel) {
      const panel = vscode.window.createWebviewPanel("mentat.worker", job.meta.title || "worker",
        { viewColumn: vscode.ViewColumn.Beside, preserveFocus: true },
        { enableScripts: true, retainContextWhenHidden: true,
          localResourceRoots: [vscode.Uri.joinPath(this._context.extensionUri, "media")] });
      panel.iconPath = vscode.Uri.joinPath(this._context.extensionUri, "media", "icon.svg");
      const nonce = crypto.randomBytes(16).toString("hex");
      const media = (f) => panel.webview.asWebviewUri(vscode.Uri.joinPath(this._context.extensionUri, "media", f)).toString();
      panel.webview.html = buildWorkerHtml({
        nonce,
        csp: `default-src 'none'; img-src data:; style-src ${panel.webview.cspSource} 'unsafe-inline'; script-src 'nonce-${nonce}';`,
        railCls: normalizeRailStyle(vscode.workspace.getConfiguration("mentat").get("railStyle")) === "dots" ? "rail-dots" : "rail-line",
        paletteCssUri: media("palette.css"),
        railCssUri: media("rail.css"),
        railJsUri: media("rail.js"),
        cssUri: media("panel.css"),
        workerCssUri: media("worker.css"),
        mdJsUri: media("markdown.js"),
        workerViewsJsUri: media("worker/views.js"),
      });
      panel.webview.onDidReceiveMessage((m) => this._onWorkerMessage(m));
      panel.onDidDispose(() => {
        this._workerPanel = null;
        this._workerJob = null;
        this._post({ type: "split_closed" });
      });
      this._workerPanel = panel;
    } else {
      this._workerPanel.title = job.meta.title || "worker";
      this._workerPanel.reveal(undefined, true);
      this._workerPanel.webview.postMessage({ type: "load", job: this._workerJob });
    }
  }

  _onWorkerMessage(m) {
    if (!m || !this._workerPanel) return;
    if (m.type === "worker_ready" && this._workerJob) {
      this._workerPanel.webview.postMessage({ type: "load", job: this._workerJob });
    } else if (m.type === "worker_reply" && typeof m.text === "string" && m.text.trim()) {
      const job = this._workerJob;
      if (!job || job.meta.id !== m.job || !this._taskRunning) return;
      // Delivered to the running worker at its next step, like a steer message typed in the chat.
      this._send({ type: "steer", id: "w" + Date.now(), text: m.text.trim(), via: "worker" });
      this._post({ type: "worker_reply", job: m.job, text: m.text.trim() });
    }
  }

  _relayWorker(msg) {
    const job = this._workerJob;
    if (!this._workerPanel || !job || job.meta.id !== msg.job) return;
    if (msg.meta) {
      job.meta = msg.meta;
      if (this._workerPanel.title !== msg.meta.title) this._workerPanel.title = msg.meta.title || "worker";
    }
    if (msg.ev) job.events.push(msg.ev);
    if (job.events.length > 4000) job.events.splice(0, job.events.length - 4000);
    this._workerPanel.webview.postMessage({ type: "event", job: msg.job, meta: msg.meta, ev: msg.ev });
  }
}

// mentat.railStyle used to offer "worm" and "head". They looked the same as "sandworm" and "line"
// except for the jump-to-latest button, so they were folded into those two (0.1.172).
const RAIL_STYLE_MIGRATION = { worm: "sandworm", head: "line" };
function normalizeRailStyle(v) {
  const s = RAIL_STYLE_MIGRATION[v] || v;
  return s === "sandworm" || s === "dots" ? s : "line";
}
function migrateRailStyle() {
  const cfg = vscode.workspace.getConfiguration("mentat");
  if (typeof cfg.inspect !== "function") return;
  const info = cfg.inspect("railStyle") || {};
  const targets = [
    ["globalValue", vscode.ConfigurationTarget.Global],
    ["workspaceValue", vscode.ConfigurationTarget.Workspace],
  ];
  for (const [key, target] of targets) {
    const old = info[key];
    if (old !== undefined && RAIL_STYLE_MIGRATION[old]) {
      Promise.resolve(cfg.update("railStyle", RAIL_STYLE_MIGRATION[old], target)).catch(() => {});
    }
  }
}

// mentat.allowCommands used to be a single string (one per line / comma list); it is now a list so
// VS Code's Settings page shows one row per command with Add Item and remove, like the panel's chips.
function migrateAllowCommands() {
  const cfg = vscode.workspace.getConfiguration("mentat");
  if (typeof cfg.inspect !== "function") return;
  const info = cfg.inspect("allowCommands") || {};
  const targets = [
    ["globalValue", vscode.ConfigurationTarget.Global],
    ["workspaceValue", vscode.ConfigurationTarget.Workspace],
  ];
  for (const [key, target] of targets) {
    const old = info[key];
    if (typeof old === "string") {
      const list = parseAllowCommands(old);
      Promise.resolve(cfg.update("allowCommands", list.length ? list : undefined, target)).catch(() => {});
    }
  }
}

// Custom starters: <dir>/*.md, optional front matter (label, icon, hint, pin), body = the prompt.
// The file name (lowercase, a-z 0-9 -) is the id and the /command.
function loadStarterFiles(dir, source) {
  let names = [];
  try { names = fs.readdirSync(dir).filter((n) => n.toLowerCase().endsWith(".md")).sort(); } catch { return []; }
  const out = [];
  for (const name of names.slice(0, 30)) {
    let raw = "";
    try { raw = fs.readFileSync(path.join(dir, name), "utf8"); } catch { continue; }
    const id = name.replace(/(\.prompt)?\.md$/i, "").toLowerCase().replace(/[^a-z0-9-]+/g, "-").replace(/^-+|-+$/g, "");
    if (!id) continue;
    const meta = {};
    let body = raw.replace(/^\uFEFF/, "");
    const fm = /^---\r?\n([\s\S]*?)\r?\n---\r?\n?/.exec(body);
    if (fm) {
      for (const line of fm[1].split(/\r?\n/)) {
        const m = /^\s*([A-Za-z]+)\s*:\s*(.*?)\s*$/.exec(line);
        if (m) meta[m[1].toLowerCase()] = m[2].replace(/^["']|["']$/g, "");
      }
      body = body.slice(fm[0].length);
    }
    const prompt = body.replace(/\$ARGUMENTS|\$\{input:[^}]*\}/g, "").trim();
    if (!prompt) continue;
    const label = (meta.label || id.replace(/-/g, " ")).split(/\s+/).slice(0, 2).join(" ");
    out.push({ id, label: label.charAt(0).toUpperCase() + label.slice(1), hint: meta.hint || meta.description || "",
      icon: meta.icon || "spark", prompt, pin: /^(true|yes|1)$/i.test(meta.pin || ""), source, file: path.join(dir, name) });
  }
  return out;
}

// Extra context a starter asks for (ctx "file" or "problems"), added to the prompt the agent gets.
function starterContext(ctx, text) {
  if (ctx === "file") {
    const ed = vscode.window.activeTextEditor;
    if (!ed) return text + "\n\n(No file is open in the editor; ask which file.)";
    return text + "\n\nActive file: " + vscode.workspace.asRelativePath(ed.document.uri);
  }
  if (ctx === "problems") {
    const lines = [];
    for (const [uri, diags] of vscode.languages.getDiagnostics()) {
      for (const d of diags) {
        if (d.severity > vscode.DiagnosticSeverity.Warning) continue;
        const sev = d.severity === vscode.DiagnosticSeverity.Error ? "error" : "warning";
        lines.push(`${vscode.workspace.asRelativePath(uri)}:${d.range.start.line + 1}: ${sev}: ${d.message.split("\n")[0]}`);
        if (lines.length >= 40) break;
      }
      if (lines.length >= 40) break;
    }
    return text + "\n\n" + (lines.length ? "Problems:\n" + lines.join("\n") : "(VS Code reports no problems right now.)");
  }
  return text;
}

// mentat.historyKeep: "forever" or "<N> days" -> N (0 = keep forever).
function historyKeepDays(v) {
  const m = /^(\d+)/.exec(String(v || ""));
  return m ? Number(m[1]) : 0;
}

/** Before VS Code 1.102 the secondary side bar has no full size: the command is missing and nothing happens. */
async function runQuiet(command) {
  try { await vscode.commands.executeCommand(command); } catch {}
}

const AGENT_START_SETTINGS = ["command", "model", "autoEdit", "autoChecks", "reviewer", "orchestrator", "attribution", "allowCommands"];

function activate(context) {
  migrateRailStyle();
  migrateAllowCommands();
  reloadOnNewBuild(context);
  const diffProvider = new DiffContentProvider();
  const viewProvider = new MentatViewProvider(context, diffProvider);
  context.subscriptions.push(
    vscode.workspace.registerTextDocumentContentProvider(DIFF_SCHEME, diffProvider),
    vscode.window.registerWebviewViewProvider("mentat.chatView", viewProvider, {
      webviewOptions: { retainContextWhenHidden: true },
    }),
    vscode.workspace.onDidSaveTextDocument((doc) => {
      if (viewProvider._rulesPath && path.resolve(doc.uri.fsPath) === path.resolve(viewProvider._rulesPath)) {
        viewProvider._send({ type: "reload_rules" });
      }
      if (/[\\/]\.mentat[\\/]starters[\\/][^\\/]+\.md$/i.test(doc.uri.fsPath)) viewProvider._postStarters();
    }),
    vscode.commands.registerCommand("mentat.newChat", () => viewProvider.newChat()),
    vscode.commands.registerCommand("mentat.open", () => viewProvider.open(false)),
    vscode.commands.registerCommand("mentat.fullScreen", () => viewProvider.open(true)),
    ...["left", "right", "wide"].map((side) => vscode.commands.registerCommand("mentat.toggle" + side[0].toUpperCase() + side.slice(1),
      () => viewProvider._post({ type: "toggle_side", side }))),
    vscode.commands.registerCommand("mentat.undo", () => viewProvider.undoLast()),
    vscode.commands.registerCommand("mentat.update", () => viewProvider._runUpdate()),
    vscode.commands.registerCommand("mentat.serverMenu", () => viewProvider.serverMenu()),
    vscode.commands.registerCommand("mentat.menuAction", (action) => viewProvider._menuAction(String(action || ""))),
    vscode.commands.registerCommand("mentat.tryPrList", () => viewProvider._tryPrList()),
    vscode.commands.registerCommand("mentat.tryPrInstall", (ref) => viewProvider._tryPrInstall(String(ref || "main"))),
    vscode.commands.registerCommand("mentat.history", () => viewProvider.showHistory()),
    vscode.commands.registerCommand("mentat.incognito", () => viewProvider.newGhostChat()),
    vscode.commands.registerCommand("mentat.askSelection", () => viewProvider.askSelection()),
    vscode.commands.registerCommand("mentat.allowedCommands", () => viewProvider.openAllowedCommands()),
    vscode.commands.registerCommand("mentat.openSettings", async (focusKey) => {
      // Opened from VS Code's Settings page (it floats as a modal there): close it so ours is visible.
      try { await vscode.commands.executeCommand("workbench.action.closeModalEditor"); } catch {}
      await viewProvider.openSettings(typeof focusKey === "string" ? focusKey : "");
    }),
    vscode.workspace.onDidChangeConfiguration((e) => {
      if (e.affectsConfiguration("mentat")) viewProvider._settings.postState();
      // Settings the agent reads at startup: restart it before the next message (never mid-turn).
      if (AGENT_START_SETTINGS.some((k) => e.affectsConfiguration(`mentat.${k}`))) viewProvider._markRestart();
      if (e.affectsConfiguration("mentat.model")) viewProvider._modelChanged();
      if (["model", "reviewer"].some((k) => e.affectsConfiguration(`mentat.${k}`))) ensureDefaultModels(viewProvider);
      const mm = viewProvider._modeMsg();
      if (e.affectsConfiguration("mentat.autoPresets") && mm && mm.mode === "auto") {  // never flips Shai-Hulud to Auto
        viewProvider._send({ type: "set_mode", mode: "auto", preset: viewProvider._autoPreset() });
      }
      if (e.affectsConfiguration("mentat.allowCommands")) viewProvider._postAllowList();
      if (e.affectsConfiguration("mentat.historyKeep")) viewProvider._historyKeepChanged();
      if (e.affectsConfiguration("mentat.railStyle")) {
        viewProvider._post({ type: "rail_style", value: normalizeRailStyle(vscode.workspace.getConfiguration("mentat").get("railStyle")) });
      }
    })
  );
  showOnce(context);
  // F5 dev window: close the Welcome tab and open the mentat panel, so testing starts right away.
  if (devAgent()) {
    setTimeout(() => {
      for (const g of vscode.window.tabGroups.all) {
        for (const t of g.tabs) {
          if (!t.input && /^Welcome/.test(t.label)) vscode.window.tabGroups.close(t).then(undefined, () => {});
        }
      }
      vscode.commands.executeCommand("mentat.chatView.focus").then(undefined, () => {});
    }, 500);
  }
}

function offerOllamaRemoval() {
  engine.offerOllamaRemoval(
    (text, ...buttons) => vscode.window.showInformationMessage(text, ...buttons),
    (cmd, args, env) => {
      // A shell, not the command itself: the window stays open to read what happened
      const term = vscode.window.createTerminal({ name: "mentat", env: env.PYTHONPATH ? { PYTHONPATH: env.PYTHONPATH } : {} });
      term.show();
      term.sendText([cmd, ...args].map((a) => (/^[\w./:@=-]+$/.test(a) ? a : `'${a.replace(/'/g, "'\\''")}'`)).join(" "));
    });
}

/* The right side bar starts hidden and has no icon in the left bar, so mentat shows itself once after the install
   (or the update that moved it there). The focus command opens it wherever the user keeps it. */
function showOnce(context) {
  const gs = context.globalState;
  if (!gs || gs.get("mentat.shown", false)) return;
  gs.update("mentat.shown", true);
  vscode.commands.executeCommand("mentat.chatView.focus", { preserveFocus: true }).then(undefined, () => {});
}

/* Default models install without asking (#437). `mentat models ensure --check --json` is a local check (no
   network when every default is present); only when one is missing does the install run, with progress. */
function ensureDefaultModels(viewProvider) {
  if (String(process.env.MENTAT_MODEL_ENSURE || "").toLowerCase() === "off") return;  // sandboxes (real-vscode check)
  const cfg = vscode.workspace.getConfiguration("mentat");
  const [cmd, base, env] = mentatCli();
  // The panel's own settings (profile, workspace, Remote-WSL), not the CLI's guess from the user settings file
  const pre = [...base, "models", "ensure", "--reviewer", String(cfg.get("reviewer", "auto") || "auto")];
  const model = String(cfg.get("model", "") || "").trim();
  if (model) pre.push("--model", model);
  cp.execFile(cmd, [...pre, "--check", "--json"], { env, timeout: 30000 }, (err, stdout) => {
    let res = {};
    try { res = JSON.parse(String(stdout || "").trim().split(/\r?\n/).pop() || "{}") || {}; } catch {}
    if (err) return;  // no mentat CLI or the model server is down: stay quiet
    const missing = res.missing || [];
    // A model in Settings that isn't one of mentat's defaults (a big model, a typo) never downloads by itself: ask
    for (const name of res.ask || []) {
      vscode.window.showInformationMessage(`${name} is set as a mentat model but isn't downloaded. Download it?`, "Download")
        .then((pick) => { if (pick === "Download" && viewProvider) viewProvider._downloadModel(name); });
    }
    if (!missing.length) { offerOllamaRemoval(); return; }
    vscode.window.withProgress(
      { location: vscode.ProgressLocation.Notification, title: "Downloading default model", cancellable: true },
      (progress, token) => new Promise((resolve) => {
        // Own process group, so Cancel also stops what it starts
        progress.report({ message: missing.join(", ") });
        const proc = cp.spawn(cmd, pre, { env, stdio: ["ignore", "pipe", "pipe"], detached: process.platform !== "win32" });
        let last = 0;
        let label = "";
        let tail = "";
        const onData = (buf) => {
          const s = buf.toString("utf8").replace(/\x1b\[[0-9;?]*[a-zA-Z]/g, "");
          tail = (tail + s).slice(-400);
          const m = s.match(/(\d{1,3})%/g);
          const step = s.match(/Default model (\d+ of \d+)/);
          if (step) { label = step[1]; last = 0; }
          if (m) {
            const pct = Math.min(100, parseInt(m[m.length - 1], 10));
            // the count restarts at 0% per file and per model: the text follows each, the bar only moves forward
            progress.report({ increment: pct > last ? pct - last : 0, message: `${missing.join(", ")}${label ? ` · ${label}` : ""} · ${pct}%` });
            last = pct;
          }
        };
        proc.stdout.on("data", onData);
        proc.stderr.on("data", onData);
        token.onCancellationRequested(() => {
          // Native Windows has no process groups: kill() stops mentat only
          try { if (process.platform !== "win32") process.kill(-proc.pid); else proc.kill(); } catch {}
        });
        proc.on("close", (code) => {
          resolve();
          if (token.isCancellationRequested) return;
          if (code !== 0) vscode.window.showErrorMessage(`Could not download ${missing.join(", ")}: ${tail.trim().slice(-240)}`);
          else {
            vscode.window.setStatusBarMessage(`$(check) Downloaded ${missing.join(", ")}.`, 4000);
            if (viewProvider) viewProvider._markRestart();  // the agent picks the new models up before its next message
            offerOllamaRemoval();
          }
        });
      })
    );
  });
}

function deactivate() {}

module.exports = { activate, deactivate };
