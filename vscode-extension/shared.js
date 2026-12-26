"use strict";
// Your settings are one file, shared with the terminal: ~/.config/mentat/settings.json. mentat itself reads and writes it
// (src/mentat/settings.py). This keeps VS Code's own settings page equal to it: a change on either side goes to the other,
// and the file wins when VS Code opens. `last` is what both had: only a value that differs from it is a change.
const cp = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");
const vscode = require("vscode");
const { setting } = require("./own");

const KEYS = ["model", "orchestrator", "workerWorktrees", "autoEdit", "autoChecks", "attribution", "notify", "otherAgents", "historyKeep", "railStyle", "allowCommands"];
const FOLDER = path.join(os.homedir(), ".config", "mentat");
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

class Shared {
  /** `cli` gives [program, first arguments, environment]; `counts(keys)` is told which settings now count in mentat too. */
  constructor(cli, counts) {
    this._cli = cli;
    this._counts = counts;
    this._last = {};
    this._queue = Promise.resolve();
  }

  _front() { return (vscode.window.state || {}).focused !== false; }

  /** Does mentat have your settings yet? If not, its first start waits for start(). */
  static known() {
    if (process.env.MENTAT_SETTINGS === "off") return true;
    try { return JSON.parse(fs.readFileSync(path.join(FOLDER, "settings.json"), "utf8"))._fromVSCode === true; } catch { return false; }
  }

  start() {
    if (process.env.MENTAT_SETTINGS === "off") return Promise.resolve();
    return this._then(async () => {
      const cfg = vscode.workspace.getConfiguration("mentat"), yours = {};
      for (const k of KEYS) { const v = (cfg.inspect(k) || {}).globalValue; if (v !== undefined) yours[k] = v; }
      const { moved } = await this._apply(await this._run("take-over", yours));  // mentat starts with these: no need to tell it
      if (moved.length) vscode.window.showInformationMessage(`mentat's settings changed outside this window, now also here: ${moved.join(", ")}.`);
      this._watch();
    });
  }

  dispose() { if (this._watcher) this._watcher.close(); clearTimeout(this._soon); }

  /** Something changed in VS Code. The window behind waits: the one in front saves it, and then there is nothing left to do. */
  async changed() {
    if (!this._front()) await new Promise((r) => setTimeout(r, 1500));
    if (!Object.keys(this._last).length) return this.start();  // mentat could not be asked before: try again, the file wins
    return this._then(async () => {
      const mine = Object.fromEntries(KEYS.filter((k) => !same(setting(k), this._last[k])).map((k) => [k, setting(k)]));
      if (!Object.keys(mine).length) return;
      const file = await this._run("save", mine);
      Object.assign(this._last, mine);
      const { news } = await this._apply(file);
      this._counts([...Object.keys(mine), ...news]);
    });
  }

  _watch() {
    if (this._watcher) return;
    try {
      this._watcher = fs.watch(FOLDER, (_, name) => {
        if (name && !["settings.json", "access.json"].includes(name)) return;
        clearTimeout(this._soon);
        this._soon = setTimeout(() => this._then(async () => {
          const { news } = await this._apply(await this._run("save", {}));
          if (news.length) this._counts(news);
        }), 200);
      });
      this._watcher.on("error", () => {});
    } catch {}  // a change in the terminal then arrives when VS Code opens next
  }

  /** What the file has, into VS Code: `news` differs from last time, `moved` from what VS Code had. */
  async _apply(file) {
    const cfg = vscode.workspace.getConfiguration("mentat"), moved = [];
    const news = KEYS.filter((k) => k in file && !same(file[k], this._last[k]));
    for (const k of news) {
      if (!same(setting(k), file[k])) {
        const usual = (cfg.inspect(k) || {}).defaultValue;
        await cfg.update(k, same(file[k], usual) ? undefined : file[k], vscode.ConfigurationTarget.Global);
        moved.push(k);
      }
      this._last[k] = file[k];  // only now: had VS Code refused it, its old value would look like a new change
    }
    return { news, moved };
  }

  _then(job) {
    this._queue = this._queue.then(job).catch((e) => {
      const why = String(e.message || e).trim();
      vscode.window.showErrorMessage(/no setting|unrecognized arguments/.test(why) ? "This panel is newer than mentat itself. Run `mentat update` in a terminal." : `mentat's settings: ${why}`);
    });
    return this._queue;
  }

  _run(what, values) {
    const [program, first, env] = this._cli();
    return new Promise((done, fail) => cp.execFile(program, [...first, "config", what, JSON.stringify(values)], { env, timeout: 30000 },
      (err, out, said) => { try { if (err) throw new Error(`${out}${said}`.trim() || err.message); if (said.trim() && said !== this._said) vscode.window.showWarningMessage(`mentat's settings: ${said.trim()}`); this._said = said; done(JSON.parse(out)); } catch (e) { fail(e); } }));
  }
}

module.exports = { Shared, KEYS };
