"""The phone auth gate (scripts/phone/authproxy.mjs) lets in only the allowed tailnet login."""

import http.client
import http.server
import os
import shutil
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

GATE = Path(__file__).resolve().parents[1] / "scripts" / "phone" / "authproxy.mjs"
ALLOWED = "me@example.com"
PHONE = {"Tailscale-User-Login": ALLOWED, "X-Forwarded-For": "192.0.2.7", "X-Forwarded-Host": "pc.example:8765"}  # as Tailscale Serve writes them


class _Backend(http.server.BaseHTTPRequestHandler):
    seen: list[str] = []

    def do_GET(self):
        self.seen.append(self.path)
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
def gate(request):
    if not sys.platform.startswith("linux"):
        pytest.skip("the gate reads Linux's table of connections")
    if not shutil.which("node"):
        pytest.skip("node not installed")
    short = tempfile.TemporaryDirectory()   # a socket's path has a limit that tmp_path can pass
    sock = os.path.join(short.name, "s")
    backend = _UnixHTTPServer(sock, _Backend)
    threading.Thread(target=backend.serve_forever, daemon=True).start()
    port = _free_port()
    env = dict(os.environ, ALLOW_LOGIN=ALLOWED, SOCK=sock, PORT=str(port), PEER_UID=str(getattr(request, "param", os.getuid())))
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


def _upgrade(port, headers):
    lines = ["GET / HTTP/1.1", "Host: x", "Connection: Upgrade", "Upgrade: websocket", *(f"{k}: {v}" for k, v in headers.items())]
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        s.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
        return int(s.recv(64).split()[1])


@pytest.mark.parametrize("origin", [{}, {"Origin": "https://pc.example:8765"}])
def test_allowed_login_reaches_vscode(gate, origin):
    assert _get(gate, {**PHONE, **origin}) == (200, b"backend")
    assert _upgrade(gate, {**PHONE, **origin}) == 200


@pytest.mark.parametrize("change", [{"Tailscale-User-Login": ""}, {"Tailscale-User-Login": "other@example.com"},
                                    {"X-Forwarded-For": ""}, {"X-Forwarded-For": "127.0.0.1"}])
def test_other_requests_are_refused(gate, change):
    assert _get(gate, {**PHONE, **change})[0] == _upgrade(gate, {**PHONE, **change}) == 403


@pytest.mark.parametrize("origin", ["https://other.example", "null"])
def test_a_websocket_from_another_site_is_refused(gate, origin):
    assert _upgrade(gate, {**PHONE, "Origin": origin}) == 403


@pytest.mark.skipif(not hasattr(os, "getuid") or os.getuid() == 0, reason="needs a user that isn't root")
@pytest.mark.parametrize("gate", [0], indirect=True)
def test_a_connection_from_another_user_is_refused(gate):
    assert _get(gate, PHONE)[0] == _upgrade(gate, PHONE) == 403
    # Linux's table shows an end that closed at once as root's
    head = "".join(f"{k}: {v}\r\n" for k, v in {"Host": "x", **PHONE}.items())
    for _ in range(50):
        with socket.create_connection(("127.0.0.1", gate), timeout=5) as s:
            s.sendall(f"GET /closed HTTP/1.1\r\n{head}\r\n".encode())
    assert _get(gate, {})[0] == 403  # the gate has seen them all
    assert "/closed" not in _Backend.seen
