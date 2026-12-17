// Sandworm rail: segments grow from 3px (oldest) to 8px (newest).  node rail_worm.mjs [path/to/rail.js]
import fs from "node:fs";
import vm from "node:vm";
const src = fs.readFileSync(process.argv[2] || "vscode-extension/media/rail.js", "utf8");
const ctx = { document: { querySelectorAll: () => [] }, window: {}, console };
vm.createContext(ctx);
vm.runInContext(src + "\n;globalThis.__shape = typeof shapeWorm === 'function' ? shapeWorm : null;", ctx);
if (!ctx.__shape) { console.log("FAIL: shapeWorm not found"); process.exit(1); }
const dots = Array.from({ length: 5 }, () => { const p = {}; return { p, style: { setProperty: (k, v) => { p[k] = v; } } }; });
ctx.__shape(dots);
const w = dots.map(d => parseFloat(d.p["--w"]));
const errs = [];
if (Math.abs(w[0] - 3) > 0.05) errs.push(`oldest width ${w[0]}, want 3`);
if (Math.abs(w[4] - 8) > 0.05) errs.push(`newest width ${w[4]}, want 8`);
for (let i = 1; i < w.length; i++) if (!(w[i] > w[i - 1])) errs.push(`widths not increasing: ${w}`);
errs.forEach(e => console.log("FAIL:", e));
if (!errs.length) console.log("ok: widths", w.join(","));
process.exit(errs.length ? 1 : 0);
