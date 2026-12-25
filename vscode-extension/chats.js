"use strict";

// mentat's own section in VS Code's Explorer, above the files (media/chats.html). The chat page owns the list: it sends
// the rows ("chats"), and a click here goes back to it. VS Code itself writes the title's first letter large.

const vscode = require("vscode");

const VIEW = "mentat.list", PLACED = "mentat.listPlaced", ROWS = "mentat.chatRows";
const run = (command, ...args) => vscode.commands.executeCommand(command, ...args);

class Chats {
  /** html(webview): the page. onAct(what, id): a click. onShown(on): the section came into view or went. */
  constructor({ context, html, onAct, onShown }) {
    Object.assign(this, { context, html, onAct, onShown, view: null, rows: null });
    this.up = new Promise((ok) => { this.onUp = ok; });  // its page has loaded
    context.subscriptions.push(vscode.window.registerWebviewViewProvider(VIEW, this, { webviewOptions: { retainContextWhenHidden: true } }));
  }

  get shown() { return Boolean(this.view && this.view.visible); }

  resolveWebviewView(view) {
    this.view = view;
    this.rows ||= this.context.workspaceState.get(ROWS);  // from last time, so that the list doesn't fill late at a start
    view.webview.options = { enableScripts: true, localResourceRoots: [vscode.Uri.joinPath(this.context.extensionUri, "media")] };
    view.webview.onDidReceiveMessage((m) => {
      if (m.type === "webview_ready") { this.onUp(); this.tell(this.rows); }
      else if (m.type === "chats_act") this.onAct(String(m.act), String(m.id || ""));
    });
    view.onDidChangeVisibility(() => this.onShown(this.shown));
    view.onDidDispose(() => { if (this.view === view) { this.view = null; this.onShown(false); } });
    view.webview.html = this.html(view.webview);
    this.onShown(this.shown);
  }

  tell(msg) {
    if (msg !== this.rows) this.context.workspaceState.update(ROWS, { ...msg, rows: msg.rows.map((r) => ({ ...r, on: false })), waiting: false, busy: false, ghost: false, faded: false });
    this.rows = msg;
    if (msg && this.view) this.view.webview.postMessage(msg);
  }

  /** Opens the section, and the Explorer with it. */
  show() { return run(VIEW + ".focus").then(undefined, () => {}); }

  /** On top of the Explorer and with most of its height, once in a lifetime: after that it stays as the person leaves it.
   *  VS Code lets an extension say how much height a section wants (initialSize; the files want 80) only in a container of
   *  its own, so package.json lists it beside the chat's view, and the move below takes that wish along. Then the command
   *  that moves the view in use up: VS Code says which one that is only once a view of its own kind has the keyboard, so
   *  mentat says it. VS Code draws the new order from its next start on, and saves the heights when the Explorer comes back
   *  into view. True: it took the keyboard for that. */
  async place() {
    const state = this.context.globalState;
    if (state.get(PLACED)) return false;
    try {
      await state.update(PLACED, true);
      await run("vscode.moveViews", { viewIds: [VIEW], destinationId: "workbench.view.explorer" });
      await run(VIEW + ".focus");
      await run("setContext", "focusedView", VIEW);
      for (let i = 0; i < 8; i++) await run("views.moveViewUp");
      await run("workbench.view.search");
    } catch {}
    await run("setContext", "focusedView", "").then(undefined, () => {});
    await this.show();
    // A section that is still loading takes the keyboard once it is there. The chat gets it back only after that.
    await Promise.race([this.up, new Promise((ok) => setTimeout(ok, 5000))]);
    return true;
  }

  /** mentat starts in the side bar: until the section has its place in the Explorer, it would stand there above the chat. */
  async wait() { if (!this.context.globalState?.get(PLACED)) await run("setContext", "mentat.listAway", true); }
}

module.exports = { Chats };
