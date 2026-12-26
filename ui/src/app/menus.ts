// Every menu that extension.js opens in VS Code, with the same choices. What a menu chooses goes to mentat as its own
// message (/mnt/project-files/web-page/messages.md) or to the panel, as extension.js sent it.
import { createSignal } from "solid-js";
import { askText, confirm, notice, pick, pickFolder } from "./Dialogs";
import type { Button, Item } from "./Dialogs";
import { openFile } from "./Files";
import { ask, hear, local, post, tell } from "./host";
import type { Msg } from "./host";
import { base, isRec, recs, str, strs } from "./menuData";
import type { Rec } from "./menuData";
import { mountNotify, notifySetting } from "./menuNotify";

const ENGINE = "llama.cpp";  // engine.js label()
const PICTURES = "image/png,image/jpeg,image/webp,image/gif", MOST = 24 * 1024 * 1024;  // as base64 it still fits host.js's 32 MB
let version = "", root = "";
const [past, setPast] = createSignal<Rec[]>([]), [rules, setRules] = createSignal<Rec[]>([]);
const [pinned, setPinned] = createSignal<string[]>([]), [hidden, setHidden] = createSignal<string[]>([]);
let context: Rec = {};       // the Context page's last data: where its rows' files are
let editing = false;         // a starter's file is open in the person's editor: read the starters again when they are back
const n = (count: number, what: string): string => `${count} ${what}${count === 1 ? "" : "s"}`;
const one = async (o: Parameters<typeof pick>[0]): Promise<string> => (await pick(o))?.[0] ?? "";

// One answer to one question of ours, for the messages that have no id.
const waits = new Map<string, (() => void)[]>();
function next(type: string): Promise<void> {
  const all = waits.get(type) ?? [];
  if (!waits.has(type)) { waits.set(type, all); hear(type, () => { for (const go of all.splice(0)) go(); }); }
  return new Promise((go) => { all.push(go); });
}
/** Nothing leaves a chat while its worker runs. True: it runs, and the chat says so. */
function stays(): boolean {
  const on = document.body.classList.contains("busy");
  if (on) tell({ type: "note", id: "stays" + Date.now(), text: "A worker is running: stop it first." });
  return on;
}
const settings = (key = ""): void => tell({ type: "open_settings", key });

// ---- the main menu ----
async function mainMenu(): Promise<void> {
  const what = await one({ title: "mentat", hint: version ? `mentat v${version} · local` : "Type to find", items: [
    { value: "history", icon: "history", label: "History", about: "past chats" },
    { value: "ghost", icon: "ghost", label: "New ghost chat", about: "nothing saved" },
    { value: "starters", icon: "starts", label: "Starters…", about: "add, pin, hide" },
    { value: "rollback", icon: "reset", label: "Rollback", about: "last turn" },
    { value: "undo", icon: "undo", label: "Undo last edit", about: "files as before" },  // a button on VS Code's title row
    { value: "stats", icon: "stats", label: "Stats for Nerds", about: "speed, VRAM" },
    { value: "log", icon: "log", label: "Worker log", about: "last run" },
    { value: "engine", icon: "engine", label: ENGINE + "…", about: "GPU, models" },
    { value: "settings", icon: "settings", label: "Settings…", about: "rules, permissions" },
    { value: "try_pr", icon: "flask", label: "Try PR", about: "dev profile" },
    { value: "update", icon: "download", label: "Update mentat", about: version ? "v" + version : "" },
  ] });
  if (what === "history") void history();
  else if (what === "ghost") { if (!stays()) tell({ type: "chats_act", act: "ghost", id: "" }); }
  else if (what === "starters") tell({ type: "starters_menu_request" });  // the panel answers with its full list, "starters_menu"
  else if (what === "rollback" || what === "undo" || what === "stats" || what === "update") post({ type: what });
  else if (what === "log") post({ type: "open_worker_log" });
  else if (what === "engine") void engineMenu();
  else if (what === "settings") settings();
  else if (what === "try_pr") settings("action:try_pr");
}
async function engineMenu(): Promise<void> {
  const act = await one({ title: ENGINE, items: [
    { value: "unload", icon: "eject", label: "Free the GPU", about: "until your next message" },
    { value: "remove", icon: "trash", label: "Remove model…", about: "free disk" },
    { value: "start", icon: "play", label: "Start " + ENGINE },
    { value: "stop", icon: "stop", label: "Stop " + ENGINE },
  ] });
  if (act === "remove") void removeModel(); else if (act) post({ type: "engine", act });
}
async function removeModel(): Promise<void> {
  const { models, why } = await ask<{ models?: unknown }>({ type: "engine_models" });
  if (why) { notice({ level: "error", text: why }); return; }
  const items = recs(models).map((m) => ({ value: str(m.name), icon: "models", label: str(m.name), about: str(m.size) }));
  const name = await one({ title: "Remove a model", hint: "The one to delete from this computer", items, empty: "No local models installed." });
  if (name && await confirm(`Delete local model ${name}?`, "Delete", true)) post({ type: "engine", act: "remove", name });
}

