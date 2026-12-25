// A file for the chat panel in full screen (ui/src/panel/views/FilePage.tsx): read only.
"use strict";
const fs = require("fs");
const path = require("path");

const MAX = 200 * 1024, LINES = 10000;

/** A file's text, or null when it is not one the panel shows (a folder, a binary, a picture, too long). */
function readText(file) {
  try {
    const st = fs.statSync(file);
    if (!st.isFile() || st.size > MAX) return null;
    const raw = fs.readFileSync(file);
    if (raw.includes(0)) return null;
    const text = raw.toString("utf8").replace(/^\uFEFF/, "").replace(/\r\n/g, "\n").replace(/\n$/, "");
    return text.split("\n").length > LINES ? null : text;
  } catch { return null; }
}

const inside = (root, rel) => { const r = path.relative(root, path.resolve(root, rel)); return r !== ".." && !r.startsWith(".." + path.sep) && !path.isAbsolute(r); };

module.exports = { readText, inside };
