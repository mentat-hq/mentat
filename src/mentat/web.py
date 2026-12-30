"""The door of mentat's own page: a small web server on 127.0.0.1 that lets in one browser tab and nobody else.

It knows nothing about chats. `Door` serves the page and its files, hands each message of the page to `on_message`
and sends what `publish` gets to the page. Who gets in:

- The connection must come from this account: the kernel says who owns its other end.
- Host must be this start's own name, <random>.localhost:6767. Browsers take every such name to this computer.
  A new name at each start is a new site to the browser, so nothing that another program left there on the same port
  (a service worker, stored data) can get at the page, and a tab of an earlier start can't either.
- A browser says which site a request comes from. Only the page itself, or an address opened by hand, gets an answer.
- Everything but the empty page and its files needs the key. A tab gets it once, for a code that stands behind the #
  of the address (browsers don't send that part) and works one time, for two minutes. The next tab gets a new key and
  the old one ends. A key is never in an address, a cookie, a file or the environment.
- After an update the page's program becomes the new version (`Door.hand`): the same process, which never lets go of its
  port, so that nobody else can answer there meanwhile. Only then do the name and the key stay, and the open tab loads
  itself again, once the new version has proved that it has the key. Both pass through memory, never through a file on the disk.

`Bell` is how a second `mentat web`, or the app's icon, gets an address from the one that runs: a socket file that only
this account can use, in the folder that Sietch hides from commands. No answer carries CORS headers, and every refusal
is the same bare 403.
"""

from __future__ import annotations

import errno
import fcntl
import hmac
import json
import os
import queue
import re
import secrets
import socket
import socketserver
import struct
import sys
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager, suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST = "127.0.0.1"
SCHEME = "http://"
PORTS = (6767, 7676)
CODE_LIFE = 120  # seconds a one-time code works
KEY_LIFE = 12 * 3600  # seconds a key works after its tab closed; an open tab keeps it
MOST = 32  # connections at a time
LEFT = "MENTAT_PAGE_LEFT"  # what the version before left: the numbers of the open file with the rest, the lock and the sockets
SLOW = 20  # seconds a request may take to arrive
MAX_BODY = 32 * 1024 * 1024  # a message with pictures in it; the page checks before it sends
MAX_WAITING = 64 * 1024 * 1024  # characters a tab that stopped reading may fall behind
PING = 15  # seconds; a tab that is gone shows when we write to it
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript"}


def own_ports() -> set[int]:
    """Every port the page may be on: Sietch keeps them out of a command's box, both ways."""
    from . import settings
    now = os.environ.get("MENTAT_PAGE_PORT", "")  # the page that started us keeps its port when the setting changes
    chosen = settings.load()["webPort"] if settings.path().exists() else 0  # looking must not begin a file, as load() does
    return {*PORTS, chosen, int(now) if now.isdigit() else 0} - {0}


def policy(nonce: str) -> str:
    """What the page may load and run: its own files, and only scripts that carry this load's nonce."""
    return ("default-src 'none'; connect-src 'self'; img-src data:; style-src 'self' 'unsafe-inline'; "
            f"script-src 'nonce-{nonce}'; base-uri 'none'; form-action 'none'")


NOBODY = -1  # no account has this number


def owner(peer: tuple[str, int], here: tuple[str, int], proc: Path = Path("/proc/net")) -> int | None:
    """The account that owns the other end of a connection on this computer: None when the kernel doesn't list it, NOBODY
    when it is closed already, also one way only. (One that its owner has closed is listed as root's.)"""
    def spell(address: tuple[str, int], six: bool) -> str:
        raw = bytes(int(n) for n in address[0].split("."))
        words = [b"\0" * 4, b"\0" * 4, b"\0\0\xff\xff", raw] if six else [raw]  # tcp6 lists it as ::ffff:127.0.0.1
        return "".join(f"{int.from_bytes(w, sys.byteorder):08X}" for w in words) + f":{address[1]:04X}"

    closed = None
    for name, six in (("tcp", False), ("tcp6", True)):
        want = [spell(peer, six), spell(here, six)]
        try:
            rows = (proc / name).read_text().splitlines()[1:]
        except OSError:
            continue
        for row in rows:
            cells = row.split()
            if cells[1:3] == want:
                if cells[3] == "01":
                    return int(cells[7])
                closed = NOBODY  # an older one can stand before the open one
    return closed


