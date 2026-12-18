// mentat Settings panel: a Dune-styled editor tab for every mentat.* setting.
// Values still live in VS Code configuration (User, or the Workspace when it overrides), so Settings
// Sync, per-project overrides and hand-edited settings.json keep working. Local only: the one external
// process is `ollama list` for model suggestions.
"use strict";
const vscode = require("vscode");
const cp = require("child_process");
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");

// Layout of the panel. Types, defaults and enum values come from package.json, so this only adds
// labels and grouping. Keys missing here still show up under "Other".
const SECTIONS = [
  { title: "Agent", rows: [
    { key: "model", label: "Model", control: "text", placeholder: "mentat's default", suggest: "models", fixed: [""] },
    { key: "orchestrator", label: "orchestrator mode", control: "toggle" },
    { key: "autoEdit", label: "Apply edits without asking", control: "toggle" },
    { key: "autoChecks", label: "Check after edits", control: "toggle" },
    { key: "reviewer", label: "Reviewer", control: "text", placeholder: "auto", suggest: "models", fixed: ["auto", "off"] },
    { key: "attribution", label: "Sign commits", control: "toggle" },
  ] },
  { title: "Permissions", rows: [
    { key: "allowCommands", label: "Allowed commands", control: "chips", placeholder: "e.g. docker compose ps" },
    { action: "rules", label: "Approved commands", description: "Remembered approvals.", button: "Manage" },
    { action: "add_folder", label: "Readable folders", description: "Extra reads.", button: "Add folder" },
    { action: "trust_env", label: ".env values", description: "Masked values.", button: "Choose" },
  ] },
  { title: "Project", rows: [
    { action: "profile", label: "Profile", description: "Specialist role.", button: "Choose" },
    { action: "agent_rules", label: "Agent rules", description: "Always followed.", button: "Edit" },
    { action: "init", label: "Project rules", description: "Generate rules.md.", button: "Generate" },
  ] },
  { title: "Chat", rows: [
    { action: "starters", label: "Starters", description: "Add, pin, hide.", button: "Edit" },
    { action: "incognito", label: "Ghost chat", description: "Nothing saved.", button: "New" },
    { action: "rollback", label: "Rollback", description: "Undo the last turn.", button: "Undo" },
    { action: "stats", label: "Stats for nerds", description: "Speed, VRAM.", button: "Show" },
    { action: "worker_log", label: "Worker log", description: "Last run.", button: "Open" },
  ] },
  { title: "Ollama", rows: [
    { action: "unload", label: "Unload GPU", description: "Free VRAM.", button: "Unload" },
    { action: "remove_model", label: "Remove model", description: "Free disk.", button: "Remove" },
    { action: "start", label: "Ollama service", description: "Start/stop.", button: "Start", button2: { action: "stop", label: "Stop" } },
  ] },
  { title: "History", rows: [
    { key: "historyKeep", label: "Keep chats", control: "segmented" },
  ] },
  { title: "Appearance", rows: [
    { key: "railStyle", label: "Turn rail", control: "segmented", preview: "rail" },
  ] },
  { title: "Advanced", rows: [
    { key: "command", label: "mentat CLI", control: "text", placeholder: "mentat", mono: true },
    { info: "version", label: "Version" },
    { action: "update", label: "Update mentat", description: "Get the latest.", button: "Update" },
    { action: "try_pr", label: "Try PR", description: "Test a PR build.", button: "Pick" },
  ] },
];

function schema() {
  const pkg = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "package.json"), "utf8"));
  const props = pkg.contributes.configuration.properties;
  const out = {};
  for (const [full, s] of Object.entries(props)) {
    if (full.startsWith("mentat.")) out[full.slice("mentat.".length)] = s;
  }
  return out;
}

function pkgVersion() {
  return JSON.parse(fs.readFileSync(path.join(__dirname, "..", "package.json"), "utf8")).version;
}

// Actions whose result shows in the chat: bring the chat into view first.
const CHAT_ACTIONS = new Set(["starters", "incognito", "rollback", "stats", "worker_log"]);

