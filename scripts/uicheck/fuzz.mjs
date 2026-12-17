// Seeded UI invariant fuzzer: generates a randomized interaction recipe (sends, mid-run queues,
// Stop, Send next, mode switches, reload) and runs it through run.mjs to catch console errors,
// layout shift, overflow, overlap, contrast regressions, lost queue items, and stuck spinners.
//
//   node scripts/uicheck/fuzz.mjs [--seed 42] [--actions 12] [--theme dark,light]
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const HERE = path.dirname(new URL(import.meta.url).pathname);
const argv = process.argv.slice(2);
const opt = (name, dflt) => { const i = argv.indexOf(name); if (i < 0) return dflt; const v = argv[i + 1]; argv.splice(i, 2); return v; };
const seed = Number(opt("--seed", "42"));
const nActions = Number(opt("--actions", "10"));
const theme = opt("--theme", "dark");

// Mulberry32 deterministic PRNG
let a = seed >>> 0;
const rand = () => {
  a |= 0; a = (a + 0x6D2B79F5) | 0;
  let t = Math.imul(a ^ (a >>> 15), 1 | a);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
const pick = (arr) => arr[Math.floor(rand() * arr.length)];

const turns = [];
const steps = [];
const modes = ["#askModeBtn", "#editModeBtn", "#autoModeBtn"];

for (let i = 1; i <= nActions; i++) {
  const roll = rand();
  if (roll < 0.45) {
    // Normal send + wait for reply
    const tag = `msg-${i}`;
    turns.push({ when: tag, steps: [{ think: `Thinking about ${tag}...`, ms: 15 }, { say: `Reply for ${tag}.`, ms: 15 }] });
    steps.push({ send: `Task ${tag}` });
    steps.push({ wait: `!s.busy && s.messages.some((m) => m.text.includes('Reply for ${tag}'))`, timeout: 15000 });
  } else if (roll < 0.7) {
    // Mid-run queue + Stop -> verify queue survives paused -> Send next
    const slow = `slow-${i}`, queued = `queued-${i}`;
    turns.push({ when: slow, steps: [{ think: `Working on ${slow}...`, ms: 25 }, { pause: 15000 }, { say: "too late" }] });
    turns.push({ when: queued, steps: [{ say: `Finished ${queued}.`, ms: 15 }] });
    steps.push({ send: `Start ${slow}` });
    steps.push({ wait: "s.busy", timeout: 5000 });
    steps.push({ send: `Next ${queued}` });
    steps.push({ assert: "s.queue.length >= 1", msg: "queued item lost before Stop" });
    steps.push({ stop: true });
    steps.push({ wait: "!s.busy", timeout: 8000 });
    steps.push({ assert: "s.queue.length >= 1 && s.paused", msg: "Stop dropped queue or failed to pause" });
    steps.push({ press: "Send next" });
    steps.push({ wait: `!s.busy && s.messages.some((m) => m.text.includes('Finished ${queued}'))`, timeout: 15000 });
  } else if (roll < 0.88) {
    // Mode toggle
    steps.push({ click: pick(modes) });
    steps.push({ sleep: 100 });
  } else {
    // Reload + verify no stuck state
    steps.push({ reload: true, timeout: 10000 });
    steps.push({ wait: "!s.busy", timeout: 8000 });
  }
}

// Final invariants: no stuck spinner, no stall bar
steps.push({ wait: "!s.busy", timeout: 10000 });
steps.push({ assert: "s.live === '' && !s.stall", msg: "stuck spinner or stall bar after fuzz run" });

const recipe = {
  name: `fuzz-seed-${seed}`,
  about: `Seeded invariant fuzz run (seed=${seed}, actions=${nActions})`,
  model: { model: "fake:1b", turns, default: "OK." },
  steps,
};

const tmp = path.join(os.tmpdir(), `mentat-fuzz-${seed}.json`);
fs.writeFileSync(tmp, JSON.stringify(recipe, null, 2));
try {
  execFileSync("node", [path.join(HERE, "run.mjs"), tmp, "--theme", theme], { stdio: "inherit" });
} finally {
  fs.rmSync(tmp, { force: true });
}
