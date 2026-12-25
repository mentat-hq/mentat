"use strict";
// mentat.* settings as the extension uses them. Those in OWN decide what runs without asking, so they count only in
// your user settings: a workspace's settings come with a cloned project. The rest may differ per project.
const vscode = require("vscode");

const OWN = ["command", "autoEdit", "allowCommands", "otherAgents"];

/** The value of mentat.KEY, or `fallback` when nothing sets it. */
function setting(key, fallback) {
  const cfg = vscode.workspace.getConfiguration("mentat");
  if (!OWN.includes(key)) return cfg.get(key, fallback);
  const { globalValue, defaultValue } = cfg.inspect(key) || {};
  return globalValue ?? defaultValue ?? fallback;
}

module.exports = { OWN, setting };
