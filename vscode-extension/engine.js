// The model engine behind the chat: llama.cpp's server through `mentat engine`. Local programs only, no network code here.
// No `vscode` import, so plain node can test it (tests/test_panel_engine.py).
"use strict";
const cp = require("child_process");
const os = require("os");
const path = require("path");

// How to run mentat: [program, first arguments, environment]. extension.js sets it: a dev checkout, a channel or a setting.
let mentat = () => ["mentat", [], process.env];
const setMentat = (fn) => { mentat = fn; };

/** The environment for running mentat: `base` plus `extra`, with ~/.local/bin (uv, mentat) first on the PATH.
 *  VS Code started from the desktop may not have it there. */
function mentatEnv(extra, base = process.env, platform = process.platform) {
  const win = platform === "win32";
  const p = win ? path.win32 : path.posix;
  const env = { ...base, ...extra };
  const key = (win && Object.keys(env).find((k) => k.toUpperCase() === "PATH")) || "PATH";  // Windows says "Path"
  const bin = p.join(os.homedir(), ".local", "bin");
  const had = env[key] || (win ? "" : "/usr/local/bin:/usr/bin:/bin");  // none: git and code must still be found
  env[key] = [bin, ...(had ? had.split(p.delimiter).filter((d) => d !== bin) : [])].join(p.delimiter);
  return env;
}

const label = () => "llama.cpp";

/** Runs a local program. A failure rejects with what it printed: `mentat` says why on stdout. */
function run(cmd, args, timeout, env = process.env) {
  return new Promise((resolve, reject) => {
    cp.execFile(cmd, args, { encoding: "utf8", timeout, windowsHide: true, env }, (err, out, errOut) => {
      if (!err) return resolve(out || "");
      const said = String(out || errOut || "").replace(/\x1b\[[0-9;]*m/g, "").trim().split("\n").pop().replace(/^\s*\[fail\]\s*/, "");
      reject(new Error(said || err.message));
    });
  });
}
function engine(args, timeout = 20000) {
  const [cmd, base, env] = mentat();
  return run(cmd, [...base, "engine", ...args], timeout, env);
}
const gb = (bytes) => (bytes / 1e9).toFixed(1) + " GB";

/** Downloaded models: [{ name, size }]. */
async function list() {
  return JSON.parse(await engine(["models", "--json"])).map((m) => ({ name: m.name, size: gb(m.bytes) }));
}

/** Models in memory now: [{ name, size, processor, until }]; [] when that can't be told. */
async function loaded() {
  try {
    return JSON.parse(await engine(["models", "--json"])).filter((m) => m.loaded)
      .map((m) => ({ name: m.name, size: gb(m.bytes), processor: "", until: "" }));
  } catch (_) { return []; }
}

/** For Settings: { known, running, loaded: [names] }. */
async function status() {
  try {
    const out = await engine(["status"]);
    return { known: true, running: /^llama\.cpp: running/m.test(out),
      loaded: out.split("\n").filter((l) => /\(loaded\)\s*$/.test(l)).map((l) => l.trim().split(/\s+/)[0]) };
  } catch (_) { return { known: true, running: false, loaded: [] }; }
}

/** Frees the GPU and resolves to the names it unloaded, "" for none. llama.cpp can hold two models: both go. */
async function unload() {
  return ((await engine(["unload"], 60000)).match(/^unloaded (.*)$/m) || ["", ""])[1];
}
const remove = (model) => engine(["remove", model], 60000);
/** Start or stop the server. */
const power = (what) => engine([what], 60000);

/** After the move to llama.cpp: offer once to remove Ollama. `ask(text, yes, no)` gives the button pressed, or undefined
 *  when closed. Yes runs the command in a terminal (`open`), which lists what goes and lets sudo ask for the password. */
async function offerOllamaRemoval(ask, open) {
  const [cmd, base, env] = mentat();
  const cli = (...args) => run(cmd, [...base, "uninstall", ...args], 60000, env);
  let offer = {};
  try { offer = JSON.parse((await cli("--ollama", "--json")).trim().split("\n").pop()); } catch (_) {}  // an older mentat: stay quiet
  if (!offer.ask) return;
  const pick = await ask(`mentat runs on llama.cpp now. Remove Ollama and its models? That frees about ${gb(offer.bytes)}. `
    + "Other apps that use Ollama stop working with it.", "Remove Ollama", "Keep it");
  if (pick === "Remove Ollama") open(cmd, [...base, "uninstall", "--ollama"], env);
  else await cli("--keep-ollama").catch(() => {});
}

module.exports = { offerOllamaRemoval, mentatEnv, setMentat, label, list, loaded, status, unload, remove, power };