function controlFor(s) {
  if (s.type === "boolean") return "toggle";
  if (s.type === "array") return "chips";
  if (Array.isArray(s.enum)) return "segmented";
  return "text";
}

class SettingsPanel {
  /** Open (or reveal) the panel; focusKey scrolls to and highlights one setting. */
  static show(context, focusKey) {
    if (SettingsPanel.current) {
      SettingsPanel.current.panel.reveal(vscode.ViewColumn.Active);
      if (focusKey) SettingsPanel.current.post({ type: "focus", key: focusKey });
      return SettingsPanel.current;
    }
    SettingsPanel.current = new SettingsPanel(context, focusKey);
    return SettingsPanel.current;
  }

  constructor(context, focusKey) {
    this.dir = __dirname;
    this.focusKey = focusKey;
    this.models = [];
    this.panel = vscode.window.createWebviewPanel("mentat.settings", "mentat Settings", vscode.ViewColumn.Active, {
      enableScripts: true,
      retainContextWhenHidden: true,
      localResourceRoots: [vscode.Uri.file(this.dir), vscode.Uri.file(path.join(this.dir, "..", "media"))],
    });
    const icon = vscode.Uri.file(path.join(this.dir, "..", "media", "icon.svg"));
    this.panel.iconPath = icon;
    this.panel.webview.html = this.html();
    this.subs = [
      this.panel.webview.onDidReceiveMessage((m) => this.onMessage(m)),
      vscode.workspace.onDidChangeConfiguration((e) => { if (e.affectsConfiguration("mentat")) this.postState(); }),
      this.panel.onDidDispose(() => this.dispose()),
    ];
    this.loadModels();
  }

  /** The chat's mode (ask/edit/auto/shai-hulud): the page takes its accent from it, live. */
  static setMode(mode) {
    SettingsPanel.mode = String(mode || "edit");
    if (SettingsPanel.current) SettingsPanel.current.post({ type: "mode", mode: SettingsPanel.mode });
  }

  /** The running agent's version (from its "ready" event), shown next to the extension's in Advanced. */
  static setAgentVersion(v) {
    SettingsPanel.agentVersion = String(v || "");
    if (SettingsPanel.current) SettingsPanel.current.postState();
  }

  dispose() {
    for (const s of this.subs) s.dispose();
    if (SettingsPanel.current === this) SettingsPanel.current = undefined;
  }

  post(msg) { this.panel.webview.postMessage(msg); }

  html() {
    const w = this.panel.webview;
    const nonce = crypto.randomBytes(16).toString("hex");
    const uri = (f) => w.asWebviewUri(vscode.Uri.file(path.join(this.dir, f))).toString();
    return fs.readFileSync(path.join(this.dir, "settings.html"), "utf8")
      .replace(/\{\{csp\}\}/g, `default-src 'none'; img-src ${w.cspSource} data:; style-src ${w.cspSource}; script-src 'nonce-${nonce}';`)
      .replace(/\{\{nonce\}\}/g, nonce)
      .replace(/\{\{css\}\}/g, uri("settings.css"))
      .replace(/\{\{paletteCss\}\}/g, uri("../media/palette.css"))
      .replace(/\{\{railCss\}\}/g, uri("../media/rail.css"))
      .replace(/\{\{railJs\}\}/g, uri("../media/rail.js"))
      .replace(/\{\{js\}\}/g, uri("settings.js"));
  }