// ---- past chats ----
async function history(ticking = false): Promise<void> {
  if (!ticking) post({ type: "list_sessions" });
  const drop = (ids: string[]) => {
    post({ type: "delete_sessions", ids });
    setPast((all) => all.filter((c) => !ids.includes(str(c.id))));
    notice({ notice: "chats", text: `Deleted ${n(ids.length, "chat")}` });
  };
  const items = (): Item[] => past().map((c) => {
    const id = str(c.id), turns = Number(c.turns) || 1, ts = Number(c.ts);
    return { value: id, label: str(c.title) || "Untitled chat", about: n(turns, "turn") + (ts ? " · " + new Date(ts * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : ""),
      ...(ticking ? {} : { buttons: [{ icon: "trash", tip: "Delete chat", danger: true, press: () => drop([id]) }] }) };
  });
  const tools: Button[] = ticking ? [{ icon: "back", tip: "Back to the list", press: () => history() }]
    : [{ icon: "ticks", tip: "Select chats", press: () => { if (past().length) void history(true); } }, { icon: "trash", tip: "Delete all chats", danger: true, press: clearHistory }];
  const got = await pick({ title: "Chat history", hint: ticking ? "Tick the chats to delete" : "Find a chat to go on with", items, tools, empty: "No past chats in this project yet.", ...(ticking ? { many: "Delete", danger: true } : {}) });
  if (!got) return;
  if (ticking) drop(got);
  else if (!stays()) { tell({ type: "close_settings" }); post({ type: "load_session", id: got[0] }); }
}
async function clearHistory(): Promise<void> {
  if (!past().length || !await confirm(`Delete all ${n(past().length, "past chat")}?`, "Delete", true)) return;
  post({ type: "clear_history" });
  notice({ notice: "chats", text: "Chat history cleared" });
}

// ---- commands allowed from a card, mentat's own rules ----
async function approved(): Promise<void> {
  const answer = next("rules");
  post({ type: "list_rules" });
  await answer;
  const where: Record<string, string> = { chat: "this chat", project: "this project", global: "all projects (older)" };
  const items = (): Item[] => rules().map((r) => {
    const rule = str(r.rule), scope = str(r.scope), start = r.kind === "prefix";
    return { value: `${scope} ${str(r.kind)} ${rule}`, icon: start ? "key" : "terminal", label: start ? rule + " …" : (rule.split("\n")[0] ?? "").slice(0, 90),
      about: `${start ? "any command starting with this" : "this exact command"} · ${where[scope] ?? scope}`,
      buttons: [{ icon: "trash", tip: "Remove approval", danger: true, press: () => { post({ type: "revoke_rule", scope: r.scope, kind: r.kind, rule: r.rule }); setRules((all) => all.filter((x) => x !== r)); } }] };
  });
  await pick({ title: "Approved commands", hint: "Find a command", items, stay: true, empty: 'None yet. Press "Always" or "Session" on a command card.' });
}
async function agentRules(): Promise<void> {
  const what = await one({ title: "Rules mentat follows in every chat", items: [
    { value: "open_rules", icon: "edit", label: "Edit rules", about: "opens your rules file" },
    { value: "reset_rules", icon: "reset", label: "Reset to defaults", about: "back to the built-in list" },
  ] });
  if (what === "reset_rules" && !await confirm("Replace your rules file with the built-in list?", "Reset", true)) return;
  if (what) post({ type: what });
}

// ---- starters ----
const editFile = (path: string): void => { editing = true; post({ type: "editor_open", path }); };
const EDITOR = ["explain-file", "write-tests", "fix-problems"];  // mentat's own that ask about VS Code's open file: also in dialogs.css
async function startersMenu(given: Rec[]): Promise<void> {
  const all = given.filter((c) => !EDITOR.includes(str(c.id)) || (str(c.source) || "default") !== "default");
  const files = new Map(all.map((c) => [str(c.id), str(c.file)]));
  const items = (): Item[] => [{ value: "", icon: "add", label: "Add starter", about: "new prompt file" }, ...all.map((c): Item => {
    const id = str(c.id), file = str(c.file), pin = c.pin === true || pinned().includes(id), off = hidden().includes(id);
    const set = (what: "pinned" | "hidden", on: boolean) => async () => {
      if (what === "pinned" && !on && c.pin === true) { notice({ text: `"${str(c.label)}" is pinned in its file (pin: true).` }); return; }
      const answer = next("starters");
      post({ type: "starter_set", starter: id, [what]: on });
      await answer;
    };
    return { value: id, icon: pin ? "pinned" : "spark", label: str(c.label), about: `/${id} · ${str(c.source) || "default"}${off ? " · hidden" : ""}${c.hint ? " · " + str(c.hint) : ""}`, buttons: [
      { icon: pin ? "pinned" : "pin", tip: pin ? "Unpin" : "Pin", press: set("pinned", !pin) },
      { icon: off ? "hidden" : "eye", tip: off ? "Show" : "Hide", press: set("hidden", !off) },
      ...(file ? [{ icon: "edit", tip: "Edit file", press: () => editFile(file) }] : []),
    ] };
  })];
  const got = await pick({ title: "Starters", hint: "Pin, hide or edit · 8 show, pinned first", items });
  if (got?.[0] === "") void addStarter();
  else if (got) { const file = files.get(got[0] ?? ""); if (file) editFile(file); }
}
async function addStarter(): Promise<void> {
  const where = await one({ title: "Add starter", hint: "Where should it live?", items: [
    { value: "project", icon: "project", label: "This project", about: ".mentat/starters" },
    { value: "all", icon: "home", label: "All projects", about: "~/.mentat/starters" },
  ] });
  if (!where) return;
  const name = await askText({ title: "Name the starter", hint: "e.g. Deploy check", yes: "Add", check: (v) => (!v ? "Name it" : v.split(/\s+/).length > 2 ? "2 words at most" : "") });
  if (!name) return;
  editing = true;  // mentat opens the new file
  post({ type: "starter_add", where, name });
}

// ---- files, folders, pictures ----
async function files(): Promise<{ items: Item[]; more: boolean } | null> {
  const got = await ask<{ paths?: unknown; more?: boolean }>({ type: "files" });
  if (got.why) { notice({ level: "error", text: got.why }); return null; }
  const items = strs(got.paths).map((path) => ({ value: path, icon: "file", label: base(path), about: path.slice(0, -base(path).length).replace(/\/$/, "") }));
  return { items: items.sort((a, b) => (a.value < b.value ? -1 : 1)), more: got.more === true };
}
const first = (more: boolean): string => (more ? " · the first 5,000" : "");
async function pickFile(): Promise<void> {
  const got = await files();
  if (!got) return;
  const path = await one({ title: "Attach a file", hint: "Find a file" + first(got.more), items: got.items, empty: "No files in this project yet." });
  if (path) tell({ type: "insert_input", text: `In ${path}: ` });
}
const input = Object.assign(document.createElement("input"), { type: "file", multiple: true, accept: PICTURES });
function pickImage(): void { input.value = ""; input.click(); }
input.onchange = async () => {
  for (const file of input.files ?? []) {
    if (!PICTURES.split(",").includes(file.type)) { notice({ level: "warn", text: `${file.name} isn't a PNG, JPG, WebP or GIF picture.` }); continue; }
    if (file.size > MOST) { notice({ level: "warn", text: `${file.name} is too big: 24 MB at most.` }); continue; }
    const read = new FileReader(), done = new Promise((ok) => { read.onloadend = ok; });
    read.readAsDataURL(file);
    await done;
    const b64 = typeof read.result === "string" ? read.result.split(",")[1] : "";
    if (b64) tell({ type: "attach_image", b64, name: file.name }); else notice({ level: "error", text: `${file.name} couldn't be read.` });
  }
};
async function folderFor(title: string, yes: string, go: (path: string) => void, from = ""): Promise<void> {
  const path = await pickFolder({ title, yes, ...(from ? { from } : {}) });
  if (path) go(path);
}
async function pin(): Promise<void> {
  const got = await files(), send = (path: string) => post({ type: "context", op: "pin", path });
  if (!got) return;
  const path = (await pick({ title: "Pin for mentat", hint: "Find a file" + first(got.more), items: [{ value: "", icon: "folder", label: "Choose a folder…", about: "one of this project" }, ...got.items] }))?.[0];
  if (path) send(path); else if (path === "") void folderFor("Pin a folder of this project", "Pin", send, root);
}
/** A click on a row of the Context page. The page names the row only: the path comes from mentat's last answer. */
async function openPinned(m: Msg): Promise<void> {
  const at = Number(m.index) || 0, inRoot = (path: string) => `${str(context.root)}/${path}`;
  if (m.what === "rules") {
    const rule = recs(context.rules)[at];
    if (rule && !str(rule.path)) post({ type: "open_rules" }); else if (rule) openFile(str(rule.path));
  } else if (m.what === "pin") {
    const p = recs(context.pins)[at], path = str(p?.path);
    if (!p || !path) return;
    if (p.kind !== "folder") { openFile(inRoot(path), Number(p.start) || 0); return; }
    const all = await files(), dir = path.replace(/\/+$/, "") + "/";
    if (!all) return;
    const file = await one({ title: dir, hint: "Find a file", items: all.items.filter((i) => i.value.startsWith(dir)), empty: "No files in this folder." });
    if (file) openFile(file);
  } else if (m.what === "saved" && recs(context.saved).some((x) => x.name === m.name)) openFile(`${str(context.dir)}/saved/${base(str(m.name))}`);
}

// ---- what Settings asks for ----
async function trustEnv(): Promise<void> {
  const what = await one({ title: ".env and direnv values in this project", items: [
    { value: "mask", icon: "hidden", label: "Mask values", about: "the model sees KEY=•••• (default)" },
    { value: "show", icon: "eye", label: "Trust this project", about: "the model sees the real values" },
  ] });
  if (what) post({ type: "trust_env", on: what === "show" });
}
async function profile(): Promise<void> {
  const name = await one({ title: "Choose mentat's specialist profile", items: [
    { value: "coder", label: "coder", about: "General software engineering (TS/React, Python, SQL)" },
    { value: "ux", label: "ux", about: "UI/UX reviewer (layout, contrast, responsiveness, CSS)" },
    { value: "stats", label: "stats", about: "Statistics and manufacturing (SPC, Cpk, ANOVA, DOE, Gage R&R)" },
    { value: "sysops", label: "sysops", about: "Linux server administration, read-only diagnostics" },
  ] });
  if (name) post({ type: "set_profile", profile: name });
}
const ACTIONS: Record<string, () => void> = {
  rules: () => { void approved(); }, agent_rules: () => { void agentRules(); }, trust_env: () => { void trustEnv(); }, profile: () => { void profile(); },
  remove_model: () => { void removeModel(); }, starters: () => tell({ type: "starters_menu_request" }), auto_presets: () => post({ type: "edit_presets" }),
  add_folder: () => { void folderFor("Let mentat read a folder", "Let mentat read it", (path) => post({ type: "add_read_folder", path })); },
  init: () => tell({ type: "run_init" }),
};

// ---- commands for a terminal ----
async function copy(command: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(command);
    notice({ notice: "copied", text: "Copied. Paste it in a terminal." });
  } catch { notice({ notice: "copied", level: "warn", text: `Your browser didn't let mentat copy this: ${command}` }); }
}
const quoted = (a: string): string => (/^[\w./:@%+=,-]+$/.test(a) ? a : `'${a.replace(/'/g, "'\\''")}'`);
const HOST = /^[\w@][\w.@:-]{0,127}$/;  // never a word that ssh would take for an option

