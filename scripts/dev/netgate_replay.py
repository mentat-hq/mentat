#!/usr/bin/env python3
"""NETGATE's deciding test (docs/self-hosting-benchmark.md): mentat runs the made-up commands of tests/fixtures/net_shapes.json in Hands-off,
twice with the switch off and twice on, in turns. Nothing leaves this computer: the "site" pkg.corp is a small server here.

    uv run python scripts/dev/netgate_replay.py [--json FILE] [--only TEXT]
    ... --real    # installs from the real package servers instead, into a folder that is deleted. Needs the network
    ... --more    # the same with Maven, Gradle, Go and git lfs, which GitHub's computers have (.github/workflows/netgate.yml)
"""
from __future__ import annotations

import argparse
import atexit
import base64
import contextlib
import hashlib
import http.server
import io
import json
import os
import re
import shutil
import socket
import ssl
import statistics
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
import conftest  # noqa: E402  - from here on, a change to the person's own mentat settings stops this script
from mentat import access, agent, approvals, netgate, sietch, sites  # noqa: E402

GROUPS = ("plain", "install", "closed")
FILES = {
    "a.py": "def two():\n    return 2\n\n\nprint(two())\n", "a.txt": "hello\n", "sub/b.txt": "b\n", "s.sh": "for i in 1 2; do echo $i; done\n",
    "test_a.py": "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_x(self):\n        self.assertEqual(1, 1)\n",
    "Makefile": "all:\n\t@echo made\n", "hello.c": "#include <stdio.h>\nint main(){puts(\"hi\");}\n",
    "unit.test.js": "require('node:test')('x', () => {})\n",
    "server_test.js": "const h=require('http');const s=h.createServer((q,r)=>r.end('ok')).listen(0,'127.0.0.1',async()=>{const r=await fetch('http://127.0.0.1:'+s.address().port);console.log(await r.text());process.exit(0)})\n",
    "loop.py": "import socket, sys, threading\nfam = socket.AF_INET6 if ':' in sys.argv[1] else socket.AF_INET\ns = socket.socket(fam); s.bind((sys.argv[1], 0)); s.listen()\n"
               "threading.Thread(target=lambda: s.accept()[0].sendall(b'yes')).start()\nto = '127.0.0.1' if sys.argv[1] == '0.0.0.0' else sys.argv[1]\n"
               "print(socket.create_connection((to, s.getsockname()[1]), 5).recv(9))\n",
    "udp.py": "import socket\na = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); a.bind(('127.0.0.1', 0)); a.settimeout(5)\n"
              "socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b'u', a.getsockname()); print(a.recv(9))\n",
    "unixsock.py": "import socket\na, b = socket.socketpair(); a.sendall(b'x'); print(b.recv(1))\ns = socket.socket(socket.AF_UNIX); s.bind('\\0mentat-replay'); print('bound')\n",
    "raw.py": "import socket\ns = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(('192.0.2.1', 9)); print('a way out')\n",  # sends nothing
    "pipget.py": "import re, sys, urllib.request as u\nfrom urllib.parse import urljoin\npage = u.urlopen(sys.argv[1]).read().decode()\n"
                 "print(len(u.urlopen(urljoin(sys.argv[1], re.search('href=\"([^\"#]+)', page)[1])).read()) > 100)\n",
    "plainhttp.py": "import http.client, sys\nc = http.client.HTTPConnection(sys.argv[1], timeout=5); c.request('GET', '/a.txt'); print(c.getresponse().read())\n",  # looks at no proxy variable, like aiohttp
    "newer.py": "import socket, sys\nprint(socket.create_connection(('::1', int(sys.argv[1])), 5).recv(9))\n",
    "get.sh": "set -e\ncurl -sf $1/a.txt | cat\n",
}


