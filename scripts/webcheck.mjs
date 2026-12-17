// Syntax-check the webview's inline <script> blocks after the _getHtml template literal is evaluated.
// Usage: node scripts/webcheck.mjs [vscode-extension/extension.js] [optional/out.js]
import fs from "node:fs";
import path from "node:path";
const file = process.argv[2] || "vscode-extension/extension.js";
const out = process.argv[3];
const src = fs.readFileSync(file, "utf8");
const m = src.match(/_getHtml\(webview\)\s*\{[\s\S]*?return\s+(`<!DOCTYPE[\s\S]*?<\/html>`);/);
if (!m) { console.log("FAILED: _getHtml(webview) template not found"); process.exit(1); }
const media = path.join(path.dirname(file), "media");
const RAIL_CSS = fs.existsSync(path.join(media, "rail.css")) ? fs.readFileSync(path.join(media, "rail.css"), "utf8") : "";
const RAIL_JS = fs.existsSync(path.join(media, "rail.js")) ? fs.readFileSync(path.join(media, "rail.js"), "utf8") : "";
const nonce = "x", railStyle = "line", railCls = "rail-line";
const webview = { cspSource: "", asWebviewUri: (u) => u };
const pre = src.slice(src.indexOf("_getHtml(webview)"), src.indexOf(m[1]));
let html;
try { html = eval(pre.replace(/^_getHtml\(webview\)\s*\{/, "") + m[1]); } catch (e) { html = eval(m[1]); }
const scripts = [...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map((x) => x[1]);
let ok = scripts.length > 0;
for (const s of scripts) { try { new Function(s); } catch (e) { ok = false; console.log("SYNTAX:", e.message); } }
console.log(ok ? `webview script OK (${scripts.length} blocks, ${html.length} chars)` : "FAILED");
if (out) fs.writeFileSync(out, scripts.join("\n;\n"));
process.exit(ok ? 0 : 1);
