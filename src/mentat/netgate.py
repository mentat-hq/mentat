"""The way out for commands in the sandbox when it has no network of its own: a proxy in mentat that connects only to the
person's trusted sites (sites.py) and to the places that packages come from (packagehosts.json).

It sees the name, the port and how many bytes go each way. What is inside an encrypted connection stays unseen, so a site is
open as a whole or not at all. Names are looked up here, not in the sandbox."""
from __future__ import annotations

import base64
import ipaddress
import json
import re
import selectors
import socket
import threading
import time
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import getproxies, proxy_bypass

from . import sites

PACKAGES = tuple(json.loads(Path(__file__).with_name("packagehosts.json").read_text())["hosts"])
_HEAD = 32_768  # a request's first lines
_WAIT, _IDLE, _LAST, _MOST = 20, 600, 60, 64  # seconds to connect, without a byte, for the answer once the client has said all; connections at a time
# Package places that take something from any account: a push, a published package, a file for a link made before
_TAKES = ("github.com", "github-cloud.githubusercontent.com", "objects.githubusercontent.com", "huggingface.co", "proxy.golang.org", "sum.golang.org",
          "registry.npmjs.org", "registry.yarnpkg.com", "plugins.gradle.org")
_NAMES = 500  # hosts to count


class Refused(ValueError):
    """The answer says why."""


def packages(host: str) -> bool:
    return any(host == p or p.startswith(".") and host.endswith(p) for p in PACKAGES)


def allowed(host: str, port: int, trusted: list[str] | None, plain: bool = False) -> bool:
    """A site that names one repository opens its host: the proxy can't see more than the host. None: only places that packages
    come from and that nobody can send something to, for a chat that has read something from outside. `plain`: unencrypted http, never on 443 or 22. What goes
    through a tunnel to 443 isn't looked at."""
    if plain and port in (22, 443):
        return False
    if trusted is None:
        return packages(host) and host not in _TAKES and not host.startswith("cas-server.") and port == 443
    if packages(host):
        return port == 443
    for site in trusted:
        try:
            name, at, _ = sites.read(site)
        except ValueError:
            continue
        if host == name and (port == at or at is None and port == 443):
            return True
    return False


def _target(line: str) -> tuple[str, int, str]:
    """(host, port, the line for the server) from a request's first line. The line is empty for a tunnel."""
    try:
        method, where, version = line.split(" ")
        url = urlsplit(where if method != "CONNECT" else "//" + where)
        port = url.port if url.port is not None else 80 if method != "CONNECT" else None
        if not version.startswith("HTTP/1.") or url.scheme != ("" if method == "CONNECT" else "http") or url.username is not None or not port:
            raise ValueError
        host = sites.read(f"[{url.hostname}]" if ":" in (url.hostname or "") else url.hostname or "")[0]
    except ValueError:
        raise Refused("mentat can't read this request") from None
    path = (url.path or "/") + ("?" + url.query if url.query else "")
    return host, port, "" if method == "CONNECT" else f"{method} {path} {version}"


