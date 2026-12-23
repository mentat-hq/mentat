// The model engine behind the chat: llama.cpp's server through `mentat engine`. Local programs only, no network code here.
// No `vscode` import, so plain node can test it (tests/test_panel_engine.py).
"use strict";
const cp = require("child_process");

// How to run mentat: [program, first arguments, environment]. extension.js sets it: a dev checkout, a channel or a setting.
let mentat = () => ["mentat", [], process.env];
const setMentat = (fn) => { mentat = fn; };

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

module.exports = { setMentat, label, list, loaded, status, unload, remove, power };
