"""The network of the sandbox's shared room (sietch.py): none of its own, only a way to the gate (netgate.py) and to this
computer's own servers. A database here answers a command, and a page that a command serves opens in the person's browser."""
from __future__ import annotations

import array
import json
import os
import re
import socket
import subprocess
import sys
import threading
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import getproxies

from . import engine, web
from .netgate import Gate, passing


def _kinds() -> list[int]:
    """The kinds of address this computer has: its kernel can be without IPv6, and then not even a socket for it can be made."""
    found = []
    for kind in (socket.AF_INET, socket.AF_INET6):
        try:
            socket.socket(kind).close()
            found.append(kind)
        except OSError:
            pass
    return found


# Makes sockets in the room's network and hands them over: listening ones for the ports asked, and unconnected ones.
_MAKE = """
import array, json, socket, sys
want, out, got = json.loads(sys.argv[1]), socket.socket(fileno=int(sys.argv[2])), []
for port in want["listen"]:
    for kind, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1"))[:2 if port else 1]:
        try:
            s = socket.socket(kind); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind((host, port)); s.listen(64); got.append((port, s))
        except OSError:
            pass
for kind in want["free"]:
    got.append((-kind, socket.socket(kind)))
for i in range(0, len(got), 100):
    part = got[i:i + 100]
    out.sendmsg([json.dumps([n for n, _ in part]).encode()], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [s.fileno() for _, s in part]))])
"""


# Programs on this computer that connect to anywhere for whoever asks: Tor, SOCKS, Squid, Privoxy, Clash. A command that could use one
# would be past the gate. One on another port isn't known; the person started it.
_FORWARDERS = {1080, 3128, 7890, 7891, 8118, 8119, 9050, 9150}
_HOST_PORTS, _ROOM_PORTS, _CONNECTIONS = 200, 32, 128  # at most, so that nothing in the room uses up mentat's own files


def _own_proxies() -> set[int]:
    found = set()
    for address in getproxies().values():
        try:
            url = urlsplit(address if "://" in address else "//" + address)
            if re.fullmatch(r"localhost|127\.[\d.]+|::1|0\.0\.0\.0", url.hostname or ""):
                found.add(url.port or 80)
        except ValueError:
            pass
    return found


def listening(proc: Path) -> set[int]:
    """The ports with a server that answers on this computer's own address, from a process's view of the network."""
    found = set()
    for name in ("tcp", "tcp6"):
        try:
            lines = (proc / "net" / name).read_text().splitlines()[1:]
        except OSError:
            continue
        for line in lines:
            _, at, _, state = line.split()[:4]
            host, _, port = at.partition(":")
            if state == "0A" and (host == "0100007F" or not host.strip("0") or host in ("00000000000000000000000001000000", "0000000000000000FFFF00000100007F")):
                found.add(int(port, 16))
    return found


class RoomNet:
    """`enter`: the words before a program that put it in the room's network. OSError: it can't be made here."""

    def __init__(self, enter: list[str], pid: int, trusted) -> None:
        self.enter, self.proc, self.lock, self.over = enter, Path(f"/proc/{pid}"), threading.RLock(), threading.Event()
        self.inside: dict[int, list[socket.socket]] = {}   # this computer's servers, as the room sees them
        self.outside: dict[int, list[socket.socket]] = {}  # the room's servers, as this computer sees them
        self.free: dict[int, list[socket.socket]] = {k: [] for k in _kinds()}
        self.slots, self.variables = threading.BoundedSemaphore(_CONNECTIONS), {}
        door = self._make([0], []).get(0)
        if not door:
            raise OSError("the sandbox's network can't be reached")
        self.port, self.gate = door[0].getsockname()[1], Gate(door[0], trusted)
        self.variables = variables(self.port)
        try:
            self.sync()
        except BaseException:
            self.close()
            raise
        threading.Thread(target=self._watch, daemon=True, name="mentat-roomnet").start()

    def _make(self, listen: list[int], free: list[int]) -> dict[int, list[socket.socket]]:
        ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        out: dict[int, list[socket.socket]] = {}
        with ours:
            with theirs:
                subprocess.run([*self.enter, sys.executable, "-ISc", _MAKE, json.dumps({"listen": listen, "free": free}), str(theirs.fileno())],
                               pass_fds=(theirs.fileno(),), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3 if self.variables else 10, check=False)
            while True:
                names, more, *_ = ours.recvmsg(65_536, socket.CMSG_LEN(400), socket.MSG_CMSG_CLOEXEC)
                if not names:
                    return out
                fds = array.array("i")
                for _, _, data in more:
                    fds.frombytes(data[:len(data) - len(data) % fds.itemsize])
                for name, fd in zip(json.loads(names), fds):
                    out.setdefault(name, []).append(socket.socket(fileno=fd))

    def sync(self) -> None:
        """Both sides see each other's servers, and none that has ended. Before each command, and while programs run on."""
        with self.lock:
            here = listening(Path("/proc/self")) - set(self.outside) - _FORWARDERS - _own_proxies() - web.own_ports()  # mentat's own page
            there = listening(self.proc) - set(self.inside) - {self.port} - web.own_ports() - set(engine.PORTS)  # nobody stands in for it or its engine
            for held, still in ((self.inside, here), (self.outside, there)):
                for port in set(held) - still:
                    for s in held.pop(port):
                        _shut(s)
            # Under 1024 only root may listen. A port that both have stays with each its own.
            new = sorted(p for p in here - there - set(self.inside) if p >= 1024 and p != self.port)[:max(0, _HOST_PORTS - len(self.inside))]
            for port, some in (self._make(new, []) if new else {}).items():
                self.inside[port] = some
                for s in some:
                    self._relay(s, lambda port=port: _dial([socket.socket(k) for k in self.free], port))
            for port in sorted(there - listening(Path("/proc/self")) - set(self.outside))[:max(0, _ROOM_PORTS - len(self.outside))]:
                try:
                    s = socket.create_server(("127.0.0.1", port), backlog=64)
                except OSError:
                    continue
                self.outside[port] = [s]
                self._relay(s, lambda port=port: _dial(self._two(), port))

    def _two(self) -> list[socket.socket]:
        """A socket of each kind that stands in the room."""
        with self.lock:
            if not all(self.free.values()):
                for kind, some in self._make([], [k for k in self.free for _ in range(16)]).items():
                    self.free[-kind] += some
            return [some.pop() for some in self.free.values() if some]

    def _relay(self, listener: socket.socket, dial) -> None:
        def one(client: socket.socket) -> None:
            try:
                with client, dial() as server:
                    passing(client, server)
            except (OSError, subprocess.SubprocessError):
                pass
            finally:
                self.slots.release()

        def run() -> None:
            while True:
                try:
                    client, _ = listener.accept()
                except OSError:
                    if listener.fileno() < 0 or self.over.wait(0.05):
                        return
                    continue
                if self.slots.acquire(timeout=5):
                    threading.Thread(target=one, args=(client,), daemon=True).start()
                else:
                    client.close()
        threading.Thread(target=run, daemon=True).start()

    def _watch(self) -> None:
        while not self.over.wait(0.5):
            if not self.proc.exists():
                return self.close()
            try:
                self.sync()
            except (OSError, ValueError, subprocess.SubprocessError):
                pass

    def close(self) -> None:
        self.over.set()
        with self.lock:
            self.gate.close()
            for s in (x for some in (*self.inside.values(), *self.outside.values()) for x in some):
                _shut(s)
            for s in (x for some in self.free.values() for x in some):
                s.close()
            self.inside, self.outside, self.free = {}, {}, {k: [] for k in self.free}


