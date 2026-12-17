// Checks the chat panel (#70): media/panel.html placeholders, and that the page built by webview.js
// (CSS and JS inlined) has script blocks that parse. Also fails if extension.js grew an inline page again.
// Usage: node scripts/webcheck.mjs [vscode-extension/extension.js] [optional/out.js]
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
const file = process.argv[2] || "vscode-extension/extension.js";
const out = process.argv[3];
const extDir = path.dirname(path.resolve(file));
const src = fs.readFileSync(file, "utf8");
let ok = true;
if (/return\s+`<!DOCTYPE/.test(src)) { ok = false; console.log("FAILED: extension.js has an inline HTML page again; it belongs in media/panel.html"); }
const shell = fs.readFileSync(path.join(extDir, "media", "panel.html"), "utf8");
for (const ph of ["{{csp}}", "{{cssUri}}", "{{jsUri}}", "{{nonce}}", "{{railCls}}"]) {
  if (!shell.includes(ph)) { ok = false; console.log("FAILED: media/panel.html is missing " + ph); }
}
const require = createRequire(import.meta.url);
const { buildPanelHtml, buildWorkerHtml } = require(path.join(extDir, "webview.js"));
// The chat panel and the worker transcript beside it (media/worker.html) must both parse.
const html = buildPanelHtml({ inline: true, nonce: "x", railCls: "rail-line", csp: "" })
  + buildWorkerHtml({ inline: true, nonce: "x", csp: "" });
if (/\{\{\w+\}\}/.test(html)) { ok = false; console.log("FAILED: unfilled placeholder"); }
const scripts = [...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map((x) => x[1]);
if (!scripts.length) ok = false;
for (const s of scripts) { try { new Function(s); } catch (e) { ok = false; console.log("SYNTAX:", e.message); } }
console.log(ok ? `webview script OK (${scripts.length} blocks, ${html.length} chars)` : "FAILED");
if (out) fs.writeFileSync(out, scripts.join("\n;\n"));
process.exit(ok ? 0 : 1);
