// The model engine behind the chat: llama.cpp's server through `mentat engine`, or Ollama's own command.
// `mentat engine use NAME` picks it (src/mentat/llamacpp.py). Local programs only, no network code here.
// No `vscode` import, so plain node can test it (tests/test_panel_engine.py).
"use strict";
const cp = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

// How to run mentat: [program, first arguments, environment]. extension.js sets it: a dev checkout, a channel or a setting.
let mentat = () => ["mentat", [], process.env];
const setMentat = (fn) => { mentat = fn; };

function onLlamaCpp() {
  let choice = (process.env.MENTAT_ENGINE || "").trim();
  if (!choice) {
    try { choice = fs.readFileSync(path.join(os.homedir(), ".config", "mentat", "engine"), "utf8").trim(); } catch (_) {}
  }
  return choice.toLowerCase() === "llamacpp";
}
const label = () => (onLlamaCpp() ? "llama.cpp" : "Ollama");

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
  if (onLlamaCpp()) return JSON.parse(await engine(["models", "--json"])).map((m) => ({ name: m.name, size: gb(m.bytes) }));
  const out = await run("ollama", ["list"], 10000);
  return out.split(/\r?\n/).slice(1).map((l) => l.trim()).filter(Boolean).map((l) => {
    const parts = l.split(/\s{2,}/);
    return { name: parts[0].split(/\s+/)[0], size: parts[2] || "" };
  });
}

/** Models in memory now: [{ name, size, processor, until }]; [] when that can't be told. */
async function loaded() {
  if (onLlamaCpp()) {
    try {
      return JSON.parse(await engine(["models", "--json"])).filter((m) => m.loaded)
        .map((m) => ({ name: m.name, size: gb(m.bytes), processor: "", until: "" }));
    } catch (_) { return []; }
  }
  // Columns: NAME ID SIZE PROCESSOR CONTEXT RUNNER UNTIL
  const lines = (await run("ollama", ["ps"], 2000).catch(() => "")).split("\n").filter((l) => l.trim());
  if (lines.length < 2) return [];
  const at = ["NAME", "ID", "SIZE", "PROCESSOR", "CONTEXT", "RUNNER", "UNTIL"].map((n) => [n, lines[0].indexOf(n)]).filter((c) => c[1] >= 0);
  const cell = (l, name) => {
    const i = at.findIndex((c) => c[0] === name);
    return i < 0 ? "" : l.slice(at[i][1], at[i + 1] ? at[i + 1][1] : undefined).trim();
  };
  return lines.slice(1).map((l) => ({ name: cell(l, "NAME").split(/\s+/)[0], size: cell(l, "SIZE"),
    processor: cell(l, "PROCESSOR"), until: cell(l, "UNTIL") })).filter((m) => m.name);
}

/** For Settings: { known, running, loaded: [names] }. */
async function status() {
  try {
    if (!onLlamaCpp()) {
      const out = await run("ollama", ["ps"], 4000);
      return { known: true, running: true, loaded: out.split("\n").slice(1).map((l) => l.trim().split(/\s+/)[0]).filter(Boolean) };
    }
    const out = await engine(["status"]);
    return { known: true, running: /^llama\.cpp: running/m.test(out),
      loaded: out.split("\n").filter((l) => /\(loaded\)\s*$/.test(l)).map((l) => l.trim().split(/\s+/)[0]) };
  } catch (_) { return { known: true, running: false, loaded: [] }; }
}

/** Frees the GPU and resolves to the names it unloaded, "" for none. llama.cpp can hold two models: both go. */
async function unload(model) {
  if (onLlamaCpp()) return ((await engine(["unload"], 60000)).match(/^unloaded (.*)$/m) || ["", ""])[1];
  await run("ollama", ["stop", model], 30000);
  return model;
}
const remove = (model) => (onLlamaCpp() ? engine(["remove", model], 60000) : run("ollama", ["rm", model], 60000));
/** Start or stop llama.cpp, which mentat owns. Ollama is a system service: the caller opens a terminal for sudo. */
const power = (what) => engine([what], 60000);

module.exports = { setMentat, onLlamaCpp, label, list, loaded, status, unload, remove, power };
