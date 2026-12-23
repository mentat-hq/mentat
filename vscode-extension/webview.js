"use strict";
// Builds the chat panel's HTML from media/panel.html, palette.css, rail.css, panel.css, rail.js, markdown.js and views.js (Solid, from ui/src),
// and the worker transcript page (media/worker.html) that opens beside the chat.
// No `vscode` import, so tests and previews can load it with plain node.
const fs = require("fs");
const path = require("path");

const MEDIA = path.join(__dirname, "media");

function read(name) {
  return fs.readFileSync(path.join(MEDIA, name), "utf8");
}

const KEYS = ["nonce", "railCls", "csp", "paletteCssUri", "railCssUri", "cssUri", "railJsUri", "mdJsUri", "workerCssUri", "workerJsUri", "chatJsUri", "viewsJsUri", "workerViewsJsUri"];
// {{uriKey}} placeholder -> media file, for inline pages (headless tests, previews).
const CSS = { paletteCssUri: "palette.css", railCssUri: "rail.css", cssUri: "panel.css", workerCssUri: "worker.css" };
const JS = { railJsUri: "rail.js", mdJsUri: "markdown.js", workerJsUri: "worker.js", chatJsUri: "chatview.js", viewsJsUri: "views.js",
  workerViewsJsUri: "worker/views.js" };

function fill(html, opts) {
  const o = Object.assign({ nonce: "", railCls: "rail-line", csp: "" }, opts || {});
  if (o.inline) {
    for (const [k, f] of Object.entries(CSS)) {
      html = html.replace('<link rel="stylesheet" href="{{' + k + '}}">', () => "<style>\n" + read(f) + "</style>");
    }
    for (const [k, f] of Object.entries(JS)) {
      html = html.replace('<script nonce="{{nonce}}" src="{{' + k + '}}"></script>',
        () => '<script nonce="{{nonce}}">\n' + read(f) + "</script>");
    }
  }
  const vals = {};
  for (const k of KEYS) vals[k] = o[k] === undefined ? "" : o[k];
  return html.replace(new RegExp("\\{\\{(" + KEYS.join("|") + ")\\}\\}", "g"), (_, k) => String(vals[k]));
}

// opts: { nonce, railCls, csp, railCssUri, cssUri, railJsUri, mdJsUri, viewsJsUri } for VS Code, or
// { inline: true, nonce, railCls } to put the CSS and JS inside the page (headless tests, previews).
function buildPanelHtml(opts) {
  return fill(read("panel.html"), opts);
}

// The worker transcript (split view). opts: { nonce, csp, cssUri, mdJsUri, workerCssUri, workerJsUri } or { inline: true }.
function buildWorkerHtml(opts) {
  return fill(read("worker.html"), opts);
}

module.exports = { buildPanelHtml, buildWorkerHtml, MEDIA };
