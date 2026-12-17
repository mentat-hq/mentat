"use strict";

// Mentat local-only VS Code extension.
// Zero runtime dependencies, zero network code: spawns `mentat agent --json` over stdin/stdout.

const vscode = require("vscode");
const cp = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");
const crypto = require("crypto");
const { SettingsPanel } = require("./settings/panel");
// Turn rail look and worm shaping, shared with the Settings tab's preview (media/rail.*).
const RAIL_CSS = fs.readFileSync(path.join(__dirname, "media", "rail.css"), "utf8");
const RAIL_JS = fs.readFileSync(path.join(__dirname, "media", "rail.js"), "utf8");

// Models Ollama currently holds in memory, via the local `ollama ps` CLI (no network code here).
// Columns: NAME ID SIZE PROCESSOR CONTEXT RUNNER UNTIL. Returns [] when unavailable.
function readOllamaPs() {
  return new Promise((resolve) => {
    cp.execFile("ollama", ["ps"], { encoding: "utf8", timeout: 2000, windowsHide: true }, (err, out) => {
      if (err || !out) return resolve([]);
      const lines = out.split("\n").filter((l) => l.trim());
      if (lines.length < 2) return resolve([]);
      const head = lines[0];
      const col = (name) => head.indexOf(name);
      const cut = (l, a, b) => (a < 0 ? "" : l.slice(a, b < 0 ? undefined : b).trim());
      const iN = col("NAME"), iId = col("ID"), iS = col("SIZE"), iP = col("PROCESSOR"), iU = col("UNTIL");
      const nextAfter = (i) => { const xs = [iId, iS, iP, col("CONTEXT"), col("RUNNER"), iU].filter((x) => x > i).sort((a, b) => a - b); return xs.length ? xs[0] : -1; };
      resolve(lines.slice(1).map((l) => ({
        name: cut(l, iN, nextAfter(iN)).split(/\s+/)[0],
        size: cut(l, iS, nextAfter(iS)),
        processor: cut(l, iP, nextAfter(iP)),
        until: cut(l, iU, -1),
      })).filter((m) => m.name));
    });
  });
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

/* The prod CLI runs `mentat try`: a PR's own CLI may predate it. */
function prodMentat() {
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
    this._outChannel = vscode.window.createOutputChannel ? vscode.window.createOutputChannel("mentat") : null;
  }

  resolveWebviewView(webviewView) {
    this._view = webviewView;
    webviewView.webview.options = { enableScripts: true };
    webviewView.webview.html = this._getHtml(webviewView.webview);

    webviewView.webview.onDidReceiveMessage((msg) => this._onWebviewMessage(msg));
    webviewView.onDidChangeVisibility(() => {
      if (webviewView.visible) webviewView.badge = undefined;
    });
    webviewView.onDidDispose(() => this._stopProcess());

    this._ensureProcess();
  }

  newChat() {
    this._send({ type: "clear" });
    this._post({ type: "cleared" });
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

  /** Start (or leave) an incognito chat: no session file, no history entry, no worker transcripts. */
  setIncognito(on) {
    this._ensureProcess();
    this._send({ type: "set_incognito", on: Boolean(on) });
  }

  _postStarters() {
    const items = [
      ...loadStarterFiles(path.join(this._workspaceRoot(), ".mentat", "starters"), "repo"),
      ...loadStarterFiles(path.join(os.homedir(), ".mentat", "starters"), "user"),
    ];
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

  _workspaceRoot() {
    const folders = vscode.workspace.workspaceFolders;
    return folders && folders.length > 0 ? folders[0].uri.fsPath : os.homedir();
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

    const args = ["agent", "--json", "--dir", root];
    if (model) args.push("--model", model);
    if (autoEdit) args.push("--auto-edit");
    if (useOrchestrator) args.push("--orchestrator");
    if (!cfg.get("attribution", true)) args.push("--no-attribution");
    if (!cfg.get("autoChecks", true)) args.push("--no-checks");
    if (this._incognito) args.push("--incognito");
    const keepDays = historyKeepDays(cfg.get("historyKeep", "forever"));
    if (keepDays > 0) args.push("--history-days", String(keepDays));
    const reviewer = String(cfg.get("reviewer", "auto") || "auto").trim();
    if (reviewer !== "auto") args.push("--reviewer", reviewer);
    if (extraAllow.length > 0) {
      // Added to the defaults (--allow would replace them, and then git status, ls... all ask again)
      args.push("--allow-add", extraAllow.join(","));
    }

    const env = { ...process.env };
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
        text: `Could not start '${cmd}': ${err.message}. Run 'uv tool install --force git+https://github.com/reshdesu/mentat' in WSL/Linux.`,
      });
      if (this._proc === proc) this._proc = null;
    });

    proc.on("exit", (code) => {
      // A restart spawns the new agent before the old one exits: only clear our own handle.
      if (this._proc === proc) this._proc = null;
      if (code && code !== 0) {
        this._post({ type: "info", text: `agent exited (code ${code})` });
      }
    });
  }

  _stopProcess() {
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
    await vscode.commands.executeCommand("vscode.diff", oldUri, newUri, `Mentat proposed: ${relPath}`);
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

  async _openFile(relPath, line) {
    if (!relPath) return;
    const absPath = path.isAbsolute(relPath) ? relPath : path.join(this._workspaceRoot(), relPath);
    if (!fs.existsSync(absPath)) return;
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
    const model = this._model || "gemma4:12b";
    const pick = await vscode.window.showQuickPick([
      { label: "$(history) History", description: "past chats", action: "history" },
      { label: "$(eye-closed) New ghost chat", description: "nothing saved", action: "incognito" },
      { label: "$(list-unordered) Starters...", description: "add, pin, hide", action: "starters" },
      { label: "$(sparkle) Model", description: model, action: "switch" },
      { label: "$(discard) Rollback", description: "last turn", action: "rollback" },
      { label: "$(pulse) Stats for Nerds", description: "speed, VRAM", action: "stats" },
      { label: "$(output) Worker log", description: "last run", action: "worker_log" },
      { label: "$(server) Ollama...", description: "GPU, models", action: "ollama" },
      { label: "$(gear) Settings...", description: "rules, permissions", action: "settings" },
      { label: "$(beaker) Try PR", description: CHANNEL ? CHANNEL.label : "dev profile", action: "try_pr" },
      { label: "$(cloud-download) Update mentat", description: CHANNEL ? "back to main" : `v${this._extVersion()}`, action: "update" },
    ], { placeHolder: `mentat v${this._extVersion()} · ${CHANNEL ? `dev · ${CHANNEL.label}` : devAgent() ? "dev (working tree)" : "local"}` });
    if (pick) await this._menuAction(pick.action);
  }

  /** Runs one mentat menu action; also used by the Settings tab's Project and Ollama rows. */
  async _menuAction(action) {
    const pick = { action };
    if (pick.action === "ollama") {
      const o = await vscode.window.showQuickPick([
        { label: "$(clear-all) Unload GPU", description: "free VRAM", action: "unload" },
        { label: "$(trash) Remove model...", description: "free disk", action: "remove_model" },
        { label: "$(play) Start Ollama", action: "start" },
        { label: "$(debug-stop) Stop Ollama", action: "stop" },
      ], { placeHolder: "Ollama" });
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
      this.setIncognito(true);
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
    } else if (pick.action === "switch") {
      cp.execFile("ollama", ["list"], async (err, stdout) => {
        if (err) {
          this._post({ type: "error", text: `Could not list Ollama models: ${err.message}` });
          return;
        }
        const names = stdout.split(/\r?\n/).slice(1).map((l) => l.trim().split(/\s+/)[0]).filter(Boolean);
        if (names.length === 0) {
          this._post({ type: "info", text: "No local Ollama models found." });
          return;
        }
        const chosen = await vscode.window.showQuickPick(names, { placeHolder: "Choose a local Ollama model" });
        if (!chosen) return;
        await vscode.workspace.getConfiguration("mentat").update("model", chosen, vscode.ConfigurationTarget.Global);
        this._model = chosen;
        this._stopProcess();
        this._post({ type: "ready", model: chosen, plan: false });
        this._ensureProcess();
      });
    } else if (pick.action === "remove_model") {
      cp.execFile("ollama", ["list"], async (err, stdout) => {
        if (err) {
          vscode.window.showErrorMessage(`Could not list Ollama models: ${err.message}`);
          return;
        }
        const rows = stdout.split(/\r?\n/).slice(1).map((l) => l.trim()).filter(Boolean).map((l) => {
          const parts = l.split(/\s{2,}/);
          return { label: parts[0], description: parts[2] || "" };
        });
        if (!rows.length) {
          vscode.window.showInformationMessage("No local Ollama models installed.");
          return;
        }
        const chosen = await vscode.window.showQuickPick(rows, { placeHolder: "Select a local model to delete (frees disk space)" });
        if (!chosen) return;
        const ok = await vscode.window.showWarningMessage(
          `Delete local model ${chosen.label}?`,
          { modal: true },
          "Delete"
        );
        if (ok !== "Delete") return;
        cp.execFile("ollama", ["rm", chosen.label], (rmErr) => {
          if (rmErr) {
            vscode.window.showErrorMessage(`Could not remove ${chosen.label}: ${rmErr.message}`);
          } else {
            vscode.window.showInformationMessage(`Removed ${chosen.label}.`);
          }
        });
      });
    } else if (pick.action === "unload") {
      cp.execFile("ollama", ["stop", model], (err) => {
        if (err) {
          this._post({ type: "error", text: `Could not unload ${model}: ${err.message}` });
        } else {
          this._post({ type: "info", text: `Unloaded ${model} from GPU (will reload on next prompt).` });
        }
      });
    } else if (pick.action === "start" || pick.action === "stop") {
      const term = vscode.window.createTerminal("Mentat Ollama");
      term.show();
      if (process.platform === "win32") {
        term.sendText(pick.action === "start" ? "ollama serve" : "taskkill /IM ollama.exe /F");
      } else {
        term.sendText(`sudo systemctl ${pick.action} ollama`);
      }
    } else if (pick.action === "settings") {
      vscode.commands.executeCommand("mentat.openSettings");
    } else if (pick.action === "update") {
      await this._runUpdate();
    } else if (pick.action === "try_pr") {
      await this._tryPr();
    }
  }

  /* Run the prod CLI's `mentat try ... --json` and resolve with its one JSON line. */
  _mentatTry(args, title) {
    return vscode.window.withProgress({ location: vscode.ProgressLocation.Notification, title }, () =>
      new Promise((resolve) => {
        cp.execFile(prodMentat(), ["try", ...args, "--json"], { timeout: 600000, windowsHide: true }, (err, stdout, stderr) => {
          let res = null;
          try { res = JSON.parse(String(stdout || "").trim().split("\n").pop()); } catch (_) { res = null; }
          if (!res) {
            const detail = String(stderr || (err && err.message) || "no output").trim();
            res = { error: /invalid choice/.test(detail) ? "update mentat first" : detail.slice(-300) };
          }
          resolve(res);
        });
      }));
  }

  /* Try PR: pick an open PR with green CI (or Back to main) and install it into the "mentat dev"
     profile. From prod, a dev window opens; inside the dev window, it reloads. */
  async _tryPr() {
    const list = await this._mentatTry(["--list"], "Listing PRs...");
    if (list.error) {
      vscode.window.showErrorMessage(`Try PR: ${list.error}`);
      return;
    }
    const cur = list.current || {};
    const items = [{ label: "$(home) Back to main", description: cur.label === "main" ? "current" : undefined, ref: "main" }];
    for (const p of list.prs || []) {
      items.push({ label: `#${p.number} ${p.title}`, description: cur.pr === p.number ? "current" : undefined, ref: String(p.number) });
    }
    const pick = await vscode.window.showQuickPick(items, { placeHolder: (list.prs || []).length ? "Try in mentat dev" : "No green PRs" });
    if (!pick) return;
    const args = [pick.ref];
    if (!CHANNEL) args.push("--open", this._workspaceRoot());
    const res = await this._mentatTry(args, `Installing ${pick.ref === "main" ? "main" : "PR " + pick.ref}...`);
    if (res.error) {
      vscode.window.showErrorMessage(`Try PR: ${res.error}`);
      return;
    }
    if (CHANNEL) {
      vscode.commands.executeCommand("workbench.action.reloadWindow");
    } else {
      vscode.window.setStatusBarMessage(`$(beaker) mentat dev: ${res.current.label}`, 6000);
    }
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
        cp.execFile(cmd, ["update"], { env, timeout: 180000 }, async (err, stdout, stderr) => {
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
      if (chosen) this._send({ type: "load_session", id: chosen.id });
    });
    qp.onDidHide(() => qp.dispose());
    qp.show();
  }

  _onAgentEvent(ev) {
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
      vscode.workspace.openTextDocument(ev.path).then((doc) => vscode.window.showTextDocument(doc, { preview: true }), () => {});
      return;
    }
    if (ev.type === "rules_file" && ev.path) {
      this._rulesPath = ev.path;
      vscode.workspace.openTextDocument(ev.path).then((doc) => vscode.window.showTextDocument(doc), () => {});
      if (ev.reset) vscode.window.showInformationMessage("mentat rules reset to the built-in list.");
      return;
    }
    if (ev.type === "rules" && this._awaitingRules) {
      this._awaitingRules = false;
      this._pickRules(ev.rules || []);
      return;
    }
    if (ev.type === "ready" && ev.model) {
      this._model = ev.model;
      const savedMode = this._context.workspaceState.get("mentat.mode", "edit");
      if (savedMode && savedMode !== "edit") {
        this._send({ type: "set_mode", mode: savedMode });
        ev = { ...ev, mode: savedMode, plan: savedMode === "ask" };
      }
      this._lastReady = ev;
    }
    if (ev.type === "restored") {
      this._lastRestored = ev;
    }
    if (ev.type === "cleared") {
      this._lastRestored = null;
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
      // Otherwise the webview asked (welcome screen "Recent chats"); fall through to post it.
    }
    if (ev.type === "stats" && ev.stats && !ev._augmented) {
      const base = ev;
      readOllamaPs().then((loaded) => {
        this._onAgentEvent({ ...base, _augmented: true,
          stats: { ...base.stats, ext_version: this._extVersion(), vram: readVram(), loaded } });
      });
      return;
    }
    if (ev.type === "tool_start" && this._outChannel) {
      this._outChannel.appendLine(`\n$ ${ev.detail || ev.name || ""}`);
    } else if (ev.type === "tool_output" && this._outChannel) {
      const clean = String(ev.text || "").replace(/\x1b\[[0-9;?]*[A-Za-z]/g, "").replace(/\r/g, "");
      if (clean) this._outChannel.append(clean.endsWith("\n") ? clean : clean + "\n");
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
    if (msg.type === "open_settings") {
      vscode.commands.executeCommand("mentat.openSettings", "allowCommands");
      return;
    }
    if (msg.type === "task") {
      // pick up changed settings between turns; an incognito chat lives only in the running agent,
      // so its restart waits until the chat leaves incognito.
      if (this._restartPending && !this._incognito) this._stopProcess();
      const payload = { type: "task", text: starterContext(msg.ctx, msg.text) };
      if (Array.isArray(msg.images) && msg.images.length > 0) payload.images = msg.images;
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
      this._openFile(msg.path, msg.line);
    } else if (msg.type === "run_in_terminal" && msg.command) {
      const term = vscode.window.terminals.find((t) => t.name === "mentat") || vscode.window.createTerminal("mentat");
      term.show();
      term.sendText(String(msg.command));
    } else if (msg.type === "server_menu") {
      this._showServerMenu();
    } else if (msg.type === "list_models") {
      const catalog = [
        { name: "gemma4:12b", note: "12GB · 30/30 · 72 tok/s", tag: "Top" },
        { name: "qwen3.5:9b", note: "8GB · 29/30 · 42 tok/s", tag: "Vision" },
        { name: "qwen3.5:4b", note: "6GB · lightweight", tag: "Fast" },
      ];
      cp.execFile("ollama", ["list"], (err, stdout) => {
        const names = err ? [] : stdout.split(/\r?\n/).slice(1).map((l) => l.trim().split(/\s+/)[0]).filter(Boolean);
        const have = new Set(names);
        const recommended = catalog.filter((c) => !have.has(c.name));
        this._post({ type: "models_list", models: names, current: this._model || "gpt-oss:20b", recommended });
      });
    } else if (msg.type === "download_model" && msg.model) {
      const target = String(msg.model);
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
            this._model = target;
            this._stopProcess();
            this._post({ type: "ready", model: target, plan: false });
            Promise.resolve(vscode.workspace.getConfiguration("mentat").update("model", target, vscode.ConfigurationTarget.Global))
              .finally(() => this._ensureProcess());
            vscode.window.setStatusBarMessage(`$(check) Switched to ${target}.`, 4000);
          });
        })
      );
    } else if (msg.type === "select_model" && msg.model) {
      const chosen = String(msg.model);
      this._model = chosen;
      this._stopProcess();
      this._post({ type: "ready", model: chosen, plan: false });
      Promise.resolve(vscode.workspace.getConfiguration("mentat").update("model", chosen, vscode.ConfigurationTarget.Global))
        .finally(() => this._ensureProcess());
    } else if (msg.type === "remove_model_direct" && msg.model) {
      const target = String(msg.model);
      vscode.window.showWarningMessage(`Delete local model ${target}?`, { modal: true }, "Delete").then((ok) => {
        if (ok !== "Delete") return;
        cp.execFile("ollama", ["rm", target], (rmErr) => {
          if (rmErr) {
            vscode.window.showErrorMessage(`Could not remove ${target}: ${rmErr.message}`);
          } else {
            vscode.window.setStatusBarMessage(`$(trash) Removed ${target}.`, 4000);
          }
        });
      });
    } else if (msg.type === "unload_gpu") {
      const m = this._model || "gpt-oss:20b";
      cp.execFile("ollama", ["stop", m], (err) => {
        this._post(err
          ? { type: "error", text: `Could not unload ${m}: ${err.message}` }
          : { type: "info", text: `Unloaded ${m} from GPU (will reload on next prompt).` });
      });
    } else if (msg.type === "answer") {
      this._send({ type: "answer", id: msg.id, text: String(msg.text || "") });
    } else if (msg.type === "set_plan") {
      this._send({ type: "set_plan", plan: Boolean(msg.plan) });
    } else if (msg.type === "set_mode") {
      const m = String(msg.mode || "edit");
      this._context.workspaceState.update("mentat.mode", m);
      this._send({ type: "set_mode", mode: m });
    } else if (msg.type === "undo") {
      this._send({ type: "undo" });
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
    } else if (msg.type === "clear_history") {
      this._send({ type: "clear_history" });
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
    const railCls = rawRail === "sandworm" ? "rail-worm rail-head" : "rail-line";
    return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'nonce-${nonce}';">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<style>
  * { box-sizing: border-box; }
  /* Dune palette: spice (melange orange) and sand. Darker variants keep contrast on light themes. */
  body { --m-spice: #e8913a; --m-sand: #d9b36c; --m-ember: #c8642a; --m-teal: #4ec9b0; }
  body.vscode-light { --m-spice: #b4561c; --m-sand: #8c6a2e; --m-ember: #9a4316; --m-teal: #0f7b6c; }
  html, body { overflow-x: hidden; }
  body {
    margin: 0; padding: 0; height: 100vh; display: flex; flex-direction: column;
    font-family: var(--vscode-font-family); font-size: 12.5px;
    color: var(--vscode-foreground); background: var(--vscode-sideBar-background);
  }
  #log {
    scrollbar-width: none;
    -ms-overflow-style: none;
    scrollbar-gutter: stable;
  }
  #log::-webkit-scrollbar { display: none; }
  .card pre, .code-block pre, .table-wrap {
    scrollbar-width: none;
    -ms-overflow-style: none;
    scrollbar-gutter: stable;
  }
  .card pre::-webkit-scrollbar, .code-block pre::-webkit-scrollbar, .table-wrap::-webkit-scrollbar {
    display: none;
  }
  .topbar {
    display: flex; align-items: center; gap: 4px; padding: 5px 8px; height: 32px;
    border-bottom: 1px solid var(--vscode-panel-border); flex-shrink: 0; overflow: hidden;
  }
  .local-pill {
    display: inline-flex; align-items: center; gap: 5px; font-size: 11px; opacity: 0.85;
    flex: 0 1 auto; margin-right: auto; min-width: 0; overflow: hidden; padding: 3px 8px;
    border-radius: 999px; cursor: pointer;
  }
  .local-pill:hover { background: var(--vscode-toolbar-hoverBackground, rgba(127,127,127,0.16)); opacity: 1; }
  .local-pill span.model-name {
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .local-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--m-teal); flex-shrink: 0; }
  .local-pill .chev { width: 10px; height: 10px; opacity: 0.6; flex-shrink: 0; margin-left: 1px; }
  button {
    background: transparent; color: var(--vscode-foreground); opacity: 0.82;
    border: 1px solid transparent; border-radius: 5px; padding: 2px 6px;
    cursor: pointer; font-size: 11px; font-family: inherit; white-space: nowrap; flex-shrink: 0;
    transition: background 0.12s, opacity 0.12s;
  }
  button:hover { background: var(--vscode-toolbar-hoverBackground, rgba(127,127,127,0.16)); opacity: 1; }
  button:disabled { opacity: 0.4; cursor: default; }
  button.primary {
    background: var(--vscode-button-background); color: var(--vscode-button-foreground); opacity: 1;
  }
  button.primary:hover { background: var(--vscode-button-hoverBackground); }
  button.outline { border-color: var(--vscode-panel-border); }
  button.plan-on { background: rgba(215, 160, 60, 0.22); color: #e8b85a; border-color: rgba(215, 160, 60, 0.45); opacity: 1; }
  #log {
    flex: 1; overflow-y: auto; padding: 12px 10px 12px 22px; display: flex; flex-direction: column; gap: 10px;
  }
${RAIL_CSS}
  .welcome {
    margin: auto 0; padding: 16px 2px; display: flex; flex-direction: column; align-items: center;
    text-align: center; gap: 10px; opacity: 0.9;
  }
  .welcome-title {
    font-size: 26px; font-weight: 300; letter-spacing: 0.14em; text-indent: 0.14em; line-height: 1.15;
    color: var(--m-spice);
    background: linear-gradient(100deg, var(--m-sand) 0%, var(--m-spice) 55%, var(--m-ember) 100%);
    -webkit-background-clip: text; background-clip: text; -webkit-text-fill-color: transparent;
  }
  .welcome-sub { font-size: 11px; opacity: 0.65; margin-top: -6px; }
  .chips { display: flex; flex-wrap: wrap; justify-content: center; gap: 6px; margin-top: 4px; }
  /* Starter cards: tidy 2-column grid, fixed height, icon + label + one-line hint. No size change on hover. */
  .chips.starters { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 5px; width: min(340px, 100%); margin-top: 8px; }
  .chip.starter {
    display: grid; grid-template-columns: 13px 1fr; column-gap: 6px; align-items: center;
    height: 30px; padding: 0 7px 0 8px; border-radius: 8px; text-align: left; white-space: nowrap; opacity: 1;
    background: color-mix(in srgb, var(--m-sand) 5%, var(--vscode-editor-background));
    border: 1px solid color-mix(in srgb, var(--m-sand) 22%, var(--vscode-panel-border));
  }
  .chip.starter:hover { border-color: color-mix(in srgb, var(--m-spice) 60%, transparent); background: color-mix(in srgb, var(--m-spice) 8%, var(--vscode-editor-background)); }
  .chip.starter:focus-visible { outline: 1px solid var(--m-spice); outline-offset: 1px; }
  .chip.starter svg { width: 13px; height: 13px; opacity: 1; color: var(--m-sand); }
  .chip.starter:hover svg { color: var(--m-spice); }
  .recent { width: min(330px, 100%); margin-top: 6px; display: none; text-align: left; }
  .recent.has { display: block; }
  .recent-head { display: flex; justify-content: space-between; align-items: baseline; font-size: 10px; text-transform: uppercase; letter-spacing: 0.06em; opacity: 0.55; padding: 0 2px 4px; }
  .recent-head button { font-size: 10.5px; text-transform: none; letter-spacing: 0; padding: 0 2px; color: var(--m-sand); opacity: 1; }
  .recent-head .rh-acts { display: inline-flex; gap: 6px; }
  .recent-head #recentClear { min-width: 7ch; text-align: right; }
  .recent-head #recentClear.armed { color: var(--m-ember); }
  .recent-row { display: grid; grid-template-columns: 1fr auto 18px; gap: 6px; width: 100%; height: 26px; align-items: center; padding: 0 2px 0 8px; border-radius: 6px; text-align: left; font-size: 11.5px; cursor: pointer; }
  .recent-row:hover, .recent-row:focus-visible { background: var(--vscode-toolbar-hoverBackground, rgba(127,127,127,0.16)); outline: none; }
  .recent-row .r-del { width: 18px; height: 18px; padding: 0; border-radius: 4px; display: inline-flex; align-items: center; justify-content: center; opacity: 0; }
  .recent-row:hover .r-del, .recent-row:focus-within .r-del { opacity: 0.6; }
  .recent-row .r-del:hover, .recent-row .r-del:focus-visible { opacity: 1; color: var(--m-ember); }
  .recent-row .r-del svg { width: 11px; height: 11px; }
  /* Incognito (ghost) chat: nothing is saved. Same size everywhere, only colour and border style change. */
  .composer-card.ghost, .composer-card.ghost.plan-mode, .composer-card.ghost.auto-mode {
    border-style: dashed; border-color: color-mix(in srgb, var(--m-spice) 65%, transparent);
    background: color-mix(in srgb, var(--m-sand) 9%, var(--vscode-editor-background)); }
  /* "Ghost chat" pill: always in the layout (visibility only), so turning incognito on moves nothing. */
  .ghost-pill { visibility: hidden; display: inline-flex; align-items: center; gap: 4px; height: 20px; padding: 0 8px 0 6px;
    border-radius: 999px; font-size: 10.5px; font-weight: 600; letter-spacing: 0.02em; white-space: nowrap; opacity: 1;
    color: var(--m-spice); background: color-mix(in srgb, var(--m-spice) 14%, transparent);
    border: 1px solid color-mix(in srgb, var(--m-spice) 45%, transparent); }
  .ghost-pill svg { width: 13px; height: 13px; }
  .ghost-pill.on { visibility: visible; }
  .w-sigil-slot { display: inline-flex; width: 28px; height: 28px; align-items: center; justify-content: center; }
  .w-sigil-slot svg { width: 28px; height: 28px; opacity: 0.9; color: var(--m-spice); }
  .welcome.ghost .w-sigil-slot svg { color: var(--m-sand); }
  .welcome.ghost .recent { visibility: hidden; }
  /* Ghost chat switch: fixed size; only colours and the knob move. */
  .ghost-switch { display: inline-flex; align-items: center; gap: 7px; height: 26px; padding: 0 6px 0 9px; border-radius: 999px; opacity: 1;
    font-size: 11.5px; font-weight: 500; color: var(--vscode-foreground); background: transparent;
    border: 1px solid color-mix(in srgb, var(--m-sand) 35%, var(--vscode-panel-border)); }
  .ghost-switch:hover { border-color: color-mix(in srgb, var(--m-spice) 60%, transparent); }
  .ghost-switch:focus-visible { outline: 1px solid var(--m-spice); outline-offset: 1px; }
  .ghost-switch .gs-ico { width: 14px; height: 14px; color: var(--m-sand); }
  .ghost-switch .gs-track { position: relative; width: 26px; height: 15px; border-radius: 999px; transition: background 0.15s;
    background: color-mix(in srgb, var(--vscode-foreground) 28%, transparent); }
  .ghost-switch .gs-knob { position: absolute; top: 2px; left: 2px; width: 11px; height: 11px; border-radius: 50%;
    background: var(--vscode-editor-background); transition: transform 0.15s; }
  .ghost-switch.on { color: var(--m-spice); border-color: color-mix(in srgb, var(--m-spice) 65%, transparent);
    background: color-mix(in srgb, var(--m-spice) 10%, transparent); }
  .ghost-switch.on .gs-ico { color: var(--m-spice); }
  .ghost-switch.on .gs-track { background: var(--m-spice); }
  .ghost-switch.on .gs-knob { transform: translateX(11px); }
  .welcome.ghost .welcome-title { letter-spacing: 0.1em; text-indent: 0.1em; }
  .recent-row .r-title { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .recent-row .r-when { font-size: 10.5px; opacity: 0.55; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .recent-row:first-of-type .r-title::before { content: "Continue · "; color: var(--m-spice); }
  .chip.starter .s-label { font-size: 11.5px; font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .chip.starter.toggle.on { color: var(--m-spice); border-style: dashed; border-color: color-mix(in srgb, var(--m-spice) 65%, transparent);
    background: color-mix(in srgb, var(--m-spice) 12%, var(--vscode-editor-background)); }
  .chip.starter.toggle.on svg { color: var(--m-spice); }
  .chip {
    border: 1px solid var(--vscode-panel-border); border-radius: 999px;
    padding: 4px 10px; font-size: 11px; background: var(--vscode-editor-background); opacity: 0.85;
  }
  .chip:hover { opacity: 1; border-color: var(--vscode-focusBorder); }
  .msg { line-height: 1.5; word-break: break-word; }
  .msg.user {
    align-self: flex-end; max-width: 88%; padding: 7px 11px; border-radius: 12px;
    background: var(--vscode-input-background); border: 1px solid var(--vscode-panel-border);
    white-space: pre-wrap;
  }
  .msg.assistant { align-self: stretch; padding: 2px 2px; white-space: pre-wrap; }
  .msg.assistant h1, .msg.assistant h2, .msg.assistant h3, .msg.assistant h4 {
    margin: 8px 0 4px; font-weight: 600; line-height: 1.3;
  }
  .msg.assistant h1 { font-size: 14.5px; }
  .msg.assistant h2 { font-size: 13.5px; }
  .msg.assistant h3 { font-size: 12.5px; }
  .msg.assistant h4, .msg.assistant h5, .msg.assistant h6 { margin: 6px 0 2px; font-weight: 600; line-height: 1.3; font-size: 12.5px; }
  .msg.assistant h5, .msg.assistant h6 { font-size: 12px; opacity: 0.85; }
  .msg.assistant .li { display: flex; gap: 6px; }
  .msg.assistant hr { border: none; border-top: 1px solid color-mix(in srgb, var(--m-sand) 35%, transparent); margin: 8px 0; }
  .msg.assistant .li-mk { flex-shrink: 0; min-width: 1.1em; opacity: 0.7; }
  .table-wrap { overflow-x: auto; margin: 6px 0; }
  .msg.assistant table {
    border-collapse: collapse; width: 100%; font-size: 11.5px;
  }
  .msg.assistant th, .msg.assistant td {
    border: 1px solid var(--vscode-panel-border); padding: 4px 7px; text-align: left;
  }
  .msg.assistant td:first-child { white-space: nowrap; }
  .msg.assistant th { background: rgba(127, 127, 127, 0.12); font-weight: 600; }
  .file-link {
    color: var(--vscode-textLink-foreground, #3794ff); text-decoration: none; cursor: pointer; font-size: 11.5px;
  }
  .file-link:hover { text-decoration: underline; }
  .msg.assistant code {
    font-family: var(--vscode-editor-font-family); font-size: 0.9em;
    background: var(--vscode-textCodeBlock-background, rgba(127,127,127,0.18));
    padding: 1px 4px; border-radius: 4px; word-break: keep-all;
  }
  .msg.error {
    padding: 8px 10px; border-radius: 8px; font-size: 12px;
    background: var(--vscode-inputValidation-errorBackground);
    border: 1px solid var(--vscode-inputValidation-errorBorder);
  }
  @keyframes mentat-pulse {
    0%, 100% { opacity: 0.35; transform: scale(0.92); }
    50% { opacity: 1; transform: scale(1.06); }
  }
  .work-icon {
    width: 13px; height: 13px; flex-shrink: 0; display: inline-block;
  }
  .work-icon.active { animation: mentat-pulse 1.4s ease-in-out infinite; color: var(--m-teal); }
  details.work {
    font-size: 11.5px; color: var(--vscode-descriptionForeground); margin-bottom: 6px;
  }
  details.work summary {
    cursor: pointer; list-style: none; display: inline-flex; align-items: center; gap: 5px;
    user-select: none; opacity: 0.8;
  }
  details.work summary:hover { opacity: 1; }
  details.work summary::after { content: "›"; font-size: 13px; transition: transform 0.12s; }
  details.work[open] summary { position: sticky; top: 0; z-index: 2; background: var(--vscode-sideBar-background); display: flex; padding: 4px 0; }
  details.work[open] summary::after { transform: rotate(90deg); }
  .work-body {
    margin-top: 4px; padding-left: 10px; border-left: 2px solid color-mix(in srgb, var(--m-sand) 35%, var(--vscode-panel-border));
    display: flex; flex-direction: column; gap: 5px; font-size: 11.5px; line-height: 1.5;
    font-family: var(--vscode-font-family); white-space: pre-wrap; overflow-wrap: anywhere; opacity: 0.85;
    max-height: 260px; overflow-y: auto; scrollbar-width: none;
  }
  .work-body::-webkit-scrollbar { display: none; }
  .code-block {
    margin: 6px 0; border: 1px solid var(--vscode-panel-border); border-radius: 7px; overflow: hidden;
    background: var(--vscode-textCodeBlock-background, var(--vscode-editor-background));
  }
  .code-header {
    display: flex; justify-content: space-between; align-items: center;
    padding: 3px 8px; font-size: 10.5px; opacity: 0.78;
    border-bottom: 1px solid var(--vscode-panel-border);
  }
  .code-block pre {
    margin: 0; padding: 7px 9px; overflow-x: auto; font-size: 11.5px;
    font-family: var(--vscode-editor-font-family); white-space: pre;
  }
  .diff-add { color: var(--vscode-gitDecoration-addedResourceForeground, var(--m-teal)); background: rgba(78, 201, 176, 0.1); display: block; }
  .diff-del { color: var(--vscode-gitDecoration-deletedResourceForeground, #f48771); background: rgba(244, 135, 113, 0.1); display: block; }
  .diff-hunk { color: var(--vscode-textLink-foreground, #569cd6); opacity: 0.85; display: block; }
  .card {
    border: 1px solid var(--vscode-panel-border); border-radius: 8px; padding: 8px 10px;
    background: var(--vscode-editor-background); display: flex; flex-direction: column; gap: 7px;
  }
  .card-head { display: flex; align-items: center; gap: 6px; font-size: 12px; }
  .card-head .stats { font-size: 11px; font-family: var(--vscode-editor-font-family); margin-left: auto; }
  .stat-add { color: var(--m-teal); }
  .stat-del { color: #f48771; }
  .card pre.wrap { white-space: pre-wrap; word-break: break-word; }
  .cmd-label { font-size: 10px; text-transform: uppercase; letter-spacing: 0.06em; color: var(--m-sand); margin: 0 0 4px; }
  .mcp-note { font-size: 10.5px; opacity: 0.7; padding: 0 2px; color: var(--m-sand); }
  .card pre {
    margin: 0; max-height: 170px; overflow: auto; font-size: 11px;
    font-family: var(--vscode-editor-font-family); white-space: pre;
    padding: 6px; border-radius: 5px; background: var(--vscode-sideBar-background);
  }
  .card-actions { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
  @media (max-width: 220px) {
    .topbar { padding: 4px 6px; gap: 2px; }
    #log { padding: 8px 6px; gap: 8px; }
    .composer-wrap { padding: 6px 6px 8px; }
    .composer-bar { padding: 3px 4px 5px; gap: 2px; }
    button { padding: 2px 4px; font-size: 10.5px; }
  }
  /* One fixed-height line: sigil · action · quote (ellipsis) · elapsed (fixed slot). Nothing reflows as it ticks. */
  .live-status {
    position: relative; z-index: 2; background: var(--vscode-sideBar-background);
    display: none; align-items: center; gap: 7px; height: 22px; padding: 0 12px;
    font-size: 11px; color: var(--vscode-descriptionForeground); flex-shrink: 0;
  }
  .live-status.on { display: flex; }
  .live-status .work-icon { flex-shrink: 0; }
  .live-status .live-lines { display: flex; align-items: baseline; gap: 7px; min-width: 0; flex: 1; }
  .live-status .live-act { font-weight: 500; color: var(--vscode-foreground); opacity: 0.88; white-space: nowrap; flex-shrink: 0; max-width: 45%; overflow: hidden; text-overflow: ellipsis; }
  .live-status .live-quote { font-size: 10.5px; opacity: 0.6; font-style: italic; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; flex: 1; }
  .live-status .live-time { flex-shrink: 0; width: 6ch; text-align: right; font-size: 10.5px; opacity: 0.7; font-variant-numeric: tabular-nums; }
  .composer-wrap {
    padding: 8px 10px 10px; flex-shrink: 0; position: relative;
    background: var(--vscode-sideBar-background);
    border-top: 1px solid color-mix(in srgb, var(--m-sand) 22%, transparent);
  }
  /* Fade the transcript out just above the composer so content doesn't run into the mode chips */
  .composer-wrap::before {
    content: ""; position: absolute; left: 0; right: 0; top: -19px; height: 18px; pointer-events: none;
    background: linear-gradient(to bottom, transparent, var(--vscode-sideBar-background));
  }
  .ctx-menu {
    display: none; position: absolute; bottom: 48px; left: 10px; z-index: 20;
    min-width: 145px; padding: 4px; border-radius: 8px;
    background: var(--vscode-menu-background, var(--vscode-editor-background));
    border: 1px solid var(--vscode-panel-border);
    box-shadow: 0 4px 14px rgba(0, 0, 0, 0.35);
    flex-direction: column; gap: 2px;
  }
  .ctx-menu.open { display: flex; }
  .ctx-menu-title { font-size: 10px; opacity: 0.55; padding: 3px 7px 2px; }
  .ctx-menu button { text-align: left; padding: 5px 8px; border-radius: 5px; font-size: 11.5px; }
  .img-bar { display: none; flex-wrap: wrap; gap: 6px; padding: 6px 10px 0; }
  .img-bar.has { display: flex; }
  .img-chip {
    position: relative; width: 48px; height: 48px; flex-shrink: 0; border-radius: 8px; overflow: hidden;
    border: 1px solid color-mix(in srgb, var(--m-sand) 30%, var(--vscode-panel-border));
    background: var(--vscode-sideBar-background);
  }
  .img-chip img { width: 100%; height: 100%; object-fit: cover; display: block; cursor: zoom-in; }
  .img-chip button {
    position: absolute; top: 2px; right: 2px; width: 16px; height: 16px; min-width: 16px; padding: 0;
    border-radius: 50%; border: none; font-size: 11px; line-height: 16px; text-align: center;
    background: rgba(0, 0, 0, 0.65); color: #fff; opacity: 0; transition: opacity 0.12s;
  }
  .img-chip:hover button, .img-chip button:focus { opacity: 1; }
  .msg-imgs { display: flex; flex-wrap: wrap; gap: 6px; justify-content: flex-end; }
  .msg-imgs + * { margin-top: 6px; }
  .msg-img {
    display: block; max-width: min(220px, 100%); max-height: 160px; width: auto; height: auto; object-fit: contain;
    border-radius: 9px; border: 1px solid var(--vscode-panel-border); cursor: zoom-in; background: var(--vscode-sideBar-background);
  }
  .msg.user.img-only { background: transparent; border: none; padding: 0; }
  .lightbox {
    display: none; position: fixed; inset: 0; z-index: 50; align-items: center; justify-content: center;
    background: rgba(0, 0, 0, 0.78); cursor: zoom-out; padding: 14px;
  }
  .lightbox.open { display: flex; }
  .lightbox img { max-width: 100%; max-height: 100%; object-fit: contain; border-radius: 8px; box-shadow: 0 8px 30px rgba(0,0,0,0.5); }
  .composer-card {
    border: 1px solid rgba(255, 255, 255, 0.12); border-radius: 12px; overflow: hidden;
    background: var(--vscode-editor-background); display: flex; flex-direction: column;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.22);
    transition: border-color 0.15s, box-shadow 0.15s;
  }
  .composer-card:focus-within {
    border-color: rgba(255, 255, 255, 0.28);
    box-shadow: 0 2px 12px rgba(0, 0, 0, 0.32);
  }
  textarea {
    width: 100%; resize: none; min-height: 44px; max-height: 140px; padding: 10px 12px 4px;
    background: transparent; color: var(--vscode-foreground);
    border: none; outline: none; font-family: inherit; font-size: 12.5px; line-height: 1.45;
  }
  textarea::placeholder { color: var(--vscode-foreground); opacity: 0.45; }
  .composer-bar {
    display: flex; align-items: center; gap: 4px; padding: 4px 8px 7px; flex-wrap: nowrap;
  }
  .icon-btn {
    width: 26px; height: 26px; min-width: 26px; border-radius: 50%; padding: 0; flex-shrink: 0;
    display: inline-flex; align-items: center; justify-content: center;
  }
  .icon-btn svg { width: 14px; height: 14px; display: block; }
  .ctx-usage {
    display: inline-flex; align-items: center; gap: 4px; cursor: pointer;
    font-size: 10px; opacity: 0.72; font-family: var(--vscode-editor-font-family);
    white-space: nowrap; flex-shrink: 0; padding: 1px 4px; border-radius: 999px;
  }
  .ctx-usage span { min-width: 3.6ch; text-align: right; font-variant-numeric: tabular-nums; }
  .ctx-usage:hover { opacity: 1; background: rgba(127,127,127,0.14); }
  .ctx-ring { width: 14px; height: 14px; transform: rotate(-90deg); display: block; }
  .ctx-ring .bg { fill: none; stroke: rgba(127,127,127,0.25); stroke-width: 2.6; }
  .ctx-ring .fg { fill: none; stroke: var(--m-teal); stroke-width: 2.6; stroke-linecap: round; transition: stroke-dashoffset 0.25s, stroke 0.25s; }
  .ctx-usage.warn { color: #e8b85a; opacity: 0.95; }
  .ctx-usage.warn .ctx-ring .fg { stroke: #e8b85a; }
  .ctx-usage.crit { color: #f48771; opacity: 1; }
  .ctx-usage.crit .ctx-ring .fg { stroke: #f48771; }
  .usage-pop {
    position: absolute; right: 10px; bottom: calc(100% - 4px); z-index: 30;
    width: min(290px, calc(100% - 20px)); padding: 12px 12px 8px; border-radius: 10px;
    background: var(--vscode-editorWidget-background, var(--vscode-editor-background));
    color: var(--vscode-editorWidget-foreground, var(--vscode-foreground));
    border: 1px solid color-mix(in srgb, var(--m-sand) 30%, var(--vscode-panel-border));
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.28);
    display: none; font-size: 11.5px;
  }
  .usage-pop.open { display: block; }
  /* Allowed commands manager: fixed-size popover so adding/removing tags never moves anything */
  .allow-pop {
    position: absolute; left: 10px; right: 10px; bottom: calc(100% + 4px); z-index: 31;
    max-width: 420px; margin: 0 auto; padding: 11px 12px 9px; border-radius: 10px;
    background: var(--vscode-editorWidget-background, var(--vscode-editor-background));
    color: var(--vscode-editorWidget-foreground, var(--vscode-foreground));
    border: 1px solid color-mix(in srgb, var(--m-sand) 30%, var(--vscode-panel-border));
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.28);
    display: none; flex-direction: column; gap: 8px; font-size: 11.5px;
  }
  .allow-pop.open { display: flex; }
  .allow-pop .up-head { margin-bottom: 0; }
  .allow-pop .al-count {
    font-size: 10px; padding: 0 6px; border-radius: 999px; font-variant-numeric: tabular-nums;
    color: var(--m-sand); border: 1px solid color-mix(in srgb, var(--m-sand) 45%, transparent);
  }
  .allow-pop .al-hint { opacity: 0.72; line-height: 1.4; margin: 0; }
  .allow-pop .al-add { display: flex; gap: 6px; }
  .allow-pop .al-add input {
    flex: 1; min-width: 0; height: 26px; padding: 0 8px; border-radius: 6px;
    font-family: var(--vscode-editor-font-family, monospace); font-size: 11.5px;
    color: var(--vscode-input-foreground); background: var(--vscode-input-background);
    border: 1px solid var(--vscode-input-border, var(--vscode-panel-border)); outline: none;
  }
  .allow-pop .al-add input:focus { border-color: var(--m-spice); }
  .allow-pop .al-add button {
    height: 26px; padding: 0 12px; border-radius: 6px; opacity: 1; font-weight: 600;
    color: var(--m-spice); border-color: color-mix(in srgb, var(--m-spice) 55%, transparent);
    background: color-mix(in srgb, var(--m-spice) 12%, transparent);
  }
  .allow-pop .al-add button:hover { background: color-mix(in srgb, var(--m-spice) 22%, transparent); }
  .allow-pop .al-tags {
    display: flex; flex-wrap: wrap; align-content: flex-start; gap: 5px;
    height: 116px; overflow-y: auto; padding: 6px; border-radius: 7px;
    background: color-mix(in srgb, var(--m-sand) 6%, transparent);
    border: 1px dashed color-mix(in srgb, var(--m-sand) 28%, transparent);
    scrollbar-width: thin;
  }
  .allow-pop .al-empty { margin: auto; opacity: 0.55; font-style: italic; }
  .allow-pop .al-tag {
    display: inline-flex; align-items: center; gap: 2px; max-width: 100%; height: 22px;
    padding: 0 2px 0 8px; border-radius: 999px;
    font-family: var(--vscode-editor-font-family, monospace); font-size: 11px;
    color: var(--vscode-foreground);
    background: color-mix(in srgb, var(--m-spice) 13%, transparent);
    border: 1px solid color-mix(in srgb, var(--m-spice) 42%, transparent);
    transition: box-shadow 0.2s;
  }
  .allow-pop .al-tag.flash { box-shadow: 0 0 0 2px var(--m-spice); }
  .allow-pop .al-tag span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .allow-pop .al-tag button {
    width: 18px; height: 18px; padding: 0; border-radius: 50%; flex-shrink: 0;
    display: inline-flex; align-items: center; justify-content: center; opacity: 0.6;
  }
  .allow-pop .al-tag button svg { width: 10px; height: 10px; }
  .allow-pop .al-tag button:hover { opacity: 1; color: var(--m-ember); background: color-mix(in srgb, var(--m-ember) 18%, transparent); }
  .allow-pop .al-foot { display: flex; align-items: center; gap: 8px; min-height: 18px; }
  .allow-pop .al-status { opacity: 0.65; font-size: 10.5px; flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .allow-pop .al-status.saved { color: var(--m-teal); opacity: 0.95; }
  .allow-pop .al-all { font-size: 10.5px; color: var(--m-sand); padding: 1px 4px; }
  .allow-pop .al-all:hover { color: var(--m-spice); }
  .worker-pop {
    position: absolute; left: 10px; right: 10px; bottom: calc(100% + 4px); z-index: 30;
    padding: 8px 12px 6px; border-radius: 10px;
    background: color-mix(in srgb, var(--vscode-editorWidget-background, var(--vscode-editor-background)) 94%, var(--vscode-foreground) 6%);
    color: var(--vscode-editorWidget-foreground, var(--vscode-foreground));
    border: 1px solid rgba(255, 255, 255, 0.12);
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.5);
    display: none; flex-direction: column; gap: 4px; font-size: 12px;
  }
  body.vscode-light .worker-pop { border-color: rgba(0, 0, 0, 0.12); box-shadow: 0 10px 28px rgba(0, 0, 0, 0.14); }
  .worker-pop.open { display: flex; }
  .wp-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; font-weight: 600; font-size: 11px; opacity: 0.85; padding-bottom: 2px; }
  .wp-title { display: inline-flex; align-items: center; gap: 6px; }
  .wp-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--m-teal); flex-shrink: 0; animation: pulse 1.6s ease-in-out infinite; }
  .wp-close { background: none; border: none; color: inherit; cursor: pointer; opacity: 0.65; padding: 0 4px; font-size: 13px; line-height: 1; }
  .wp-close:hover { opacity: 1; }
  .wp-acts { display: inline-flex; align-items: center; gap: 2px; }
  .wp-sz { background: none; border: none; color: inherit; cursor: pointer; opacity: 0.45; padding: 1px 4px; font-size: 10px; border-radius: 4px; font-weight: 600; }
  .wp-sz:hover { opacity: 0.85; }
  .wp-sz.active { opacity: 1; background: rgba(127, 127, 127, 0.22); }
  .wp-body {
    height: 160px; overflow-y: auto; overflow-x: hidden; scrollbar-width: none; padding: 6px 0;
    font-size: 12px; line-height: 1.5; overflow-wrap: anywhere;
    -webkit-mask-image: linear-gradient(to bottom, transparent 0, #000 8px, #000 calc(100% - 8px), transparent 100%);
    mask-image: linear-gradient(to bottom, transparent 0, #000 8px, #000 calc(100% - 8px), transparent 100%);
  }
  .wp-body::-webkit-scrollbar { display: none; }
  .worker-pop.sz-m .wp-body { height: 240px; }
  .worker-pop.sz-l .wp-body { height: 360px; }
  .wp-body .msg.assistant { max-width: 100%; padding: 0; margin: 0; background: none; border: none; font-size: 12px; line-height: 1.5; }
  .wp-cmd { font-family: var(--vscode-editor-font-family, monospace); font-size: 11.5px; color: var(--m-teal); font-weight: 500; margin-bottom: 4px; white-space: pre-wrap; }
  .wp-out { font-family: var(--vscode-editor-font-family, monospace); font-size: 11.5px; opacity: 0.85; white-space: pre-wrap; }
  .wp-think { font-style: normal; opacity: 0.78; }
  .wp-think code { opacity: 1; }
  .up-head { display: flex; align-items: center; gap: 8px; margin-bottom: 10px; }
  .up-head strong { font-size: 12.5px; color: var(--m-spice); letter-spacing: 0.02em; }
  .up-head .up-model { opacity: 0.6; font-size: 10.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin-left: auto; min-width: 0; }
  .up-acts { display: inline-flex; gap: 2px; flex-shrink: 0; }
  .up-acts button { width: 22px; height: 22px; padding: 0; display: inline-flex; align-items: center; justify-content: center; color: var(--m-sand); border-radius: 5px; }
  .up-acts button:hover { color: var(--m-spice); }
  .up-acts svg { width: 14px; height: 14px; }
  .up-row { display: flex; justify-content: space-between; gap: 8px; margin: 2px 0; }
  .up-row .k { opacity: 0.85; }
  .up-row .v { opacity: 0.65; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .up-bar { position: relative; height: 6px; border-radius: 999px; background: rgba(127,127,127,0.2); margin: 5px 0 3px; overflow: visible; }
  .up-bar .fill { height: 100%; border-radius: 999px; background: var(--m-sand); }
  .up-bar .fill.warn { background: var(--m-spice); }
  .up-bar .fill.crit { background: var(--m-ember); }
  .up-bar .tick { position: absolute; top: -3px; width: 2px; height: 12px; border-radius: 1px; background: var(--vscode-foreground); opacity: 0.45; }
  .up-note { font-size: 10.5px; opacity: 0.55; margin-bottom: 8px; }
  .up-sep { height: 1px; background: var(--vscode-panel-border); margin: 9px -12px; }
  .up-sec { font-size: 10px; text-transform: uppercase; letter-spacing: 0.06em; opacity: 0.5; margin: 0 0 5px; }
  .up-foot { display: flex; justify-content: space-between; gap: 8px; margin-top: 2px; }
  .up-foot button { padding: 2px 4px; font-size: 11px; color: var(--m-sand); opacity: 0.9; }
  .up-foot button:hover { color: var(--m-spice); }
  #planBtn {
    background: rgba(127, 127, 127, 0.14); border-color: transparent;
    border-radius: 999px; padding: 3px 9px; font-weight: 500;
  }
  #planBtn.plan-on { background: rgba(215, 160, 60, 0.22); color: #e8b85a; border-color: rgba(215, 160, 60, 0.4); }
  #sendBtn {
    background: rgba(127, 127, 127, 0.18); color: var(--vscode-foreground); opacity: 0.45;
    transition: background 0.15s, color 0.15s, opacity 0.15s;
  }
  #sendBtn.ready {
    background: var(--vscode-foreground); color: var(--vscode-editor-background); opacity: 0.95;
  }
  #sendBtn.ready:hover { opacity: 1; }
  #stopBtn { display: none; background: rgba(244, 135, 113, 0.22); color: #f48771; opacity: 1; }
  /* Fixed width so the menu never resizes with model names, hover or selection */
  .model-menu { left: 32px; width: 220px; min-width: 0; max-width: calc(100% - 20px); }
  .model-menu button { padding: 4px 6px 4px 8px; }
  .model-menu #modelList { display: flex; flex-direction: column; gap: 2px; }
  .model-menu #modelList button, .model-menu > button { width: 100%; }
  .model-menu .m-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
  .model-menu .m-slot { width: 18px; height: 18px; flex-shrink: 0; display: inline-flex; align-items: center; justify-content: center; }
  .model-menu .menu-div { height: 1px; background: var(--vscode-panel-border); margin: 4px 0; }
  .model-menu button { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .model-menu .chk { color: var(--m-spice); font-weight: 700; }
  .model-menu .m-row { display: inline-flex; align-items: center; gap: 6px; min-width: 0; flex: 1; overflow: hidden; }
  .m-ico { width: 13px; height: 13px; flex-shrink: 0; display: inline-flex; align-items: center; justify-content: center; }
  .model-menu .m-tag { flex-shrink: 0; font-size: 9.5px; opacity: 0.65; border: 1px solid var(--vscode-panel-border); border-radius: 999px; padding: 0 5px; }
  .model-menu .m-tag.new { color: #60a5fa; border-color: rgba(96,165,250,0.45); opacity: 0.95; }
  .model-menu .m-dl { opacity: 0.55; font-size: 11px; }
  .model-menu button:hover .m-dl { opacity: 1; color: var(--m-teal); }
  .model-menu .m-rm { opacity: 0; display: inline-flex; align-items: center; padding: 2px; border-radius: 4px; color: #f48771; transition: opacity 0.12s; }
  .model-menu button:hover .m-rm { opacity: 0.65; }
  .model-menu .m-rm:hover { opacity: 1 !important; background: rgba(244, 135, 113, 0.16); }
  .stats-grid { display: grid; grid-template-columns: auto 1fr; gap: 3px 10px; font-size: 11px; line-height: 1.45; }
  .stats-k { opacity: 0.65; white-space: nowrap; }
  .stats-v { font-family: var(--vscode-editor-font-family); word-break: break-word; }
  .stats-sec { grid-column: 1 / -1; font-size: 10px; text-transform: uppercase; letter-spacing: 0.05em; opacity: 0.55; margin-top: 4px; }
  .stat-bar-wrap { grid-column: 1 / -1; display: flex; flex-direction: column; gap: 3px; margin: 2px 0; }
  .stat-bar-track { height: 5px; border-radius: 999px; background: rgba(127,127,127,0.18); overflow: hidden; }
  .stat-bar-fill { height: 100%; border-radius: 999px; background: var(--m-teal); transition: width 0.25s; }
  .stat-bar-fill.warn { background: #e8b85a; }
  .stat-bar-fill.crit { background: #f48771; }
  .spark-svg { width: 100%; height: 26px; display: block; margin-top: 2px; }
  .mb-row { grid-column: 1 / -1; display: flex; flex-direction: column; gap: 2px; margin-top: 2px; }
  .mb-head { display: flex; justify-content: space-between; font-size: 10.5px; gap: 6px; }
  .mb-head span:last-child { opacity: 0.65; font-family: var(--vscode-editor-font-family); white-space: nowrap; }
  .composer-card.plan-mode {
    border-color: rgba(107, 191, 176, 0.34);
    background: rgba(107, 191, 176, 0.045);
  }
  .composer-card.auto-mode {
    border-color: rgba(217, 179, 108, 0.36);
    background: rgba(217, 179, 108, 0.055);
  }
  .mode-strip {
    display: flex; align-items: center; justify-content: space-between; gap: 6px;
    margin-bottom: 5px; padding: 0 2px;
  }
  .mode-seg {
    display: inline-flex; background: rgba(127, 127, 127, 0.12);
    border-radius: 999px; padding: 2px; gap: 2px;
  }
  .mode-seg button {
    border: none; border-radius: 999px; padding: 2px 9px; font-size: 10.5px;
    opacity: 0.65; font-weight: 500;
  }
  .mode-seg button.active {
    background: rgba(127, 127, 127, 0.28); color: var(--vscode-foreground); opacity: 1;
  }
  .mode-seg button.active.plan {
    background: rgba(107, 191, 176, 0.16); color: #7ec4b8; opacity: 1;
  }
  .mode-seg button.active.auto {
    background: rgba(217, 179, 108, 0.18); color: #d9b36c; opacity: 1;
  }
  body.vscode-light .mode-seg button.active.plan { color: #2f7d70; }
  body.vscode-light .mode-seg button.active.auto { color: var(--m-sand); }
  .done-foot {
    display: block; flex-shrink: 0; font-size: 10.5px; opacity: 0.55; padding: 2px 0 4px;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .done-foot::before { content: "✓"; color: var(--m-teal); font-weight: 700; margin-right: 6px; }
  .done-foot.stopped::before { content: "■"; color: var(--m-ember); font-size: 9px; }
  .done-foot.unfinished::before { content: "!"; color: var(--m-ember); font-weight: 700; }
  .card.ask-card {
    border-left: 2px solid var(--m-sand);
    background: color-mix(in srgb, var(--vscode-editor-background) 96%, var(--m-sand) 4%);
    padding: 10px 12px; gap: 8px;
  }
  .ask-label { font-size: 10px; text-transform: uppercase; letter-spacing: 0.06em; color: var(--m-sand); opacity: 0.85; font-weight: 600; }
  .ask-q { font-size: 12px; line-height: 1.5; }
  .ask-q p { margin: 0 0 4px; } .ask-q p:last-child { margin-bottom: 0; }
  .ask-input {
    flex: 1; min-width: 0; background: var(--vscode-input-background, var(--vscode-sideBar-background));
    color: var(--vscode-input-foreground, var(--vscode-foreground));
    border: 1px solid var(--vscode-panel-border); border-radius: 7px;
    padding: 6px 9px; font-family: inherit; font-size: 12px; outline: none;
  }
  .ask-input:focus { border-color: var(--m-sand); }
  .ask-reply-btn {
    border-radius: 7px; padding: 5px 11px; font-weight: 500;
    background: color-mix(in srgb, var(--m-sand) 22%, transparent);
    color: var(--m-sand); border: 1px solid color-mix(in srgb, var(--m-sand) 45%, transparent); opacity: 1;
  }
  .ask-reply-btn:hover { background: color-mix(in srgb, var(--m-sand) 32%, transparent); }
  .queue-bar { display: none; flex-direction: column; gap: 4px; margin-bottom: 6px; }
  .queue-bar.has { display: flex; }
  .queue-head {
    display: flex; align-items: center; gap: 5px; padding: 0 4px;
    font-size: 10px; text-transform: uppercase; letter-spacing: 0.05em; opacity: 0.5;
  }
  .queue-head svg { width: 11px; height: 11px; flex-shrink: 0; }
  .queue-item {
    display: flex; align-items: flex-start; gap: 6px;
    padding: 6px 6px 6px 10px; border-radius: 10px;
    background: var(--vscode-input-background); border: 1px dashed var(--vscode-panel-border);
  }
  .queue-item .q-text {
    flex: 1; min-width: 0; font-size: 12px; line-height: 1.45; opacity: 0.78;
    white-space: pre-wrap; word-break: break-word;
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
  }
  .queue-item .q-img { font-size: 10.5px; opacity: 0.55; white-space: nowrap; }
  .queue-item .q-acts { display: inline-flex; gap: 2px; flex-shrink: 0; opacity: 0; transition: opacity 0.12s; }
  .queue-item:hover .q-acts, .queue-item:focus-within .q-acts { opacity: 1; }
  .queue-item .q-acts button {
    width: 20px; height: 20px; min-width: 20px; padding: 0; border: none; border-radius: 5px;
    background: transparent; color: var(--vscode-foreground); opacity: 0.6;
    display: inline-flex; align-items: center; justify-content: center;
  }
  .queue-item .q-acts button:hover { opacity: 1; background: rgba(127, 127, 127, 0.18); }
  .queue-item .q-acts svg { width: 12px; height: 12px; }
  /* Live step: 1-line status bar; click to toggle the in-chat Worked drawer. No floating popup over chat. */
  .live-status { position: relative; cursor: pointer; }
  .live-status .live-caret { display: none; }
  .live-status .live-quote.detail { font-style: normal; font-variant-numeric: tabular-nums; opacity: 0.72; }
  .live-peek { display: none !important; }
  .live-peek .pk-head { display: none; }
  .live-peek .pk-cmd { white-space: pre-wrap; word-break: break-all; color: var(--m-teal); font-weight: 500; margin-bottom: 4px; }
  .live-peek .pk-out { white-space: pre-wrap; overflow-wrap: anywhere; opacity: 0.75; }
  .live-peek .pk-think { font-family: var(--vscode-font-family); font-size: 11.5px; font-style: italic; white-space: pre-wrap; overflow-wrap: anywhere; opacity: 0.75; }
  /* Stall watchdog bar */
  .stall-bar { display: none; align-items: center; gap: 8px; margin-bottom: 6px; padding: 6px 8px 6px 10px; border-radius: 10px;
    font-size: 11.5px; border: 1px solid color-mix(in srgb, var(--m-ember) 55%, transparent);
    background: color-mix(in srgb, var(--m-ember) 10%, transparent); }
  .stall-bar.on { display: flex; }
  .stall-bar .st-text { flex: 1; min-width: 0; }
  .stall-bar button, .queue-head .q-ctl { border-radius: 6px; padding: 2px 9px; font-size: 11px; background: transparent;
    color: var(--m-sand); border: 1px solid color-mix(in srgb, var(--m-sand) 45%, transparent); text-transform: none; letter-spacing: 0; }
  .stall-bar button:hover, .queue-head .q-ctl:hover { background: color-mix(in srgb, var(--m-sand) 18%, transparent); }
  .queue-head .q-ctl { margin-left: 4px; padding: 1px 8px; font-size: 10.5px; opacity: 1; }
  .queue-head .q-spacer { flex: 1; }
  .queue-bar.paused .queue-head { opacity: 0.85; }
  .queue-item .q-mode { flex-shrink: 0; width: 46px; height: 18px; padding: 0; border-radius: 9px; font-size: 10px; margin-top: 1px;
    background: transparent; border: 1px solid var(--vscode-panel-border); color: var(--vscode-foreground); opacity: 0.7; }
  .queue-item .q-mode.steer { color: var(--m-sand); border-color: color-mix(in srgb, var(--m-sand) 55%, transparent); opacity: 1; }
  .cmd-why { font-size: 11px; opacity: 0.7; margin: 2px 0 0; }
  .done-foot .acts-bad { color: var(--m-ember); }
</style>
</head>
<body class="${railCls}">
  <div class="turn-rail" id="turnRail"><div class="turn-dots" id="turnDots"></div>
    <button class="jump-latest" id="jumpLatest" title="Jump to latest" aria-label="Jump to latest"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3.5 6 8 10.5 12.5 6"/></svg></button>
  </div>
  <div id="log"></div>
  <div class="lightbox" id="lightbox"><img alt=""></div>
  <div class="live-status" id="liveStatus">
    <svg class="work-icon active" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="butt"><g transform="rotate(-45 12 12)"><path d="M22 7 H10 Q7 7 7 10 V17"/><path d="M2 17 H14 Q17 17 17 14 V7"/></g></svg>
    <div class="live-lines">
      <span class="live-act" id="liveAction">Thinking</span>
      <span class="live-quote" id="liveLabel"></span>
    </div>
    <span class="live-time" id="liveTime"></span>
    <svg class="live-caret" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 10l4-4 4 4"/></svg>
    <div class="live-peek" id="livePeek"></div>
  </div>
  <div class="composer-wrap">
    <div class="ctx-menu" id="ctxMenu">
      <div class="ctx-menu-title">Add Context</div>
      <button id="addFileBtn">Active file</button>
      <button id="addSelBtn">Selection</button>
      <button id="pickFileBtn">Pick file...</button>
      <button id="addDiffBtn">Git diff (uncommitted)</button>
      <button id="pickImgBtn">Attach image...</button>
    </div>
    <div class="ctx-menu model-menu" id="modelMenu">
      <div class="ctx-menu-title">Model · Local</div>
      <div id="modelList"></div>
      <div class="menu-div"></div>
      <button id="menuUnloadBtn"><span>Unload GPU</span></button>
    </div>
    <div class="stall-bar" id="stallBar"><span class="st-text" id="stallText"></span><button id="stallRetry" title="Cancel this model request and send it again">Retry step</button><button id="stallStop">Stop</button></div>
    <div class="queue-bar" id="queueBar"></div>
    <div class="mode-strip">
      <div class="mode-seg" title="Switch Ask / Edit / Auto mode (Shift+Tab)">
        <button id="askModeBtn" title="Read-only: explain &amp; plan without editing files">Ask</button>
        <button id="editModeBtn" class="active" title="Safe default: asks before editing files or running commands">Edit</button>
        <button id="autoModeBtn" title="Auto-applies file edits &amp; safe tests; still asks before shell commands">Auto</button>
      </div>
      <span class="ghost-pill" id="ghostPill" title="Nothing saved" role="status">
        <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"><path d="M2.5 14V7.5a5.5 5.5 0 0 1 11 0V14c-.9.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0z" fill="currentColor" fill-opacity=".16"/><ellipse cx="6" cy="7.6" rx="1" ry="1.3" fill="currentColor" stroke="none"/><ellipse cx="10" cy="7.6" rx="1" ry="1.3" fill="currentColor" stroke="none"/></svg><span>Ghost chat</span>
      </span>
      <span class="ctx-usage" id="ctxUsage" title="Context window usage"></span>
    </div>
    <div class="usage-pop" id="usagePop" role="dialog" aria-label="Usage"></div>
    <div class="allow-pop" id="allowPop" role="dialog" aria-label="Allowed commands">
      <div class="up-head"><strong>Allowed commands</strong><span class="al-count" id="allowCount">0</span>
        <span class="up-acts" style="margin-left:auto;"><button id="allowClose" title="Close (Esc)" aria-label="Close"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8"/></svg></button></span></div>
      <p class="al-hint">Run without asking. <code>make</code> also covers <code>make test</code>.</p>
      <div class="al-add"><input id="allowInput" type="text" spellcheck="false" autocomplete="off" placeholder="e.g. docker compose ps" aria-label="Command prefix to allow"><button id="allowAddBtn">Add</button></div>
      <div class="al-tags" id="allowTags" aria-live="polite"></div>
      <div class="al-foot"><span class="al-status" id="allowStatus"></span><button class="al-all" id="allowAll">All settings…</button></div>
    </div>
    <div class="worker-pop" id="workerPop" role="dialog" aria-label="Worker output"></div>
    <div class="composer-card" id="composerCard">
      <div class="img-bar" id="imgBar"></div>
      <textarea id="input" placeholder="Ask mentat... (Ctrl+V to paste screenshot)"></textarea>
      <div class="composer-bar">
        <button id="addCtxBtn" class="icon-btn" title="Add context (file or selection)">
          <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M8 3v10M3 8h10"/></svg>
        </button>
        <button id="serverBtn" class="local-pill" title="Switch local model">
          <span class="m-ico" id="modelIconEl"></span><span class="model-name" id="modelBadge">gemma4:12b</span><svg class="chev" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 4.5l3 3 3-3"/></svg>
        </button>
        <button id="stopBtn" class="icon-btn" title="Stop current run (Esc)">
          <svg viewBox="0 0 16 16" fill="currentColor"><rect x="4" y="4" width="8" height="8" rx="1.5"/></svg>
        </button>
        <button id="sendBtn" class="icon-btn" title="Send (Enter)">
          <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 8h9.5M8.5 4l4 4-4 4"/></svg>
        </button>
      </div>
    </div>
  </div>
<script nonce="${nonce}">
  const vscode = acquireVsCodeApi();
  const log = document.getElementById("log");
  const turnRail = document.getElementById("turnRail");
  const turnDots = document.getElementById("turnDots");
${RAIL_JS}
  // One dot per turn; past what fits in ~70% of the panel height, each dot stands for a range of turns.
  function syncTurnRail() {
    const turns = Array.from(log.querySelectorAll(".msg.user"));
    const n = turns.length;
    turnRail.classList.toggle("on", n >= 2);
    if (n < 2) { turnDots.innerHTML = ""; turnDots.dataset.key = ""; return; }
    const maxDots = Math.max(8, Math.floor((window.innerHeight * 0.7) / 9));
    const per = Math.ceil(n / maxDots);
    const key = n + ":" + per;
    if (turnDots.dataset.key !== key) {
      turnDots.dataset.key = key;
      turnDots.innerHTML = "";
      for (let a = 0; a < n; a += per) {
        const b = Math.min(n, a + per) - 1;
        const d = document.createElement("button");
        d.className = "turn-dot" + (per > 1 ? " range" : "");
        d.title = per > 1 ? "Jump to turns " + (a + 1) + "–" + (b + 1) : "Jump to turn " + (a + 1);
        d.onclick = () => {
          const t = log.querySelectorAll(".msg.user")[a];
          if (t) t.scrollIntoView({ behavior: "smooth", block: "start" });
        };
        turnDots.appendChild(d);
      }
    }
    const mid = log.scrollTop + log.clientHeight * 0.35;
    let activeIdx = 0;
    if (log.scrollHeight - log.scrollTop - log.clientHeight <= 4) {
      activeIdx = n - 1;
    } else {
      for (let i = 0; i < n; i++) { if (turns[i].offsetTop <= mid) activeIdx = i; else break; }
    }
    const activeDot = Math.floor(activeIdx / per);
    if (document.body.classList.contains("rail-worm")) shapeWorm(turnDots.children);
    Array.from(turnDots.children).forEach((d, i) => d.classList.toggle("active", i === activeDot));
  }
  let railRaf = 0;
  function syncTurnRailSoon() {
    if (railRaf) return;
    railRaf = requestAnimationFrame(() => { railRaf = 0; syncTurnRail(); });
  }
  window.addEventListener("resize", syncTurnRailSoon);
  const input = document.getElementById("input");
  const composerCard = document.getElementById("composerCard");
  const askModeBtn = document.getElementById("askModeBtn");
  const editModeBtn = document.getElementById("editModeBtn");
  const autoModeBtn = document.getElementById("autoModeBtn");
  let curMode = "edit";
  const queueBar = document.getElementById("queueBar");
  let queuedTasks = [];
  const Q_EDIT_SVG = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M10.5 2.5l3 3L6 13H3v-3z"/></svg>';
  const Q_DEL_SVG = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8"/></svg>';
  const Q_CLOCK_SVG = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><circle cx="8" cy="8" r="6"/><path d="M8 5v3l2 1.5"/></svg>';
  // Queue: "Steer" items go to the model at its next step (after the current tool or reply); "After" items
  // wait until the run ends. Stop pauses the queue instead of clearing it.
  let queuePaused = false;
  let qSeq = 0;
  function postSteer(t) { t.sent = true; vscode.postMessage({ type: "steer", id: t.id, text: t.text, images: t.images }); }
  function unsteer(t) { if (t.sent) { t.sent = false; vscode.postMessage({ type: "unsteer", id: t.id }); } }
  function sendNextQueued() {
    const next = queuedTasks.shift();
    if (!next) return;
    renderQueue();
    resetAssistant();
    autoScroll = true;
    addUserMsg(next.text, next.images);
    setBusy(true);
    ensureWork();
    vscode.postMessage({ type: "task", text: next.text, images: next.images });
  }
  function renderQueue() {
    queueBar.classList.toggle("has", queuedTasks.length > 0);
    queueBar.classList.toggle("paused", queuePaused && queuedTasks.length > 0);
    queueBar.innerHTML = "";
    if (!queuedTasks.length) { queuePaused = false; return; }
    const head = document.createElement("div");
    head.className = "queue-head";
    head.innerHTML = Q_CLOCK_SVG;
    const label = document.createElement("span");
    const n = queuedTasks.length;
    label.textContent = queuePaused ? "Paused · " + n + " queued" : (n === 1 ? "Queued" : n + " queued");
    head.appendChild(label);
    if (queuePaused && !busy) {
      const sp = document.createElement("span"); sp.className = "q-spacer"; head.appendChild(sp);
      const one = document.createElement("button"); one.className = "q-ctl"; one.textContent = "Send next";
      one.title = "Send the first queued message, keep the rest paused";
      one.onclick = () => sendNextQueued();
      const all = document.createElement("button"); all.className = "q-ctl"; all.textContent = "Resume";
      all.title = "Send queued messages one after another again";
      all.onclick = () => { queuePaused = false; sendNextQueued(); };
      head.append(one, all);
    }
    queueBar.appendChild(head);
    queuedTasks.forEach((t, i) => {
      const row = document.createElement("div");
      row.className = "queue-item";
      const mode = document.createElement("button");
      mode.className = "q-mode" + (t.mode === "steer" ? " steer" : "");
      mode.textContent = t.mode === "steer" ? "Steer" : "After";
      mode.title = t.mode === "steer"
        ? "Steer: mentat reads this at its next step, without waiting for the run to end. Click to send after instead."
        : "After: sends when mentat finishes. Click to steer the current run with it.";
      mode.onclick = () => {
        if (t.mode === "steer") { unsteer(t); t.mode = "after"; }
        else { t.mode = "steer"; if (busy && !queuePaused) postSteer(t); }
        renderQueue();
      };
      row.appendChild(mode);
      const txt = document.createElement("div");
      txt.className = "q-text";
      txt.textContent = t.text || "Image";
      txt.title = t.text || "";
      row.appendChild(txt);
      if (t.images && t.images.length) {
        const im = document.createElement("span");
        im.className = "q-img";
        im.textContent = t.images.length === 1 ? "+1 image" : "+" + t.images.length + " images";
        row.appendChild(im);
      }
      const acts = document.createElement("span");
      acts.className = "q-acts";
      const edit = document.createElement("button");
      edit.title = "Edit (moves it back to the input)";
      edit.innerHTML = Q_EDIT_SVG;
      edit.onclick = () => {
        unsteer(t);
        queuedTasks.splice(i, 1);
        input.value = t.text || "";
        pendingImages = pendingImages.concat(t.images || []);
        renderImgBar();
        renderQueue();
        syncSendState();
        input.focus();
      };
      const del = document.createElement("button");
      del.title = "Remove from queue";
      del.innerHTML = Q_DEL_SVG;
      del.onclick = () => { unsteer(t); queuedTasks.splice(i, 1); renderQueue(); };
      acts.appendChild(edit);
      acts.appendChild(del);
      row.appendChild(acts);
      queueBar.appendChild(row);
    });
  }
  const sendBtn = document.getElementById("sendBtn");
  const stopBtn = document.getElementById("stopBtn");
  const liveStatus = document.getElementById("liveStatus");
  const liveAction = document.getElementById("liveAction");
  const liveLabel = document.getElementById("liveLabel");
  const liveTime = document.getElementById("liveTime");
  function fmtElapsed(sec) { return sec < 60 ? sec + "s" : Math.floor(sec / 60) + "m " + String(sec % 60).padStart(2, "0") + "s"; }
  function setQuote(q) { liveLabel.textContent = q; liveLabel.title = q; }
  let curAction = "Thinking";
  // ---- live step: phase + detail from the agent's progress events, peek panel, stall watchdog ----
  const livePeek = document.getElementById("livePeek");
  const stallBar = document.getElementById("stallBar");
  const stallText = document.getElementById("stallText");
  let lastEventAt = Date.now();
  let runStart = 0, lastProgress = null, lastProgressAt = 0, curPhase = "", stopping = false;
  let thinkTail = "", toolCmd = "", toolName = "", toolOut = [];
  let peekOpen = false;
  liveStatus.classList.toggle("peek-open", peekOpen);
  const workerPop = document.getElementById("workerPop");
  let wpSize = (vscode.getState() && vscode.getState().wpSize) || "s";
  function applyWpSize(sz) {
    wpSize = sz;
    workerPop.classList.toggle("sz-m", sz === "m");
    workerPop.classList.toggle("sz-l", sz === "l");
    vscode.setState(Object.assign({}, vscode.getState() || {}, { wpSize: sz }));
  }
  applyWpSize(wpSize);
  liveStatus.title = "Click to inspect worker output";
  liveStatus.onclick = (e) => {
    e.stopPropagation();
    workerPop.classList.toggle("open");
    if (workerPop.classList.contains("open")) renderPeek(true);
  };
  document.addEventListener("click", (e) => {
    if (workerPop.classList.contains("open") && !workerPop.contains(e.target) && !liveStatus.contains(e.target)) {
      workerPop.classList.remove("open");
    }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") workerPop.classList.remove("open");
  });
  const PHASES = { reading: "Reading context", loading: "Loading model", thinking: "Thinking", writing: "Writing",
    drafting: "Drafting tool call", compacting: "Compacting" };
  function kTok(n) { n = Number(n) || 0; return n >= 1000 ? (n / 1000).toFixed(1) + "k" : String(n); }
  function setDetail(t) { liveLabel.classList.add("detail"); liveLabel.textContent = t; liveLabel.title = t; }
  function detailFor(p) {
    if (p.phase === "reading" || p.phase === "loading") return "~" + kTok(p.prompt_est) + " tokens of context";
    if (p.phase === "thinking") return kTok(p.tokens) + " tok";
    if (p.phase === "writing") return kTok(p.tokens) + " tok · " + p.tok_s + " tok/s";
    if (p.phase === "drafting") return "~" + kTok(p.draft_est) + " tokens so far" + (p.gpu !== null && p.gpu !== undefined ? " · GPU " + p.gpu + "%" : "") + " · not streamed by Ollama";
    if (p.phase === "compacting") return "summarizing the chat to free context";
    return "";
  }
  let peekRaf = 0;
  function ensureWorkerPopShell() {
    if (workerPop.dataset.shell) return;
    workerPop.dataset.shell = "1";
    const szBtn = (k, lbl) => '<button class="wp-sz" data-sz="' + k + '" title="Height: ' + lbl + '">' + lbl + "</button>";
    workerPop.innerHTML = '<div class="wp-head"><span class="wp-title"><svg class="work-icon active" style="width:12px;height:12px;" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="butt"><g transform="rotate(-45 12 12)"><path d="M22 7 H10 Q7 7 7 10 V17"/><path d="M2 17 H14 Q17 17 17 14 V7"/></g></svg><span class="wp-title-text">fedaykin</span></span>'
      + '<span class="wp-acts">' + szBtn("s", "S") + szBtn("m", "M") + szBtn("l", "L")
      + '<button class="wp-close" title="Close" aria-label="Close">✕</button></span></div>'
      + '<div class="wp-body"></div>';
    workerPop.querySelectorAll(".wp-sz").forEach((b) => {
      b.onclick = (ev) => { ev.stopPropagation(); applyWpSize(b.getAttribute("data-sz")); syncWpSzBtns(); };
    });
    workerPop.querySelector(".wp-close").onclick = (ev) => { ev.stopPropagation(); workerPop.classList.remove("open"); };
    syncWpSzBtns();
  }
  function syncWpSzBtns() {
    workerPop.querySelectorAll(".wp-sz").forEach((b) => b.classList.toggle("active", b.getAttribute("data-sz") === wpSize));
  }
  function renderPeekNow(force) {
    if (!workerPop.classList.contains("open")) return;
    ensureWorkerPopShell();
    const esc = (x) => escHtml(String(x || ""));
    let title = "Worker";
    let body = "";
    if (curPhase === "tool" && toolCmd) {
      title = "Running command";
      body = '<div class="wp-cmd">$ ' + esc(toolCmd) + "</div>"
        + (toolOut.length ? '<div class="wp-out">' + esc(toolOut.slice(-40).join("\\n")) + "</div>" : '<div class="wp-out">Waiting for output...</div>');
    } else if (curPhase === "thinking" && thinkTail.trim()) {
      title = "Thinking";
      body = '<div class="msg assistant wp-think">' + renderMarkdown(thinkTail.slice(-3000), true) + "</div>";
    } else if (curPhase === "drafting" && lastProgress) {
      title = "Drafting tool call";
      body = '<div class="msg assistant wp-think">Estimated ~' + kTok(lastProgress.draft_est) + " tokens at " + lastProgress.tok_s + " tok/s"
        + (lastProgress.gpu !== null && lastProgress.gpu !== undefined ? ", GPU " + lastProgress.gpu + "% busy." : ".") + "</div>";
    } else if (thinkTail.trim()) {
      title = curAction || "Worker";
      body = '<div class="msg assistant wp-think">' + renderMarkdown(thinkTail.slice(-3000), true) + "</div>";
    } else {
      title = curAction || "Worker";
      body = '<div class="msg assistant wp-think">' + esc(liveLabel.textContent || "Working...") + "</div>";
    }
    const key = title + "|" + body;
    if (!force && workerPop.dataset.key === key) return;
    workerPop.dataset.key = key;
    const titleEl = workerPop.querySelector(".wp-title-text");
    if (titleEl && titleEl.textContent !== "fedaykin · " + title) titleEl.textContent = "fedaykin · " + title;
    const bodyEl = workerPop.querySelector(".wp-body");
    if (bodyEl) {
      const wasAtBottom = (bodyEl.scrollHeight - bodyEl.scrollTop - bodyEl.clientHeight) < 28;
      bodyEl.innerHTML = body;
      if (wasAtBottom) bodyEl.scrollTop = bodyEl.scrollHeight;
    }
  }
  function renderPeek(force) {
    if (!workerPop.classList.contains("open")) return;
    if (force) { renderPeekNow(true); return; }
    if (peekRaf) return;
    peekRaf = requestAnimationFrame(() => { peekRaf = 0; renderPeekNow(false); });
  }
  const STALL_GPU_S = 45, STALL_NOGPU_S = 150, NO_UPDATES_S = 25;
  function checkStall() {
    let why = "";
    const now = Date.now();
    const modelPhase = curPhase && curPhase !== "tool" && curPhase !== "person";
    if (busy && !stopping && curPhase !== "tool" && curPhase !== "person" && now - lastEventAt > 60000) {
      why = "No updates from mentat for " + fmtElapsed(Math.round((now - lastEventAt) / 1000)) + ". It may have lost its connection.";
    } else if (busy && !stopping && modelPhase && lastProgress) {
      const p = lastProgress;
      const silent = p.silent + (now - lastProgressAt) / 1000;
      if (now - lastProgressAt > NO_UPDATES_S * 1000) why = "No updates from mentat for " + fmtElapsed(Math.round((now - lastProgressAt) / 1000)) + ".";
      else if (p.gpu !== null && p.gpu !== undefined && p.gpu < 10 && silent >= STALL_GPU_S) why = "No output for " + fmtElapsed(Math.round(silent)) + " and the GPU is idle. The model may be stuck.";
      else if ((p.gpu === null || p.gpu === undefined) && silent >= STALL_NOGPU_S) why = "No output for " + fmtElapsed(Math.round(silent)) + ". It may be drafting a big tool call, or stuck.";
    }
    stallBar.classList.toggle("on", !!why);
    if (why) stallText.textContent = why;
  }
  document.getElementById("stallRetry").onclick = () => { vscode.postMessage({ type: "retry" }); lastProgressAt = Date.now(); stallBar.classList.remove("on"); };
  document.getElementById("stallStop").onclick = () => stopBtn.click();
  const TOOL_LABELS = { run_command: "Running command", read_file: "Reading file", list_files: "Listing files", search: "Searching",
    write_file: "Writing file", append_file: "Appending to file", replace_in_file: "Editing file", ask_specialist: "Asking specialist" };
  function waitingOnPerson() { curPhase = "person"; curAction = "Waiting for you"; renderLive(); }
  function personAnswered() { if (curPhase === "person") { curPhase = "tool"; curAction = TOOL_LABELS[toolName] || "Working"; toolOut = []; } }
  function renderLive() {
    if (!busy) return;
    liveTime.textContent = fmtElapsed(Math.max(1, Math.round((Date.now() - (runStart || Date.now())) / 1000)));
    if (stopping) { liveAction.textContent = "Stopping"; setDetail("cancelling the current step"); }
    else if (lastProgress && curPhase !== "tool" && Date.now() - lastProgressAt < 4000) {
      liveAction.textContent = PHASES[lastProgress.phase] || "Working";
      setDetail(detailFor(lastProgress));
    } else {
      liveAction.textContent = curAction;
      if (liveLabel.classList.contains("detail")) { liveLabel.classList.remove("detail"); setQuote(pickQuote()); }
    }
    renderPeek();
    checkStall();
  }
  setInterval(renderLive, 1000);
  function actionsSummary(acts) {
    if (!Array.isArray(acts) || !acts.length) return null;
    const cmds = acts.filter((a) => a.kind !== "edit"), edits = acts.filter((a) => a.kind === "edit");
    const bad = (xs, st) => xs.filter((a) => a.status === st).length;
    const parts = [];
    if (cmds.length) {
      let t = cmds.length + (cmds.length === 1 ? " command" : " commands");
      const f = bad(cmds, "failed") + bad(cmds, "timed out"), d = bad(cmds, "declined");
      if (f) t += ", " + f + " failed";
      if (d) t += ", " + d + " not run";
      parts.push({ t, bad: f + d > 0 });
    }
    if (edits.length) {
      const ok = edits.filter((a) => a.status === "ok").length;
      parts.push({ t: ok + (ok === 1 ? " edit" : " edits") + (ok < edits.length ? ", " + (edits.length - ok) + " rejected" : ""), bad: ok < edits.length });
    }
    const mark = { ok: "✓", failed: "✗", "timed out": "✗", declined: "–", stopped: "■" };
    const title = acts.map((a) => (mark[a.status] || "·") + " " + a.what + (a.status !== "ok" ? "  (" + a.detail + ")" : "")).join("\\n");
    return { parts, title };
  }
  function addFoot(prefix, acts) {
    const foot = document.createElement("div");
    foot.className = "done-foot" + (prefix === "Stopped" ? " stopped" : prefix === "Not finished" ? " unfinished" : "");
    foot.appendChild(document.createTextNode(prefix + " · " + new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })));
    const sum = actionsSummary(acts);
    if (sum) {
      foot.title = "Actions taken (from the real tool results):\\n" + sum.title;
      sum.parts.forEach((p) => {
        foot.appendChild(document.createTextNode(" · "));
        const s = document.createElement("span");
        if (p.bad) s.className = "acts-bad";
        s.textContent = p.t;
        foot.appendChild(s);
      });
    }
    log.appendChild(foot);
    scroll();
  }
  const ctxUsage = document.getElementById("ctxUsage");
  const usagePop = document.getElementById("usagePop");
  let wantUsagePop = false;
  ctxUsage.onclick = (e) => {
    e.stopPropagation();
    if (usagePop.classList.contains("open")) { usagePop.classList.remove("open"); return; }
    wantUsagePop = true;
    vscode.postMessage({ type: "stats" });
  };
  document.addEventListener("click", (e) => {
    if (usagePop.classList.contains("open") && !usagePop.contains(e.target)) usagePop.classList.remove("open");
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") usagePop.classList.remove("open"); });
  // ---- Allowed commands manager (mentat.allowCommands) ----
  const allowPop = document.getElementById("allowPop");
  const allowTags = document.getElementById("allowTags");
  const allowInput = document.getElementById("allowInput");
  const allowStatus = document.getElementById("allowStatus");
  let allowItems = [];
  const X_ICON = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8"/></svg>';
  function renderAllow() {
    document.getElementById("allowCount").textContent = String(allowItems.length);
    allowTags.innerHTML = "";
    if (!allowItems.length) {
      const em = document.createElement("span");
      em.className = "al-empty";
      em.textContent = "No extra commands yet.";
      allowTags.appendChild(em);
      return;
    }
    allowItems.forEach((cmd, i) => {
      const tag = document.createElement("span");
      tag.className = "al-tag";
      tag.title = cmd;
      const label = document.createElement("span");
      label.textContent = cmd;
      const rm = document.createElement("button");
      rm.innerHTML = X_ICON;
      rm.title = "Remove " + cmd;
      rm.setAttribute("aria-label", "Remove " + cmd);
      rm.onclick = (e) => {
        e.stopPropagation();
        allowItems.splice(i, 1);
        saveAllow("Removed " + cmd);
      };
      tag.append(label, rm);
      allowTags.appendChild(tag);
    });
  }
  function saveAllow(note) {
    renderAllow();
    allowStatus.textContent = note + " · saving…";
    allowStatus.classList.remove("saved");
    vscode.postMessage({ type: "set_allow", items: allowItems.slice() });
  }
  function addAllow() {
    const fresh = [];
    for (const raw of allowInput.value.split(/[\\n,]/)) {
      const c = raw.trim().replace(/\\s+/g, " ");
      if (!c) continue;
      const at = allowItems.indexOf(c);
      if (at >= 0) {
        const el = allowTags.children[at];
        if (el) { el.classList.add("flash"); el.scrollIntoView({ block: "nearest" }); setTimeout(() => el.classList.remove("flash"), 700); }
      } else if (!fresh.includes(c)) fresh.push(c);
    }
    allowInput.value = "";
    allowInput.focus();
    if (!fresh.length) return;
    allowItems.push(...fresh);
    saveAllow("Added " + fresh.join(", "));
    allowTags.scrollTop = allowTags.scrollHeight;
  }
  function openAllow() {
    usagePop.classList.remove("open");
    allowStatus.textContent = "";
    allowStatus.classList.remove("saved");
    allowPop.classList.add("open");
    setTimeout(() => allowInput.focus(), 0);
  }
  document.getElementById("allowAddBtn").onclick = addAllow;
  allowInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); addAllow(); }
  });
  document.getElementById("allowClose").onclick = () => allowPop.classList.remove("open");
  document.getElementById("allowAll").onclick = () => vscode.postMessage({ type: "open_settings" });
  allowPop.addEventListener("click", (e) => e.stopPropagation());
  document.addEventListener("click", () => allowPop.classList.remove("open"));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && allowPop.classList.contains("open")) { allowPop.classList.remove("open"); input.focus(); } });
  renderAllow();
  const AUTO_COMPACT_PCT = 85; // mirrors agent.py auto-compact threshold
  let ctxTotal = 32768, ctxEstimate = 0;
  // Always show the ring (0% before the first turn) so the usage popover is reachable any time.
  function setRing(used, estimated) {
    const total = ctxTotal;
    const pct = Math.min(1, Math.max(0, used / total));
    const pctInt = Math.round(pct * 100);
    const circ = 2 * Math.PI * 5.2;
    const dash = (circ * (1 - pct)).toFixed(2);
    const usedStr = used >= 1000 ? (used / 1000).toFixed(1) + "k" : String(used);
    ctxUsage.title = (estimated ? "Context (estimated): ~" : "Context: ") + usedStr + " / " + Math.round(total / 1024) + "k (" + pctInt + "%) — click for usage";
    ctxUsage.innerHTML = '<svg class="ctx-ring" viewBox="0 0 14 14"><circle class="bg" cx="7" cy="7" r="5.2"/>'
      + (used > 0 ? '<circle class="fg" cx="7" cy="7" r="5.2" stroke-dasharray="' + circ.toFixed(2) + '" stroke-dashoffset="' + dash + '"/>' : "")
      + "</svg><span>" + (estimated ? "~" : "") + pctInt + "%</span>";
    ctxUsage.className = "ctx-usage" + (pct >= 0.85 ? " crit" : pct >= 0.7 ? " warn" : "");
  }
  setRing(0, false);
  function fmtTok(n) { n = Number(n) || 0; return n >= 1000 ? (n / 1000).toFixed(n >= 10000 ? 0 : 1) + "k" : String(n); }
  function renderUsagePop(s) {
    const estimated = !(Number(s.prompt_tokens) > 0) && ctxEstimate > 0;
    const used = estimated ? ctxEstimate : (Number(s.prompt_tokens) || 0), total = Number(s.context) || ctxTotal;
    const pct = total ? Math.min(100, Math.round(100 * used / total)) : 0;
    const cAt = Number(s.compact_at_pct) || AUTO_COMPACT_PCT;
    const fillCls = pct >= cAt ? "fill crit" : pct >= 70 ? "fill warn" : "fill";
    const row = (k, v) => '<div class="up-row"><span class="k">' + escHtml(k) + '</span><span class="v">' + escHtml(String(v)) + "</span></div>";
    const h = s.historic || {};
    const icoCompact = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 2.5 8 5.5 11 2.5M5 13.5 8 10.5 11 13.5M2.5 8h11"/></svg>';
    const icoStats = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M1.5 8.5h3l2-5 3 9 2-4h3"/></svg>';
    let html = '<div class="up-head"><strong>Usage</strong><span class="up-model">' + escHtml(s.model || "") + "</span>"
      + '<span class="up-acts"><button id="upCompact" title="Compact now: summarize older messages to free context" aria-label="Compact now">' + icoCompact + "</button>"
      + '<button id="upDetails" title="Stats for Nerds: full details in the chat" aria-label="Stats for Nerds">' + icoStats + "</button></span></div>";
    if (total) {
      html += row("Context window" + (estimated ? " (est.)" : ""), (estimated ? "~" : "") + fmtTok(used) + " / " + fmtTok(total) + " · " + pct + "%")
        + '<div class="up-bar"><div class="' + fillCls + '" style="width:' + pct + '%"></div><div class="tick" style="left:calc(' + cAt + '% - 1px)" title="Auto-compact"></div></div>'
        + '<div class="up-note">Auto-compacts at ' + cAt + "% (" + fmtTok(total * cAt / 100) + " tokens)</div>";
    }
    html += '<div class="up-sec">This chat</div>'
      + row("Output tokens", fmtTok(s.total_eval_tokens))
      + row("Turns · tools · edits", (s.turns || 0) + " · " + (s.tool_calls || 0) + " · " + (s.files_edited || 0));
    if (s.last_tok_s) html += (row("Speed", s.last_tok_s + " tok/s" + (s.last_prefill_s ? " · prefill " + s.last_prefill_s + "s" : "")));
    const v = s.vram;
    const loaded = Array.isArray(s.loaded) ? s.loaded : null;
    if (v || loaded) {
      html += '<div class="up-sep"></div><div class="up-sec">GPU</div>';
      if (v) {
        const vp = Math.min(100, Math.round(100 * v.used_mb / v.total_mb));
        html += row("VRAM in use (all apps)", (v.used_mb / 1024).toFixed(1) + " / " + (v.total_mb / 1024).toFixed(1) + " GB · " + vp + "%")
          + '<div class="up-bar"><div class="' + (vp >= 90 ? "fill crit" : vp >= 75 ? "fill warn" : "fill") + '" style="width:' + vp + '%"></div></div>'
          + (v.name ? '<div class="up-note">' + escHtml(String(v.name).replace(/^NVIDIA (GeForce )?/, "")) + "</div>" : "");
      }
      if (loaded) {
        const left = (u) => {
          const m = String(u || "").replace(/ from now$/, "");
          return m && !/forever|stopping/i.test(m) ? " · unloads in " + m : (/forever/i.test(m) ? " · kept loaded" : "");
        };
        const mine = loaded.find((m) => m.name === s.model);
        html += row(s.model, mine ? "loaded · " + mine.size + left(mine.until) : "unloaded (idle)");
        if (!mine) html += '<div class="up-note">Loads into the GPU on your next message.</div>';
        for (const m of loaded.filter((x) => x.name !== s.model)) {
          html += row(m.name + " (other)", m.size + left(m.until));
        }
      }
    }
    if (h.turns) {
      html += '<div class="up-sep"></div><div class="up-sec">All time</div>'
        + row("Output tokens", fmtTok(h.total_eval_tokens)) + row("Turns", h.turns)
        + (h.peak_tok_s ? row("Peak speed", h.peak_tok_s + " tok/s") : "");
    }
    usagePop.innerHTML = html;
    usagePop.classList.add("open");
    document.getElementById("upCompact").onclick = () => { usagePop.classList.remove("open"); vscode.postMessage({ type: "compact" }); };
    document.getElementById("upDetails").onclick = () => { usagePop.classList.remove("open"); vscode.postMessage({ type: "stats" }); };
  }
  const imgBar = document.getElementById("imgBar");
  const modelBadge = document.getElementById("modelBadge");
  const modelIconEl = document.getElementById("modelIconEl");
  function modelIcon(n) {
    const low = String(n || "").toLowerCase();
    if (low.includes("gemma") || low.includes("gemini")) {
      return '<svg class="m-ico" viewBox="0 0 24 24" fill="none"><path d="M12 2C12.6 7.5 16.5 11.4 22 12C16.5 12.6 12.6 16.5 12 22C11.4 16.5 7.5 12.6 2 12C7.5 11.4 11.4 7.5 12 2Z" fill="#60a5fa"/></svg>';
    }
    if (low.includes("qwen")) {
      return '<svg class="m-ico" viewBox="0 0 24 24" fill="none"><path d="M12 2.5L19.8 7V17L12 21.5L4.2 17V7L12 2.5Z" stroke="#a78bfa" stroke-width="2" fill="rgba(167,139,250,0.18)"/><path d="M12 7L16.2 12L12 17L7.8 12L12 7Z" fill="#c4b5fd"/></svg>';
    }
    if (low.includes("gpt")) {
      return '<svg class="m-ico" viewBox="0 0 24 24" fill="none" stroke="var(--m-teal)" stroke-width="1.9"><circle cx="12" cy="12" r="8.5"/><path d="M12 3.5v17M4.6 7.8l14.8 8.4M19.4 7.8L4.6 16.2" opacity="0.85"/><circle cx="12" cy="12" r="2.6" fill="var(--vscode-editor-background)"/></svg>';
    }
    return '<svg class="m-ico" viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="6" fill="#9ca3af"/></svg>';
  }
  modelIconEl.innerHTML = modelIcon(modelBadge.textContent);
  let pendingImages = [];
  const promptHistory = [];
  let histIdx = -1;
  let isPlan = false;
  let busy = false;
  let curAssistant = null;
  let curBody = null;
  let curRaw = "";
  let curWork = null;
  let curWorkSum = null;
  let curWorkLabel = null;
  let curWorkIcon = null;
  let curWorkBody = null;
  let curThinkEl = null;
  let workStart = 0;
  let workTimer = null;

  let autoScroll = true;
  const jumpLatest = document.getElementById("jumpLatest");
  function syncJumpLatest() {
    const away = log.scrollHeight - log.scrollTop - log.clientHeight;
    jumpLatest.classList.toggle("on", away > 120);
  }
  jumpLatest.onclick = () => { autoScroll = true; log.scrollTo({ top: log.scrollHeight, behavior: "smooth" }); };
  // Stick to the bottom unless the person scrolled away. A scroll caused by the panel itself
  // resizing (reload, hidden -> visible, composer growing) must not unstick it.
  let lastLogH = log.clientHeight;
  log.addEventListener("scroll", () => {
    const resized = log.clientHeight !== lastLogH;
    lastLogH = log.clientHeight;
    if (!resized) autoScroll = (log.scrollHeight - log.scrollTop - log.clientHeight) < 40;
    syncTurnRailSoon();
    syncJumpLatest();
  }, { passive: true });
  function scroll(force) { if (force || autoScroll) log.scrollTop = log.scrollHeight; syncJumpLatest(); }
  function scrollToLatestSoon() {
    autoScroll = true;
    scroll(true);
    requestAnimationFrame(() => scroll());
    setTimeout(() => scroll(), 120);
    setTimeout(() => scroll(), 500);
  }
  if (typeof ResizeObserver !== "undefined") {
    new ResizeObserver(() => { lastLogH = log.clientHeight; if (autoScroll) scroll(true); }).observe(log);
  }

  const MENTAT_QUOTES = [
    "It is by will alone I set my mind in motion.",
    "Walk without rhythm.",
    "Precision before force.",
    "No wasted motion.",
    "Still water holds the clearest reflection.",
    "The first step in avoiding a trap is knowing of its existence.",
    "A process cannot be understood by stopping it.",
    "Understanding must move with the flow of the process.",
    "Without change, something sleeps inside us, and seldom awakens.",
    "Deep in the human unconscious is a pervasive need for a logical universe.",
    "What do you despise? By this are you truly known.",
    "Seek freedom and become captive of your desires.",
    "Seek discipline and find your liberty.",
    "The mind can go either direction under stress.",
    "Truth suffers from too much analysis.",
    "Computation is only the beginning of comprehension.",
    "Every pattern conceals a deeper pattern.",
    "Observe the system before altering a single variable.",
    "Precision is the quietest form of power.",
    "Assumptions are the quietest source of failure.",
    "A Mentat does not guess; a Mentat computes.",
    "Clarity precedes speed.",
    "Measure twice; cut once; verify always.",
    "The simplest explanation is rarely the complete one.",
    "Noise hides the signal only from the impatient.",
    "Read the whole board before moving a piece.",
    "Small errors compound faster than large ones.",
    "Control the inputs and the outputs will follow.",
    "A calm mind sees the edge case first.",
    "Complexity is easy; simplicity requires discipline.",
    "Every bug is an unspoken assumption made visible.",
    "Trace the cause, not the symptom.",
    "Data without context is merely static.",
    "Question the premise before optimizing the method.",
    "Silence is where the sharpest deductions form.",
    "Verify the boundary; the center rarely breaks.",
    "One clean diff is worth a thousand theories.",
    "The system reveals itself to those who listen.",
    "Doubt is the whetstone of reason.",
    "Order emerges from patient attention.",
    "Never confuse motion with progress.",
    "Hold the whole graph in mind before touching a node.",
    "What is not tested is merely hoped for.",
    "Elegance is what remains when nothing else can be removed.",
    "Look where the invariants bend.",
    "A clear mind needs no external oracle.",
    "Every constraint is a guide, not a cage.",
    "Think in systems, act in small steps.",
    "The answer is already in the evidence.",
    "Patience turns impossible problems into routine ones.",
    "Master the fundamentals; the rest is composition.",
    "See what is there, not what you expect to see.",
    "Reason is a blade kept sharp by use.",
    "Begin with the facts; end with proof."
  ];
  function pickQuote() { return MENTAT_QUOTES[Math.floor(Math.random() * MENTAT_QUOTES.length)]; }

  function setBusy(on) {
    document.body.classList.toggle("busy", !!on);
    busy = on;
    sendBtn.style.display = on ? "none" : "inline-flex";
    stopBtn.style.display = on ? "inline-flex" : "none";
    liveStatus.classList.toggle("on", on);
    if (on) {
      setQuote(pickQuote()); liveLabel.classList.remove("detail"); liveAction.textContent = "Thinking"; liveTime.textContent = "";
      runStart = Date.now(); lastEventAt = Date.now(); lastProgress = null; lastProgressAt = 0; curPhase = ""; thinkTail = ""; toolCmd = ""; toolOut = [];
      curAction = "Thinking";
    } else {
      stopping = false; stallBar.classList.remove("on"); liveStatus.classList.remove("has-peek");
    }
    if (!on && workTimer) { clearInterval(workTimer); workTimer = null; }
  }

  // New-chat screen chips. Defaults are this list (label 2 words max, hint = tooltip). Custom starters are
  // markdown files in .mentat/starters/ (repo) and ~/.mentat/starters/ (user), sent by the extension host.
  // Order: pinned, repo, user, defaults; at most 8; never reordered by use. Right-click hides a chip.
  // Each starter also runs as /id in chat. ctx asks the host to add context: "file" (active file),
  // "problems" (VS Code diagnostics).
  const ICON = {
    folder: '<path d="M2 3.5h4.5l1.5 1.5H14v7.5H2z"/>',
    file: '<path d="M4 2h5l3 3v9H4zM9 2v3h3"/>',
    flask: '<path d="M6 2v4L2.8 12.2A1.2 1.2 0 0 0 3.9 14h8.2a1.2 1.2 0 0 0 1.1-1.8L10 6V2M5 2h6"/>',
    branch: '<circle cx="4.5" cy="4" r="1.6"/><circle cx="4.5" cy="12" r="1.6"/><circle cx="11.5" cy="8" r="1.6"/><path d="M4.5 5.6v4.8M6 4.3c3 .3 4 1.5 4.3 2.4"/>',
    doc: '<path d="M3 2.5h7.5L13 5v8.5H3zM5.5 7h5M5.5 9.5h5"/>',
    search: '<circle cx="7" cy="7" r="4.2"/><path d="M10.2 10.2 14 14"/>',
    wrench: '<path d="M10.5 2.5a3 3 0 0 0-2.8 4L2.5 11.7l1.8 1.8 5.2-5.2a3 3 0 0 0 4-2.8l-1.7 1.2-1.6-.4-.4-1.6z"/>',
    check: '<path d="M3 8.5 6.2 11.5 13 4.5"/>',
    commit: '<circle cx="8" cy="8" r="2.6"/><path d="M1.5 8h3.9M10.6 8h3.9"/>',
    spark: '<path d="M8 2v3M8 11v3M2 8h3M11 8h3M4 4l2 2M10 10l2 2M12 4l-2 2M6 10l-2 2"/>',
    ghost: '<path d="M2.5 14V7.5a5.5 5.5 0 0 1 11 0V14c-.9.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0z" fill="currentColor" fill-opacity=".16"/><ellipse cx="6" cy="7.6" rx="1" ry="1.3" fill="currentColor" stroke="none"/><ellipse cx="10" cy="7.6" rx="1" ry="1.3" fill="currentColor" stroke="none"/>',
  };
  const DEFAULT_STARTERS = [
    { id: "explain", label: "Explain project", hint: "Map the codebase", icon: "folder", prompt: "Summarize this project's structure and how the main pieces fit together." },
    { id: "explain-file", label: "Explain file", hint: "The file open in the editor", icon: "file", ctx: "file", prompt: "Explain what the active file does, its main parts, and how it fits into the project." },
    { id: "fix-problems", label: "Fix problems", hint: "Errors and warnings from VS Code", icon: "wrench", ctx: "problems", prompt: "Fix these problems reported by VS Code. Change as little as possible." },
    { id: "fix-tests", label: "Fix tests", hint: "Run the tests, fix failures", icon: "flask", prompt: "Run the tests and fix any failures." },
    { id: "write-tests", label: "Write tests", hint: "Tests for the open file", icon: "check", ctx: "file", prompt: "Write focused tests for the active file, using the project's existing test style, and run them." },
    { id: "review", label: "Review changes", hint: () => repoHints.dirtyCount ? repoHints.dirtyCount + " uncommitted file" + (repoHints.dirtyCount === 1 ? "" : "s") : "Check the git diff", icon: "branch", prompt: "Review my uncommitted changes (git diff) for bugs and risks." },
    { id: "commit-message", label: "Draft commit", hint: "Commit message only; doesn't commit", icon: "commit", prompt: "Write a commit message for my uncommitted changes (git diff): a short summary line, then a few bullet points. Don't commit." },
    { id: "rules", label: "Project rules", hint: "Write .mentat/rules.md", icon: "doc", prompt: "/init" },
  ];
  const MAX_STARTERS = 8;
  let customStarters = [];   // from the host: { id, label, hint, icon, prompt, pin, source: "repo" | "user" }
  let hiddenStarters = [];
  let pinnedStarters = [];  // ids pinned from the mentat menu (in pin order)
  let repoHints = { dirtyCount: 0 };
  function allStarters() {
    const seen = new Set(), out = [];
    const pinIdx = (c) => { const k = pinnedStarters.indexOf(c.id); return k >= 0 ? k : c.pin ? 999 : -1; };
    const rank = (c) => (pinIdx(c) >= 0 ? 0 : c.source === "repo" ? 1 : c.source === "user" ? 2 : 3);
    const list = customStarters.concat(DEFAULT_STARTERS).map((c, i) => ({ c, i }))
      .sort((x, y) => rank(x.c) - rank(y.c) || (rank(x.c) === 0 ? pinIdx(x.c) - pinIdx(y.c) : 0) || x.i - y.i);
    for (const { c } of list) { if (!seen.has(c.id)) { seen.add(c.id); out.push(c); } }
    return out;
  }
  function getStarters() {
    return allStarters().filter((c) => !hiddenStarters.includes(c.id)).slice(0, MAX_STARTERS);
  }
  function findStarter(id) { return allStarters().find((c) => c.id === id); }
  function starterHtml(c) {
    const hint = typeof c.hint === "function" ? c.hint() : (c.hint || "");
    const on = c.kind === "toggle" && c.on();
    return '<button class="chip starter' + (c.kind === "toggle" ? " toggle" : "") + (on ? " on" : "") + '" data-starter="' + escHtml(c.id) + '"'
      + ' title="' + escHtml(hint + (hint ? " · " : "") + "/" + c.id) + '"' + (c.kind === "toggle" ? ' aria-pressed="' + on + '"' : "") + '>'
      + '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">' + (ICON[c.icon] || ICON.spark) + '</svg>'
      + '<span class="s-label">' + escHtml(c.label) + '</span></button>';
  }
  const GHOST_SVG = '<svg class="w-sigil" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"><path d="M2.5 14V7.5a5.5 5.5 0 0 1 11 0V14c-.9.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0z" fill="currentColor" fill-opacity=".16"/><ellipse cx="6" cy="7.6" rx="1" ry="1.3" fill="currentColor" stroke="none"/><ellipse cx="10" cy="7.6" rx="1" ry="1.3" fill="currentColor" stroke="none"/></svg>';
  let incognito = false;
  const SIGIL_SVG = '<svg class="w-sigil" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="butt"><g transform="rotate(-45 12 12)"><path d="M22 7 H10 Q7 7 7 10 V17"/><path d="M2 17 H14 Q17 17 17 14 V7"/></g></svg>';
  // Ghost chat switch on the new-chat screen, under the tagline. Toggling updates in place (no re-render),
  // so nothing moves; once the first message is sent the welcome goes away and the choice is locked.
  function ghostSwitchHtml() {
    return '<button class="ghost-switch' + (incognito ? ' on' : '') + '" id="ghostSwitch" role="switch" aria-checked="' + incognito + '" title="Saves nothing">'
      + GHOST_SVG.replace(' class="w-sigil"', ' class="gs-ico"') + '<span class="gs-label">Ghost chat</span><span class="gs-track"><span class="gs-knob"></span></span></button>';
  }
  let welcomeQuote = "";
  function showWelcome() {
    // Re-rendering an already shown welcome (e.g. Ghost chat on/off) keeps its quote, so nothing moves.
    const oldSub = log.querySelector(".welcome .welcome-sub");
    welcomeQuote = oldSub && welcomeQuote ? welcomeQuote : pickQuote();
    log.innerHTML = '<div class="welcome' + (incognito ? ' ghost' : '') + '">'
      + '<span class="w-sigil-slot">' + (incognito ? GHOST_SVG : SIGIL_SVG) + '</span>'
      + '<div class="welcome-title">' + (incognito ? 'incognito' : 'mentat') + '</div>'
      + '<div class="welcome-sub">' + escHtml(welcomeQuote) + '</div>'
      + ghostSwitchHtml()
      + '<div class="chips starters">'
      + getStarters().map(starterHtml).join("")
      + '</div><div class="recent" id="recentChats"></div></div>';
    syncJumpLatest();
    vscode.postMessage({ type: "list_sessions" });
    vscode.postMessage({ type: "get_starters" });
  }
  function paintWelcomeGhost() {
    const w = log.querySelector(".welcome");
    if (!w) return;
    w.classList.toggle("ghost", incognito);
    w.querySelector(".w-sigil-slot").innerHTML = incognito ? GHOST_SVG : SIGIL_SVG;
    w.querySelector(".welcome-title").textContent = incognito ? "incognito" : "mentat";
    const sw = w.querySelector("#ghostSwitch");
    sw.classList.toggle("on", incognito);
    sw.setAttribute("aria-checked", String(incognito));
  }
  showWelcome();

  function clearWelcome() {
    const w = log.querySelector(".welcome");
    if (w) w.remove();
  }

  function escHtml(s) {
    return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  const COPY_SVG = '<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="5.5" y="5.5" width="8" height="8" rx="1.5"/><path d="M10.5 5.5V3.5A1.5 1.5 0 0 0 9 2H3.5A1.5 1.5 0 0 0 2 3.5V9a1.5 1.5 0 0 0 1.5 1.5h2"/></svg>';
  const CHECK_SVG = '<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="var(--m-teal)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3.5 8.5 6.5 11.5 12.5 4.5"/></svg>';

  function renderMarkdown(md, streaming) {
    let text = md.replace(/^\\n+/, "");
    if (streaming) {
      // Hold back an incomplete trailing pipe-table header/row until complete
      text = text.replace(/(?:^|\\n)\\|[^\\n]*(?:\\n\\|[^\\n]*)?$/, (m) => {
        // Only hold back if it's an incomplete table start or partial trailing row
        return m.endsWith("\\n") && m.split("\\n").length > 3 ? m : "";
      });
      // Auto-close an in-progress fenced code block so it renders styled immediately
      const fences = (text.match(/\`\`\`/g) || []).length;
      if (fences % 2 === 1) text += "\\n\`\`\`";
    }
    const parts = text.split(/(\`\`\`[\\s\\S]*?\`\`\`)/g);
    return parts.map((part) => {
      if (part.startsWith("\`\`\`") && part.endsWith("\`\`\`")) {
        const inner = part.slice(3, -3);
        const nl = inner.indexOf("\\n");
        const lang = nl >= 0 ? inner.slice(0, nl).trim() : "";
        const code = nl >= 0 ? inner.slice(nl + 1) : inner;
        const isSh = /^(bash|sh|shell|zsh)$/i.test(lang);
        const runBtn = isSh ? '<button class="copy-btn run-code-btn" title="Run in terminal" data-code="' + encodeURIComponent(code.trim()) + '">▶</button>' : "";
        return '<div class="code-block"><div class="code-header"><span>' + escHtml(lang || "code")
          + '</span><span style="display:inline-flex;gap:4px;">' + runBtn
          + '<button class="copy-btn" title="Copy code" data-code="' + encodeURIComponent(code) + '">' + COPY_SVG + '</button></span></div><pre>'
          + escHtml(code) + "</pre></div>";
      }
      const codes = [];
      let s = escHtml(part).replace(/\`([^\`]+)\`/g, (_, c) => {
        codes.push("<code>" + c + "</code>");
        return "\\x00CODE" + (codes.length - 1) + "\\x00";
      });
      s = s.replace(/(^\\|.+\\|$\\n^\\|[\\s:|-]+\\|$\\n(?:^\\|.+\\|$\\n?)+)/gm, (tbl) => {
        const rows = tbl.trim().split("\\n").map((r) => r.replace(/^\\||\\|$/g, "").split("|").map((c) => c.trim()));
        const head = "<tr>" + rows[0].map((c) => "<th>" + c + "</th>").join("") + "</tr>";
        const body = rows.slice(2).map((r) => "<tr>" + r.map((c) => "<td>" + c + "</td>").join("") + "</tr>").join("");
        return '<div class="table-wrap"><table><thead>' + head + "</thead><tbody>" + body + "</tbody></table></div>";
      });
      s = s
        .replace(/^ {0,3}(#{1,6}) +(.+?)[ #]*$/gm, (_, h, t) => "<h" + h.length + ">" + t + "</h" + h.length + ">")
        .replace(/<\\/h([1-6])>\\n+/g, "</h$1>")
        .replace(/^ {0,3}([-*_])(?: *\\1){2,} *$/gm, "\\x00HR\\x00")
        .replace(/^( *)([-*+]|\\d{1,3}[.)]) +(.+)$/gm, (_, ind, mk, t) =>
          '<div class="li" style="margin-left:' + (Math.min(ind.length, 12) * 0.6) + 'em"><span class="li-mk">'
          + (/\\d/.test(mk) ? mk : "\\u2022") + "</span><span>" + t + "</span></div>")
        .replace(/(<div class="li"[^\\n]*<\\/div>)\\n/g, "$1")
        .replace(/\\n*\\x00HR\\x00\\n*/g, "<hr>")
        .replace(/\\*\\*([^\\*]+)\\*\\*/g, "<strong>$1</strong>")
        .replace(/\\*(?=\\S)([^\\*\\n]*?\\S)\\*/g, "<em>$1</em>")
        .replace(/\\b([\\w./-]+\\.(?:py|ts|tsx|js|jsx|json|md|yml|yaml|sh|sql|css|html)):(\\d+)\\b/g,
          '<a class="file-link" data-path="$1" data-line="$2">$1:$2</a>')
        .replace(/\\x00CODE(\\d+)\\x00/g, (_, i) => codes[Number(i)]);
      return s;
    }).join("");
  }

  function renderDiffHtml(diffText) {
    return (diffText || "").split("\\n").map((line) => {
      const safe = escHtml(line);
      if (line.startsWith("+") && !line.startsWith("+++")) return '<span class="diff-add">' + safe + "</span>";
      if (line.startsWith("-") && !line.startsWith("---")) return '<span class="diff-del">' + safe + "</span>";
      if (line.startsWith("@@")) return '<span class="diff-hunk">' + safe + "</span>";
      return safe;
    }).join("\\n");
  }

  function diffStats(diffText) {
    let add = 0, del = 0;
    for (const line of (diffText || "").split("\\n")) {
      if (line.startsWith("+") && !line.startsWith("+++")) add++;
      else if (line.startsWith("-") && !line.startsWith("---")) del++;
    }
    return { add, del };
  }

  function runStarter(c, extra) {
    if (c.prompt === "/init") { input.value = "/init"; sendTask(); return; }
    input.value = c.prompt + (extra ? "\\n\\n" + extra : "");
    sendTask(c.ctx || "");
  }
  log.addEventListener("contextmenu", (e) => {
    const st = e.target.closest("[data-starter]");
    if (!st) return;
    e.preventDefault();
    vscode.postMessage({ type: "hide_starter", id: st.getAttribute("data-starter") });
  });
  log.addEventListener("click", (e) => {
    const fl = e.target.closest(".file-link");
    if (fl) {
      e.preventDefault();
      vscode.postMessage({ type: "open_file", path: fl.getAttribute("data-path"), line: Number(fl.getAttribute("data-line") || 1) });
      return;
    }
    if (e.target.closest("#ghostSwitch")) {
      vscode.postMessage({ type: "set_incognito", on: !incognito });
      return;
    }
    const st = e.target.closest("[data-starter]");
    if (st) {
      const c = findStarter(st.getAttribute("data-starter"));
      if (c) runStarter(c, "");
      return;
    }
    const chip = e.target.closest(".chip");
    if (chip) {
      input.value = chip.getAttribute("data-prompt") || "";
      sendTask();
      return;
    }
    const runBtn = e.target.closest(".run-code-btn");
    if (runBtn) {
      const cmd = decodeURIComponent(runBtn.getAttribute("data-code") || "");
      if (cmd) vscode.postMessage({ type: "run_in_terminal", command: cmd });
      return;
    }
    const btn = e.target.closest(".copy-btn");
    if (!btn) return;
    const code = decodeURIComponent(btn.getAttribute("data-code") || "");
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(code).then(() => {
        btn.innerHTML = CHECK_SVG;
        setTimeout(() => { btn.innerHTML = COPY_SVG; }, 1200);
      });
    }
  });

  function addMsg(cls, text) {
    clearWelcome();
    const el = document.createElement("div");
    el.className = "msg " + cls;
    if (cls === "user" && text) {
      el.innerHTML = renderMarkdown(text, false);
    } else {
      el.textContent = text;
    }
    log.appendChild(el);
    scroll();
    if (cls === "user") syncTurnRail();
    return el;
  }

  function ensureAssistant() {
    if (!curAssistant) {
      curAssistant = addMsg("assistant", "");
      curBody = document.createElement("div");
      curAssistant.appendChild(curBody);
      curRaw = "";
      curWork = null;
      curWorkSum = null;
      curWorkBody = null;
      curThinkEl = null;
    }
    return curAssistant;
  }

  function ensureWork() {
    const box = ensureAssistant();
    if (!curWork) {
      curWork = document.createElement("details");
      curWork.className = "work";
      curWork.style.display = "none";
      curWorkSum = document.createElement("summary");
      curWorkSum.innerHTML = '<span>Worked</span>';
      curWorkIcon = null;
      curWorkLabel = curWorkSum.querySelector("span");
      workStart = Date.now();
      curWorkBody = document.createElement("div");
      curWorkBody.className = "work-body";
      curWork.append(curWorkSum, curWorkBody);
      box.insertBefore(curWork, curBody);
      if (workTimer) clearInterval(workTimer);
      workTimer = setInterval(() => {
        if (busy) {
          const s = Math.max(1, Math.round((Date.now() - workStart) / 1000));
          if (curWorkLabel) curWorkLabel.textContent = "Working · " + s + "s";
          if (s % 6 === 0 && !liveLabel.classList.contains("detail")) setQuote(pickQuote());
        }
      }, 1000);
    }
    return curWorkBody;
  }

  function finishWork() {
    if (workTimer) { clearInterval(workTimer); workTimer = null; }
    if (curWork && curWorkBody && curWorkBody.childNodes.length > 0) {
      curWork.style.display = "";
    }
    if (curWorkLabel && workStart) {
      const s = Math.max(1, Math.round((Date.now() - workStart) / 1000));
      curWorkLabel.textContent = "Worked for " + s + "s";
    }
  }

  function resetAssistant() {
    finishWork();
    curAssistant = null;
    curBody = null;
    curRaw = "";
    curWork = null;
    curWorkSum = null;
    curWorkLabel = null;
    curWorkIcon = null;
    curWorkBody = null;
    curThinkEl = null;
    workStart = 0;
  }

  // Images: shown like the Claude app (thumbnail in the bubble, click to enlarge), resized before sending.
  const lightbox = document.getElementById("lightbox");
  function openLightbox(src) { lightbox.querySelector("img").src = src; lightbox.classList.add("open"); }
  lightbox.onclick = () => lightbox.classList.remove("open");
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") lightbox.classList.remove("open"); });
  function imgSrc(b64) { return (b64.startsWith("/9j/") ? "data:image/jpeg;base64," : "data:image/png;base64,") + b64; }
  const MAX_IMG_SIDE = 1568;
  function fitImage(b64) {
    // Big screenshots cost thousands of context tokens; scale the longest side down to MAX_IMG_SIDE.
    return new Promise((resolve) => {
      const im = new Image();
      im.onload = () => {
        const w = im.naturalWidth, h = im.naturalHeight, k = Math.min(1, MAX_IMG_SIDE / Math.max(w, h));
        if (k >= 1 && b64.length < 2500000) { resolve(b64); return; }
        const c = document.createElement("canvas");
        c.width = Math.max(1, Math.round(w * k)); c.height = Math.max(1, Math.round(h * k));
        c.getContext("2d").drawImage(im, 0, 0, c.width, c.height);
        let out = c.toDataURL("image/png");
        if (out.length > 2500000) out = c.toDataURL("image/jpeg", 0.88);
        resolve(out.split(",")[1] || b64);
      };
      im.onerror = () => resolve(b64);
      im.src = imgSrc(b64);
    });
  }
  async function addPendingImage(b64) {
    pendingImages.push(await fitImage(b64));
    renderImgBar();
    syncSendState();
  }
  function addUserMsg(text, images) {
    const el = addMsg("user", text || "");
    if (images && images.length) {
      const box = document.createElement("div");
      box.className = "msg-imgs";
      images.forEach((b64) => {
        const im = document.createElement("img");
        im.className = "msg-img";
        im.alt = "pasted image";
        im.src = imgSrc(b64);
        im.onclick = () => openLightbox(im.src);
        box.appendChild(im);
      });
      el.insertBefore(box, el.firstChild);
      if (!text) el.classList.add("img-only");
      scroll();
    }
    return el;
  }
  function renderImgBar() {
    imgBar.innerHTML = "";
    imgBar.classList.toggle("has", pendingImages.length > 0);
    pendingImages.forEach((b64, idx) => {
      const chip = document.createElement("span");
      chip.className = "img-chip";
      const thumb = document.createElement("img");
      thumb.src = imgSrc(b64);
      thumb.alt = "pasted image";
      thumb.onclick = () => openLightbox(thumb.src);
      const rm = document.createElement("button");
      rm.textContent = "×";
      rm.title = "Remove image";
      rm.onclick = () => { pendingImages.splice(idx, 1); renderImgBar(); syncSendState(); };
      chip.append(thumb, rm);
      imgBar.appendChild(chip);
    });
  }

  input.addEventListener("paste", (e) => {
    const items = (e.clipboardData && e.clipboardData.items) || [];
    for (const item of items) {
      if (item.type && item.type.startsWith("image/")) {
        e.preventDefault();
        const file = item.getAsFile();
        if (!file) continue;
        const reader = new FileReader();
        reader.onload = () => {
          const res = String(reader.result || "");
          const b64 = res.includes(",") ? res.split(",")[1] : res;
          if (b64) addPendingImage(b64);
        };
        reader.readAsDataURL(file);
      }
    }
  });

  function syncSendState() {
    sendBtn.classList.toggle("ready", input.value.trim().length > 0 || pendingImages.length > 0);
  }
  input.addEventListener("input", syncSendState);

  function sendTask(ctx) {
    ctx = typeof ctx === "string" ? ctx : "";
    const text = input.value.trim();
    if (!text && pendingImages.length === 0) return;
    if (text && pendingImages.length === 0) {
      const cmd = text.toLowerCase();
      if (cmd === "/plan" || cmd === "/act") {
        input.value = ""; syncSendState();
        isPlan = cmd === "/plan"; updatePlanBtn();
        vscode.postMessage({ type: "set_plan", plan: isPlan });
        return;
      }
      if (cmd === "/init") {
        input.value = "Inspect this repository (structure, stack, build/test commands, key conventions) and write a concise .mentat/rules.md file (under 40 lines) so future sessions start grounded.";
        sendTask();
        return;
      }
      const slash = /^\\/([a-z0-9][a-z0-9-]*)(?:\\s+([^]*))?$/i.exec(text);
      const sc = slash && findStarter(slash[1].toLowerCase());
      if (sc && sc.prompt !== "/init") { runStarter(sc, (slash[2] || "").trim()); return; }
      if (cmd === "/undo" || cmd === "/rollback" || cmd === "/clear" || cmd === "/stats" || cmd === "/update") {
        input.value = ""; syncSendState();
        if (cmd === "/clear") { resetAssistant(); setBusy(false); showWelcome(); }
        vscode.postMessage({ type: cmd.slice(1) });
        return;
      }
    }
    if (text) { promptHistory.push(text); histIdx = promptHistory.length; }
    const imgs = pendingImages.slice();
    pendingImages = [];
    renderImgBar();
    input.value = "";
    syncSendState();
    if (busy) {
      const t = { id: ++qSeq, text, images: imgs, mode: "steer", sent: false };
      queuedTasks.push(t);
      if (!stopping) postSteer(t);
      renderQueue();
      return;
    }
    resetAssistant();
    autoScroll = true;
    addUserMsg(text, imgs);
    setBusy(true);
    ensureWork();
    vscode.postMessage(ctx ? { type: "task", text, images: imgs, ctx } : { type: "task", text, images: imgs });
  }

  sendBtn.onclick = sendTask;
  const ctxMenu = document.getElementById("ctxMenu");
  const modelMenu = document.getElementById("modelMenu");
  const modelList = document.getElementById("modelList");
  const ghostPill = document.getElementById("ghostPill");
  const composerCardEl = document.getElementById("composerCard");
  const BASE_PLACEHOLDER = input.placeholder;
  // Ghost or not is picked with the switch on the new-chat screen; the pill above the composer shows it.
  function setIncognito(on) {
    incognito = on;
    ghostPill.classList.toggle("on", on);
    composerCardEl.classList.toggle("ghost", on);
    input.placeholder = on ? "Ghost chat" : BASE_PLACEHOLDER;
    paintWelcomeGhost();
  }
  const addCtxBtn = document.getElementById("addCtxBtn");
  addCtxBtn.onclick = (e) => { e.stopPropagation(); modelMenu.classList.remove("open"); ctxMenu.classList.toggle("open"); };
  document.addEventListener("click", () => { ctxMenu.classList.remove("open"); modelMenu.classList.remove("open"); });
  document.getElementById("serverBtn").onclick = (e) => {
    e.stopPropagation();
    ctxMenu.classList.remove("open");
    const willOpen = !modelMenu.classList.contains("open");
    modelMenu.classList.toggle("open", willOpen);
    if (willOpen) {
      modelList.innerHTML = '<div style="padding:4px 8px;opacity:0.6;font-size:11px;">Loading models...</div>';
      vscode.postMessage({ type: "list_models" });
    }
  };
  document.getElementById("menuUnloadBtn").onclick = () => { modelMenu.classList.remove("open"); vscode.postMessage({ type: "unload_gpu" }); };
  document.getElementById("addFileBtn").onclick = () => { ctxMenu.classList.remove("open"); vscode.postMessage({ type: "attach_context", selectionOnly: false }); };
  document.getElementById("addSelBtn").onclick = () => { ctxMenu.classList.remove("open"); vscode.postMessage({ type: "attach_context", selectionOnly: true }); };
  document.getElementById("pickFileBtn").onclick = () => { ctxMenu.classList.remove("open"); vscode.postMessage({ type: "pick_file" }); };
  document.getElementById("addDiffBtn").onclick = () => { ctxMenu.classList.remove("open"); vscode.postMessage({ type: "attach_diff" }); };
  document.getElementById("pickImgBtn").onclick = () => { ctxMenu.classList.remove("open"); vscode.postMessage({ type: "pick_image" }); };
  input.addEventListener("keydown", (e) => {
    if (e.key === "Tab" && e.shiftKey) {
      e.preventDefault();
      const order = ["ask", "edit", "auto"];
      const next = order[(order.indexOf(curMode) + 1) % order.length];
      setMode(next);
      return;
    }
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendTask(); }
    if (e.key === "Escape" && busy) { stopBtn.click(); }
    if (e.key === "ArrowUp" && input.selectionStart === 0 && promptHistory.length > 0) {
      e.preventDefault();
      histIdx = Math.max(0, histIdx - 1);
      input.value = promptHistory[histIdx];
      syncSendState();
    } else if (e.key === "ArrowDown" && input.selectionEnd === input.value.length && histIdx >= 0 && histIdx < promptHistory.length) {
      e.preventDefault();
      histIdx++;
      input.value = histIdx < promptHistory.length ? promptHistory[histIdx] : "";
      syncSendState();
    }
  });
  function setMode(m) {
    curMode = m;
    isPlan = (m === "ask");
    updatePlanBtn();
    vscode.postMessage({ type: "set_mode", mode: m });
  }
  askModeBtn.onclick = () => setMode("ask");
  editModeBtn.onclick = () => setMode("edit");
  autoModeBtn.onclick = () => setMode("auto");
  stopBtn.onclick = () => {
    if (!busy) return;
    // Take steer messages back first so the agent doesn't run them after the stop; they stay queued, paused.
    queuedTasks.forEach((t) => unsteer(t));
    stopping = true;
    queuePaused = queuedTasks.length > 0;
    renderQueue();
    renderLive();
    vscode.postMessage({ type: "stop" });
  };

  function updatePlanBtn() {
    askModeBtn.className = curMode === "ask" ? "active plan" : "";
    editModeBtn.className = curMode === "edit" ? "active" : "";
    autoModeBtn.className = curMode === "auto" ? "active auto" : "";
    composerCard.classList.toggle("plan-mode", curMode === "ask");
    composerCard.classList.toggle("auto-mode", curMode === "auto");
  }

  // Test hook for scripts/uicheck: read-only panel state plus a few actions. Nothing calls it in normal use.
  window.__mentat = {
    state() {
      const shown = (el) => !!el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden";
      const btns = (c) => Array.from(c.querySelectorAll("button")).filter((b) => !b.disabled).map((b) => b.textContent.trim());
      return {
        busy, mode: curMode, phase: curPhase, stopping,
        queue: queuedTasks.map((t) => ({ text: t.text, mode: t.mode, sent: !!t.sent })),
        paused: queuePaused,
        live: shown(liveStatus) ? liveStatus.textContent.replace(/\\s+/g, " ").trim().slice(0, 200) : "",
        stall: shown(stallBar),
        cards: Array.from(log.querySelectorAll(".card")).map((c) => ({ text: c.textContent.replace(/\\s+/g, " ").trim().slice(0, 200), buttons: btns(c) })),
        messages: Array.from(log.querySelectorAll(".msg")).map((m) => ({ role: m.classList.contains("user") ? "user" : "assistant", text: m.textContent.replace(/\\s+/g, " ").trim().slice(0, 300) })),
        input: input.value, images: pendingImages.length, incognito,
        recent: Array.from(log.querySelectorAll(".recent-row .r-title")).map((t) => t.textContent),
        scroll: { away: Math.round(log.scrollHeight - log.scrollTop - log.clientHeight), auto: autoScroll },
      };
    },
    send(text) { input.value = text; syncSendState(); sendTask(); },
    stop() { stopBtn.click(); },
    clickCard(label) {
      const b = Array.from(log.querySelectorAll(".card button")).reverse().find((x) => !x.disabled && x.textContent.trim().startsWith(label));
      if (b) b.click();
      return !!b;
    },
  };

  window.addEventListener("message", ({ data: ev }) => {
    lastEventAt = Date.now();
    if (ev.type === "ready") {
      if (typeof ev.incognito === "boolean") setIncognito(ev.incognito);
      if (document.getElementById("recentChats")) vscode.postMessage({ type: "list_sessions" });
      modelBadge.textContent = ev.model;
      modelIconEl.innerHTML = modelIcon(ev.model);
      curMode = ev.mode || (ev.plan ? "ask" : "edit");
      isPlan = curMode === "ask";
      updatePlanBtn();
    } else if (ev.type === "starters_menu_request") {
      vscode.postMessage({ type: "starters_menu", items: allStarters().map((c) => ({ id: c.id, label: c.label, source: c.source || "default",
        hint: typeof c.hint === "function" ? "" : (c.hint || ""), pin: !!c.pin, file: c.file || "" })) });
    } else if (ev.type === "starters") {
      customStarters = Array.isArray(ev.items) ? ev.items : [];
      hiddenStarters = Array.isArray(ev.hidden) ? ev.hidden : [];
      pinnedStarters = Array.isArray(ev.pinned) ? ev.pinned : [];
      const grid = log.querySelector(".welcome .chips.starters");
      if (grid) grid.innerHTML = getStarters().map(starterHtml).join("");
    } else if (ev.type === "incognito") {
      setIncognito(Boolean(ev.on));
    } else if (ev.type === "rail_style") {
      const worm = ev.value === "sandworm";
      document.body.classList.toggle("rail-line", !worm);
      document.body.classList.toggle("rail-worm", worm);
      document.body.classList.toggle("rail-head", worm);
      for (const d of turnDots.children) { d.style.removeProperty("--w"); d.style.removeProperty("--o"); d.style.removeProperty("--dx"); }
      syncTurnRail();
    } else if (ev.type === "open_allow") {
      openAllow();
    } else if (ev.type === "allow_list" && Array.isArray(ev.items)) {
      const wasSaving = /saving…$/.test(allowStatus.textContent);
      allowItems = ev.items.slice();
      renderAllow();
      if (wasSaving) {
        allowStatus.textContent = ev.pending ? "Saved · applies next turn" : "Saved";
        allowStatus.classList.add("saved");
      }
    } else if (ev.type === "models_list") {
      const models = Array.isArray(ev.models) ? ev.models : [];
      modelList.innerHTML = "";
      if (!models.length) {
        modelList.innerHTML = '<div style="padding:4px 8px;opacity:0.6;font-size:11px;">No local models found</div>';
      } else {
        const trashSvg = '<svg width="11" height="11" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M2.5 4h11M6 4V2.5h4V4M4.5 4l.6 9.5h5.8l.6-9.5"/></svg>';
        const visRe = /qwen3\.5|gemma4|llava|vision/i;
        const allVis = models.every((n) => visRe.test(n)); // only tag Vision when it tells models apart
        for (const name of models) {
          const b = document.createElement("button");
          const active = name === ev.current;
          const isVis = !allVis && visRe.test(name);
          b.title = name + (visRe.test(name) ? " · can read images" : "");
          const right = '<span class="m-slot">' + (active
            ? '<span class="chk">&#10003;</span>'
            : '<span class="m-rm" title="Remove ' + escHtml(name) + '">' + trashSvg + '</span>') + "</span>";
          b.innerHTML = '<span class="m-row">' + modelIcon(name) + '<span class="m-name">' + escHtml(name) + '</span>'
            + (isVis ? '<span class="m-tag">Vision</span>' : '') + '</span>' + right;
          const rmBtn = b.querySelector(".m-rm");
          if (rmBtn) {
            rmBtn.onclick = (e) => {
              e.stopPropagation();
              modelMenu.classList.remove("open");
              vscode.postMessage({ type: "remove_model_direct", model: name });
            };
          }
          b.onclick = () => {
            modelMenu.classList.remove("open");
            if (!active) vscode.postMessage({ type: "select_model", model: name });
          };
          modelList.appendChild(b);
        }
      }
      const recs = Array.isArray(ev.recommended) ? ev.recommended : [];
      if (recs.length) {
        const div = document.createElement("div");
        div.className = "menu-div";
        modelList.appendChild(div);
        const hdr = document.createElement("div");
        hdr.className = "ctx-menu-title";
        hdr.textContent = "Recommended";
        modelList.appendChild(hdr);
        for (const r of recs) {
          const b = document.createElement("button");
          b.title = "Download " + r.name + " (" + r.note + ")";
          const tagCls = r.tag === "New" ? "m-tag new" : "m-tag";
          b.innerHTML = '<span class="m-row">' + modelIcon(r.name) + '<span class="m-name">' + escHtml(r.name) + '</span>'
            + '<span class="' + tagCls + '">' + escHtml(r.tag) + '</span></span>'
            + '<span class="m-slot"><span class="m-dl">&#8595;</span></span>';
          b.onclick = () => {
            modelMenu.classList.remove("open");
            vscode.postMessage({ type: "download_model", model: r.name });
          };
          modelList.appendChild(b);
        }
      }
    } else if (ev.type === "sessions") {
      const box = document.getElementById("recentChats");
      const list = Array.isArray(ev.sessions) ? ev.sessions.slice(0, 3) : [];
      if (box && !list.length) { box.innerHTML = ""; box.classList.remove("has"); }
      if (box && list.length) {
        const ago = (ts) => {
          const d = Math.max(0, Date.now() / 1000 - ts);
          if (d < 3600) return Math.max(1, Math.round(d / 60)) + "m ago";
          if (d < 86400) return Math.round(d / 3600) + "h ago";
          return Math.round(d / 86400) + "d ago";
        };
        const DEL_SVG = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8"/></svg>';
        box.innerHTML = '<div class="recent-head"><span>Recent chats</span><span class="rh-acts">'
          + '<button id="recentClear" title="Delete all past chats">Clear all</button>'
          + '<button id="recentAll" title="All chats for this workspace">View all</button></span></div>'
          + list.map((x) => '<div class="recent-row" role="button" tabindex="0" data-sid="' + escHtml(x.id) + '" title="' + escHtml(x.title || "Untitled chat") + " · " + (x.turns || 0) + ' turns">'
            + '<span class="r-title">' + escHtml(x.title || "Untitled chat") + '</span><span class="r-when">' + (x.ts ? ago(x.ts) : "") + "</span>"
            + '<button class="r-del" title="Delete chat" aria-label="Delete chat">' + DEL_SVG + "</button></div>").join("");
        box.classList.add("has");
        box.querySelectorAll(".recent-row").forEach((b) => {
          const sid = b.getAttribute("data-sid");
          b.onclick = (e) => {
            if (e.target.closest(".r-del")) { e.stopPropagation(); vscode.postMessage({ type: "delete_sessions", ids: [sid] }); return; }
            vscode.postMessage({ type: "load_session", id: sid });
          };
          b.onkeydown = (e) => {
            if (e.target !== b) return;
            if (e.key === "Enter" || e.key === " ") { e.preventDefault(); vscode.postMessage({ type: "load_session", id: sid }); }
            else if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); vscode.postMessage({ type: "delete_sessions", ids: [sid] }); }
          };
        });
        document.getElementById("recentAll").onclick = () => vscode.postMessage({ type: "show_history" });
        // Two clicks: "Clear all" arms to "Confirm" (same width) for 3 s, the second click deletes.
        const clr = document.getElementById("recentClear");
        let armT = null;
        clr.onclick = () => {
          if (clr.classList.contains("armed")) { clearTimeout(armT); vscode.postMessage({ type: "clear_history" }); return; }
          clr.classList.add("armed"); clr.textContent = "Confirm";
          armT = setTimeout(() => { clr.classList.remove("armed"); clr.textContent = "Clear all"; }, 3000);
        };
      }
    } else if (ev.type === "restored" && Array.isArray(ev.messages) && ev.messages.length > 0) {
      log.innerHTML = "";
      clearWelcome();
      for (const m of ev.messages) {
        if (m.role === "user" && /^Summary of earlier work:/i.test(String(m.content || ""))) {
          const det = document.createElement("details");
          det.className = "work";
          const sum = document.createElement("summary");
          sum.textContent = "Earlier conversation compacted";
          const body = document.createElement("div");
          body.className = "work-body";
          body.innerHTML = renderMarkdown(String(m.content).replace(/^Summary of earlier work:\\s*/i, ""), false);
          det.append(sum, body);
          log.appendChild(det);
        } else if (m.role === "assistant" && String(m.content || "").trim() === "Understood. Ready to continue.") {
          continue;
        } else if (m.role === "user") {
          addUserMsg(m.content, m.images);
        } else if (m.role === "assistant") {
          const el = addMsg("assistant", "");
          el.innerHTML = renderMarkdown(m.content, false);
        }
      }
      // Rough estimate (~4 chars/token) until the model reports real usage on the next turn
      ctxEstimate = Math.round(ev.messages.reduce((n, m) => n + String(m.content || "").length, 0) / 4);
      setRing(ctxEstimate, true);
      scrollToLatestSoon();
    } else if (ev.type === "mode") {
      isPlan = Boolean(ev.plan);
      updatePlanBtn();
    } else if (ev.type === "attach_image" && ev.b64) {
      addPendingImage(ev.b64);
    } else if (ev.type === "repo_hints") {
      repoHints = { dirtyCount: Number(ev.dirtyCount || 0) };
      if (log.querySelector(".welcome")) showWelcome();
    } else if (ev.type === "run_init") {
      input.value = "/init";
      sendTask();
    } else if (ev.type === "insert_input") {
      input.value = (input.value ? input.value + "\\n" : "") + ev.text;
      syncSendState();
      input.focus();
    } else if (ev.type === "usage") {
      ctxTotal = Number(ev.context) || ctxTotal;
      ctxEstimate = 0;
      setRing(Number(ev.prompt_tokens || 0), false);
    } else if (ev.type === "cleared") {
      ctxEstimate = 0;
      setRing(0, false);
      resetAssistant();
      setBusy(false);
      showWelcome();
    } else if (ev.type === "think") {
      curAction = "Thinking";
      thinkTail = (thinkTail + ev.text).slice(-1200);
      const wb = ensureWork();
      if (!curThinkEl) {
        curThinkEl = document.createElement("div");
        wb.appendChild(curThinkEl);
      }
      curThinkEl.textContent += ev.text;
      scroll();
    } else if (ev.type === "say") {
      ensureAssistant();
      curRaw += ev.text;
      curBody.innerHTML = renderMarkdown(curRaw.replace(/\\n+$/, ""), true);
      scroll();
    } else if (ev.type === "info" && /^MCP:/.test(String(ev.text || ""))) {
      // MCP status line: keep it visible above the reply rather than inside the collapsed work log
      clearWelcome();
      const n = document.createElement("div");
      n.className = "mcp-note";
      n.textContent = ev.text;
      log.appendChild(n);
      scroll();
    } else if (ev.type === "info") {
      if (busy) {
        const it = String(ev.text || "");
        if (/^→ /.test(it)) { curPhase = "tool"; toolName = it.slice(2).split("(")[0]; toolCmd = it.slice(2); toolOut = []; }
        else if (/^\\$ /.test(it)) { curPhase = "tool"; toolName = "run_command"; toolCmd = it.slice(2); toolOut = []; }
        else if (curPhase === "tool" && /^  /.test(it)) { toolOut.push(it.slice(2)); if (toolOut.length > 50) toolOut.shift(); }
        curAction = curPhase === "tool" && TOOL_LABELS[toolName] ? TOOL_LABELS[toolName] : it.replace(/^\[|\]$/g, "").slice(0, 60);
        if (workStart) { liveAction.textContent = curAction; liveTime.textContent = fmtElapsed(Math.max(1, Math.round((Date.now() - workStart) / 1000))); }
        const wb = ensureWork();
        curThinkEl = null;
        const row = document.createElement("div");
        row.textContent = ev.text;
        wb.appendChild(row);
        scroll();
      } else {
        addMsg("assistant", ev.text);
      }
    } else if (ev.type === "stats" && ev.stats && wantUsagePop) {
      wantUsagePop = false;
      renderUsagePop(ev.stats);
    } else if (ev.type === "stats" && ev.stats) {
      const s = ev.stats;
      const h = s.historic || {};
      const pct = Math.min(100, Math.max(0, Number(s.context_pct) || 0));
      const barCls = pct >= 85 ? "stat-bar-fill crit" : pct >= 70 ? "stat-bar-fill warn" : "stat-bar-fill";
      const ctxK = (s.prompt_tokens / 1000).toFixed(1) + "k / " + Math.round(s.context / 1000) + "k (" + pct + "%)";
      const row = (k, v) => '<span class="stats-k">' + escHtml(k) + '</span><span class="stats-v">' + escHtml(String(v)) + '</span>';
      let sparkHtml = "";
      const pts = Array.isArray(s.tok_s_history) ? s.tok_s_history.filter((x) => x > 0) : [];
      if (pts.length >= 2) {
        const mn = Math.min(...pts), mx = Math.max(...pts), span = Math.max(1, mx - mn);
        const coords = pts.map((v, i) => {
          const x = (i / (pts.length - 1)) * 100;
          const y = 22 - ((v - mn) / span) * 18;
          return x.toFixed(1) + "," + y.toFixed(1);
        }).join(" ");
        sparkHtml = '<div class="stat-bar-wrap"><svg class="spark-svg" viewBox="0 0 100 26" preserveAspectRatio="none">'
          + '<polyline fill="none" stroke="var(--m-teal)" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" points="' + coords + '"/>'
          + '</svg></div>';
      }
      let modelsHtml = "";
      const mEntries = Object.entries(h.models || {}).filter(([n]) => !n.startsWith("fake:")).sort((a, b) => (b[1].turns || 0) - (a[1].turns || 0)).slice(0, 5);
      if (mEntries.length) {
        const maxT = Math.max(1, ...mEntries.map(([, v]) => v.turns || 0));
        modelsHtml = '<div class="stats-sec">Models Used</div>' + mEntries.map(([mName, mv]) => {
          const w = Math.max(6, Math.round(100 * (mv.turns || 0) / maxT));
          const pk = mv.peak_tok_s ? " · " + mv.peak_tok_s + " tok/s" : "";
          return '<div class="mb-row"><div class="mb-head"><span>' + escHtml(mName) + '</span><span>'
            + (mv.turns || 0) + ' turns' + escHtml(pk) + '</span></div>'
            + '<div class="stat-bar-track"><div class="stat-bar-fill" style="width:' + w + '%"></div></div></div>';
        }).join("");
      }
      const savedUsd = (((h.total_eval_tokens || 0) * 15) / 1e6 + ((h.turns || 0) * 4000 * 3) / 1e6);
      const savedStr = "$" + savedUsd.toFixed(2) + " est. vs cloud API";
      const html = [
        '<div class="stats-sec">Session</div>',
        row("mentat", "v" + (s.ext_version || "0.1")),
        row("Model", s.model + " (" + s.profile + " · " + s.mode + ")"),
        row("Speed", (s.last_tok_s ? s.last_tok_s + " tok/s" : "—") + (s.last_prefill_s ? " · prefill " + s.last_prefill_s + "s" : "")),
        sparkHtml,
        row("Context", ctxK),
        '<div class="stat-bar-wrap"><div class="stat-bar-track"><div class="' + barCls + '" style="width:' + pct + '%"></div></div></div>',
        row("Activity", s.turns + " turns · " + s.tool_calls + " tools · " + s.files_edited + " edits"),
        row("Output", s.total_eval_tokens + " tok"),
        row("GPU", s.gpu || "idle"),
        row("MCP", s.mcp_servers && s.mcp_servers.length ? s.mcp_servers.join(", ") : "none"),
        '<div class="stats-sec">All-Time (local)</div>',
        row("Totals", (h.turns || 0) + " turns · " + (h.tool_calls || 0) + " tools"),
        row("Output", (h.total_eval_tokens || 0) + " tok"),
        row("API saved", savedStr),
        row("Peak", h.peak_tok_s ? h.peak_tok_s + " tok/s" : "—"),
        modelsHtml,
      ].join("");
      usagePop.innerHTML = '<div class="up-head"><strong>Stats for Nerds</strong><span class="up-acts" style="margin-left:auto;">'
        + '<button id="closeStatsPop" title="Close">✕</button></span></div>'
        + '<div class="stats-grid" style="max-height:58vh;overflow-y:auto;">' + html + '</div>';
      usagePop.classList.add("open");
      const cb = document.getElementById("closeStatsPop");
      if (cb) cb.onclick = () => usagePop.classList.remove("open");
    } else if (ev.type === "progress") {
      if (ev.phase === "reading" && curPhase !== "reading") thinkTail = "";
      lastProgress = ev; lastProgressAt = Date.now();
      curPhase = ev.phase; if (ev.phase !== "drafting") toolCmd = "";
      renderLive();
    } else if (ev.type === "tool_start") {
      curPhase = "tool"; toolName = String(ev.name || ""); toolCmd = String(ev.detail || ""); toolOut = [];
      curAction = TOOL_LABELS[toolName] || toolName.replace(/^mcp__/, "MCP ");
      renderLive();
    } else if (ev.type === "tool_output") {
      const clean = String(ev.text || "").replace(/\\x1b\\[[0-9;?]*[A-Za-z]/g, "").replace(/\\r/g, "");
      if (clean) toolOut.push(clean);
      if (toolOut.length > 50) toolOut.shift();
    } else if (ev.type === "steered") {
      (ev.ids || []).forEach((id) => {
        const i = queuedTasks.findIndex((t) => t.id === id);
        if (i < 0) return;
        const t = queuedTasks.splice(i, 1)[0];
        if (curBody && curRaw.trim()) curBody.innerHTML = renderMarkdown(curRaw.trim(), false);
        const keepStart = runStart;
        resetAssistant();
        addUserMsg(t.text, t.images);
        if (!busy) setBusy(true); else runStart = keepStart;
        ensureWork();
      });
      renderQueue();
    } else if (ev.type === "cancelled") {
      if (ev.idle && !busy) return;
      if (curBody && curRaw.trim()) curBody.innerHTML = renderMarkdown(curRaw.trim(), false);
      log.querySelectorAll(".card-actions").forEach((a) => {
        if (a.querySelector("button")) a.innerHTML = '<span style="font-size:11px;opacity:0.6;">Cancelled by Stop</span>';
      });
      log.querySelectorAll(".ask-card .ask-input, .ask-card button").forEach((x) => { x.disabled = true; });
      const hadWork = Boolean(workStart);
      setBusy(false);
      resetAssistant();
      if (hadWork || ev.text) addFoot("Stopped", ev.actions);
      queuePaused = queuedTasks.length > 0;
      renderQueue();
    } else if (ev.type === "error") {
      setBusy(false);
      resetAssistant();
      addMsg("error", ev.text);
    } else if (ev.type === "done") {
      const finalTxt = String(ev.text || "").trim();
      if (curBody) {
        let out = curRaw.trim();
        if (finalTxt && !out.endsWith(finalTxt)) out = (out ? out + "\\n\\n" : "") + finalTxt;
        curBody.innerHTML = renderMarkdown(out, false);
      } else if (finalTxt) {
        const el = addMsg("assistant", "");
        el.innerHTML = renderMarkdown(finalTxt, false);
      }
      const hadWork = Boolean(workStart);
      setBusy(false);
      resetAssistant();
      const unfinished = Array.isArray(ev.unfinished) ? ev.unfinished : [];
      if (hadWork || (ev.actions && ev.actions.length) || unfinished.length) addFoot(unfinished.length ? "Not finished" : "Done", ev.actions);
      // Steer messages already handed to the agent run next on their own; "After" items go when nothing is pending.
      if (!queuePaused && queuedTasks.length && !queuedTasks.some((t) => t.sent)) sendNextQueued();
      else renderQueue();
    } else if (ev.type === "approve_edit") {
      waitingOnPerson();
      finishWork();
      clearWelcome();
      const st = diffStats(ev.diff || "");
      const card = document.createElement("div");
      card.className = "card";
      const head = document.createElement("div");
      head.className = "card-head";
      head.innerHTML = "<strong>" + escHtml(ev.path) + '</strong><span class="stats"><span class="stat-add">+'
        + st.add + '</span> <span class="stat-del">-' + st.del + "</span></span>";
      card.appendChild(head);
      const pre = document.createElement("pre");
      pre.innerHTML = renderDiffHtml(ev.diff || "");
      card.appendChild(pre);
      const actions = document.createElement("div");
      actions.className = "card-actions";
      const accept = document.createElement("button");
      accept.className = "primary"; accept.textContent = "Accept";
      const reject = document.createElement("button");
      reject.className = "outline"; reject.textContent = "Reject";
      const show = document.createElement("button");
      show.className = "outline"; show.textContent = "Review";
      show.onclick = () => vscode.postMessage({ type: "show_diff", id: ev.id });
      const resolve = (approved) => {
        actions.innerHTML = approved
          ? '<span style="font-size:11px;color:var(--m-teal);">&#10003; Accepted</span>'
          : '<span style="font-size:11px;color:#f48771;">&#10005; Rejected</span>';
        personAnswered();
        vscode.postMessage({ type: "approval", id: ev.id, approved });
      };
      accept.onclick = () => resolve(true);
      reject.onclick = () => resolve(false);
      actions.append(accept, reject, show);
      card.appendChild(actions);
      log.appendChild(card);
      scroll();
    } else if (ev.type === "approve_command") {
      waitingOnPerson();
      finishWork();
      clearWelcome();
      const card = document.createElement("div");
      card.className = "card";
      const cmdText = String(ev.command || "");
      let label = "", body = "$ " + cmdText;
      if (/^start MCP server/i.test(cmdText)) { label = "MCP server"; body = cmdText.replace(/^start MCP server\s*/i, ""); }
      else if (/^mcp:/i.test(cmdText)) { label = "MCP tool"; body = cmdText.replace(/^mcp:/i, ""); }
      if (label) {
        const lab = document.createElement("div");
        lab.className = "cmd-label";
        lab.textContent = label;
        card.appendChild(lab);
      }
      const pre = document.createElement("pre");
      pre.className = "wrap";
      pre.textContent = body;
      card.appendChild(pre);
      const actions = document.createElement("div");
      actions.className = "card-actions";
      const run = document.createElement("button");
      run.className = "primary"; run.textContent = "Once";
      const deny = document.createElement("button");
      deny.className = "outline"; deny.textContent = "Decline";
      const resolve = (approved, remember) => {
        card.remove();
        const m = { type: "approval", id: ev.id, approved };
        if (remember) m.remember = remember;
        personAnswered();
        vscode.postMessage(m);
      };
      run.onclick = () => resolve(true);
      deny.onclick = () => resolve(false);
      actions.append(run);
      const rem = ev.remember || {};
      if (rem.chat) {
        const chat = document.createElement("button");
        chat.className = "outline"; chat.textContent = "Session";
        chat.title = rem.project && rem.project.kind === "prefix"
          ? "Run, and don't ask again in this chat for commands starting with: " + rem.project.rule
          : "Run, and don't ask again in this chat for this exact command";
        chat.onclick = () => resolve(true, "chat");
        actions.append(chat);
      }
      if (rem.project) {
        const always = document.createElement("button");
        always.className = "outline";
        always.textContent = "Always";
        always.title = rem.project.kind === "prefix"
          ? "Run, and never ask again in this project for commands starting with: " + rem.project.rule + " (simple commands only; remove it under Approved commands)"
          : "Run, and never ask again in this project for this exact command (remove it under Approved commands)";
        always.onclick = () => resolve(true, "project");
        actions.append(always);
      }
      actions.append(deny);
      if (rem.why) {
        const w = document.createElement("div");
        w.className = "cmd-why";
        w.textContent = rem.why;
        card.appendChild(w);
      }
      card.appendChild(actions);
      log.appendChild(card);
      scroll();
    } else if (ev.type === "approve_access") {
      waitingOnPerson();
      finishWork();
      clearWelcome();
      const card = document.createElement("div");
      card.className = "card";
      const lab = document.createElement("div");
      lab.className = "cmd-label";
      lab.textContent = ev.kind === "credentials" ? "Credentials" : ev.kind === "env" ? "Secrets file" : "Outside the project";
      card.appendChild(lab);
      const q = document.createElement("div");
      q.textContent = String(ev.question || "Allow access?");
      card.appendChild(q);
      const actions = document.createElement("div");
      actions.className = "card-actions";
      const choices = Array.isArray(ev.choices) ? ev.choices : ["once"];
      const labels = { once: "Once", always: "Always" };
      const titles = {
        once: "Allow this access once",
        always: ev.kind === "env" ? "Always allow reading .env files in this project" : "Always allow reading files in this folder",
      };
      const resolve = (choice) => {
        card.remove();
        personAnswered();
        vscode.postMessage({ type: "approval", id: ev.id, approved: choice !== "no", choice });
      };
      choices.forEach((c, i) => {
        const b = document.createElement("button");
        b.className = i === 0 ? "primary" : "outline";
        b.textContent = labels[c] || c;
        if (titles[c]) b.title = titles[c];
        b.onclick = () => resolve(c);
        actions.appendChild(b);
      });
      const no = document.createElement("button");
      no.className = "outline"; no.textContent = "Decline";
      no.onclick = () => resolve("no");
      actions.appendChild(no);
      card.appendChild(actions);
      log.appendChild(card);
      scroll();
    } else if (ev.type === "ask") {
      waitingOnPerson();
      finishWork();
      clearWelcome();
      const card = document.createElement("div");
      card.className = "card ask-card";
      const lbl = document.createElement("div");
      lbl.className = "ask-label";
      lbl.textContent = "Question";
      const q = document.createElement("div");
      q.className = "ask-q";
      q.innerHTML = renderMarkdown(String(ev.question || ""), false);
      const row = document.createElement("div");
      row.className = "card-actions";
      const ans = document.createElement("input");
      ans.className = "ask-input";
      ans.placeholder = "Type your reply and press Enter...";
      const btn = document.createElement("button");
      btn.className = "ask-reply-btn"; btn.textContent = "Reply";
      const submit = () => {
        const val = ans.value.trim();
        row.innerHTML = '<span style="font-size:11px;color:var(--m-teal);">&#10003; Replied: ' + escHtml(val || "(empty)") + '</span>';
        resetAssistant();
        personAnswered();
        vscode.postMessage({ type: "answer", id: ev.id, text: val });
      };
      btn.onclick = submit;
      ans.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); submit(); } };
      row.append(ans, btn);
      card.append(lbl, q, row);
      log.appendChild(card);
      scroll();
      ans.focus();
    }
  });
  vscode.postMessage({ type: "webview_ready" });
</script>
</body>
</html>`;
  }
}

// mentat.railStyle used to offer "worm" and "head". They looked the same as "sandworm" and "line"
// except for the jump-to-latest button, so they were folded into those two (0.1.172).
const RAIL_STYLE_MIGRATION = { worm: "sandworm", head: "line" };
function normalizeRailStyle(v) {
  const s = RAIL_STYLE_MIGRATION[v] || v;
  return s === "sandworm" ? "sandworm" : "line";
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
    const id = name.slice(0, -3).toLowerCase().replace(/[^a-z0-9-]+/g, "-").replace(/^-+|-+$/g, "");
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
    const prompt = body.trim();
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

const AGENT_START_SETTINGS = ["command", "model", "autoEdit", "autoChecks", "reviewer", "orchestrator", "attribution", "allowCommands"];

function activate(context) {
  migrateRailStyle();
  migrateAllowCommands();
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
    vscode.commands.registerCommand("mentat.undo", () => viewProvider.undoLast()),
    vscode.commands.registerCommand("mentat.update", () => viewProvider._runUpdate()),
    vscode.commands.registerCommand("mentat.serverMenu", () => viewProvider.serverMenu()),
    vscode.commands.registerCommand("mentat.menuAction", (action) => viewProvider._menuAction(String(action || ""))),
    vscode.commands.registerCommand("mentat.history", () => viewProvider.showHistory()),
    vscode.commands.registerCommand("mentat.incognito", () => viewProvider.setIncognito(true)),
    vscode.commands.registerCommand("mentat.askSelection", () => viewProvider.askSelection()),
    vscode.commands.registerCommand("mentat.allowedCommands", () => viewProvider.openAllowedCommands()),
    vscode.commands.registerCommand("mentat.openSettings", async (focusKey) => {
      // Opened from VS Code's Settings page (it floats as a modal there): close it so ours is visible.
      try { await vscode.commands.executeCommand("workbench.action.closeModalEditor"); } catch {}
      SettingsPanel.show(context, typeof focusKey === "string" ? focusKey : undefined);
    }),
    vscode.workspace.onDidChangeConfiguration((e) => {
      // Settings the agent reads at startup: restart it before the next message (never mid-turn).
      if (AGENT_START_SETTINGS.some((k) => e.affectsConfiguration(`mentat.${k}`))) viewProvider._markRestart();
      if (e.affectsConfiguration("mentat.allowCommands")) viewProvider._postAllowList();
      if (e.affectsConfiguration("mentat.historyKeep")) viewProvider._historyKeepChanged();
      if (e.affectsConfiguration("mentat.railStyle")) {
        viewProvider._post({ type: "rail_style", value: normalizeRailStyle(vscode.workspace.getConfiguration("mentat").get("railStyle")) });
      }
    })
  );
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

function deactivate() {}

module.exports = { activate, deactivate };
