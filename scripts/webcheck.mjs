// Checks mentat's page (#70): media/panel.html has the places that webhost.py fills, every script it loads parses, and
// the sources keep the UI rules (.mentat/rules.md).
// Usage: node scripts/webcheck.mjs [folder of the repository]
import fs from "node:fs";
import path from "node:path";
import { attrStrings, viewSources } from "./mockups/views.mjs";
const root = path.resolve(process.argv[2] || path.join(import.meta.dirname, "..")), page = path.join(root, "src", "mentat", "page"), media = path.join(page, "media");
let ok = true;
const shell = fs.readFileSync(path.join(media, "panel.html"), "utf8");
for (const ph of ["{{csp}}", "{{cssUri}}", "{{viewsJsUri}}", "{{nonce}}", "{{railCls}}"]) {
  if (!shell.includes(ph)) { ok = false; console.log("FAILED: media/panel.html is missing " + ph); }
}
const pages = [["page", page], ["media", media]];
const scripts = [...[...shell.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map((x) => x[1]), ...pages.flatMap(([, abs]) => fs.readdirSync(abs).filter((n) => n.endsWith(".js")).map((n) => fs.readFileSync(path.join(abs, n), "utf8")))];
for (const s of scripts) { try { new Function(s); } catch (e) { ok = false; console.log("SYNTAX:", e.message); } }
const BUILT = ["views.js", "app.js"];  // by ui/build.mjs: their sources are checked instead
// Minimal, themed UI (.mentat/rules.md): no native form controls or stock VS Code buttons.
// Native checkboxes, radios, selects and sliders ignore mentat's theme; draw a themed control instead.
for (const [dir, abs] of pages) {
  for (const f of fs.readdirSync(abs).filter((n) => /\.(js|html|css)$/.test(n) && !BUILT.includes(n))) {
    const t = fs.readFileSync(path.join(abs, f), "utf8");
    t.split("\n").forEach((line, i) => {
      const at = `${dir}/${f}:${i + 1}`;
      if (/type\s*=\s*["'](checkbox|radio|range|color|date)["']|\.type\s*=\s*["'](checkbox|radio|range|color|date)["']|<select\b|createElement\(["']select["']\)/.test(line)) {
        ok = false; console.log(`FAILED: ${at} native form control; use a themed one (see .mode-pop .mp-check)`);
      }
      if (f.endsWith(".css") && /accent-color\s*:/.test(line)) { ok = false; console.log(`FAILED: ${at} accent-color styles a native control; use a themed one`); }
      if (f.endsWith(".css") && /var\(--vscode-button-(background|foreground|hoverBackground|secondary)/.test(line)) {
        ok = false; console.log(`FAILED: ${at} stock VS Code button colour; use mentat's sand, spice or the mode colour`);
      }
    });
  }
}
// Icons and buttons have the sizes of palette.css (--m-icon, --m-btn ...), so every screen looks like one family: no px
// of their own in a rule for a button, .btn, .yn or svg. On purpose odd: say why in the rule, /* odd: reason */.
for (const [dir, f] of [["page", "chart.css"], ["page", "dialogs.css"], ["page", "files.css"], ["page", "left.css"], ["page", "news.css"], ["page", "tree.css"], ["media", "settings.css"], ["media", "panel.css"], ["media", "worker.css"], ["media", "rail.css"]]) {
  const t = fs.readFileSync(path.join(dir === "page" ? page : media, f), "utf8");
  for (const m of t.matchAll(/([^{};]*)\{([^{}]*)\}(?=([^\n]*))/g)) {
    if (m[2].includes("--m-icon-s)") && !m[2].includes("--m-line-s)")) { ok = false; console.log(`FAILED: ${dir}/${f}: a small icon needs its line, stroke-width: var(--m-line-s): ${m[1].trim().slice(-60)}`); }
    if (!/button|btn|-ib\b|\.yn\b|svg/.test(m[1].replace(/\/\*[^]*?\*\//g, "")) || /\/\* odd:/.test(m[0] + m[3])) continue;
    const odd = /(?:^|[;\s])(?:width|height|min-width|min-height|border-radius|font-size)\s*:\s*\d[\d.]*px/.exec(m[2]);
    if (odd) { ok = false; console.log(`FAILED: ${dir}/${f}:${t.slice(0, m.index + m[1].length).split("\n").length} a size of its own (${odd[0].replace(/^;/, "").trim()}); use one of palette.css, or say why: /* odd: reason */`); }
  }
}
// Tooltips are mentat's themed one (data-tip, shown by rail.js), never the native title attribute: that is the OS's
// grey box, unthemed and invisible in screenshots. Any title= or .title = / setAttribute("title") on an element in a
// page fails (the <title> tag and document.title are fine). Tooltips are short too: six words at most per
// line, in data-tip="..." and the string literals given to a .dataset.tip or a tooltip label. Paths and words without
// letters don't count.
const tipWords = (t) => t.split(/\s+/).filter((w) => w && !/[\/~]/.test(w) && /[A-Za-z]/.test(w)).length;
const longTip = (t, at) => { for (const line of t.split(/\\n|\n/)) if (tipWords(line) > 6) { ok = false; console.log(`FAILED: ${at} tooltip over 6 words: ${JSON.stringify(line.slice(0, 80))}`); return; } };
for (const [dir, abs] of pages) for (const f of fs.readdirSync(abs).filter((n) => /\.(js|html)$/.test(n) && !BUILT.includes(n))) {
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
// The Solid views (ui/src, not what is compiled from them) keep the same rules in JSX.
for (const file of viewSources(root)) {
  const t = fs.readFileSync(file, "utf8"), lineAt = (i) => `${path.relative(root, file)}:${t.slice(0, i).split("\n").length}`;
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
// tooltips. Text of two or more sentences keeps its periods. The rows of Settings: tests/test_websettings.py.
for (const [dir, abs] of pages) for (const f of fs.readdirSync(abs).filter((n) => /\.(js|html)$/.test(n))) {
  const t = fs.readFileSync(path.join(abs, f), "utf8");
  for (const re of [/\bdata-tip="([^"{}$]*)"/g, /<p class="sub">([^<{]*)<\/p>/g]) for (const m of t.matchAll(re)) {
    const s = m[1].trim();
    if (s.endsWith(".") && !s.endsWith("...") && !/[.!?]\s+\S/.test(s)) { ok = false; console.log(`FAILED: ${dir}/${f}:${t.slice(0, m.index).split("\n").length} trailing period on a one-line string: ${JSON.stringify(s.slice(0, 60))}`); }
  }
}
console.log(ok ? `page OK (${scripts.length} scripts)` : "FAILED");
process.exit(ok ? 0 : 1);
