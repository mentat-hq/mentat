"""Local same-origin preview server for the Mentat VS Code webview (127.0.0.1:8001).

Serves the exact HTML from vscode-extension/extension.js with VS Code dark theme CSS vars
and bridges acquireVsCodeApi() to a live `mentat agent --json` process over SSE/POST.
"""

from __future__ import annotations

import http.server
import json
import queue
import re
import subprocess
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXT_JS = ROOT / "vscode-extension" / "extension.js"
DEMO_DIR = Path.home() / "mentat-demo"

DARK_VARS = """<style>
:root {
  --vscode-font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  --vscode-editor-font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  --vscode-foreground: #cccccc;
  --vscode-descriptionForeground: #9d9d9d;
  --vscode-sideBar-background: #181818;
  --vscode-editor-background: #1f1f1f;
  --vscode-input-background: #2b2b2b;
  --vscode-input-foreground: #cccccc;
  --vscode-panel-border: #2b2b2b;
  --vscode-focusBorder: #0078d4;
  --vscode-button-background: #0078d4;
  --vscode-button-foreground: #ffffff;
  --vscode-button-hoverBackground: #026ec1;
  --vscode-menu-background: #1f1f1f;
  --vscode-textCodeBlock-background: #222222;
  --vscode-textLink-foreground: #3794ff;
  --vscode-toolbar-hoverBackground: rgba(90, 93, 94, 0.31);
}
body { max-width: 340px; margin: 0 auto; border-left: 1px solid #2b2b2b; border-right: 1px solid #2b2b2b; }
</style>
<script>
window.acquireVsCodeApi = () => ({
  postMessage(msg) {
    fetch("/send", { method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(msg) });
  }
});
const es = new EventSource("/events");
es.onmessage = (e) => window.postMessage(JSON.parse(e.data), "*");
</script>
"""


def build_html() -> str:
    js = EXT_JS.read_text()
    # Extract _getHtml return template via node so template escapes match VS Code 100%
    out = subprocess.check_output(
        ["node", "-e",
         "const fs=require('fs');const s=fs.readFileSync(process.argv[1],'utf8');"
         "const m=s.match(/_getHtml\\(webview\\)\\s*\\{[\\s\\S]*?return\\s+(`<!DOCTYPE[\\s\\S]*?<\\/html>`);/);"
         "const path=require('path');const md=path.join(path.dirname(process.argv[1]),'media');const RAIL_CSS=fs.readFileSync(path.join(md,'rail.css'),'utf8');const RAIL_JS=fs.readFileSync(path.join(md,'rail.js'),'utf8');const nonce='preview'; console.log(eval(m[1]));",
         str(EXT_JS)],
        text=True,
    )
    out = re.sub(r'<meta http-equiv="Content-Security-Policy"[^>]*>', "", out)
    return out.replace("<head>", "<head>" + DARK_VARS, 1)


events_q: queue.Queue[str] = queue.Queue()
proc = subprocess.Popen(
    ["mentat", "agent", "--json", "--dir", str(DEMO_DIR), "--model", "qwen3.5:9b"],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1,
)


def reader():
    assert proc.stdout
    for line in proc.stdout:
        line = line.strip()
        if line:
            events_q.put(line)


threading.Thread(target=reader, daemon=True).start()


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/events":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            while True:
                data = events_q.get()
                self.wfile.write(f"data: {data}\n\n".encode())
                self.wfile.flush()
        else:
            body = build_html().encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(n).decode()
        assert proc.stdin
        proc.stdin.write(raw.strip() + "\n")
        proc.stdin.flush()
        self.send_response(204)
        self.end_headers()


if __name__ == "__main__":
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8001), Handler)
    print("Preview UI at http://127.0.0.1:8001", flush=True)
    srv.serve_forever()