class PortsTaken(OSError):
    """Other programs have every port that mentat may use."""


class _Tab:
    """The messages that one open page still has to get. `None` ends its stream. `size` changes under the door's lock."""

    def __init__(self) -> None:
        self.lines: queue.SimpleQueue[str | None] = queue.SimpleQueue()
        self.size = 0


class Door(ThreadingHTTPServer):
    """page(nonce, policy) gives the page's HTML, `files` its styles and scripts by name. `wsl`: the browser runs in
    Windows, so its connections come from root's relay or from outside this kernel's list; there the key decides."""

    daemon_threads = True
    request_queue_size = MOST
    _six: socket.socket | None = None

    def __init__(self, page: Callable[[str, str], str], files: dict[str, bytes], on_message: Callable[[dict], None],
                 wsl: bool = False, ports: tuple[int, ...] = PORTS, left: dict | None = None):
        self.page, self.files, self.on_message, self.wsl = page, files, on_message, wsl
        self._key, self._used = "", 0.0
        self._codes: dict[str, float] = {}
        self._lock = threading.Lock()
        self._places = threading.BoundedSemaphore(MOST)
        self._tab: _Tab | None = None
        self._closed = False
        if left:
            super().__init__((HOST, 0), _Request, bind_and_activate=False)
            self.socket.close()
            self.socket, *six = left["sockets"]
            self._six = six[0] if six else None
            self.server_address = self.server_name, self.server_port = self.socket.getsockname()
            self.name, self._key, self._used = left["name"], left["key"], left["used"]
            self._serve()
            return
        for port in ports:
            try:
                super().__init__((HOST, port), _Request)
            except OSError as e:
                if e.errno != errno.EADDRINUSE:
                    raise
                continue
            if self._hold_six():
                break
            self.server_close()
        else:
            raise PortsTaken(f"other programs use port {' and '.join(map(str, ports))}")
        self.name = f"m{secrets.token_hex(16)}.localhost:{self.server_port}"
        self._serve()

    def _serve(self) -> None:
        threading.Thread(target=self.serve_forever, args=(0.05,), name="mentat-web", daemon=True).start()

    def _hold_six(self) -> bool:
        """A browser may try ::1 for a .localhost name first. Keep that port too, without listening, so that nobody
        else can answer there. False when somebody already has it."""
        try:
            self._six = socket.socket(socket.AF_INET6)
            self._six.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            self._six.bind(("::1", self.server_port))
        except OSError as e:
            return e.errno != errno.EADDRINUSE  # no IPv6 here: a browser can't use it either
        return True

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)  # HTTPServer's own also looks this computer's name up in DNS
        self.server_name, self.server_port = self.server_address[:2]

    def server_close(self) -> None:
        super().server_close()
        if self._six:
            self._six.close()

    def verify_request(self, request, client_address) -> bool:
        """Other accounts are turned away before they take a place."""
        uid = owner(client_address, self.server_address[:2])
        if uid == os.getuid() or (self.wsl and uid in (None, 0)):
            return True
        with suppress(OSError):  # it may be gone, and an error here would end the server
            request.sendall(b"HTTP/1.0 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
        return False

    def process_request(self, request, client_address) -> None:
        if self._places.acquire(blocking=False):
            super().process_request(request, client_address)
        else:
            self.shutdown_request(request)

    def process_request_thread(self, request, client_address) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._places.release()

    def handle_error(self, request, client_address) -> None:
        if not isinstance(sys.exc_info()[1], OSError):  # a tab that closed is no error
            super().handle_error(request, client_address)

    def close(self) -> None:
        self._end()
        self.server_close()

    def _end(self) -> tuple[str, float]:
        """The key, and when it was used last: an open tab uses it all the time."""
        with self._lock:
            self._closed, key, self._key = True, self._key, ""
            used = self._used if self._tab is None else time.monotonic()
        self._show(None)
        self.shutdown()
        return key, used

    def hand(self, lock: int, **more: object) -> str:
        """End, but keep the port for the version that this process becomes next. Gives back what goes in
        LEFT. Another version reads it (left_over): a change that an older or newer one would misread needs another `format`."""
        self.publish({"type": "over", "again": True})
        (key, used), end = self._end(), time.monotonic() + 3
        for _ in range(MOST):  # until each answer is out
            self._places.acquire(timeout=max(0.0, end - time.monotonic()))
        sockets = [s.fileno() for s in (self.socket, self._six) if s]
        file = os.memfd_create("mentat")
        os.write(file, json.dumps({"format": 1, "name": self.name, "key": key, "used": used, **more}).encode())
        for fd in (numbers := (file, lock, *sockets)):
            os.set_inheritable(fd, True)
        return " ".join(map(str, numbers))

    def address(self) -> str:
        """An address that opens the page once, within two minutes."""
        code, now = secrets.token_urlsafe(32), time.monotonic()
        with self._lock:
            self._codes = {c: end for c, end in self._codes.items() if end > now}
            self._codes[code] = now + CODE_LIFE
        return f"{SCHEME}{self.name}/#{code}"

    def redeem(self, code: object) -> str | None:
        """The key for a tab, which ends the key and the stream of the tab before."""
        now = time.monotonic()
        with self._lock:
            if self._closed or not isinstance(code, str) or self._codes.pop(code, 0.0) <= now:
                return None
            self._key, self._used = secrets.token_urlsafe(32), now
            key = self._key
        self.publish({"type": "over"})
        self._show(None)
        return key

    def has_key(self, sent: str) -> bool:
        now = time.monotonic()
        with self._lock:
            ok = (bool(self._key) and secrets.compare_digest(sent.encode("utf-8", "replace"), self._key.encode())
                  and (self._tab is not None or now - self._used < KEY_LIFE))
            if ok:
                self._used = now
        return ok

    def publish(self, message: dict) -> None:
        """To the open tab. With none open it is dropped: a tab asks for the state when it opens."""
        if self._tab is None:
            return
        line = json.dumps(message)  # before the lock: a big one takes a while, and each request needs the lock
        with self._lock:
            tab = self._tab
            if tab is None:
                return
            tab.size += len(line)
            if tab.size > MAX_WAITING:
                self._tab, tab.lines = None, queue.SimpleQueue()  # its page is told the state when it opens again
                line = None
            tab.lines.put(line)

    def proof(self, asked: object) -> str | None:
        """For a tab that waits for the version after its own. It sends its key only to who has it already."""
        with self._lock:
            if not self._key or not isinstance(asked, str) or not re.fullmatch("[0-9a-f]{64}", asked):
                return None
            return hmac.new(self._key.encode(), b"mentat page " + asked.encode(), "sha256").hexdigest()

    def _show(self, tab: _Tab | None) -> None:
        """One tab at a time: a new one ends the stream of the one before."""
        with self._lock:
            old, self._tab = self._tab, None if self._closed else tab
            if self._closed and tab is not None:
                tab.lines.put(None)
        if old is not None:
            if tab is not None:  # a copy of the tab has the same key: without a last word the two would push each other out in turn
                old.lines.put('{"type": "over"}')
            old.lines.put(None)

    def stream(self, write: Callable[[bytes], None], begin: Callable[[], None] = lambda: None) -> None:
        tab = _Tab()
        self._show(tab)  # before the page hears that it is in: what it asks for then must reach it
        try:
            begin()
            write(b"\n")
            while True:
                try:
                    line = tab.lines.get(timeout=PING)
                except queue.Empty:
                    line = ""
                if line is None:
                    return
                with self._lock:
                    tab.size -= len(line)
                write(line.encode() + b"\n")
        finally:
            with self._lock:
                if self._tab is tab:
                    self._tab, self._used = None, time.monotonic()


class _Request(BaseHTTPRequestHandler):
    server: Door
    timeout = SLOW  # a connection that says nothing, or a tab that takes nothing

    def setup(self) -> None:
        super().setup()
        self._clock = threading.Timer(SLOW, self._too_slow)  # `timeout` starts again with each byte, this doesn't
        self._clock.daemon = True
        self._clock.start()

    def finish(self) -> None:
        self._clock.cancel()
        super().finish()

    def _too_slow(self) -> None:
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def log_message(self, *args) -> None:
        pass

    def version_string(self) -> str:
        return "mentat"

    def _answer(self, status: int, body: bytes = b"", kind: str = "text/plain", **more: str) -> None:
        self.send_response(status)
        headers = {"Content-Type": f"{kind}; charset=utf-8", "Cache-Control": "no-store",
                   "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                   "Cross-Origin-Opener-Policy": "same-origin", "Cross-Origin-Resource-Policy": "same-origin",
                   "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
                   **{k.replace("_", "-"): v for k, v in more.items()}}
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def send_error(self, code, message=None, explain=None) -> None:
        self._answer(403)  # the base class's own answers repeat what was asked

    def _one(self, name: str) -> str | None:
        """A header's value; one sent twice counts as wrong."""
        headers = getattr(self, "headers", None)  # HTTP/0.9 has none, or an empty dict
        found = (headers.get_all(name) or []) if headers else []
        return found[0] if len(found) == 1 else ("" if found else None)

    def _refused(self, post: bool) -> bool:
        home = self.server.name
        ok = (self._one("Host") == home
              and self._one("Sec-Fetch-Site") in (None, "same-origin", "none")
              and self._one("Origin") in ((SCHEME + home,) if post else (None, SCHEME + home)))
        if not ok:
            self._refuse()
        return not ok

    def _refuse(self) -> None:
        length = self._one("Content-Length") or ""
        if length.isascii() and length.isdigit() and int(length) <= 65536:
            self.rfile.read(int(length))  # closing with it unread could cut our answer off
        self._answer(403)

    def do_GET(self) -> None:
        if self._refused(post=False):
            return
        if self.path == "/":
            nonce = secrets.token_urlsafe(18)
            rules = policy(nonce)
            self._answer(200, self.server.page(nonce, rules).encode(), TYPES[".html"],
                         Content_Security_Policy=f"{rules}; frame-ancestors 'none'")
        elif self.path.startswith("/media/") and (body := self.server.files.get(self.path[7:])) is not None:
            self._answer(200, body, TYPES.get(Path(self.path).suffix, "application/octet-stream"))
        else:
            self._refuse()

    def do_POST(self) -> None:
        if self._refused(post=True):
            return
        if self.path not in ("/key", "/proof") and not self.server.has_key(self._one("X-Mentat-Key") or ""):
            return self._refuse()
        if self.path == "/events":
            self._clock.cancel()
            return self.server.stream(self.wfile.write, lambda: self._answer(200, kind="application/x-ndjson"))
        length = self._one("Content-Length") or ""
        most = MAX_BODY if self.path == "/send" else 1024
        if self.path not in ("/key", "/send", "/proof") or not (length.isascii() and length.isdigit()) or int(length) > most:
            return self._refuse()
        try:
            message = json.loads(self.rfile.read(int(length)))
        except (ValueError, RecursionError):
            message = None
        if not isinstance(message, dict):
            return self._answer(403)
        if self.path == "/send":
            self.server.on_message(message)
            return self._answer(204)
        name, got = ("key", self.server.redeem(message.get("code"))) if self.path == "/key" else ("proof", self.server.proof(message.get("asked")))
        self._answer(200 if got else 403, json.dumps({name: got}).encode() if got else b"", "application/json")


def left_over() -> dict | None:
    """What the version before left (Door.hand), if this process was that one a moment ago. {}: this one can't read it."""
    numbers = [int(n) for n in os.environ.pop(LEFT, "").split() if n.isdecimal()]
    if not numbers:
        return None
    try:
        for fd in numbers:
            os.set_inheritable(fd, False)  # not for the programs that this one starts
        file, lock, *sockets = numbers
        left = json.loads(os.pread(file, os.fstat(file).st_size, 0))
        if left["format"] == 1 and sockets and all(isinstance(left[k], str) for k in ("name", "key")) and isinstance(left["used"], float):
            os.close(file)
            return {**left, "lock": lock, "sockets": [socket.socket(fileno=fd) for fd in sockets]}
    except (OSError, ValueError, TypeError, KeyError):
        pass
    for fd in numbers:  # the port and the lock are free again for a fresh start
        with suppress(OSError):
            os.close(fd)
    return {}


def told(answer: str | None) -> tuple[str, str, str]:
    """What the mentat that runs said on a bell: an address, its folders, and why it hasn't opened the asked ones, each "" without one."""
    address, where, waits = (*(answer or "").split("\n"), "", "")[:3]
    return address, where, waits


AGAIN = {"again": True}  # a mentat up to 0.2.1252 answers it with an address


class Bell:
    """Only one mentat has it. `held` is False when another one does; `ask` gets an address from that one, and may name
    the folders it should show. The caller has made sure that the person trusts them."""

    def __init__(self, folder: Path, lock: int | None = None):
        """`lock`: the open lock that the version before left to this one."""
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / "web.sock"
        self._lock = open(folder / "web.lock" if lock is None else lock, "a")  # noqa: SIM115  (held as long as mentat runs)
        try:
            fcntl.flock(self._lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.held = True
        except BlockingIOError:
            self.held = False
        self._listener: socket.socket | None = None

    @contextmanager
    def _short(self) -> Iterator[str]:
        """The socket's path by way of this process's open files: Linux takes no more than 107 characters."""
        folder = os.open(self.path.parent, os.O_PATH)
        try:
            yield f"/proc/self/fd/{folder}/{self.path.name}"
        finally:
            os.close(folder)

    def answer(self, address: Callable[[list[str]], str], again: Callable[[], None] | None = None,
               busy: Callable[[], object] = lambda: False) -> None:
        """`again`: mentat was updated, and this process should become the new version, unless it is `busy`."""
        self.path.unlink(missing_ok=True)  # left by a mentat that was killed; we hold the lock
        self._listener = socket.socket(socket.AF_UNIX)
        with self._short() as path:
            self._listener.bind(path)
        os.chmod(self.path, 0o600)
        self._listener.listen(8)
        threading.Thread(target=self._serve, args=(self._listener, address, again, busy), name="mentat-bell", daemon=True).start()

    @staticmethod
    def _serve(listener: socket.socket, address: Callable[[list[str]], str], again: Callable[[], None] | None, busy: Callable[[], object]) -> None:
        while True:
            try:
                caller, _ = listener.accept()
            except OSError:
                return  # closed
            with caller:
                _pid, uid, _gid = struct.unpack("3i", caller.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
                if uid == os.getuid():
                    try:
                        caller.settimeout(5)
                        folders = json.loads(caller.makefile().readline(MAX_BODY) or "[]")
                        if folders == AGAIN and again:
                            caller.sendall(b"busy" if (no := busy()) else b"again")
                            if not no:
                                again()
                            continue
                        caller.sendall(address(folders if isinstance(folders, list) else []).encode())
                    except Exception:  # noqa: BLE001, S110  (one bad caller must not end this thread)
                        pass

    def ask(self, folders: Sequence[Path] = (), again: bool = False) -> str | None:
        try:
            with socket.socket(socket.AF_UNIX) as s, self._short() as path:
                s.settimeout(10)
                s.connect(path)
                s.sendall(json.dumps(AGAIN if again else [str(f) for f in folders]).encode() + b"\n")
                return s.makefile().read() or None
        except OSError:
            return None

    def close(self, hand: bool = False) -> None:
        """`hand`: the lock stays with this process, for the version that it becomes."""
        if self._listener:
            self._listener.shutdown(socket.SHUT_RDWR)
            self._listener.close()
            self.path.unlink(missing_ok=True)
        if not hand:
            self._lock.close()
