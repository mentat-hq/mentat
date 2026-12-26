"""Serve the mentat webview outside VS Code for UI tests, bridged to a real `mentat --json`.

Usage: python3 serve.py --port 8011 --dir /tmp/ws [--model fake:1b]
Open http://127.0.0.1:PORT/?theme=dark (or light). Theme variables are the real VS Code Dark Modern and
Light Modern values, captured from code serve-web into themes/*.json.

The agent runs from this repo's src/ (not the installed CLI), so tests check the code you are editing.
Only binds 127.0.0.1. Stdlib only.
"""

from __future__ import annotations

import argparse
import http.server
import json
import os
import queue
import re
import subprocess
import sys
import time
import threading
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
# MENTAT_UICHECK_ROOT: serve the panel and run the agent from another checkout (an approved mockup's commit,
# scripts/mockups/fidelity.mjs), while this checkout's test tooling drives it.
ROOT = Path(os.environ.get("MENTAT_UICHECK_ROOT") or HERE.parents[1]).resolve()
WEBVIEW_JS = ROOT / "vscode-extension" / "webview.js"  # builds the panel from media/panel.*

SHIM = """<script>
window.__sent = [];  // what the page sent the host, for recipes that check it (clicks-*.json); not "chats", the list as it stands for the Explorer
let sendChain = Promise.resolve();  // one request at a time, so messages arrive in order (like VS Code's postMessage)
window.acquireVsCodeApi = () => ({
  postMessage(msg) {
    const body = JSON.stringify(msg);
    const m = JSON.parse(body); if (m.type !== "chats") window.__sent.push(m);
    sendChain = sendChain.then(() => fetch("/send", { method: "POST", headers: {"Content-Type": "application/json"}, body })).catch(() => {});
  },
  getState() { try { return JSON.parse(localStorage.getItem("mentat-state") || "null"); } catch { return null; } },
  setState(s) { localStorage.setItem("mentat-state", JSON.stringify(s)); return s; },
});
window.__mentatTest = { console: [] };
window.addEventListener("error", (e) => window.__mentatTest.console.push("error: " + e.message));
const es = new EventSource("/events");
es.onmessage = (e) => window.postMessage(JSON.parse(e.data), "*");
</script>
"""


def theme_css(name: str) -> tuple[str, str]:
    # MENTAT_UICHECK_THEMES: a folder of themes captured from a real VS Code run (scripts/mockups/fidelity.mjs),
    # so the mockup is drawn in the same theme the real panel had.
    alt = Path(os.environ.get("MENTAT_UICHECK_THEMES") or "/nonexistent") / f"{name}.json"
    data = json.loads((alt if alt.is_file() else HERE / "themes" / f"{name}.json").read_text())
    body = "".join(f"  {k}: {v};\n" for k, v in data["vars"].items())
    css = (f"<style>\n:root {{\n{body}}}\nbody {{ background: var(--vscode-sideBar-background); "
           "width: 300px; height: 100vh; margin: 0; }\n</style>\n")
    return css, data["bodyClass"]


def first_message(root: str) -> str:
    """What `mentat demo` left for the workspace, like _firstMessage in extension.js."""
    try:
        d = json.loads((Path.home() / ".local" / "share" / "mentat" / "prefill.json").read_text())
        return d["text"] if Path(d["root"]) == Path(root).resolve() and not d.get("sent") else ""
    except (OSError, ValueError, KeyError):
        return ""


def build_html(theme: str, page: str = "panel", wide: bool = False, first: str = "") -> str:
    fn = "buildWorkerHtml" if page == "worker" else "buildPanelHtml"
    out = subprocess.check_output(
        ["node", "-e",
         f"const {{{fn}}}=require(process.argv[1]);"
         f"process.stdout.write({fn}({{inline:true,nonce:'preview',railCls:'rail-line',first:process.argv[2]}}));",
         str(WEBVIEW_JS), first],
        text=True,
    )
    out = re.sub(r'<meta http-equiv="Content-Security-Policy"[^>]*>', "", out)
    if os.environ.get("MENTAT_UICHECK_VIEWS"):  # run.mjs: the same views with Solid's development build, which warns
        name = "worker/views.js" if page == "worker" else "views.js"
        shipped = (ROOT / "vscode-extension/media" / name).read_text(encoding="utf-8")
        assert shipped in out, f"the page has no media/{name}"
        out = out.replace(shipped, (Path(os.environ["MENTAT_UICHECK_VIEWS"]) / name).read_text(encoding="utf-8"))
    css, body_class = theme_css(theme)
    shim = SHIM
    if page == "worker":
        shim = SHIM.replace('"/send"', '"/send-worker"').replace('"/events"', '"/worker-events"')
        css = re.sub(r"var\(--vscode-sideBar-background\);\s*width: 300px;", "var(--vscode-editor-background); width: 100%;", css)
    if wide:  # a maximized sidebar: the page is as wide as the browser window
        css = re.sub(r"width: 300px;", "width: 100%;", css)
    out = out.replace("<head>", "<head>" + css + shim, 1)
    return out.replace('<body class="', f'<body class="{body_class} ', 1)



