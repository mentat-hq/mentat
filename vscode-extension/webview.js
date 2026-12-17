"use strict";
// Builds the chat panel's HTML from media/panel.html, panel.css and panel.js (#70).
// No `vscode` import, so tests and previews can load it with plain node.
const fs = require("fs");
const path = require("path");

const MEDIA = path.join(__dirname, "media");

function read(name) {
  return fs.readFileSync(path.join(MEDIA, name), "utf8");
}

// opts: { nonce, railCls, csp, cssUri, jsUri } for VS Code, or { inline: true, nonce, railCls } to put the
// CSS and JS inside the page (headless tests, previews), where there is no webview URI scheme.
function buildPanelHtml(opts) {
  const o = Object.assign({ nonce: "", railCls: "rail-line", csp: "" }, opts || {});
  let html = read("panel.html");
  if (o.inline) {
    html = html.replace('<link rel="stylesheet" href="{{cssUri}}">', () => "<style>\n" + read("panel.css") + "</style>");
    html = html.replace('<script nonce="{{nonce}}" src="{{jsUri}}"></script>',
      () => '<script nonce="{{nonce}}">\n' + read("panel.js") + "</script>");
  }
  const vals = { nonce: o.nonce, railCls: o.railCls, csp: o.csp, cssUri: o.cssUri || "", jsUri: o.jsUri || "" };
  // Only the placeholders in the shell are replaced; panel.js and panel.css are left untouched.
  return html.replace(/\{\{(nonce|railCls|csp|cssUri|jsUri)\}\}/g, (_, k) => String(vals[k]));
}

module.exports = { buildPanelHtml, MEDIA };