/** The model's name under the message box opens the main menu. */
function menuButton(): void {
  const b = document.getElementById("serverBtn");
  if (!b) return;
  b.tabIndex = 0;
  b.role = "button";
  b.ariaHasPopup = "dialog";
  b.onclick = () => { void mainMenu(); };
  b.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); void mainMenu(); } };
}

export function mountMenus(): void {
  mountNotify();
  window.addEventListener("DOMContentLoaded", menuButton);
  hear("ready", (m) => { version = str(m.version) || version; root = str(m.root) || root; });
  hear("sessions", (m) => { setPast(recs(m.sessions)); });
  hear("rules", (m) => { setRules(recs(m.rules)); });
  hear("starters", (m) => { setPinned(strs(m.pinned)); setHidden(strs(m.hidden)); });
  hear("context", (m) => { if (isRec(m.context)) context = m.context; });
  hear("rules_file", (m) => { openFile(str(m.path)); if (m.reset) notice({ text: "mentat rules reset to the built-in list." }); });
  for (const type of ["presets_file", "open_path"]) hear(type, (m) => openFile(str(m.path)));
  hear("host_terminal", (m) => { const argv = strs(m.argv); if (argv[0] === "ssh" && argv.at(-1) === m.alias && HOST.test(str(m.alias))) void copy(argv.map(quoted).join(" ")); });
  window.addEventListener("focus", () => { if (editing) post({ type: "get_starters" }); editing = false; });

  local("server_menu", () => { void mainMenu(); });
  local("show_history", () => { void history(); });
  local("show_rules", () => { void approved(); });
  local("starters_menu", (m) => { void startersMenu(recs(m.items)); });
  local("hands_off_add_folder", () => { void folderFor("Add a folder for Hands-off", "Allow Hands-off here", (path) => post({ type: "hands_off_add", folders: [path] })); });
  local("pick_file", () => { void pickFile(); });
  local("pick_image", pickImage);
  local("context", (m) => { if (m.op === "pin_pick") void pin(); else if (m.op === "open") void openPinned(m); else return false; });
  local("settings", (m) => {
    notifySetting(m);
    const go = isRec(m.msg) && m.msg.type === "action" ? ACTIONS[str(m.msg.action)] : undefined;
    if (!go) return false;
    go();
  });
  local("hide_starter", () => { notice({ text: "Starter hidden. It's under Starters in mentat's menu." }); return false; });
  local("run_in_terminal", (m) => { void copy(str(m.command)); });
  local("host_terminal", (m) => { if (HOST.test(str(m.alias))) void copy("ssh " + str(m.alias)); });
  // What only VS Code had: its open file, its sections and tabs. dialogs.css hides the buttons that did nothing else.
  for (const type of ["attach_context", "chats", "show_chats", "swap_sides", "follow", "panel_big", "panel_focus", "details", "details_act", "details_show", "worker_event", "open_worker"])
    local(type, () => {});
}