class Bridge:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
        self.env.setdefault("MENTAT_HW", "full")  # same tier on every machine (CI has no GPU); a recipe's "env" overrides
        # The Context page's store (~/.local/share/mentat/context) goes next to the test workspace, so runs don't mix.
        self.env["XDG_DATA_HOME"] = str(Path(args.dir).resolve()) + "-data"
        self.cmd = [sys.executable, "-c", "import sys; from mentat.cli import main; sys.exit(main())",
                    "--json", "--dir", args.dir]
        if args.model:
            self.cmd += ["--model", args.model]
        if getattr(args, "orchestrator", False):
            self.cmd += ["--orchestrator"]
        if getattr(args, "worktrees", False):
            self.cmd += ["--worktrees"]
        self.listeners: list[queue.Queue[str]] = []
        self.wlisteners: list[queue.Queue[str]] = []  # the worker transcript page (editor tab)
        self.worker_job: dict | None = None
        self.context: dict | None = None
        self.lock = threading.Lock()
        self.last_ready: str | None = None
        self.last_restored: str | None = None
        self.ready_ev = threading.Event()
        # mentat.allowCommands, held here instead of VS Code settings; applied on the next agent start
        self.allow: list[str] = []
        self.allow_pending = False
        self.hidden: list[str] = []
        self.settings: dict = {}  # mentat.* values set on the Settings page
        self._start()

    def _start(self) -> None:
        cmd = self.cmd + (["--allow-add", ",".join(self.allow)] if self.allow else [])
        self.allow_pending = False
        self.proc = subprocess.Popen(cmd, cwd=self.args.dir, env=self.env, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE,
                                     stderr=open(Path(self.args.dir) / ".uicheck-agent.log", "a"), text=True, bufsize=1)
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()

    def restart(self) -> None:
        try:
            self.proc.terminate()
            self.proc.wait(timeout=3)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass
        self.last_ready = None
        self.last_restored = None
        self.ready_ev.clear()
        self._start()
        # Wait until the new agent has emitted `ready` (and any immediate `restored` right after it)
        # so the subsequent page reload always receives `last_restored` on `webview_ready` (#64).
        if self.ready_ev.wait(timeout=10):
            time.sleep(0.05)

    def _read(self, proc: subprocess.Popen) -> None:
        assert proc.stdout
        for line in proc.stdout:
            if proc is not self.proc:
                break
            line = line.strip()
            if not line:
                continue
            kind = json.loads(line).get("type") if line.startswith("{") else None
            if kind == "ready":
                self.last_ready = line
                self.ready_ev.set()
            elif kind == "restored":
                self.last_restored = line
            elif kind == "context":
                self.context = json.loads(line).get("context")
            elif kind == "cleared":
                self.last_restored = None
                line = json.dumps({**json.loads(line), "first": first_message(self.args.dir)})
            elif kind == "rewound":  # like extension.js: a reload shows the chat as rewound
                msgs = json.loads(line).get("messages") or []
                self.last_restored = json.dumps({"type": "restored", "messages": msgs}) if msgs else None
            elif kind == "check_diagnostics":
                # Like extension.js _replyDiagnostics, minus a language server: no errors (the agent waits 30 s).
                self._to_agent({"type": "diagnostics", "id": json.loads(line).get("id"), "errors": []})
                continue
            self.post(line)

    def post(self, line: str) -> None:
        with self.lock:
            for q in self.listeners:
                q.put(line)

    def post_worker(self, msg: dict) -> None:
        with self.lock:
            for q in self.wlisteners:
                q.put(json.dumps(msg))

    def send_worker(self, raw: str) -> None:
        """Messages from the worker page, like _onWorkerMessage in extension.js."""
        msg = json.loads(raw)
        job = self.worker_job
        if msg.get("type") == "worker_ready" and job:
            self.post_worker({"type": "load", "job": job})
        elif msg.get("type") == "worker_reply" and job and msg.get("job") == job["meta"]["id"] and str(msg.get("text", "")).strip():
            text = str(msg["text"]).strip()
            self._to_agent({"type": "steer", "id": f"w{time.time_ns()}", "text": text})
            self.post(json.dumps({"type": "worker_reply", "job": msg["job"], "text": text}))

    def _to_agent(self, msg: dict) -> None:
        assert self.proc.stdin
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    # Same translation as _onWebviewMessage in extension.js. Host-only actions (file pickers, model
    # downloads, menus) are dropped: they need VS Code.
    PASS = {"task", "answer", "set_mode", "undo", "clear", "compact", "rollback", "stats",
            "list_sessions", "load_session", "retry", "here", "steer", "unsteer",
            "set_incognito", "restore_checkpoint", "edit_message"}

    def send(self, raw: str) -> None:
        msg = json.loads(raw)
        kind = msg.get("type")
        if kind == "worker_steer" and str(msg.get("text", "")).strip():
            text = str(msg["text"]).strip()
            self._to_agent({"type": "steer", "id": f"w{time.time_ns()}", "text": text})
            self.post(json.dumps({"type": "worker_reply", "job": msg.get("job"), "text": text}))
        elif kind == "open_worker" and isinstance(msg.get("job"), dict):
            self.worker_job = {"meta": msg["job"].get("meta"), "events": list(msg["job"].get("events") or [])}
            self.post_worker({"type": "load", "job": self.worker_job})
        elif kind == "worker_event":
            job = self.worker_job
            if job and job["meta"] and job["meta"].get("id") == msg.get("job"):
                if msg.get("meta"):
                    job["meta"] = msg["meta"]
                if msg.get("ev"):
                    job["events"].append(msg["ev"])
                self.post_worker({"type": "event", "job": msg.get("job"), "meta": msg.get("meta"), "ev": msg.get("ev")})
        elif kind == "get_allow":
            self._post_allow()
        elif kind == "set_allow":
            items = [" ".join(str(x).split()) for x in msg.get("items") or []]
            items = list(dict.fromkeys(x for x in items if x))
            if items != self.allow:
                self.allow, self.allow_pending = items, True
            self._post_allow()
        elif kind == "settings":
            self._settings_page(msg.get("msg") or {})
        elif kind == "get_starters":
            self.post(json.dumps({"type": "starters", "items": self._starters(), "hidden": self.hidden}))
        elif kind == "hide_starter":
            if msg.get("id") and msg["id"] not in self.hidden:
                self.hidden.append(str(msg["id"]))
            self.post(json.dumps({"type": "starters", "items": self._starters(), "hidden": self.hidden}))
        elif kind == "webview_ready":
            self.post(json.dumps({"type": "starters", "items": self._starters(), "hidden": self.hidden}))
            for line in (self.last_ready, self.last_restored):
                if line:
                    self.post(line)
        elif kind == "stop":
            self._to_agent({"type": "cancel"})
        elif kind == "approval":
            reply = {"type": "approval", "id": msg.get("id"), "approved": bool(msg.get("approved"))}
            for k in ("choice", "remember"):
                if k in msg:
                    reply[k] = msg[k]
            self._to_agent(reply)
        elif kind == "hands_off_menu":
            # Stands in for the host's folder suggestions: the test workspace is the one Hands-off folder.
            self.post(json.dumps({"type": "hands_off_menu", "items": [
                {"path": str(Path(self.args.dir).resolve()), "kind": "git", "why": "This project, a git repo: changes can be undone", "on": True}]}))
        elif kind == "context":
            op = msg.get("op")
            if op == "pin_pick":
                # Stands in for the host's quick pick: pins the first of these that isn't pinned yet.
                have = {p.get("path") for p in (self.context or {}).get("pins", [])}
                nxt = next((p for p in ("src/app.py", "src/big.py", "docs") if p not in have and (Path(self.args.dir) / p).exists()), None)
                if nxt:
                    self._to_agent({"type": "context", "op": "pin", "path": nxt})
            elif op in ("get", "note", "unpin", "unnote", "unsave", "pin"):
                self._to_agent(msg)
        elif kind == "auto_menu":
            self.post(json.dumps({"type": "auto_menu", "current": getattr(self, "auto_preset_id", "default"), "items": [
                {"id": "default", "label": "Default", "detail": "Today's Auto."},
                {"id": "aggressive", "label": "Aggressive", "hot": True, "detail": "Runs commands that stay in the project."}]}))
        elif kind == "set_auto_preset":
            self.auto_preset_id = str(msg.get("id") or "default")
            self._to_agent({"type": "set_mode", "mode": "auto", "preset": self.auto_preset_id})
        elif kind in self.PASS:
            if kind == "task" and self.allow_pending:
                self.restart()  # this stand-in has no settings file, where mentat reads allowed commands without a restart
            self._to_agent(msg)

    def _starters(self) -> list[dict]:
        """Repo starters, like loadStarterFiles in extension.js (front matter: label, icon, hint, pin)."""
        out = []
        d = Path(self.args.dir) / ".mentat" / "starters"
        for f in sorted(d.glob("*.md")) if d.is_dir() else []:
            text, meta = f.read_text(), {}
            m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n?", text, re.S)
            if m:
                for line in m.group(1).splitlines():
                    k, _, v = line.partition(":")
                    meta[k.strip().lower()] = v.strip().strip("\"'")
                text = text[m.end():]
            sid = re.sub(r"[^a-z0-9-]+", "-", f.stem.lower()).strip("-")
            label = " ".join((meta.get("label") or sid.replace("-", " ")).split()[:2])
            out.append({"id": sid, "label": label[:1].upper() + label[1:], "hint": meta.get("hint", ""),
                        "icon": meta.get("icon", "spark"), "prompt": text.strip(),
                        "pin": meta.get("pin", "").lower() in ("true", "yes", "1"), "source": "repo"})
        return out

    def _settings_page(self, msg: dict) -> None:
        """Settings, like vscode-extension/settings/panel.js: its real rows, values kept here, three example pull requests."""
        def tell(m: dict) -> None:
            self.post(json.dumps({"type": "settings", "msg": m}))
        kind = msg.get("type")
        if kind == "pr_list":
            tell({"type": "prs", "current": {"label": "main"}, "prs": [
                {"number": n, "title": title, "branch": branch, "sha": "b", "ci": "pass"} for n, title, branch in (
                    (482, "Install git in WSL when missing", "claude/wsl-git"),
                    (479, "Show workers as one compact line", "claude/worker-line"),
                    (470, "Schema calls for small workers", "claude/schema-calls"))]})
        elif kind in ("ready", "set"):
            if kind == "set":
                self.settings[str(msg.get("key"))] = msg.get("value")
            out = subprocess.check_output(["node", str(HERE / "settings-state.cjs"), str(ROOT), json.dumps(self.settings)], text=True)
            tell(json.loads(out))
            if kind == "set":
                tell({"type": "saved", "key": msg.get("key")})

    def _post_allow(self) -> None:
        self.post(json.dumps({"type": "allow_list", "items": self.allow, "pending": False}))


