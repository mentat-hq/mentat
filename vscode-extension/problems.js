"use strict";
// The errors VS Code finds in a file that mentat just edited, for the edit's answer. The file need not be open: it is
// loaded without being shown, and nothing changes on screen.
const fs = require("fs");
const path = require("path");
const vscode = require("vscode");

const WAIT = 1500;     // ms: the longest an edit waits for a language that may have nothing to say
const TS_WAIT = 5000;  // its server answers each question, but first has to load the project

const later = (ms) => new Promise((done) => { setTimeout(done, ms); });
const plain = (text) => text.replace(/^\uFEFF/, "").replace(/\r\n/g, "\n");

/** Up to 10 errors as "line 3: ...", none when VS Code doesn't know. */
async function errors(file) {
  const [, home, copy] = /^(.*)[\\/]\.mentat[\\/]worktrees[\\/]([^\\/]+)[\\/]/.exec(file) || [];
  const uri = vscode.Uri.file(file), end = Date.now() + WAIT, kind = /\.[cm]?ts$|\.tsx$/i.test(file) ? "typescript" : /\.[cm]?js$|\.jsx$/i.test(file) ? "javascript" : "";
  const asks = kind && vscode.workspace.getConfiguration(kind, uri).get("validate.enable") !== false;  // Deno, Flow and Vue turn it off
  // Other languages look for a worktree's modules in the project's own folder, and report what isn't wrong.
  if (copy && !asks) return [];
  let heard = false, doc = null, now = "";
  const current = () => !doc.isDirty && plain(doc.getText()) === now;
  const sub = vscode.languages.onDidChangeDiagnostics((e) => { if (doc && current() && e.uris.some((u) => String(u) === String(uri))) heard = true; });
  try {
    now = plain(fs.readFileSync(file, "utf8"));
    doc = await vscode.workspace.openTextDocument(uri);
    while (!current() && Date.now() < end) await later(50);  // it was loaded: VS Code reads it again on its own
    if (!current()) return [];  // the person types in it
    let found = [];
    if (asks) found = await typescript(uri, !copy || packages(home, path.join(home, ".mentat", "worktrees", copy), path.dirname(file)));
    else {
      while (!heard && Date.now() < end) await later(50);
      if (heard) found = vscode.languages.getDiagnostics(uri).filter((d) => d.severity === vscode.DiagnosticSeverity.Error).map((d) => [d.range.start.line + 1, d.message]);
    }
    return found.slice(0, 10).map(([line, text]) => `line ${line}: ${text.slice(0, 300)}`);
  } catch { return []; } finally { sub.dispose(); }
}

/** VS Code asks its TypeScript only about files in a tab, so mentat asks it itself. */
async function typescript(uri, types) {
  const ask = (what) => vscode.commands.executeCommand("typescript.tsserverRequest", what, { file: uri }).then((r) => (r && r.body) || [], () => []);
  const answers = Promise.all([ask("syntacticDiagnosticsSync"), types ? ask("semanticDiagnosticsSync") : []]);
  const found = (await Promise.race([answers, later(TS_WAIT)])) || [];
  return found.flat().filter((d) => d.category === "error").map((d) => [d.start.line, d.text]);
}

/** Does a worktree's file find its packages? git leaves node_modules out, and only the one at the project's top is found
 *  from in there. Without them most of what TypeScript says about types is wrong. */
function packages(home, tree, dir) {
  const has = (...at) => fs.existsSync(path.join(...at));
  while (dir !== tree && !has(dir, "package.json")) dir = path.dirname(dir);
  if (!has(dir, "package.json")) return true;  // it uses none
  return has(home, "node_modules") && (dir === tree || !has(home, path.relative(tree, dir), "node_modules"));
}

module.exports = { errors };