def here(host: str) -> bool:
    """Whether this leads to this computer: its name, or one of its addresses, however the number is written. It asks no name server."""
    if host.lower() == socket.gethostname().lower():
        return True
    try:
        ip = ipaddress.ip_address(socket.inet_aton(host)) if ":" not in host else ipaddress.ip_address(host.strip("[]"))
        ip = getattr(ip, "ipv4_mapped", None) or ip
        if ip.is_loopback or ip.is_unspecified:
            return True
        with socket.socket(socket.AF_INET6 if ip.version == 6 else socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind((str(ip), 0))  # only an address of this computer can be taken
        return True
    except (OSError, ValueError):
        return False


def _connect(host: str, port: int, far: bool = False) -> socket.socket:
    """To the server, or through the proxy that the person's own network needs. `far`: never to this computer, whose servers can lead anywhere."""
    shown = f"[{host}]" if ":" in host else host
    own = getproxies().get("https" if port != 80 else "http", "")
    if far and here(host):
        raise OSError("it is this computer")
    if own and not proxy_bypass(host):
        url = urlsplit(own if "://" in own else "http://" + own)
        s = socket.create_connection((url.hostname, url.port or 80), _WAIT)
        sign = base64.b64encode(f"{unquote(url.username)}:{unquote(url.password or '')}".encode()).decode() if url.username else ""
        s.sendall((f"CONNECT {shown}:{port} HTTP/1.1\r\nHost: {shown}:{port}\r\n" + (f"Proxy-Authorization: Basic {sign}\r\n" if sign else "") + "\r\n").encode())
        head, rest = _head(s)
        if head.split(" ")[1:2] != ["200"] or rest:
            s.close()
            raise OSError("this network's proxy refused it")
        return s
    problem: OSError | None = None
    for *_, address in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM):
        ip = sites._plain_ip(address[0])
        if ip.is_link_local or ip.is_unspecified or ip.is_multicast or str(ip) in sites._KEYS or packages(host) and not ip.is_global:
            continue
        try:
            if far and ip.is_loopback:
                raise OSError("it is this computer")
            s = socket.create_connection(address[:2], _WAIT)
            if not far or s.getpeername()[0] != s.getsockname()[0]:
                return s
            s.close()
            problem = OSError("it is this computer")
        except OSError as e:
            problem = e
    raise problem or OSError("it has no address that mentat connects to")


def _head(s: socket.socket) -> tuple[str, bytes]:
    got = b""
    while b"\r\n\r\n" not in got:
        more = s.recv(4096)
        if not more or len(got) > _HEAD:
            raise Refused("mentat can't read this request")
        got += more
    head, _, rest = got.partition(b"\r\n\r\n")
    return head.decode("latin-1"), rest


