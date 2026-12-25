"use strict";
// mentat reads files from disk, so what you typed but didn't save is invisible to it, and an edit of its own under that
// text makes your next save fail. So your message waits until the project's unsaved files are saved.
const fs = require("fs");
const vscode = require("vscode");

const WAIT = 3000;  // ms: format on save, or a save that asks something, doesn't hold a message for longer

/** Save the unsaved files of the folder mentat works in, but bring none back that was deleted on disk.
 *  Undefined when there are none, else a promise of the names still unsaved. */
function save(wait = WAIT) {
  const open = [...vscode.workspace.textDocuments, ...vscode.workspace.notebookDocuments];
  const own = open.filter((d) => d.isDirty && d.uri.scheme === "file" && (vscode.workspace.getWorkspaceFolder(d.uri) || {}).index === 0
    && fs.existsSync(d.uri.fsPath));
  if (!own.length) return undefined;
  let timer;
  const late = new Promise((done) => { timer = setTimeout(done, wait); });
  return Promise.race([Promise.allSettled(own.map(async (d) => d.save())), late]).then(() => {
    clearTimeout(timer);
    return own.filter((d) => d.isDirty).map((d) => vscode.workspace.asRelativePath(d.uri));
  });
}

module.exports = { save };