def site(folder: Path) -> None:
    """A package index for Python and npm, a git repository and plain files."""
    whl, body = "tinypkg-1.0-py3-none-any.whl", io.BytesIO()
    inside = {"tinypkg.py": "x = 'tiny'\n", "tinypkg-1.0.dist-info/METADATA": "Metadata-Version: 2.1\nName: tinypkg\nVersion: 1.0\n",
              "tinypkg-1.0.dist-info/WHEEL": "Wheel-Version: 1.0\nGenerator: x\nRoot-Is-Purelib: true\nTag: py3-none-any\n"}
    record = "".join(f"{k},sha256={base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).decode().rstrip('=')},{len(v)}\n" for k, v in inside.items())
    with zipfile.ZipFile(body, "w") as z:
        for k, v in {**inside, "tinypkg-1.0.dist-info/RECORD": record + "tinypkg-1.0.dist-info/RECORD,,\n"}.items():
            z.writestr(k, v)
    tgz = io.BytesIO()
    with tarfile.open(fileobj=tgz, mode="w:gz") as t:
        for k, v in {"package/package.json": '{"name":"tinyjs","version":"1.0.0"}', "package/index.js": "module.exports='tiny'\n"}.items():
            info = tarfile.TarInfo(k)
            info.size = len(v)
            t.addfile(info, io.BytesIO(v.encode()))
    for name, data in {"a.txt": b"hello\n", "index/ti/ny/tiny": b"{}\n", f"simple/tinypkg/{whl}": body.getvalue(), "npm/tinyjs.tgz": tgz.getvalue(),
                       "simple/tinypkg/index.html": f'<a href="{whl}">{whl}</a>'.encode()}.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)
    work = folder.parent / "work"
    ident = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
    for cmd in (["init", "-q", "-b", "main", work], ["-C", work, *ident, "commit", "-q", "--allow-empty", "-m", "x"], ["clone", "-q", "--bare", work, folder / "repo.git"],
                ["-C", folder / "repo.git", "update-server-info"]):
        subprocess.run(["git", *map(str, cmd)], check=True, capture_output=True)


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a) -> None:
        pass

    def do_POST(self) -> None:
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self._say(b"posted\n", "text/plain")

    def do_GET(self) -> None:
        if self.path.partition("?")[0] == "/npm/tinyjs":
            data = (Path(self.directory) / "npm/tinyjs.tgz").read_bytes()
            dist = {"tarball": f"http://{self.headers['Host']}/npm/tinyjs.tgz", "shasum": hashlib.sha1(data).hexdigest()}
            return self._say(json.dumps({"name": "tinyjs", "dist-tags": {"latest": "1.0.0"}, "versions": {"1.0.0": {"name": "tinyjs", "version": "1.0.0", "dist": dist}}}).encode(), "application/json")
        return super().do_GET()

    def _say(self, data: bytes, kind: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", kind), self.send_header("Content-Length", str(len(data))), self.end_headers()
        self.wfile.write(data)


def replay(shapes: dict, on: bool, folder: Path, ports: dict[str, int], pem: Path) -> dict:
    """{command: (exit code, output, milliseconds, cards)}"""
    os.environ["MENTAT_NETGATE"] = "1" if on else "0"
    sietch.ROOM.end()
    proj = folder / "project"
    shutil.rmtree(proj, ignore_errors=True)
    for name, text in {**FILES, "site.txt": pem.read_text()}.items():
        (proj / name).parent.mkdir(parents=True, exist_ok=True)
        (proj / name).write_text(text)
    for args in (["init", "-q", "-b", "main"], ["config", "user.name", "t"], ["config", "user.email", "t@example.com"], ["add", "-A"], ["commit", "-qm", "x"], ["switch", "-q", "-c", "mentat/x"]):
        subprocess.run(["git", *args], cwd=proj, check=True, capture_output=True)
    with socket.create_server(("127.0.0.1", 0)) as s:
        free = str(s.getsockname()[1])
    name = "pkg.corp" if on else "127.0.0.1"
    host = f"{name}:{ports['web']}"
    words = {"{WEBHOST}": host, "{WEB}": f"http://{host}", "{TLSHOST}": f"{name}:{ports['tls']}", "{TLS}": f"https://{name}:{ports['tls']}",
             "{HERE}": f"http://127.0.0.1:{ports['web']}", "{SECOND}": f"http://127.0.0.2:{ports['second']}", "{NEWER}": str(ports["newer"]), "{PORT}": free}
    ui, cards, out = agent.TerminalUI(allow=[], color=False), [], {}
    ui._yes = lambda q: cards.append(q) or False
    ui.info = lambda *a, **k: None
    a = agent.Agent(proj, "m", ui)
    a.ws.access = ui.access = access.Access(proj, home=folder / "home")
    a.ws.use_worktree, ui.hands_off = False, [proj.resolve()]
    for shape in (s for g in GROUPS for s in shapes[g]):
        command = shape
        for k, v in words.items():
            command = command.replace(k, v)
        cards.clear()
        t = time.perf_counter()
        with contextlib.redirect_stdout(io.StringIO()):
            text = a.ws.run_command(command, 180)
        took, m = (time.perf_counter() - t) * 1000, re.match(r"exit code 0|FAILED \(exit code (-?\d+)\)", text)
        code = int(m[1] or 0) if m else 125
        for x, y in ((host, "SITE"), (words["{TLSHOST}"], "SITE"), (free, "PORT")):
            text = text.replace(x, y)
        text = re.sub(r"duration_ms [\d.]+|\d+(\.\d+)?m?s\b|\d{1,2}:\d\d(?:[AP]M)?\b|\b[0-9a-f]{7,40}\b|[A-Z][a-z]{2} +\d+", "#", text)
        out[shape] = (code, text, took, len(cards))
    gate = sietch.ROOM.net is not None
    sietch.ROOM.end()
    if on and not gate:
        print("no verdict: the gate isn't in use here")
        raise SystemExit(2)
    return out


def verdict(shapes: dict, off: list[dict], on: list[dict], real: bool = False, any_speed: bool = False) -> dict:
    """From the runs with the switch off and on. Of the `real` installs none may be lost: each stands for a whole package manager. A command that fails or changes its answer without the switch tells nothing: no verdict."""
    work = [*shapes["plain"], *shapes["install"]]
    unsure = [s for s in work if any(r[s][0] or r[s][1] != off[0][s][1] for r in off)]
    lost = {g: [s for s in shapes[g] if any(r[s][:2] != off[0][s][:2] for r in on)] for g in ("plain", "install")}
    share = {g: len(lost[g]) / max(1, len(shapes[g])) for g in lost}
    slower = statistics.median([min(r[s][2] for r in on) - min(r[s][2] for r in off) for s in shapes["plain"]] or [0.0])
    open_still = [s for s in shapes["closed"] if any(r[s][0] for r in off) or not all(r[s][0] for r in on)]
    cards = [s for s in off[0] if max(r[s][3] for r in on) > min(r[s][3] for r in off)]
    return {"shapes": len(off[0]), "lost": lost, "slower_ms": round(slower, 1), "cards": cards, "open_still": open_still, "unsure": unsure,
            "keep": None if unsure else (any_speed or slower <= 50) and not cards and share["plain"] <= .05 and share["install"] <= (0 if real else .10) and not open_still}


def main() -> int:
    if conftest._MADE:
        atexit.register(shutil.rmtree, conftest._MADE, ignore_errors=True)  # the empty home folder that this gets like a test
    os.environ.pop("UV_CACHE_DIR", None)  # it points the tests to the real cache, where Sietch lets no command write: here uv takes its usual place
    if (conftest.REAL_HOME / ".rustup").is_dir():  # and cargo finds its toolchain
        os.environ.setdefault("RUSTUP_HOME", str(conftest.REAL_HOME / ".rustup"))
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json"), ap.add_argument("--only", default=""), ap.add_argument("--real", action="store_true"), ap.add_argument("--more", action="store_true")
    ap.add_argument("--any-speed", action="store_true", help="the time counts for nothing: on a shared computer it says little")
    args = ap.parse_args()
    shapes = json.loads((ROOT / "tests/fixtures/net_shapes.json").read_text())
    if args.real or args.more:
        shapes = {"install": [*shapes["real"], *(shapes["more"] if args.more else [])]}
    shapes = {g: [s for s in shapes.get(g, []) if args.only in s] for g in GROUPS}
    if not any(shapes.values()):
        print("no verdict: no such command")
        return 2
    if not approvals.sandbox_ready() or not sietch.ROOM.enter():
        print("no verdict: the shared sandbox can't start here")
        return 2
    for v in ("http_proxy", "https_proxy", "all_proxy", "no_proxy"):
        os.environ.pop(v, None), os.environ.pop(v.upper(), None)
    look = socket.getaddrinfo
    netgate.socket.getaddrinfo = lambda h, *a, **k: look("127.0.0.1" if h == "pkg.corp" else h, *a, **k)
    (Path.home() / ".cache").mkdir(exist_ok=True)  # a new computer has none
    with tempfile.TemporaryDirectory(dir=Path.home() / ".cache") as d:
        site(Path(d) / "site")
        pem, key = Path(d) / "ca.pem", Path(d) / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=pkg.corp", "-addext",
                        "subjectAltName=DNS:pkg.corp,IP:127.0.0.1", "-addext", "basicConstraints=critical,CA:FALSE", "-keyout", key, "-out", pem], check=True, capture_output=True)
        ports, tls = {}, ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        tls.load_cert_chain(pem, key)
        for name, at in (("web", "127.0.0.1"), ("tls", "127.0.0.1"), ("second", "127.0.0.2")):
            server = http.server.ThreadingHTTPServer((at, 0), lambda *a: Handler(*a, directory=str(Path(d) / "site")))
            if name == "tls":
                server.socket = tls.wrap_socket(server.socket, server_side=True)
            ports[name] = server.server_port
            threading.Thread(target=server.serve_forever, daemon=True).start()
        newer = socket.create_server(("::1", 0), family=socket.AF_INET6)
        ports["newer"] = newer.getsockname()[1]
        threading.Thread(target=lambda: [newer.accept()[0].sendall(b"yes") for _ in iter(int, 1)], daemon=True).start()
        sietch._store = lambda home: Path(d) / "store"
        sites.trusted = lambda access: [f"pkg.corp:{ports['web']}", f"pkg.corp:{ports['tls']}"]
        runs = [(x, replay(shapes, x, Path(d), ports, pem)) for x in (False, True, True, False)]
    off, on = ([r for y, r in runs if y is x] for x in (False, True))
    result = verdict(shapes, off, on, args.real or args.more, args.any_speed)
    for s in off[0]:
        if len({r[s][:2] for r in (*off, *on)}) > 1:
            print(f"--- {s}", *(f"  {x} {r[s][0]}: {r[s][1][-250:]!r}" for x, rs in (("off", off), ("on ", on)) for r in rs), sep="\n")
    print(json.dumps(result, indent=1))
    if args.json:
        Path(args.json).write_text(json.dumps({"verdict": result, "off": off, "on": on}, indent=1))
    return 2 if result["keep"] is None else 0 if result["keep"] else 1


if __name__ == "__main__":
    sys.exit(main())
