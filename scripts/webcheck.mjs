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
// Minimal, themed UI (.mentat/rules.md): no native form controls or stock VS Code buttons in the webviews.
// Native checkboxes, radios, selects and sliders ignore mentat's theme; draw a themed control instead.
const media = path.join(extDir, "media");
for (const f of fs.readdirSync(media).filter((n) => /\.(js|html|css)$/.test(n))) {
  const t = fs.readFileSync(path.join(media, f), "utf8");
  t.split("\n").forEach((line, i) => {
    const at = `${f}:${i + 1}`;
    if (/type\s*=\s*["'](checkbox|radio|range|color|date)["']|\.type\s*=\s*["'](checkbox|radio|range|color|date)["']|<select\b|createElement\(["']select["']\)/.test(line)) {
      ok = false; console.log(`FAILED: ${at} native form control; use a themed one (see .mode-pop .mp-check)`);
    }
    if (f.endsWith(".css") && /accent-color\s*:/.test(line)) { ok = false; console.log(`FAILED: ${at} accent-color styles a native control; use a themed one`); }
    if (f.endsWith(".css") && /--vscode-button-(background|foreground|hoverBackground|secondary)/.test(line)) {
      ok = false; console.log(`FAILED: ${at} stock VS Code button colour; use mentat's sand, spice or the mode colour`);
    }
  });
}
// Tooltips are short (six words at most per line): title="..." in the HTML, and the string literals given to a
// .title or a tooltip label in the scripts. Paths and words without letters don't count.
const tipWords = (t) => t.split(/\s+/).filter((w) => w && !/[\/~]/.test(w) && /[A-Za-z]/.test(w)).length;
const longTip = (t, at) => { for (const line of t.split(/\\n|\n/)) if (tipWords(line) > 6) { ok = false; console.log(`FAILED: ${at} tooltip over 6 words: ${JSON.stringify(line.slice(0, 80))}`); return; } };
for (const f of fs.readdirSync(media).filter((n) => /\.(js|html)$/.test(n))) {
  const t = fs.readFileSync(path.join(media, f), "utf8");
  const lineAt = (i) => `${f}:${t.slice(0, i).split("\n").length}`;
  for (const m of t.matchAll(/\btitle="([^"{}$]*)"/g)) longTip(m[1].replace(/&amp;/g, "&"), lineAt(m.index));
  // a .title = ...; statement (may span lines), a titles map entry, or mpIconBtn/mpHead labels
  for (const m of t.matchAll(/\.title\s*=\s*([^;]*);|\btitles\s*=\s*\{([^}]*)\}|mp(?:IconBtn|Head)\(([^)]*)\)/g)) {
    for (const lit of (m[1] || m[2] || m[3]).matchAll(/"((?:[^"\\]|\\.)*)"/g)) longTip(lit[1], lineAt(m.index));
  }
}
{ // the host's popover tooltips: Auto preset details and Shai-Hulud folder reasons
  const ext = fs.readFileSync(path.join(extDir, "extension.js"), "utf8");
  for (const m of ext.matchAll(/detail: "([^"]*)"|add\([^,]+, "[a-z]+", (?:[^,?]*\? )?"([^"]*)"(?: : "([^"]*)")?/g))
    for (const x of [m[1], m[2], m[3]]) if (x) longTip(x, "extension.js");
}
console.log(ok ? `webview script OK (${scripts.length} blocks, ${html.length} chars)` : "FAILED");
if (out) fs.writeFileSync(out, scripts.join("\n;\n"));
process.exit(ok ? 0 : 1);
