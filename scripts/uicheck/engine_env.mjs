// The environment that points a mentat checkout at the fake model, or at this machine's real llama.cpp.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

export const REAL_MODEL = "http://127.0.0.1:11435";  // start it first: `mentat engine start`

export function engineEnv(root, url, real) {
  // The address is named so the agent accepts a server started outside its sandbox home (engine.start).
  if (real) return { MENTAT_ENGINE: "llamacpp", MENTAT_LLAMACPP_API: REAL_MODEL };
  // An approved mockup's commit can be older than the switch to llama.cpp (#706). The fake model speaks both APIs.
  // Only the fake model counts, not the ones downloaded here (a reviewer among them would change what is drawn).
  const now = fs.existsSync(path.join(root, "scripts", "uicheck", "engine_env.mjs"));
  return now ? { MENTAT_ENGINE: "llamacpp", MENTAT_LLAMACPP_API: url, MENTAT_MODELS_DIR: "/nonexistent",
    MENTAT_LLAMA_SERVER: "/nonexistent" } : { MENTAT_ENGINE: "ollama", MENTAT_OLLAMA_API: url };
}

// A home folder of the check's own. mentat keeps its engine setting, chats, stats and rules under ~, so a check in the
// real home changes the person's installed mentat (Dec 23: it deleted ~/.config/mentat/engine). Only the agent and
// VS Code get this home. The browser and the profile copy keep the real one: snap Chromium only starts there.
// Recipe "prefill": "text" is the message `mentat demo` leaves for the folder it made (src/mentat/demo.py).
export function writePrefill(home, root, text) {
  const dir = path.join(home, ".local", "share", "mentat");
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, "prefill.json"), JSON.stringify({ root: fs.realpathSync(root), text }));
}
export function homeEnv(home, real) {
  const mine = path.join(os.homedir(), ".local", "share", "mentat"), cache = path.join(os.homedir(), ".cache", "mentat");
  for (const d of [".config", ".cache", path.join(".local", "share")]) fs.mkdirSync(path.join(home, d), { recursive: true });
  return { HOME: home, USERPROFILE: home, XDG_CONFIG_HOME: path.join(home, ".config"), XDG_CACHE_HOME: path.join(home, ".cache"),
    XDG_DATA_HOME: path.join(home, ".local", "share"),
    // The real model needs its key, its files and its turn on the GPU. The fake one must never wait for the GPU.
    ...(real ? { MENTAT_LLAMACPP_KEY_FILE: path.join(mine, "engine", "key"), MENTAT_MODELS_DIR: process.env.MENTAT_MODELS_DIR || path.join(mine, "models"),
      MENTAT_GPU_LOCK: process.env.MENTAT_GPU_LOCK || path.join(cache, "gpu.lock"),
      MENTAT_GPU_GATE_STATE: process.env.MENTAT_GPU_GATE_STATE || path.join(cache, "gpu-gate.json") }
      : { MENTAT_GPU_LOCK: "/nonexistent", MENTAT_GPU_GATE_STATE: path.join(home, "gpu-gate.json") }) };
}
