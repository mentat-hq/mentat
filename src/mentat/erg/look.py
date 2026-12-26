"""Shows a finished page in the browser. It is handed over once through 127.0.0.1, because browsers that come as a snap or flatpak, or that
run on Windows beside WSL, may not open files in a hidden folder.
"""
from __future__ import annotations

import http.server
import os
import secrets
import shutil
import subprocess
import threading
import webbrowser
from pathlib import Path

from .. import system

WAIT = 20  # seconds for the browser to come and get it


def show(page: Path, wait: float = WAIT) -> bool:
    """Whether a browser fetched the page. Without a screen, or a BROWSER such as VS Code sets, nothing is tried: a text browser would take over the terminal."""
    kind = system.detect_os()
    if kind == "linux" and not any(map(os.environ.get, ("DISPLAY", "WAYLAND_DISPLAY", "BROWSER"))):
        return False
    body, path, fetched, over = page.read_bytes(), f"/{secrets.token_urlsafe(16)}", threading.Event(), threading.Event()

    class Once(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            right = self.path == path
            self.send_response(200 if right else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body) if right else 0))
            self.end_headers()
            if right:
                self.wfile.write(body)
                fetched.set()
                over.set()

        def log_message(self, *args):
            pass

    def browse(url):
        windows = shutil.which("explorer.exe") or "/mnt/c/Windows/explorer.exe"
        if kind == "wsl" and not os.environ.get("BROWSER") and Path(windows).exists():
            subprocess.run([windows, url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        elif not webbrowser.open(url):
            over.set()

    try:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Once)
    except OSError:
        return False
    with server:
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        # beside, because some wait for the browser's end, which waits for the page
        threading.Thread(target=browse, args=(f"http://127.0.0.1:{server.server_port}{path}",), daemon=True).start()
        over.wait(wait)
        server.shutdown()
    return fetched.is_set()