  state() {
    const cfg = vscode.workspace.getConfiguration("mentat");
    const sch = schema();
    const seen = new Set();
    const row = (spec) => {
      if (spec.action) return { ...spec, control: "action", key: "action:" + spec.action };
      if (spec.info === "version") {
        // One version for the extension and the agent; the running agent can lag until Update.
        const ext = pkgVersion();
        const agent = SettingsPanel.agentVersion || "";
        return { ...spec, control: "version", key: "info:version", value: ext, agentVersion: agent,
          description: agent && agent !== ext ? "Agent differs." : "Agent and extension." };
      }
      const s = sch[spec.key];
      if (!s) return null;
      seen.add(spec.key);
      const info = cfg.inspect(spec.key) || {};
      return {
        ...spec,
        control: spec.control || controlFor(s),
        description: (s.markdownDescription || s.description || "").replace(/\s*\[[^\]]*\]\([^)]*\)\.?/g, "").replace(/`/g, "").trim(),
        options: Array.isArray(s.enum) ? s.enum.map((v, i) => ({ value: v, about: (s.enumDescriptions || [])[i] || "" })) : undefined,
        value: cfg.get(spec.key),
        defaultValue: info.defaultValue !== undefined ? info.defaultValue : s.default,
        userSet: info.globalValue !== undefined,
        workspaceSet: info.workspaceValue !== undefined,
      };
    };
    const sections = SECTIONS.map((sec) => ({ title: sec.title, rows: sec.rows.map(row).filter(Boolean) }));
    const rest = Object.keys(sch).filter((k) => !seen.has(k)).map((k) => row({ key: k, label: k }));
    if (rest.length) sections.push({ title: "Other", rows: rest });
    return { type: "state", sections, hasWorkspace: Boolean(vscode.workspace.workspaceFolders && vscode.workspace.workspaceFolders.length), models: this.models };
  }

  postState() { this.post(this.state()); }

  loadModels() {
    cp.execFile("ollama", ["list"], { encoding: "utf8", timeout: 4000, windowsHide: true }, (err, out) => {
      if (err || !out) return;
      this.models = out.split("\n").slice(1).map((l) => l.trim().split(/\s+/)[0]).filter(Boolean);
      this.post({ type: "models", models: this.models });
    });
  }

  async onMessage(m) {
    const cfg = vscode.workspace.getConfiguration("mentat");
    if (m.type === "ready") {
      this.postState();
      this.post({ type: "mode", mode: SettingsPanel.mode });
      if (this.focusKey) this.post({ type: "focus", key: this.focusKey });
    } else if (m.type === "set" && typeof m.key === "string") {
      // Edit where the value currently comes from: the workspace when it overrides, else the user.
      const info = cfg.inspect(m.key) || {};
      const target = info.workspaceValue !== undefined ? vscode.ConfigurationTarget.Workspace : vscode.ConfigurationTarget.Global;
      let value = m.value;
      if (info.defaultValue !== undefined && JSON.stringify(value) === JSON.stringify(info.defaultValue) && target === vscode.ConfigurationTarget.Global) {
        value = undefined; // back to default: drop the line from settings.json
      }
      await this.update(cfg, m.key, value, target);
      this.post({ type: "saved", key: m.key, reload: Boolean(m.reload) });
    } else if (m.type === "reset" && typeof m.key === "string") {
      const target = m.scope === "workspace" ? vscode.ConfigurationTarget.Workspace : vscode.ConfigurationTarget.Global;
      await this.update(cfg, m.key, undefined, target);
      this.post({ type: "saved", key: m.key });
    } else if (m.type === "action" && typeof m.action === "string") {
      if (CHAT_ACTIONS.has(m.action)) await vscode.commands.executeCommand("mentat.chatView.focus").then(undefined, () => {});
      vscode.commands.executeCommand("mentat.menuAction", m.action);
    } else if (m.type === "reload_window") {
      vscode.commands.executeCommand("workbench.action.reloadWindow");
    } else if (m.type === "open_json") {
      vscode.commands.executeCommand(m.scope === "workspace" ? "workbench.action.openWorkspaceSettingsFile" : "workbench.action.openSettingsJson");
    }
  }

  async update(cfg, key, value, target) {
    try {
      await cfg.update(key, value, target);
    } catch (err) {
      vscode.window.showErrorMessage(`Could not save mentat.${key}: ${err.message}`);
    }
    this.postState();
  }
}

SettingsPanel.mode = "edit";
SettingsPanel.agentVersion = "";

module.exports = { SettingsPanel, SECTIONS };
