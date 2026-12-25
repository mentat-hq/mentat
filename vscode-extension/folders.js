"use strict";
// The folders of a window. With several, mentat works in a folder of its own that holds a link to each (src/mentat/links.py):
// it says "etl/app.py", and VS Code knows that file by its real path.
const fs = require("fs");
const os = require("os");
const path = require("path");
const vscode = require("vscode");
const { inside } = require("./files");

let links;
/** Whether mentat can make its links: Windows lets it only in Developer Mode or as administrator. */
function canLink() {
  if (process.platform !== "win32" || links !== undefined) return links !== false;
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "mentat-"));
  try { fs.symlinkSync(os.tmpdir(), path.join(dir, "to"), "dir"); links = true; } catch { links = false; }
  fs.rmSync(dir, { recursive: true, force: true });
  return links;
}

/** The window's folders: a lone one as it is, of several those that are there on this machine. */
function open() {
  const all = vscode.workspace.workspaceFolders || [];
  const here = all.length > 1 && canLink() ? all.filter((f) => (f.uri.scheme || "file") === "file" && fs.existsSync(f.uri.fsPath)) : all.slice(0, 1);
  return (here.length ? here : all.slice(0, 1)).map((f) => f.uri.fsPath);
}

/** A path without links; one that isn't there stays as it is. */
function real(file) {
  try { return fs.realpathSync(file); } catch { return file; }
}

/** A file as VS Code knows it: in the window's folder, also when that one was opened through a link. */
function shown(file) {
  const to = real(file), folder = open().find((d) => inside(real(d), to));
  return folder ? path.join(folder, path.relative(real(folder), to)) : to;
}

/** {name: real path} of the projects that mentat's folder of links leads to, {} for any other folder. */
function linked(root) {
  if (path.dirname(root) !== real(path.join(os.homedir(), ".local", "share", "mentat", "workspaces"))) return {};
  try {
    return Object.fromEntries(fs.readdirSync(root, { withFileTypes: true }).filter((e) => e.isSymbolicLink()).map((e) => [e.name, real(path.join(root, e.name))]));
  } catch { return {}; }
}

module.exports = { open, canLink, real, shown, linked };
