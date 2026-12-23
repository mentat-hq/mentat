// The environment that points a mentat checkout at the fake model, or at this machine's real llama.cpp.
import fs from "node:fs";
import path from "node:path";

export const REAL_MODEL = "http://127.0.0.1:11435";  // start it first: `mentat engine start`

export function engineEnv(root, url, real) {
  if (real) return { MENTAT_ENGINE: "llamacpp" };
  // An approved mockup's commit can be older than the switch to llama.cpp (#706). The fake model speaks both APIs.
  // Only the fake model counts, not the ones downloaded here (a reviewer among them would change what is drawn).
  // The fake model needs no GPU: with the real lock, a check waits for this machine's other GPU jobs before each call.
  const lock = { MENTAT_GPU_LOCK: "/nonexistent" };
  const now = fs.existsSync(path.join(root, "scripts", "uicheck", "engine_env.mjs"));
  return now ? { ...lock, MENTAT_ENGINE: "llamacpp", MENTAT_LLAMACPP_API: url, MENTAT_MODELS_DIR: "/nonexistent",
    MENTAT_LLAMA_SERVER: "/nonexistent" } : { ...lock, MENTAT_ENGINE: "ollama", MENTAT_OLLAMA_API: url };
}
