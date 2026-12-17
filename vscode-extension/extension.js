"use strict";

// Mentat local-only VS Code extension.
// Zero runtime dependencies, zero network code: spawns `mentat agent --json` over stdin/stdout.

const vscode = require("vscode");
const cp = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");
const crypto = require("crypto");
const { buildPanelHtml } = require("./webview");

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

function resolveMentatCommand(configured) {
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
    webviewView.webview.options = {
      enableScripts: true,
      localResourceRoots: [vscode.Uri.joinPath(this._context.extensionUri, "media")],
    };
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
    this._allowRestartPending = false;
    const root = this._workspaceRoot();

    const args = ["agent", "--json", "--dir", root];
    if (model) args.push("--model", model);
    if (autoEdit) args.push("--auto-edit");
    if (useOrchestrator) args.push("--orchestrator");
    if (!cfg.get("attribution", true)) args.push("--no-attribution");
    if (!cfg.get("autoChecks", true)) args.push("--no-checks");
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
    const proc = cp.spawn(cmd, args, { cwd: root, env, stdio: ["pipe", "pipe", "pipe"] });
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
      { label: "$(history) History", description: "resume a past chat", action: "history" },
      { label: "$(sparkle) Model", description: model, action: "switch" },
      { label: "$(person) Profile", description: "coder · ux · stats · sysops", action: "profile" },
      { label: "$(book) Init project rules", description: "generate .mentat/rules.md", action: "init" },
      { label: "$(discard) Rollback", description: "revert last turn", action: "rollback" },
      { label: "$(checklist) Rules...", description: "what the agent always follows (worktrees, warnings, tests)", action: "agent_rules" },
      { label: "$(terminal) Allowed commands...", description: "prefixes that run without asking", action: "allowed_commands" },
      { label: "$(shield) Approved commands...", description: "view or remove remembered approvals", action: "rules" },
      { label: "$(folder-opened) Add readable folder...", description: "e.g. another repo mentat may read", action: "add_folder" },
      { label: "$(key) .env values", description: "masked or shown to the model in this project", action: "trust_env" },
      { label: "$(pulse) Stats for Nerds", description: "tok/s, VRAM, history", action: "stats" },
      { label: "$(output) Open last worker log", description: "what the worker did in its last run", action: "worker_log" },
      { label: "$(clear-all) Unload GPU", description: "free VRAM", action: "unload" },
      { label: "$(trash) Remove model...", description: "free disk space", action: "remove_model" },
      { label: "$(play) Start Ollama", action: "start" },
      { label: "$(debug-stop) Stop Ollama", action: "stop" },
      { label: "$(cloud-download) Update mentat", action: "update" },
      { label: "$(gear) Settings...", description: "railStyle, autoEdit, model", action: "settings" },
    ], { placeHolder: `mentat v${this._extVersion()} · local` });
    if (!pick) return;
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
      vscode.commands.executeCommand("workbench.action.openSettings", "@ext:mentat.mentat-agent");
    } else if (pick.action === "update") {
      await this._runUpdate();
    }
  }

  async _runUpdate() {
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
    const items = sessions.map((s) => {
      const when = s.ts ? new Date(s.ts * 1000).toLocaleString() : "";
      const turns = `${s.turns || 1} turn${s.turns === 1 ? "" : "s"}`;
      return { label: s.title || "Untitled chat", description: `${turns}${when ? " · " + when : ""}`, id: s.id };
    });
    const chosen = await vscode.window.showQuickPick(items, { placeHolder: "Resume a previous mentat session" });
    if (chosen) {
      this._send({ type: "load_session", id: chosen.id });
    }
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
      vscode.commands.executeCommand("workbench.action.openSettings", "@ext:mentat.mentat-agent");
      return;
    }
    if (msg.type === "task") {
      if (this._allowRestartPending) this._stopProcess(); // pick up new allowed commands between turns
      const payload = { type: "task", text: msg.text };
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
    this._post({ type: "allow_list", items, pending: Boolean(this._allowRestartPending) });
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
    if (items.join("\n") !== before && this._proc) this._allowRestartPending = true;
    this._postAllowList();
  }

  _getHtml(webview) {
    // The panel lives in media/panel.html, panel.css and panel.js (#70); webview.js fills in the shell.
    const nonce = crypto.randomBytes(16).toString("hex");
    const rawRail = normalizeRailStyle(vscode.workspace.getConfiguration("mentat").get("railStyle"));
    const railCls = rawRail === "sandworm" ? "rail-worm rail-head" : "rail-line";
    const media = vscode.Uri.joinPath(this._context.extensionUri, "media");
    const csp = `default-src 'none'; img-src data: ${webview.cspSource}; style-src ${webview.cspSource} 'unsafe-inline'; script-src 'nonce-${nonce}';`;
    return buildPanelHtml({
      nonce, railCls, csp,
      cssUri: webview.asWebviewUri(vscode.Uri.joinPath(media, "panel.css")).toString(),
      jsUri: webview.asWebviewUri(vscode.Uri.joinPath(media, "panel.js")).toString(),
    });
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
    }),
    vscode.commands.registerCommand("mentat.newChat", () => viewProvider.newChat()),
    vscode.commands.registerCommand("mentat.undo", () => viewProvider.undoLast()),
    vscode.commands.registerCommand("mentat.update", () => viewProvider._runUpdate()),
    vscode.commands.registerCommand("mentat.serverMenu", () => viewProvider.serverMenu()),
    vscode.commands.registerCommand("mentat.history", () => viewProvider.showHistory()),
    vscode.commands.registerCommand("mentat.askSelection", () => viewProvider.askSelection()),
    vscode.commands.registerCommand("mentat.allowedCommands", () => viewProvider.openAllowedCommands())
  );
}

function deactivate() {}

module.exports = { activate, deactivate };
