"""Serve the mentat webview outside VS Code for UI tests, bridged to a real `mentat agent --json`.

Usage: python3 serve.py --port 8011 --dir /tmp/ws [--model fake:1b] [--ollama http://127.0.0.1:11999]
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
ROOT = HERE.parents[1]
WEBVIEW_JS = ROOT / "vscode-extension" / "webview.js"  # builds the panel from media/panel.*

SHIM = """<script>
window.acquireVsCodeApi = () => ({
  postMessage(msg) {
    fetch("/send", { method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(msg) });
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
    data = json.loads((HERE / "themes" / f"{name}.json").read_text())
    body = "".join(f"  {k}: {v};\n" for k, v in data["vars"].items())
    css = (f"<style>\n:root {{\n{body}}}\nbody {{ background: var(--vscode-sideBar-background); "
           "width: 300px; height: 100vh; margin: 0; }\n</style>\n")
    return css, data["bodyClass"]


def build_html(theme: str) -> str:
    out = subprocess.check_output(
        ["node", "-e",
         "const {buildPanelHtml}=require(process.argv[1]);"
         "process.stdout.write(buildPanelHtml({inline:true,nonce:'preview',railCls:'rail-line'}));",
         str(WEBVIEW_JS)],
        text=True,
    )
    out = re.sub(r'<meta http-equiv="Content-Security-Policy"[^>]*>', "", out)
    css, body_class = theme_css(theme)
    out = out.replace("<head>", "<head>" + css + SHIM, 1)
    return out.replace('<body class="', f'<body class="{body_class} ', 1)


class Bridge:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
        if args.ollama:
            self.env["MENTAT_OLLAMA_API"] = args.ollama
        self.cmd = [sys.executable, "-c", "import sys; from mentat.cli import main; sys.exit(main())",
                    "agent", "--json", "--dir", args.dir]
        if args.model:
            self.cmd += ["--model", args.model]
        if getattr(args, "orchestrator", False):
            self.cmd += ["--orchestrator"]
        self.listeners: list[queue.Queue[str]] = []
        self.lock = threading.Lock()
        self.last_ready: str | None = None
        self.last_restored: str | None = None
        self.ready_ev = threading.Event()
        # mentat.allowCommands, held here instead of VS Code settings; applied on the next agent start
        self.allow: list[str] = []
        self.allow_pending = False
        self.hidden: list[str] = []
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
            elif kind == "cleared":
                self.last_restored = None
            self.post(line)

    def post(self, line: str) -> None:
        with self.lock:
            for q in self.listeners:
                q.put(line)

    def _to_agent(self, msg: dict) -> None:
        assert self.proc.stdin
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    # Same translation as _onWebviewMessage in extension.js. Host-only actions (file pickers, model
    # downloads, menus) are dropped: they need VS Code.
    PASS = {"task", "answer", "set_plan", "set_mode", "undo", "clear", "compact", "rollback", "stats",
            "list_sessions", "load_session", "retry", "steer", "unsteer",
            "set_incognito", "delete_sessions", "clear_history"}

    def send(self, raw: str) -> None:
        msg = json.loads(raw)
        kind = msg.get("type")
        if kind == "get_allow":
            self._post_allow()
        elif kind == "set_allow":
            items = [" ".join(str(x).split()) for x in msg.get("items") or []]
            items = list(dict.fromkeys(x for x in items if x))
            if items != self.allow:
                self.allow, self.allow_pending = items, True
            self._post_allow()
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
        elif kind in self.PASS:
            if kind == "task" and self.allow_pending:
                self.restart()  # like extension.js: pick up new allowed commands between turns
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

    def _post_allow(self) -> None:
        self.post(json.dumps({"type": "allow_list", "items": self.allow, "pending": self.allow_pending}))


def make_handler(bridge: Bridge):
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            url = urllib.parse.urlparse(self.path)
            if url.path == "/events":
                q: queue.Queue[str] = queue.Queue()
                with bridge.lock:
                    bridge.listeners.append(q)
                # Messages the page posts before this stream opens get answers nobody hears; starters
                # come from files here (not the agent), so send them on connect.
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
                        bridge.listeners.remove(q)
                return
            theme = urllib.parse.parse_qs(url.query).get("theme", ["dark"])[0]
            body = build_html("light" if theme == "light" else "dark").encode()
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
            bridge.send(self.rfile.read(n).decode())
            self.send_response(204)
            self.end_headers()

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8011)
    ap.add_argument("--dir", required=True)
    ap.add_argument("--model", default="")
    ap.add_argument("--ollama", default="")
    ap.add_argument("--orchestrator", action="store_true")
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