def _shut(s: socket.socket) -> None:
    try:
        s.shutdown(socket.SHUT_RDWR)  # wakes accept()
    except OSError:
        pass
    s.close()


def _dial(sockets: list[socket.socket], port: int) -> socket.socket:
    """Connected to the port on the own address, with the first of these sockets that gets there."""
    left = list(sockets)
    try:
        while left:
            s = left.pop(0)
            s.settimeout(10)
            try:
                s.connect(("127.0.0.1" if s.family == socket.AF_INET else "::1", port))
                return s
            except OSError:
                s.close()
        raise OSError("no server there")
    finally:
        for s in left:
            s.close()


def variables(port: int) -> dict[str, str]:
    """What tells programs about the gate. One that doesn't look at these has no way out."""
    at = f"http://127.0.0.1:{port}"
    return {**{k: at for n in ("http_proxy", "https_proxy") for k in (n, n.upper())}, **{k: f"localhost,.localhost,127.0.0.1,0.0.0.0,::1,[::1],{','.join(_own()[1])}" for k in ("no_proxy", "NO_PROXY")}, "NODE_USE_ENV_PROXY": "1"}


def _own() -> tuple[str, list[str]]:
    """The hosts file as the room needs it, and this computer's own names. Its address in the network, or a name server that
    knows it, isn't there in the room, so the names lead to where this computer's servers are: 127.0.0.1 and ::1."""
    name, names, found = socket.gethostname(), [socket.gethostname()], False
    try:
        lines = Path("/etc/hosts").read_text(encoding="utf-8", errors="surrogateescape").splitlines()
    except OSError:
        return "", names
    for i, line in enumerate(lines):
        if name and name.lower() in line.lower():
            address, *here = line.partition("#")[0].split() or [""]
            if name.lower() in map(str.lower, here):
                lines[i] = " ".join(["::1" if ":" in address else "127.0.0.1", *here])
                names, found = [*names, *here], found or ":" not in address
    return "\n".join([*lines, *([] if found or not name else [f"127.0.0.1 {name}"])]) + "\n", [*dict.fromkeys(names)]


_COPY = ".cache/mentat/hosts"  # in the home folder, where no command can write


def hosts() -> list[str]:
    """bwrap's options for that hosts file."""
    try:
        text, mine = _own()[0].encode("utf-8", "surrogateescape"), Path.home() / _COPY
        if not text:
            return []
        if not mine.exists() or mine.read_bytes() != text:
            mine.parent.mkdir(parents=True, exist_ok=True)
            new = mine.with_name(f"hosts.{os.getpid()}.{threading.get_ident()}")
            try:
                new.write_bytes(text), new.replace(mine)
            finally:
                new.unlink(missing_ok=True)
        return ["--ro-bind-try", str(mine), os.path.realpath("/etc/hosts")]
    except (OSError, RuntimeError, ValueError):
        return []


def java(port: int) -> str:
    """The same for Maven and Gradle, for the shell to put behind what a command's environment has in these variables."""
    own = " ".join([*(f"-D{s}.proxyHost=127.0.0.1 -D{s}.proxyPort={port}" for s in ("http", "https")),
                     "-Daether.connector.http.useSystemProperties=true", "-Daether.transport.apache.useSystemProperties=true"])  # Maven 3 and 4 ask for these. Java itself leaves out localhost; naming it needs a |, which breaks mvn 4
    return "".join(f'export {k}="${{{k}:+${k} }}{own}"; ' for k in ("MAVEN_OPTS", "GRADLE_OPTS"))  # JAVA_TOOL_OPTIONS adds a line to all that Java prints
