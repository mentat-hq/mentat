"use strict";

// Mentat local-only VS Code extension.
// Zero runtime dependencies, zero network code: spawns `mentat agent --json` over stdin/stdout.

const vscode = require("vscode");
const cp = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");
const crypto = require("crypto");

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

class MentatViewProvider {
  constructor(context, diffProvider) {
    this._context = context;
    this._diffProvider = diffProvider;
    this._view = null;
    this._proc = null;
    this._buf = "";
    this._pendingDiffs = new Map();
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

  _workspaceRoot() {
    const folders = vscode.workspace.workspaceFolders;
    return folders && folders.length > 0 ? folders[0].uri.fsPath : os.homedir();
  }

  _ensureProcess() {
    if (this._proc && !this._proc.killed) return;
    const cfg = vscode.workspace.getConfiguration("mentat");
    const cmd = resolveMentatCommand(cfg.get("command", "mentat"));
    const model = (cfg.get("model", "") || "").trim();
    const autoEdit = Boolean(cfg.get("autoEdit", false));
    const root = this._workspaceRoot();

    const args = ["agent", "--json", "--dir", root];
    if (model) args.push("--model", model);
    if (autoEdit) args.push("--auto-edit");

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
      this._proc = null;
    });

    proc.on("exit", (code) => {
      this._proc = null;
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

  _onAgentEvent(ev) {
    if (ev.type === "approve_edit") {
      this._openDiff(ev.id, ev.path, ev.old, ev.new).catch(() => {});
    }
    if (this._view && !this._view.visible) {
      if (ev.type === "done") {
        this._view.badge = { value: 1, tooltip: "Mentat finished" };
      } else if (ev.type === "approve_edit" || ev.type === "approve_command" || ev.type === "ask") {
        this._view.badge = { value: 1, tooltip: "Mentat is waiting for your input" };
      }
    }
    this._post(ev);
  }

  _onWebviewMessage(msg) {
    if (msg.type === "task") {
      this._send({ type: "task", text: msg.text });
    } else if (msg.type === "approval") {
      const diff = this._pendingDiffs.get(msg.id);
      if (diff) {
        this._closeDiffTab(diff.newUri).catch(() => {});
        this._diffProvider.delete(diff.newUri);
        this._pendingDiffs.delete(msg.id);
      }
      this._send({ type: "approval", id: msg.id, approved: Boolean(msg.approved) });
    } else if (msg.type === "attach_context") {
      this._attachActiveContext(Boolean(msg.selectionOnly));
    } else if (msg.type === "answer") {
      this._send({ type: "answer", id: msg.id, text: String(msg.text || "") });
    } else if (msg.type === "set_plan") {
      this._send({ type: "set_plan", plan: Boolean(msg.plan) });
    } else if (msg.type === "undo") {
      this._send({ type: "undo" });
    } else if (msg.type === "clear") {
      this._send({ type: "clear" });
    } else if (msg.type === "stop") {
      this._stopProcess();
      this._post({ type: "info", text: "Stopped. Restarting agent..." });
      this._ensureProcess();
    } else if (msg.type === "show_diff") {
      const diff = this._pendingDiffs.get(msg.id);
      if (diff) {
        vscode.commands.executeCommand("vscode.diff", diff.oldUri, diff.newUri, `Mentat proposed: ${diff.relPath}`);
      }
    }
  }

  _getHtml(webview) {
    const nonce = crypto.randomBytes(16).toString("hex");
    return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-${nonce}';">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<style>
  * { box-sizing: border-box; }
  body {
    margin: 0; padding: 0; height: 100vh; display: flex; flex-direction: column;
    font-family: var(--vscode-font-family); font-size: var(--vscode-font-size);
    color: var(--vscode-foreground); background: var(--vscode-sideBar-background);
  }
  .toolbar {
    display: flex; align-items: center; gap: 6px; padding: 6px 8px;
    border-bottom: 1px solid var(--vscode-panel-border); flex-wrap: wrap;
  }
  .badge {
    font-size: 11px; opacity: 0.8; margin-right: auto;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 140px;
  }
  button {
    background: var(--vscode-button-secondaryBackground);
    color: var(--vscode-button-secondaryForeground);
    border: none; border-radius: 3px; padding: 3px 8px; cursor: pointer; font-size: 11px;
  }
  button:hover { background: var(--vscode-button-secondaryHoverBackground); }
  button.primary {
    background: var(--vscode-button-background); color: var(--vscode-button-foreground);
  }
  button.primary:hover { background: var(--vscode-button-hoverBackground); }
  button.plan-on { background: var(--vscode-statusBarItem-warningBackground, #8a6d3b); color: #fff; }
  #log {
    flex: 1; overflow-y: auto; padding: 8px; display: flex; flex-direction: column; gap: 8px;
  }
  .msg { padding: 6px 8px; border-radius: 4px; white-space: pre-wrap; word-break: break-word; line-height: 1.4; }
  .msg.user { background: var(--vscode-input-background); border-left: 3px solid var(--vscode-focusBorder); }
  .msg.assistant { background: transparent; }
  .msg.assistant code {
    font-family: var(--vscode-editor-font-family); font-size: 0.92em;
    background: var(--vscode-textCodeBlock-background, rgba(127,127,127,0.18));
    padding: 1px 4px; border-radius: 3px;
  }
  .code-block {
    margin: 6px 0; border: 1px solid var(--vscode-panel-border); border-radius: 4px; overflow: hidden;
    background: var(--vscode-textCodeBlock-background, var(--vscode-editor-background));
  }
  .code-header {
    display: flex; justify-content: space-between; align-items: center;
    padding: 2px 8px; font-size: 10px; opacity: 0.8;
    border-bottom: 1px solid var(--vscode-panel-border);
  }
  .code-block pre {
    margin: 0; padding: 6px 8px; overflow-x: auto; font-size: 11px;
    font-family: var(--vscode-editor-font-family); white-space: pre;
  }
  .diff-add { color: var(--vscode-gitDecoration-addedResourceForeground, #4ec9b0); background: rgba(78, 201, 176, 0.1); display: block; }
  .diff-del { color: var(--vscode-gitDecoration-deletedResourceForeground, #f48771); background: rgba(244, 135, 113, 0.1); display: block; }
  .diff-hunk { color: var(--vscode-textLink-foreground, #569cd6); opacity: 0.85; display: block; }
  .msg.info { font-size: 11px; opacity: 0.8; font-family: var(--vscode-editor-font-family); padding: 2px 4px; }
  .msg.error { background: var(--vscode-inputValidation-errorBackground); border: 1px solid var(--vscode-inputValidation-errorBorder); }
  details.think { font-size: 11px; opacity: 0.75; margin-bottom: 4px; }
  details.think summary { cursor: pointer; }
  .card {
    border: 1px solid var(--vscode-panel-border); border-radius: 4px; padding: 8px;
    background: var(--vscode-editor-background); display: flex; flex-direction: column; gap: 6px;
  }
  .card pre {
    margin: 0; max-height: 180px; overflow: auto; font-size: 11px;
    font-family: var(--vscode-editor-font-family); white-space: pre;
  }
  .card-actions { display: flex; gap: 6px; }
  .context-bar {
    display: flex; gap: 6px; padding: 4px 8px 0; border-top: 1px solid var(--vscode-panel-border);
  }
  .composer {
    display: flex; gap: 6px; padding: 6px 8px 8px;
  }
  textarea {
    flex: 1; resize: none; min-height: 44px; max-height: 140px; padding: 6px;
    background: var(--vscode-input-background); color: var(--vscode-input-foreground);
    border: 1px solid var(--vscode-input-border, transparent); border-radius: 3px;
    font-family: var(--vscode-font-family); font-size: var(--vscode-font-size);
  }
  textarea:focus { outline: 1px solid var(--vscode-focusBorder); }
</style>
</head>
<body>
  <div class="toolbar">
    <span class="badge" id="modelBadge">Mentat · 127.0.0.1</span>
    <button id="planBtn" title="Toggle Plan (read-only) vs Act mode">ACT</button>
    <button id="undoBtn" title="Revert last edit">Undo</button>
    <button id="clearBtn" title="Start a new conversation">Clear</button>
    <button id="stopBtn" title="Stop current run">Stop</button>
  </div>
  <div id="log"></div>
  <div class="context-bar">
    <button id="addFileBtn" title="Attach active file path">+ File</button>
    <button id="addSelBtn" title="Attach highlighted selection">+ Selection</button>
  </div>
  <div class="composer">
    <textarea id="input" placeholder="Ask Mentat (Enter to send, Shift+Enter for newline)..."></textarea>
    <button id="sendBtn" class="primary">Send</button>
  </div>
<script nonce="${nonce}">
  const vscode = acquireVsCodeApi();
  const log = document.getElementById("log");
  const input = document.getElementById("input");
  const planBtn = document.getElementById("planBtn");
  const modelBadge = document.getElementById("modelBadge");
  let isPlan = false;
  let curAssistant = null;
  let curBody = null;
  let curRaw = "";
  let curThink = null;

  function scroll() { log.scrollTop = log.scrollHeight; }

  function escHtml(s) {
    return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  function renderMarkdown(md) {
    const parts = md.split(/(\`\`\`[\s\S]*?\`\`\`)/g);
    return parts.map((part) => {
      if (part.startsWith("\`\`\`") && part.endsWith("\`\`\`")) {
        const inner = part.slice(3, -3);
        const nl = inner.indexOf("\\n");
        const lang = nl >= 0 ? inner.slice(0, nl).trim() : "";
        const code = nl >= 0 ? inner.slice(nl + 1) : inner;
        return '<div class="code-block"><div class="code-header"><span>' + escHtml(lang || "code")
          + '</span><button class="copy-btn" data-code="' + encodeURIComponent(code) + '">Copy</button></div><pre>'
          + escHtml(code) + "</pre></div>";
      }
      return escHtml(part)
        .replace(/\`([^\`]+)\`/g, "<code>$1</code>")
        .replace(/\\*\\*([^\\*]+)\\*\\*/g, "<strong>$1</strong>");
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

  log.addEventListener("click", (e) => {
    const btn = e.target.closest(".copy-btn");
    if (!btn) return;
    const code = decodeURIComponent(btn.getAttribute("data-code") || "");
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(code).then(() => {
        btn.textContent = "Copied";
        setTimeout(() => { btn.textContent = "Copy"; }, 1200);
      });
    }
  });

  function addMsg(cls, text) {
    const el = document.createElement("div");
    el.className = "msg " + cls;
    el.textContent = text;
    log.appendChild(el);
    scroll();
    return el;
  }

  function ensureAssistant() {
    if (!curAssistant) {
      curAssistant = addMsg("assistant", "");
      curBody = document.createElement("div");
      curAssistant.appendChild(curBody);
      curRaw = "";
      curThink = null;
    }
    return curAssistant;
  }

  function resetAssistant() {
    curAssistant = null;
    curBody = null;
    curRaw = "";
    curThink = null;
  }

  function sendTask() {
    const text = input.value.trim();
    if (!text) return;
    input.value = "";
    resetAssistant();
    addMsg("user", text);
    vscode.postMessage({ type: "task", text });
  }

  document.getElementById("sendBtn").onclick = sendTask;
  document.getElementById("addFileBtn").onclick = () => vscode.postMessage({ type: "attach_context", selectionOnly: false });
  document.getElementById("addSelBtn").onclick = () => vscode.postMessage({ type: "attach_context", selectionOnly: true });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendTask(); }
  });
  planBtn.onclick = () => {
    isPlan = !isPlan;
    vscode.postMessage({ type: "set_plan", plan: isPlan });
  };
  document.getElementById("undoBtn").onclick = () => vscode.postMessage({ type: "undo" });
  document.getElementById("clearBtn").onclick = () => {
    log.innerHTML = "";
    resetAssistant();
    vscode.postMessage({ type: "clear" });
  };
  document.getElementById("stopBtn").onclick = () => vscode.postMessage({ type: "stop" });

  function updatePlanBtn() {
    planBtn.textContent = isPlan ? "PLAN" : "ACT";
    planBtn.className = isPlan ? "plan-on" : "";
  }

  window.addEventListener("message", ({ data: ev }) => {
    if (ev.type === "ready") {
      modelBadge.textContent = ev.model + " · local";
      isPlan = Boolean(ev.plan);
      updatePlanBtn();
    } else if (ev.type === "mode") {
      isPlan = Boolean(ev.plan);
      updatePlanBtn();
      addMsg("info", isPlan ? "PLAN mode (read-only)" : "ACT mode (edits & commands with approval)");
    } else if (ev.type === "insert_input") {
      input.value = (input.value ? input.value + "\\n" : "") + ev.text;
      input.focus();
    } else if (ev.type === "cleared") {
      log.innerHTML = "";
      resetAssistant();
    } else if (ev.type === "think") {
      const box = ensureAssistant();
      if (!curThink) {
        const det = document.createElement("details");
        det.className = "think";
        const sum = document.createElement("summary");
        sum.textContent = "Thinking...";
        const body = document.createElement("div");
        det.appendChild(sum);
        det.appendChild(body);
        box.insertBefore(det, curBody);
        curThink = body;
      }
      curThink.textContent += ev.text;
      scroll();
    } else if (ev.type === "say") {
      ensureAssistant();
      curRaw += ev.text;
      curBody.innerHTML = renderMarkdown(curRaw);
      scroll();
    } else if (ev.type === "info") {
      resetAssistant();
      addMsg("info", ev.text);
    } else if (ev.type === "error") {
      resetAssistant();
      addMsg("error", ev.text);
    } else if (ev.type === "done") {
      resetAssistant();
    } else if (ev.type === "approve_edit") {
      resetAssistant();
      const card = document.createElement("div");
      card.className = "card";
      const title = document.createElement("strong");
      title.textContent = "Edit: " + ev.path;
      card.appendChild(title);
      const pre = document.createElement("pre");
      pre.innerHTML = renderDiffHtml(ev.diff || "");
      card.appendChild(pre);
      const actions = document.createElement("div");
      actions.className = "card-actions";
      const accept = document.createElement("button");
      accept.className = "primary"; accept.textContent = "Accept";
      const reject = document.createElement("button");
      reject.textContent = "Reject";
      const show = document.createElement("button");
      show.textContent = "Show Diff";
      show.onclick = () => vscode.postMessage({ type: "show_diff", id: ev.id });
      const resolve = (approved) => {
        accept.disabled = reject.disabled = true;
        accept.textContent = approved ? "Accepted" : "Accept";
        reject.textContent = approved ? "Reject" : "Rejected";
        vscode.postMessage({ type: "approval", id: ev.id, approved });
      };
      accept.onclick = () => resolve(true);
      reject.onclick = () => resolve(false);
      actions.append(accept, reject, show);
      card.appendChild(actions);
      log.appendChild(card);
      scroll();
    } else if (ev.type === "approve_command") {
      curAssistant = null;
      curThink = null;
      const card = document.createElement("div");
      card.className = "card";
      const pre = document.createElement("pre");
      pre.textContent = "$ " + ev.command;
      card.appendChild(pre);
      const actions = document.createElement("div");
      actions.className = "card-actions";
      const run = document.createElement("button");
      run.className = "primary"; run.textContent = "Run";
      const deny = document.createElement("button");
      deny.textContent = "Decline";
      const resolve = (approved) => {
        run.disabled = deny.disabled = true;
        vscode.postMessage({ type: "approval", id: ev.id, approved });
      };
      run.onclick = () => resolve(true);
      deny.onclick = () => resolve(false);
      actions.append(run, deny);
      card.appendChild(actions);
      log.appendChild(card);
      scroll();
    } else if (ev.type === "ask") {
      curAssistant = null;
      curThink = null;
      const card = document.createElement("div");
      card.className = "card";
      const q = document.createElement("div");
      q.textContent = "? " + ev.question;
      const row = document.createElement("div");
      row.className = "card-actions";
      const ans = document.createElement("input");
      ans.style.flex = "1";
      const btn = document.createElement("button");
      btn.className = "primary"; btn.textContent = "Reply";
      btn.onclick = () => {
        ans.disabled = btn.disabled = true;
        vscode.postMessage({ type: "answer", id: ev.id, text: ans.value });
      };
      row.append(ans, btn);
      card.append(q, row);
      log.appendChild(card);
      scroll();
    }
  });
</script>
</body>
</html>`;
  }
}

function activate(context) {
  const diffProvider = new DiffContentProvider();
  const viewProvider = new MentatViewProvider(context, diffProvider);
  context.subscriptions.push(
    vscode.workspace.registerTextDocumentContentProvider(DIFF_SCHEME, diffProvider),
    vscode.window.registerWebviewViewProvider("mentat.chatView", viewProvider, {
      webviewOptions: { retainContextWhenHidden: true },
    }),
    vscode.commands.registerCommand("mentat.newChat", () => viewProvider.newChat()),
    vscode.commands.registerCommand("mentat.askSelection", () => viewProvider.askSelection())
  );
}

function deactivate() {}

module.exports = { activate, deactivate };
