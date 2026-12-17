"use strict";
// Builds the chat panel's HTML from media/panel.html, rail.css, panel.css, rail.js and panel.js (#70).
// No `vscode` import, so tests and previews can load it with plain node.
const fs = require("fs");
const path = require("path");

const MEDIA = path.join(__dirname, "media");

function read(name) {
  return fs.readFileSync(path.join(MEDIA, name), "utf8");
}

// opts: { nonce, railCls, csp, railCssUri, cssUri, railJsUri, jsUri } for VS Code, or
// { inline: true, nonce, railCls } to put the CSS and JS inside the page (headless tests, previews).
function buildPanelHtml(opts) {
  const o = Object.assign({ nonce: "", railCls: "rail-line", csp: "" }, opts || {});
  let html = read("panel.html");
  if (o.inline) {
    html = html.replace('<link rel="stylesheet" href="{{railCssUri}}">', () => "<style>\n" + read("rail.css") + "</style>");
    html = html.replace('<link rel="stylesheet" href="{{cssUri}}">', () => "<style>\n" + read("panel.css") + "</style>");
    html = html.replace('<script nonce="{{nonce}}" src="{{railJsUri}}"></script>',
      () => '<script nonce="{{nonce}}">\n' + read("rail.js") + "</script>");
    html = html.replace('<script nonce="{{nonce}}" src="{{jsUri}}"></script>',
      () => '<script nonce="{{nonce}}">\n' + read("panel.js") + "</script>");
  }
  const vals = {
    nonce: o.nonce,
    railCls: o.railCls,
    csp: o.csp,
    railCssUri: o.railCssUri || "",
    cssUri: o.cssUri || "",
    railJsUri: o.railJsUri || "",
    jsUri: o.jsUri || "",
  };
  return html.replace(/\{\{(nonce|railCls|csp|railCssUri|cssUri|railJsUri|jsUri)\}\}/g, (_, k) => String(vals[k]));
}

module.exports = { buildPanelHtml, MEDIA };
