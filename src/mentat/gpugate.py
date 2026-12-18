#!/usr/bin/env python3
"""A gate in front of Ollama so every caller takes its turn on the GPU.

It listens where clients expect Ollama (for example 127.0.0.1:11434, with Ollama itself moved to another
port) and passes every connection through untouched. Calls that run the model (generate, chat, embed and
their OpenAI-style twins) first wait for ~/.cache/mentat/gpu.lock, first come first served among the
gate's callers, and hold it until the answer has been sent. A caller that already runs under the lock
(a job started with gpu-run.sh or `flock gpu.lock`, and anything it starts) goes straight through, so a
benchmark that drives mentat never waits for itself. Everything else (/api/ps, /api/tags, ...) is never held.

Who waits and who runs is written to ~/.cache/mentat/gpu-gate.json, which `mentat gpu`, the panel's GPU
popover and the live page read. Local only: it listens and connects on loopback addresses only.
Standard library only, so it also runs as a plain file.

    python3 gpugate.py --listen 127.0.0.1:11435 --upstream 127.0.0.1:11434
"""
import argparse
import fcntl
import importlib.util
import json
import os
import select
import signal
import socket
import sys
import threading
import time
from pathlib import Path

LOCK = os.environ.get("MENTAT_GPU_LOCK") or os.path.expanduser("~/.cache/mentat/gpu.lock")
STATE = os.environ.get("MENTAT_GPU_GATE_STATE") or os.path.expanduser("~/.cache/mentat/gpu-gate.json")
GATED = ("/api/generate", "/api/chat", "/api/embed", "/api/embeddings",
         "/v1/chat/completions", "/v1/completions", "/v1/embeddings", "/v1/responses")
LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def _load_queue():
    """gpuqueue for readable names: the package module, or gpu_queue.py beside an installed copy."""
    try:
        from . import gpuqueue  # type: ignore
        return gpuqueue
    except ImportError:
        here = Path(__file__).resolve().parent
        for name in ("gpuqueue.py", "gpu_queue.py"):
            if (here / name).exists():
                spec = importlib.util.spec_from_file_location("gpuqueue", here / name)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return mod
    return None


gq = _load_queue()


def _hostport(text, default_host="127.0.0.1"):
    host, _, port = text.rpartition(":")
    host = (host or default_host).strip("[]")
    if host not in LOOPBACK:
        raise SystemExit(f"gpugate: {host} is not a loopback address; mentat stays local-only")
    return host, int(port)


# ---- who is calling ---------------------------------------------------------------------------------

def _socket_inode(client_port, server_port):
    """Inode of the client's end of a loopback TCP connection, from /proc/net/tcp{,6}."""
    for table in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            with open(table) as f:
                next(f)
                for line in f:
                    parts = line.split()
                    local, remote, inode = parts[1], parts[2], parts[9]
                    if int(local.rsplit(":", 1)[1], 16) == client_port and int(remote.rsplit(":", 1)[1], 16) == server_port:
                        return inode
        except OSError:
            continue
    return None


def client_pid(client_port, server_port):
    """The process that opened this connection, or None (another user's process, or it already left)."""
    inode = _socket_inode(client_port, server_port)
    if not inode:
        return None
    target = f"socket:[{inode}]"
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            for fd in os.listdir(f"/proc/{d}/fd"):
                if os.readlink(f"/proc/{d}/fd/{fd}") == target:
                    return int(d)
        except OSError:
            continue
    return None


def _ppid(pid):
    try:
        with open(f"/proc/{pid}/stat") as f:
            stat = f.read()
        return int(stat[stat.rindex(")") + 2:].split()[1])
    except (OSError, ValueError, IndexError):
        return 0


def _holders():
    """pids holding gpu.lock, except this gate (its own turns are not someone else's job)."""
    try:
        ino = os.stat(LOCK).st_ino
    except OSError:
        return set()
    held = set()
    with open("/proc/locks") as f:
        for line in f:
            parts = line.split()
            if len(parts) > 5 and parts[1] == "FLOCK" and parts[5].endswith(f":{ino}"):
                held.add(int(parts[4]))
    held.discard(os.getpid())
    return held


def under_lock(pid):
    """True if pid is a lock holder or runs under one (a child of `flock gpu.lock CMD`)."""
    held = _holders()
    seen = 0
    while pid and pid > 1 and seen < 64:
        if pid in held:
            return True
        pid, seen = _ppid(pid), seen + 1
    return False


def describe(pid):
    if not pid:
        return {"name": "unknown caller", "where": ""}
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            cmd = " ".join(a.decode(errors="replace") for a in f.read().split(b"\0") if a)
        cwd = os.readlink(f"/proc/{pid}/cwd")
    except OSError:
        return {"name": f"pid {pid}", "where": ""}
    if gq:
        return {"name": gq._label(cmd), "where": gq._where(cwd)}
    return {"name": os.path.basename(cmd.split()[0]) if cmd else f"pid {pid}", "where": os.path.basename(cwd)}


# ---- the queue --------------------------------------------------------------------------------------

