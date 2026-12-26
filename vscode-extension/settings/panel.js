// mentat Settings, the extension's side: every mentat.* setting, for the page the chat panel shows (ui/src/settings).
// Values still live in VS Code configuration (User, or the Workspace when it overrides, except for ../own.js), so Settings
// Sync, per-project overrides and hand-edited settings.json keep working. Local only: the one external
// process is the engine's own command, for its models and state (../engine.js).
"use strict";
const vscode = require("vscode");
const fs = require("fs");
const path = require("path");
const engine = require("../engine");
const { OWN, setting } = require("../own");

// Layout of the panel. Types, defaults and enum values come from package.json, so this only adds labels,
// grouping and plain descriptions ("description" here wins over package.json's, "" means none). Every
// mentat.* setting is listed (a test checks), so no raw key ever shows. Settings hold values that persist;
// one-shot chat actions (ghost chat, rollback, stats, worker log) live in the chat panel. Each section is a tab and
// each row names its card; a tab shows its cards side by side so no tab scrolls (person, Dec 19). A row with a `part`
// shows when the switch at the section's top is on it (Security: Access or Sietch).
const SECTIONS = [
  { id: "agent", title: "Agent", rows: [
    { card: "Who works", key: "model", label: "Model", control: "text", placeholder: "mentat's default", suggest: "models", fixed: [""], description: "Blank picks for your graphics card" },
    { card: "Who works", key: "orchestrator", label: "Orchestrator", control: "toggle", description: "A conductor plans, workers do steps" },
    { card: "Who works", key: "workerWorktrees", label: "Worker worktrees", control: "toggle", description: "Each worker on its own branch" },
    { card: "How it edits", key: "autoEdit", label: "Apply edits without asking", control: "toggle", description: "Skip the diff card" },
    { card: "How it edits", key: "autoChecks", label: "Check after edits", control: "toggle", description: "Run tests after edits, fix failures" },
    { card: "How it edits", key: "attribution", label: "Sign commits", control: "toggle", description: "Add mentat as co-author" },
    { card: "When you're away", key: "notify", label: "Desktop notification", control: "toggle", description: "When mentat needs you or finishes" },
  ] },
  { id: "security", title: "Security", rows: [
    { card: "Commands", key: "allowCommands", label: "Allowed commands", control: "chips", placeholder: "e.g. docker compose ps", description: "Run without asking" },
    { card: "Commands", action: "rules", label: "Approved commands", description: "What you allowed from a card", button: "Manage", icon: "list" },
    { card: "Reach", action: "add_folder", label: "Readable folders", description: "Folders outside the project to read", button: "Add", icon: "folder" },
    { card: "Reach", action: "trust_env", label: ".env values", description: "Values mentat may see unmasked", button: "Choose", icon: "key" },
    { card: "Reach", action: "auto_presets", label: "Auto presets", description: "Your own Auto modes", button: "Edit", icon: "out" },
    { card: "Hands-off", key: "otherAgents", label: "Start other AI agents", control: "slide", description: "mentat running claude, codex or agy" },
    { part: "Sietch", card: "Sietch", info: "sandbox", label: "Sandbox", control: "state", description: "The closed box commands run in" },
    { part: "Sietch", card: "Sietch", info: "trust", label: "Allow trusting new sites", control: "trust", description: "Turns itself off after 10 minutes" },
    { part: "Sietch", card: "Sietch", info: "sites", label: "Trusted sites", control: "sites", placeholder: "e.g. harbor.corp:8443", description: "Hands-off may send there unasked" },
  ] },
  { id: "project", title: "Project", rows: [
    { card: "Rules", action: "profile", label: "Profile", description: "A specialist role for this project", button: "Choose", icon: "person" },
    { card: "Rules", action: "agent_rules", label: "Agent rules", description: "Rules mentat always follows", button: "Edit", icon: "out" },
    { card: "Rules", action: "init", label: "Project rules", description: "Write .mentat/rules.md from the code", button: "Generate", icon: "spark" },
    { card: "Chat", action: "starters", label: "Starters", description: "Quick prompts in the + menu", button: "Edit", icon: "out" },
    { card: "Chat", key: "historyKeep", label: "Keep chats", control: "segmented", description: "" },
    { card: "Look", key: "railStyle", label: "Turn rail", control: "segmented", preview: "rail", description: "" },
  ] },
  { id: "models", title: "Models", rows: [
    { card: "Ollama", action: "start", label: "Ollama", control: "service", description: "" },
    { card: "Ollama", action: "unload", label: "Free the GPU", control: "unload", description: "Reloads with your next message", button: "Free", icon: "eject" },
    { card: "Ollama", action: "remove_model", label: "Remove model", description: "Delete a model to free disk", button: "Remove", icon: "trash", danger: true },
  ] },
  { id: "build", title: "Build", rows: [
    { card: "Try a PR", action: "try_pr", label: "Try a PR", control: "prs", description: "Own window, uses GitHub" },
    { card: "mentat", key: "command", label: "mentat CLI", control: "text", placeholder: "mentat", mono: true, description: "" },
    { card: "mentat", info: "version", label: "Version" },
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

// package.json descriptions are markdown for VS Code's own settings UI: links, code and bold become plain text.
function plainText(md) {
  return String(md || "").replace(/\s*\[[^\]]*\]\([^)]*\)\.?/g, "").replace(/[`*]/g, "").trim();
}

function controlFor(s) {
  if (s.type === "boolean") return "toggle";
  if (s.type === "array") return "chips";
  if (Array.isArray(s.enum)) return "segmented";
  return "text";
}

class Settings {
  /** post: sends the page one message. ask: sends the agent one. */
  constructor(post, ask) {
    this.post = post;
    this.ask = ask;
    this.sites = null;  // the agent's answer: the lists of trusted sites, and why there is no sandbox
    this.models = [];
    this.agentVersion = "";
    this.asked = false;  // the page has asked for its values
    this.ollama = { known: false, running: false, loaded: [] };
  }

  /** The running agent's version (from its "ready" event), shown next to the extension's. */
  setAgentVersion(v) {
    this.agentVersion = String(v || "");
    this.postState();
  }

  /** The agent's "sites" event. */
  setSites(ev) {
    this.sites = ev;
    this.until = Date.now() + (Number(ev.open) || 0) * 1000;
    this.postState();
  }

  state() {
    const cfg = vscode.workspace.getConfiguration("mentat");
    const sch = schema();
    const seen = new Set();
    const row = (spec) => {
      if (spec.setting) seen.add(spec.setting);  // an action row that edits a setting elsewhere (settings.json)
      if (spec.action) {
        const named = { ...(spec.card === "Ollama" && { card: engine.label() }), ...(spec.control === "service" && { label: engine.label() }) };
        return { control: "action", ...spec, ...named, key: "action:" + spec.action, ollama: this.ollama, model: cfg.get("model") || "" };
      }
      if (spec.info === "version") {
        // One version for the extension and the agent; the running agent can lag until Update.
        const ext = pkgVersion();
        const agent = this.agentVersion;
        return { ...spec, control: "version", key: "info:version", value: ext, agentVersion: agent,
          description: agent && agent !== ext ? "Agent differs" : "Agent and extension" };
      }
      if (spec.info) return { ...spec, key: "info:" + spec.info, value: this.sites && { ...this.sites, open: Math.max(0, (this.until - Date.now()) / 1000) } };
      const s = sch[spec.key];
      if (!s) return null;
      seen.add(spec.key);
      const info = cfg.inspect(spec.key) || {};
      return {
        ...spec,
        control: spec.control || controlFor(s),
        description: "description" in spec ? spec.description : plainText(s.markdownDescription || s.description || ""),
        options: Array.isArray(s.enum) ? s.enum.map((v, i) => ({ value: v, about: (s.enumDescriptions || [])[i] || "" })) : undefined,
        value: setting(spec.key),
        defaultValue: info.defaultValue !== undefined ? info.defaultValue : s.default,
        userSet: info.globalValue !== undefined,
        workspaceSet: info.workspaceValue !== undefined && !OWN.includes(spec.key),
      };
    };
    const sections = SECTIONS.map((sec) => ({ id: sec.id, title: sec.title, rows: sec.rows.map(row).filter(Boolean) }));
    // A setting added to package.json but not to SECTIONS still shows (under Agent), never silently missing.
    const rest = Object.keys(sch).filter((k) => !seen.has(k)).map((k) => row({ key: k, label: k, card: "Other" }));
    if (rest.length) sections[0].rows.push(...rest);
    return { type: "state", sections, models: this.models };
  }

  postState() { if (this.asked) this.post(this.state()); }

  loadModels() {
    engine.list().then((models) => {
      this.models = models.map((m) => m.name);
      this.post({ type: "models", models: this.models });
    }, () => {});
  }

  /** Is the engine up, and which models sit in memory: Start or Stop, Unload or nothing. */
  loadOllama() {
    engine.status().then((next) => {
      if (JSON.stringify(next) === JSON.stringify(this.ollama)) return;
      this.ollama = next;
      this.postState();
    });
  }

  async onMessage(m) {
    const cfg = vscode.workspace.getConfiguration("mentat");
    if ((m.type === "set" || m.type === "reset") && !Object.hasOwn(schema(), String(m.key))) return;
    if (m.type === "ready") {
      this.asked = true;
      this.postState();
      this.loadModels();
      this.loadOllama();
      this.ask({ type: "sites" });
    } else if (m.type === "sites" && /^(add|remove)$/.test(m.act)) {
      this.ask({ type: "sites", act: m.act, names: Array.isArray(m.names) ? m.names.map(String) : [], every: Boolean(m.every), id: String(m.id) });
    } else if (m.type === "sites" && m.act === "allow") {
      this.ask({ type: "sites", act: "allow", on: m.on === true, id: String(m.id) });
    } else if (m.type === "set" && typeof m.key === "string") {
      // Edit where the value currently comes from: the workspace when it overrides, else the user.
      const info = cfg.inspect(m.key) || {};
      const target = info.workspaceValue !== undefined && !OWN.includes(m.key) ? vscode.ConfigurationTarget.Workspace : vscode.ConfigurationTarget.Global;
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
      vscode.commands.executeCommand("mentat.menuAction", m.action);
      if (/^(start|stop|unload)$/.test(m.action)) for (const ms of [1500, 4000, 9000, 20000]) setTimeout(() => this.loadOllama(), ms);
    } else if (m.type === "pr_list") {
      const res = await vscode.commands.executeCommand("mentat.tryPrList").then((r) => r || { error: "no answer" }, (e) => ({ error: String(e && e.message || e) }));
      this.post({ type: "prs", ...res });
    } else if (m.type === "pr_try" && /^(main|\d+)$/.test(String(m.ref || ""))) {
      const res = await vscode.commands.executeCommand("mentat.tryPrInstall", String(m.ref)).then((r) => r || { error: "no answer" }, (e) => ({ error: String(e && e.message || e) }));
      this.post({ type: "pr_done", ref: String(m.ref), ...res });
    } else if (m.type === "reload_window") {
      vscode.commands.executeCommand("workbench.action.reloadWindow");
    } else if (m.type === "open_json") {
      const files = [{ label: "User", command: "workbench.action.openSettingsJson" }, { label: "Workspace", command: "workbench.action.openWorkspaceSettingsFile" }];
      const inWorkspace = Boolean((vscode.workspace.workspaceFolders || []).length);
      const pick = inWorkspace ? await vscode.window.showQuickPick(files, { placeHolder: "Which settings.json?" }) : files[0];
      if (pick) vscode.commands.executeCommand(pick.command);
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

module.exports = { Settings, SECTIONS };