def make_handler(bridge: Bridge):
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            url = urllib.parse.urlparse(self.path)
            if url.path in ("/events", "/worker-events"):
                q: queue.Queue[str] = queue.Queue()
                worker = url.path == "/worker-events"
                with bridge.lock:
                    (bridge.wlisteners if worker else bridge.listeners).append(q)
                # Messages the page posts before this stream opens get answers nobody hears; starters
                # come from files here (not the agent), so send them on connect.
                if worker:
                    if bridge.worker_job:
                        q.put(json.dumps({"type": "load", "job": bridge.worker_job}))
                else:
                    q.put(json.dumps({"type": "starters", "items": bridge._starters(), "hidden": bridge.hidden}))
                    for line in (bridge.last_ready, bridge.last_restored):
                        if line:
                            q.put(line)
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                try:
                    while True:
                        self.wfile.write(f"data: {q.get()}\n\n".encode())
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    with bridge.lock:
                        (bridge.wlisteners if worker else bridge.listeners).remove(q)
                return
            theme = urllib.parse.parse_qs(url.query).get("theme", ["dark"])[0]
            theme = "light" if theme == "light" else "dark"
            wide = urllib.parse.parse_qs(url.query).get("wide", ["0"])[0] == "1"
            body = build_html(theme, "worker" if url.path == "/worker" else "panel", wide,
                              first_message(bridge.args.dir)).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if self.path == "/restart":
                bridge.restart()
                self.send_response(204)
                self.end_headers()
                return
            n = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(n).decode()
            if self.path == "/send-worker":
                bridge.send_worker(raw)
            else:
                bridge.send(raw)
            self.send_response(204)
            self.end_headers()

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8011)
    ap.add_argument("--dir", required=True)
    ap.add_argument("--model", default="")
    ap.add_argument("--orchestrator", action="store_true")
    ap.add_argument("--worktrees", action="store_true")
    a = ap.parse_args()
    bridge = Bridge(a)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(bridge))
    print(f"uicheck panel at http://127.0.0.1:{a.port}/?theme=dark", flush=True)
    try:
        srv.serve_forever()
    finally:
        bridge.proc.kill()


if __name__ == "__main__":
    main()