class Gate:
    def __init__(self):
        self.cv = threading.Condition()
        self.tickets = []          # FIFO of waiting entries
        self.running = None        # entry holding the GPU through this gate
        self.lock_fd = None
        self.write()

    def write(self):
        state = {"pid": os.getpid(), "time": time.time(), "running": self.running, "waiting": list(self.tickets)}
        tmp = STATE + ".tmp"
        try:
            with open(tmp, "w") as f:
                json.dump(state, f)
            os.replace(tmp, STATE)
        except OSError:
            pass

    def acquire(self, entry, gone):
        """Wait for our turn; False if the caller hung up while waiting (its place is given up)."""
        with self.cv:
            self.tickets.append(entry)
            self.write()
            while self.running is not None or self.tickets[0] is not entry:
                self.cv.wait(1.0)
                if gone():
                    self._drop(entry)
                    return False
            # First in line: take the system-wide lock (jobs started with flock compete here too).
            fd = os.open(LOCK, os.O_RDWR | os.O_CREAT, 0o664)
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    self.cv.wait(1.0)
                    if gone():
                        os.close(fd)
                        self._drop(entry)
                        return False
            self.tickets.pop(0)
            self.lock_fd = fd
            entry["since"] = time.time()
            self.running = entry
            self.write()
            return True

    def _drop(self, entry):
        self.tickets.remove(entry)
        self.write()
        self.cv.notify_all()

    def release(self, entry):
        with self.cv:
            if self.running is entry:
                fcntl.flock(self.lock_fd, fcntl.LOCK_UN)
                os.close(self.lock_fd)
                self.lock_fd, self.running = None, None
            elif entry in self.tickets:
                self.tickets.remove(entry)
            self.write()
            self.cv.notify_all()


def _read_head(sock):
    data = b""
    while b"\r\n\r\n" not in data and len(data) < 65536:
        chunk = sock.recv(65536)
        if not chunk:
            break
        data += chunk
    return data


def _hung_up(conn):
    """True once the caller closed its end (a client that timed out while queued)."""
    try:
        ready, _, _ = select.select([conn], [], [], 0)
        return bool(ready) and conn.recv(1, socket.MSG_PEEK) == b""
    except OSError:
        return True


def _close_after(head):
    """Ask for Connection: close, so one connection carries one gated request."""
    top, _, rest = head.partition(b"\r\n\r\n")
    lines = [ln for ln in top.split(b"\r\n") if not ln.lower().startswith(b"connection:")]
    return b"\r\n".join(lines + [b"Connection: close"]) + b"\r\n\r\n" + rest


def _pipe(a, b):
    socks = [a, b]
    while True:
        ready, _, _ = select.select(socks, [], [], 3600)
        if not ready:
            return
        for s in ready:
            data = s.recv(65536)
            if not data:
                return
            (b if s is a else a).sendall(data)


def handle(gate, conn, upstream, server_port):
    entry = None
    try:
        head = _read_head(conn)
        if not head:
            return
        first = head.split(b"\r\n", 1)[0].decode(errors="replace").split()
        method, path = (first + ["", ""])[:2]
        if path == "/gate-health":  # answered here, without Ollama: the watchdog's proof the gate serves
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok")
            return
        gated = method == "POST" and path.split("?")[0].rstrip("/") in GATED
        if gated:
            pid = client_pid(conn.getpeername()[1], server_port)
            if not under_lock(pid):
                entry = {**describe(pid), "pid": pid, "path": path, "queued": time.time()}
                if not gate.acquire(entry, lambda: _hung_up(conn)):
                    entry = None
                    return
        head = _close_after(head)  # every request on its own connection, so none slips past ungated
        up = socket.create_connection(upstream, timeout=10)
        up.settimeout(None)
        try:
            up.sendall(head)
            _pipe(conn, up)
        finally:
            up.close()
    except OSError:
        pass
    finally:
        if entry is not None:
            gate.release(entry)
        try:
            conn.close()
        except OSError:
            pass


def _notify(msg):
    """sd_notify without libsystemd: a datagram to $NOTIFY_SOCKET (set by systemd for Type=notify)."""
    addr = os.environ.get("NOTIFY_SOCKET")
    if not addr:
        return
    if addr.startswith("@"):
        addr = "\0" + addr[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.sendto(msg.encode(), addr)
    except OSError:
        pass


def _watchdog(listen):
    """Tell systemd we are alive only while a real request to /gate-health gets answered."""
    usec = int(os.environ.get("WATCHDOG_USEC") or 0)
    if not usec:
        return
    every = max(1.0, usec / 1e6 / 3)
    while True:
        try:
            with socket.create_connection(listen, timeout=5) as c:
                c.sendall(b"GET /gate-health HTTP/1.1\r\nHost: gate\r\n\r\n")
                if c.recv(64).startswith(b"HTTP/1.1 200"):
                    _notify("WATCHDOG=1")
        except OSError:
            pass
        time.sleep(every)


def serve(listen, upstream):
    family = socket.AF_INET6 if ":" in listen[0] else socket.AF_INET
    srv = socket.socket(family, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(listen)
    srv.listen(128)
    gate = Gate()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    print(f"gpugate: {listen[0]}:{listen[1]} -> {upstream[0]}:{upstream[1]}, lock {LOCK}", flush=True)
    _notify("READY=1")
    threading.Thread(target=_watchdog, args=(listen,), daemon=True).start()
    try:
        while True:
            conn, _ = srv.accept()
            threading.Thread(target=handle, args=(gate, conn, upstream, listen[1]), daemon=True).start()
    finally:
        try:
            os.remove(STATE)
        except OSError:
            pass


def main(argv=None):
    p = argparse.ArgumentParser(description="Queue Ollama calls behind the GPU lock")
    p.add_argument("--listen", default="127.0.0.1:11434")
    p.add_argument("--upstream", default="127.0.0.1:11433")
    a = p.parse_args(argv)
    serve(_hostport(a.listen), _hostport(a.upstream))
    return 0


if __name__ == "__main__":
    sys.exit(main())
