"""The phone auth gate (scripts/phone/authproxy.mjs) lets in only the allowed tailnet login."""

import http.client
import http.server
import os
import shutil
import socket
import socketserver
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import pytest

GATE = Path(__file__).resolve().parents[1] / "scripts" / "phone" / "authproxy.mjs"
ALLOWED = "me@example.com"


class _Backend(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"backend")

    def log_message(self, *a):
        pass


class _UnixHTTPServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True

    def get_request(self):
        req, _ = super().get_request()
        return req, ("local", 0)


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def gate():
    if not shutil.which("node"):
        pytest.skip("node not installed")
    short = tempfile.TemporaryDirectory()   # a socket's path has a limit that tmp_path can pass
    sock = os.path.join(short.name, "s")
    backend = _UnixHTTPServer(sock, _Backend)
    threading.Thread(target=backend.serve_forever, daemon=True).start()
    port = _free_port()
    env = dict(os.environ, ALLOW_LOGIN=ALLOWED, SOCK=sock, PORT=str(port))
    proc = subprocess.Popen(["node", str(GATE)], env=env)
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    yield port
    proc.terminate()
    proc.wait(timeout=5)
    backend.shutdown()
    short.cleanup()


def _get(port, headers):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.request("GET", "/", headers=headers)
    r = c.getresponse()
    return r.status, r.read()


def test_allowed_login_reaches_vscode(gate):
    assert _get(gate, {"Tailscale-User-Login": ALLOWED}) == (200, b"backend")


@pytest.mark.parametrize("headers", [{}, {"Tailscale-User-Login": "other@example.com"}])
def test_other_requests_are_refused(gate, headers):
    assert _get(gate, headers)[0] == 403


@pytest.mark.parametrize("login", [None, "other@example.com"])
def test_websocket_without_allowed_login_is_refused(gate, login):
    s = socket.create_connection(("127.0.0.1", gate), timeout=5)
    req = "GET / HTTP/1.1\r\nHost: x\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n"
    req += "Sec-WebSocket-Version: 13\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n"
    if login:
        req += f"Tailscale-User-Login: {login}\r\n"
    s.sendall((req + "\r\n").encode())
    assert s.recv(64).startswith(b"HTTP/1.1 403")
    s.close()