class Gate:
    """`listener`: where the sandbox's programs connect. `trusted` is asked at each connection, so a new site works at once."""

    def __init__(self, listener: socket.socket, trusted) -> None:
        self.listener, self.trusted, self.lock = listener, trusted, threading.Lock()
        self.sent: Counter[str] = Counter()  # bytes that left, by host
        self.refused: Counter[str] = Counter()
        self.let: tuple[str, ...] = ()  # `host:port`s that the person allowed for the command that runs now
        self.held: set[socket.socket] = set()  # the connections to those
        self.fresh: dict[str, None] = {}  # refused since `since` was last asked
        self.slots = threading.BoundedSemaphore(_MOST)
        threading.Thread(target=self._run, daemon=True, name="mentat-netgate").start()

    def close(self) -> None:
        try:
            self.listener.shutdown(socket.SHUT_RDWR)  # wakes accept()
        except OSError:
            pass
        self.listener.close()

    def open(self, sites: tuple[str, ...]) -> None:
        """Only these are open from now on, on top of the trusted ones. What an earlier yes opened ends."""
        with self.lock:
            self.let, held, self.held = sites, self.held, set()
        for s in held:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def news(self, told: set) -> list[str]:
        """The refused `host:port`s that aren't in `told`, and puts them there."""
        with self.lock:
            new = [x for x in self.refused if x not in told and x != "others"]
        told.update(new)
        return new

    def since(self) -> list[str]:
        """The `host:port`s refused since this was last asked."""
        with self.lock:
            new, self.fresh = list(self.fresh), {}
        return new

    def _run(self) -> None:
        while True:
            try:
                client, _ = self.listener.accept()
            except OSError:
                if self.listener.fileno() < 0:
                    return
                time.sleep(0.05)  # too many open files, say
                continue
            self.slots.acquire()
            threading.Thread(target=self._one, args=(client,), daemon=True).start()

    def _one(self, client: socket.socket) -> None:
        try:
            with client:
                client.settimeout(_WAIT)
                self._serve(client)
        except OSError:
            pass
        finally:
            self.slots.release()

    def _serve(self, client: socket.socket) -> None:
        try:
            head, rest = _head(client)
            first, *lines = head.split("\r\n")
            host, port, line = _target(first)
            name = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
            if line and port in (22, 443):
                raise Refused(f"mentat: {host} gets no plain http on port {port}: use https")
            if name not in self.let and not allowed(host, port, self.trusted(), bool(line)):
                self._count(self.refused, name, 1)
                if name in self.refused:
                    self.fresh[name] = None
                raise Refused(f"mentat: {host}{'' if port == 443 else f':{port}'} is not a trusted site" if self.trusted() is not None else f"mentat: {host} is closed, since this chat has read something from outside")
        except Refused as e:
            return _answer(client, "403 Forbidden", str(e))
        try:
            server = _connect(host, port, name in self.let)
            with self.lock:
                if name in self.let:
                    self.held.add(server)
                elif not allowed(host, port, self.trusted(), bool(line)):  # the command ended meanwhile
                    server.close()
                    raise OSError("it is closed again")
        except (OSError, ValueError) as e:  # ValueError: a name or an answer that can't be read
            return _answer(client, "502 Bad Gateway", f"mentat: {host} can't be reached: {e}")
        most = None  # bytes still to come from the client
        with server:
            if line:
                names = [x.partition(":")[0].strip().lower() for x in lines]
                keep = [x for x, n in zip(lines, names) if n not in ("connection", "keep-alive") and not n.startswith("proxy-")]
                sizes = [x.partition(":")[2].strip() for x, n in zip(lines, names) if n == "content-length"]
                if "upgrade" not in names and "transfer-encoding" not in names:  # one request a connection: the next can be for another host
                    if len(sizes) > 1 or any(not re.fullmatch(r"\d{1,15}", x) for x in sizes):
                        return _answer(client, "400 Bad Request", "mentat can't read this request")
                    most = int(sizes[0]) if sizes else 0
                rest = rest if most is None else rest[:most]
                most = None if most is None else most - len(rest)
                rest = "\r\n".join([line, *keep, f"Connection: {'Upgrade' if 'upgrade' in names else 'close'}", "", ""]).encode("latin-1") + rest
            else:
                client.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
            self._pass(client, server, rest, host, most)

    def _pass(self, client: socket.socket, server: socket.socket, rest: bytes, host: str, most: int | None) -> None:
        self._count(self.sent, host, len(rest))
        server.settimeout(_IDLE)
        server.sendall(rest)
        passing(client, server, lambda n: self._count(self.sent, host, n), most)

    def _count(self, which: Counter[str], name: str, n: int) -> None:
        with self.lock:
            which[name if name in which or len(which) < _NAMES else "others"] += n


def passing(client: socket.socket, server: socket.socket, sent=lambda n: None, most: int | None = None) -> None:
    """Everything from one to the other, until the server ends it. `sent` hears how many bytes the client sends, `most` is how many it may."""
    client.settimeout(_IDLE), server.settimeout(_IDLE)
    with selectors.DefaultSelector() as both:
        both.register(client, selectors.EVENT_READ, server), both.register(server, selectors.EVENT_READ, client)
        wait = _IDLE
        while ready := both.select(wait):
            for key, _ in ready:
                data = key.fileobj.recv(65_536)
                if data and key.fileobj is client:
                    if most is not None:
                        data, most = data[:most], max(0, most - len(data))
                    sent(len(data))
                if data:
                    key.data.sendall(data)
                elif key.fileobj is server:
                    return
                elif not most:  # it has said all, or more than it may: the answer can still come
                    both.unregister(client)
                    wait = _LAST
                    if most is None:
                        server.shutdown(socket.SHUT_WR)
                else:
                    return


def _answer(client: socket.socket, status: str, why: str) -> None:
    text = "".join(c if c.isprintable() else " " for c in why)[:300]
    body = (text + "\n").encode()
    client.sendall(f"HTTP/1.1 {status.split(' ')[0]} {text.encode('ascii', 'replace').decode()}\r\nContent-Type: text/plain; charset=utf-8\r\n"
                   f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body)
