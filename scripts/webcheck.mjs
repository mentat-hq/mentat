// Checks the chat panel (#70): media/panel.html placeholders, and that the page built by webview.js
// (CSS and JS inlined) has script blocks that parse. Also fails if extension.js grew an inline page again.
// Usage: node scripts/webcheck.mjs [vscode-extension/extension.js] [optional/out.js]
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { attrStrings, viewSources } from "./mockups/views.mjs";
const file = process.argv[2] || "vscode-extension/extension.js";
const out = process.argv[3];
const extDir = path.dirname(path.resolve(file));
const src = fs.readFileSync(file, "utf8");
let ok = true;
if (/return\s+`<!DOCTYPE/.test(src)) { ok = false; console.log("FAILED: extension.js has an inline HTML page again; it belongs in media/panel.html"); }
const shell = fs.readFileSync(path.join(extDir, "media", "panel.html"), "utf8");
for (const ph of ["{{csp}}", "{{cssUri}}", "{{viewsJsUri}}", "{{nonce}}", "{{railCls}}"]) {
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
const settingsDir = path.join(extDir, "settings");
for (const [dir, abs] of [["media", media], ["settings", settingsDir]]) {
  if (!fs.existsSync(abs)) continue;
  for (const f of fs.readdirSync(abs).filter((n) => /\.(js|html|css)$/.test(n) && n !== "views.js" && !(dir === "settings" && n === "panel.js"))) {
    const t = fs.readFileSync(path.join(abs, f), "utf8");
    t.split("\n").forEach((line, i) => {
      const at = `${dir}/${f}:${i + 1}`;
      if (/type\s*=\s*["'](checkbox|radio|range|color|date)["']|\.type\s*=\s*["'](checkbox|radio|range|color|date)["']|<select\b|createElement\(["']select["']\)/.test(line)) {
        ok = false; console.log(`FAILED: ${at} native form control; use a themed one (see .mode-pop .mp-check)`);
      }
      if (f.endsWith(".css") && /accent-color\s*:/.test(line)) { ok = false; console.log(`FAILED: ${at} accent-color styles a native control; use a themed one`); }
      if (f.endsWith(".css") && /--vscode-button-(background|foreground|hoverBackground|secondary)/.test(line)) {
        ok = false; console.log(`FAILED: ${at} stock VS Code button colour; use mentat's sand, spice or the mode colour`);
      }
    });
  }
}
// Tooltips are mentat's themed one (data-tip, shown by rail.js), never the native title attribute: that is the OS's
// grey box, unthemed and invisible in screenshots. Any title= or .title = / setAttribute("title") on an element in a
// webview page fails (the <title> tag and document.title are fine). Tooltips are short too: six words at most per
// line, in data-tip="..." and the string literals given to a .dataset.tip or a tooltip label. Paths and words without
// letters don't count.
const tipWords = (t) => t.split(/\s+/).filter((w) => w && !/[\/~]/.test(w) && /[A-Za-z]/.test(w)).length;
const longTip = (t, at) => { for (const line of t.split(/\\n|\n/)) if (tipWords(line) > 6) { ok = false; console.log(`FAILED: ${at} tooltip over 6 words: ${JSON.stringify(line.slice(0, 80))}`); return; } };
const pages = [["media", media], ["settings", path.join(extDir, "settings")]];
for (const [dir, abs] of pages) for (const f of fs.readdirSync(abs).filter((n) => /\.(js|html)$/.test(n) && n !== "views.js" && !(dir === "settings" && n === "panel.js"))) {
  const t = fs.readFileSync(path.join(abs, f), "utf8");
  const lineAt = (i) => `${dir}/${f}:${t.slice(0, i).split("\n").length}`;
  for (const m of t.matchAll(/(?<![\w-])title\s*=\s*["'{]|(?<!document)\.title\s*=(?!=)|setAttribute\(\s*["']title["']/g)) {
    ok = false; console.log(`FAILED: ${lineAt(m.index)} native title tooltip; use data-tip (the themed tooltip in rail.js)`);
  }
  for (const m of t.matchAll(/\bdata-tip="([^"{}$]*)"/g)) longTip(m[1].replace(/&amp;/g, "&"), lineAt(m.index));
  // a .dataset.tip = ...; statement (may span lines), a titles map entry, or mpIconBtn/mpHead labels
  for (const m of t.matchAll(/\.dataset\.tip\s*=\s*([^;]*);|\btitles\s*=\s*\{([^}]*)\}|mp(?:IconBtn|Head)\(([^)]*)\)/g)) {
    for (const lit of (m[1] || m[2] || m[3]).matchAll(/"((?:[^"\\]|\\.)*)"/g)) longTip(lit[1], lineAt(m.index));
  }
}
// The Solid views (ui/src, not the compiled views.js) keep the same rules in JSX.
for (const file of viewSources(path.join(extDir, ".."))) {
  const t = fs.readFileSync(file, "utf8"), lineAt = (i) => `${path.relative(path.join(extDir, ".."), file)}:${t.slice(0, i).split("\n").length}`;
  const fail = (i, why) => { ok = false; console.log(`FAILED: ${lineAt(i)} ${why}`); };
  for (const m of t.matchAll(/<select\b|(?<![\w-])type\s*=\s*["'](?:checkbox|radio|range|color|date)["']/g)) fail(m.index, "native form control; use a themed one (see .mode-pop .mp-check)");
  for (const a of attrStrings(t, "type")) if (a.strings.some((s) => /^(checkbox|radio|range|color|date)$/.test(s))) fail(a.index, "native form control; use a themed one (see .mode-pop .mp-check)");
  for (const m of t.matchAll(/(?<![\w-])title\s*=\s*["'{]|(?<!document)\.title\s*=(?!=)|setAttribute\(\s*["']title["']/g)) fail(m.index, "title= is the native tooltip: use data-tip, and call a prop or variable heading");
  for (const m of t.matchAll(/(?<![\w-])on(?:click|input|change|key\w+|mouse\w+|pointer\w+|focus\w*|blur|scroll|wheel|submit|paste|drop|drag\w*|toggle|contextmenu|dblclick)\s*=\s*\{/g)) fail(m.index, "Solid takes a lower-case event for a plain attribute; write onClick, not onclick");
  for (const m of t.matchAll(/\.dataset\.tip\s*=\s*([^;]*);/g)) for (const lit of m[1].matchAll(/"((?:[^"\\]|\\.)*)"/g)) longTip(lit[1], lineAt(m.index));
  const tips = [...[...t.matchAll(/(?<![\w-])data-tip\s*=\s*(["'])(.*?)\1/g)].map((m) => ({ index: m.index, strings: [m[2]] })), ...attrStrings(t, "data-tip")];
  for (const a of tips) for (const s of a.strings) {
    longTip(s.replace(/\$\{[^}]*\}/g, "x"), lineAt(a.index));
    if (/[^.]\.$/.test(s.trim()) && !/[.!?]\s+\S/.test(s)) fail(a.index, `trailing period on a one-line string: ${JSON.stringify(s.slice(0, 60))}`);
  }
}
// One-line UI copy has no trailing period (.mentat/rules.md): labels, descriptions, subtitles, placeholders and
// tooltips. Text of two or more sentences keeps its periods. Checked: data-tip, <p class="sub">, description/label/
// placeholder strings in settings/panel.js, and the setting descriptions in package.json.
{
  const oneLine = (s) => { const t = s.trim(); return t.endsWith(".") && !t.endsWith("...") && !/[.!?]\s+\S/.test(t); };
  const bad = (at, s) => { ok = false; console.log(`FAILED: ${at} trailing period on a one-line string: ${JSON.stringify(s.slice(0, 60))}`); };
  const scan = (rel, text, re) => { for (const m of text.matchAll(re)) if (oneLine(m[1])) bad(`${rel}:${text.slice(0, m.index).split("\n").length}`, m[1]); };
  for (const [dir, abs] of pages) for (const f of fs.readdirSync(abs).filter((n) => /\.(js|html)$/.test(n))) {
    const t = fs.readFileSync(path.join(abs, f), "utf8");
    scan(`${dir}/${f}`, t, /\bdata-tip="([^"{}$]*)"/g);
    scan(`${dir}/${f}`, t, /<p class="sub">([^<{]*)<\/p>/g);
    if (dir === "settings" && f === "panel.js") scan(`${dir}/${f}`, t, /\b(?:description|label|placeholder)\s*:\s*"((?:[^"\\]|\\.)*)"/g);
  }
  const pkg = JSON.parse(fs.readFileSync(path.join(extDir, "package.json"), "utf8"));
  const props = Object.assign({}, ...[].concat(pkg.contributes?.configuration || []).map((c) => c.properties || {}));
  for (const [k, v] of Object.entries(props)) for (const key of ["description", "markdownDescription"]) if (v[key] && oneLine(v[key])) bad(`package.json ${k}`, v[key]);
}
{ // the host's popover tooltips: Auto preset details and Shai-Hulud folder reasons
  const ext = fs.readFileSync(path.join(extDir, "extension.js"), "utf8");
  for (const m of ext.matchAll(/detail: "([^"]*)"|add\([^,]+, "[a-z]+", (?:[^,?]*\? )?"([^"]*)"(?: : "([^"]*)")?/g))
    for (const x of [m[1], m[2], m[3]]) if (x) longTip(x, "extension.js");
}
console.log(ok ? `webview script OK (${scripts.length} blocks, ${html.length} chars)` : "FAILED");
if (out) fs.writeFileSync(out, scripts.join("\n;\n"));
process.exit(ok ? 0 : 1);
