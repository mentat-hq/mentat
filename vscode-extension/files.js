"use strict";
const path = require("path");

/** Is a file inside this folder? */
const inside = (root, rel) => { const r = path.relative(root, path.resolve(root, rel)); return r !== ".." && !r.startsWith(".." + path.sep) && !path.isAbsolute(r); };

module.exports = { inside };
