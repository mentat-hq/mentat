"""`mentat web`: the chat in a browser page. web.py is the door, this is what stands behind it.

`Host` does for the page what vscode-extension/extension.js does for the panel. It runs `mentat --json`, starts it
again when it stops, and passes messages both ways. From the page only what `_from_page` names gets through, each
rebuilt from the fields it may have: the agent itself trusts what it reads. A yes on a card can be remembered, and
Hands-off takes the folders the page names, as in the panel. Allowed commands and settings can't be changed here yet.
"""

from __future__ import annotations

import contextlib
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import zipfile
from collections.abc import Callable
from pathlib import Path

from . import web

HERE = Path(__file__).resolve().parent
PAGE = HERE / "page"  # host.js and theme.css
PLAIN = {"clear", "compact", "stats", "list_sessions", "here", "retry", "hands_off_menu", "hosts", "undo", "rollback"}
# A click on one of these gets a line in the chat. Others that aren't passed on are the panel's own news to VS Code.
NOT_YET = {"open_file", "open_output", "open_worker", "show_diff", "pick_file", "pick_image", "attach_context",
           "attach_diff", "server_menu", "run_in_terminal", "update", "show_history", "show_rules", "set_allow",
           "starters_menu", "hands_off_add_folder", "host_terminal", "show_chats"}
ENDS = {"done", "cancelled", "error"}
GRACE = 5  # seconds a run may take to stop


class Host:
    """`publish` sends a message to the page. `command` starts the agent."""

    def __init__(self, folders: list[Path], publish: Callable[[dict], None], command: list[str] | None = None):
        self.folders, self.publish = folders, publish
        # -P: a folder named mentat in the project must not be run in place of mentat
        self.command = command or [sys.executable, "-P", "-m", "mentat", "--json", "--saved",
                                   *(a for f in folders for a in ("--dir", str(f)))]
        self.lock = threading.RLock()
        self.proc: subprocess.Popen | None = None
        self._out: queue.SimpleQueue[str | None] = queue.SimpleQueue()  # what the agent still has to read
        self.ready: dict | None = None
        self.up = self.running = self.closed = False
        self.mode: dict | None = None  # as the page picked it, for an agent that starts again
        self.preset, self.draft = "default", ""
        self.queue: dict = {"items": [], "paused": False}
        self._stop: threading.Timer | None = None
        self.ghost = False  # a chat that saves nothing stays one when its agent starts again

    # ---------- the agent ----------

    def start(self) -> None:
        with self.lock:
            if self.closed or self.proc:
                return
            env = dict(os.environ)
            env["PATH"] = os.pathsep.join([str(Path.home() / ".local" / "bin"), env.get("PATH") or "/usr/local/bin:/usr/bin:/bin"])
            self.proc = proc = subprocess.Popen([*self.command, *(["--incognito"] if self.ghost else [])], cwd=self.folders[0], env=env, text=True, encoding="utf-8", errors="replace",
                                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self._out = out = queue.SimpleQueue()
            threading.Thread(target=self._write, args=(proc, out), daemon=True).start()
            said: list[str] = []
            err = threading.Thread(target=self._read_errors, args=(proc, said), daemon=True)
            err.start()
            threading.Thread(target=self._read, args=(proc, out, err, said), daemon=True, name="mentat-host").start()
            if self.mode:
                self.send({**self.mode, "quiet": True})

    def send(self, message: dict) -> None:
        with self.lock:
            self.start()
            self._out.put(json.dumps(message) + "\n")

    @staticmethod
    def _write(proc: subprocess.Popen, out: queue.SimpleQueue[str | None]) -> None:
        """Without the lock: an agent that is busy printing doesn't read, and `_read` needs the lock to take its lines."""
        try:
            while (line := out.get()) is not None and proc.stdin:
                proc.stdin.write(line)
                proc.stdin.flush()
        except OSError:
            pass  # it ended: _read says so

    @staticmethod
    def _read_errors(proc: subprocess.Popen, said: list[str]) -> None:
        for line in proc.stderr or ():
            if line.strip():
                said[:] = [line.strip()[:300]]

    def _read(self, proc: subprocess.Popen, out: queue.SimpleQueue[str | None], err: threading.Thread, said: list[str]) -> None:
        for line in proc.stdout or ():
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except ValueError:
                event = None
            with self.lock:
                if proc is self.proc:
                    self._from_agent(event if isinstance(event, dict) else {"type": "info", "text": line.strip()})
        code = proc.wait()
        out.put(None)
        err.join(2)
        why = f": {said[0]}" if said else ""
        with self.lock:
            if proc is not self.proc:
                return  # we stopped it ourselves
            self.proc, self.up = None, False
            if self.running:
                self.running = False
                self.publish({"type": "cancelled", "gone": True, "text": f"mentat's agent stopped unexpectedly (exit code {code}{why}) in the "
                              "middle of the task. Edits it already made are kept. Restarting it now; say \"continue\" to pick up where it stopped."})
                self.start()
            elif code:
                self.publish({"type": "info", "gone": True, "text": f"agent exited (code {code}){why}"})

    def _kill(self) -> None:
        proc, self.proc = self.proc, None
        self.up = self.running = False
        if proc:
            proc.terminate()
            try:
                proc.wait(3)
            except subprocess.TimeoutExpired:
                proc.kill()

    def close(self) -> None:
        with self.lock:
            self.closed = True
            self._stopped()
            self._kill()

    def _stopped(self) -> None:
        if self._stop:
            self._stop.cancel()
            self._stop = None

    def _too_slow(self) -> None:
        with self.lock:
            if self._stop is None:
                return
            self._stop = None
            self._kill()
            self.publish({"type": "cancelled", "gone": True, "text": "Stopped (the agent didn't respond, so it was restarted)."})
            self.start()

    def _from_agent(self, event: dict) -> None:
        kind = event.get("type")
        if kind == "check_diagnostics":  # at once: the agent waits up to 30 s for an editor's errors, and here is none
            self.send({"type": "diagnostics", "id": event.get("id"), "errors": []})
            return
        if kind in ("open_path", "rules_file", "presets_file"):
            event = {"type": "info", "text": f"The file is at {event.get('path')}"}
        elif kind == "open_preview":
            event = {"type": "info", "text": f"Open {event.get('url')} in your browser."}
        elif kind in ("host_terminal", "sites"):
            return
        if kind in ENDS:
            self.running = False
            self._stopped()
        elif kind == "steered":
            self.running = True  # sent at the very end of a run, it began the next one
            taken = event.get("ids") or []
            self.queue["items"] = [t for t in self.queue["items"] if t.get("id") not in taken]
        elif kind == "ready":
            if self.mode:
                event = {**event, "mode": self.mode["mode"], "plan": self.mode["mode"] == "ask"}
            self.ready, self.up = event, True
        elif kind == "mode" and event.get("mode"):
            if self.mode:  # what the agent took, not what was asked: a refused folder must not come back
                self.mode = {"type": "set_mode", "mode": event["mode"], **({"folders": event.get("folders") or []} if event["mode"] == "hands-off" else
                                                                         {"preset": self.preset} if event["mode"] == "auto" else {})}
            if self.ready:
                self.ready = {**self.ready, "mode": event["mode"], "plan": bool(event.get("plan"))}
        elif kind == "incognito":
            self.ghost = bool(event.get("on"))
            if self.ready:
                self.ready = {**self.ready, "incognito": self.ghost}
        elif kind == "worktree" and event.get("adopted"):
            event = {"type": "worktree", "base": event.get("base")}
        elif kind == "restored" and "run" in event:  # an empty one too: messages can wait without a run
            event = {**event, "queue": self.queue["items"], "paused": self.queue["paused"]}
        elif kind == "edit":
            event = {k: v for k, v in event.items() if k != "old"}
        self.publish(event)

    # ---------- the page ----------

    def on_message(self, message: dict) -> None:
        kind = message.get("type")
        if not isinstance(kind, str):
            return
        with self.lock:
            if kind == "webview_ready":
                if self.up and self.ready:
                    self.publish(self.ready)
                    self.send({"type": "attach"})  # the chat, and its run as it stands
                self.start()
                if self.draft:
                    self.publish({"type": "insert_input", "text": self.draft})
            elif kind == "draft":
                self.draft = _text(message)
            elif kind == "queue":
                items = message.get("items")
                self.queue = {"items": [t for t in items if isinstance(t, dict)] if isinstance(items, list) else [], "paused": bool(message.get("paused"))}
            elif kind == "stop":
                if not self.proc:
                    self.publish({"type": "cancelled", "idle": True})
                    return
                self.send({"type": "cancel"})
                self._stopped()
                self._stop = threading.Timer(GRACE, self._too_slow)
                self._stop.daemon = True
                self._stop.start()
            elif kind == "worker_steer":
                if self.running and _text(message).strip():
                    self.send({"type": "steer", "id": f"w{time.time_ns()}", "text": _text(message).strip(), "via": "worker"})
                    self.publish({"type": "worker_reply", "job": message.get("job"), "text": _text(message).strip()})
            elif kind in NOT_YET or (kind == "settings" and isinstance(message.get("msg"), dict) and message["msg"].get("type") == "set"):
                self.publish({"type": "info", "text": "That isn't in the page yet. Use VS Code or the terminal for it."})
            elif allowed := self._from_page(kind, message):
                if kind == "task":
                    self.draft, self.running = "", True
                self.send(allowed)

    def _from_page(self, kind: str, m: dict) -> dict | None:
        """What the agent gets for a message of the page, or None."""
        if kind in PLAIN:
            return {"type": kind}
        if kind == "task":
            return {"type": "task", "text": _text(m), **_pictures(m), **_mid(m), **_only(m, "re")}
        if kind == "answer":
            return {"type": "answer", "id": m.get("id"), "text": _text(m)}
        if kind == "approval":
            secret, choice, remember = m.get("secret"), m.get("choice"), m.get("remember")
            return {"type": "approval", "id": m.get("id"), "approved": m.get("approved") is True,
                    **({"choice": choice} if isinstance(choice, str) else {}),
                    **({"secret": secret} if isinstance(secret, str) and len(secret) <= 1024 else {}),  # an ssh or sudo password: never kept, never logged
                    **({"remember": remember} if remember in ("chat", "project", "site") else {})}
        if kind == "set_mode":
            mode = str(m.get("mode") or "edit")
            if mode == "hands-off":
                folders = [str(f) for f in m["folders"]] if isinstance(m.get("folders"), list) else []
                if not folders:
                    return {"type": "hands_off_menu"}
                self.mode = {"type": "set_mode", "mode": mode, "folders": folders}
            else:
                self.mode = {"type": "set_mode", "mode": mode, **({"preset": self.preset} if mode == "auto" else {})}
            return self.mode
        if kind == "auto_menu":
            return {"type": "auto_menu", "current": self.preset}
        if kind == "set_auto_preset":
            if m.get("id") == "__edit":
                return {"type": "edit_presets"}
            self.preset = str(m.get("id") or "default")
            self.mode = {"type": "set_mode", "mode": "auto", "preset": self.preset}
            return self.mode
        if kind == "context":
            return _context(m)
        if kind in ("host_rule", "host_disconnect") and re.fullmatch(r"[\w.@:-]{1,128}", str(m.get("alias") or "")):
            rule = {"mode": m.get("mode") if m.get("mode") in ("normal", "read-only", "ask") else "normal"} if kind == "host_rule" else {}
            return {"type": kind, "alias": str(m["alias"]), **rule}
        if kind == "host_stop" and re.fullmatch(r"[0-9a-z]{6,16}", str(m.get("id") or "")):
            return {"type": kind, "id": str(m["id"])}
        if kind == "edit_message" and _text(m).strip():
            index = m.get("index")
            return {"type": kind, "text": _text(m), "code": m.get("code") if m.get("code") in ("ask", "rollback", "keep") else "ask", **_mid(m),
                    **({"index": index} if type(index) is int and index >= 0 else {})}
        if kind == "restore_checkpoint" and re.fullmatch(r"[0-9a-f]{7,64}|start", str(m.get("sha") or "")):
            return {"type": kind, "sha": str(m["sha"])}
        if kind == "load_session" and m.get("id"):
            return {"type": kind, "id": str(m["id"])}
        if kind == "set_incognito":
            return {"type": kind, "on": m.get("on") is True}
        if kind == "steer" and "id" in m:
            return {"type": kind, "id": m["id"], "text": _text(m), **_pictures(m), **_only(m, "re")}
        if kind == "unsteer" and "id" in m:
            return {"type": kind, "id": m["id"]}
        return None


def _text(m: dict) -> str:
    return m["text"] if isinstance(m.get("text"), str) else ""


def _only(m: dict, *names: str) -> dict:
    return {n: m[n] for n in names if n in m}


def _pictures(m: dict) -> dict:
    return {"images": m["images"]} if isinstance(m.get("images"), list) and m["images"] else {}


def _mid(m: dict) -> dict:
    return {"mid": m["mid"]} if isinstance(m.get("mid"), str) and re.fullmatch(r"[a-z0-9]{1,64}", m["mid"], re.IGNORECASE) else {}


def _context(m: dict) -> dict | None:
    op = m.get("op")
    out = {"type": "context", "op": op}
    if op == "get":
        return out
    if op == "note":
        return {**out, "text": _text(m)[:300]}
    if op in ("unpin", "unnote") and type(m.get("index")) is int:
        return {**out, "index": m["index"]}
    if op == "unsave":
        return {**out, "name": str(m.get("name") or "")[:200]}
    if op == "pin" and m.get("path"):  # the agent checks that the path is inside the project
        lines = {k: m[k] for k in ("start", "end") if type(m.get(k)) is int and m[k] > 0}
        return {**out, "path": str(m["path"])[:1000], **lines}
    return None


# ---------- the page's files ----------

def media() -> Callable[[str], bytes]:
    """Reads one of the panel's files: from a checkout, or from the extension that an installed mentat carries."""
    folder, packed = HERE.parents[1] / "vscode-extension" / "media", HERE / "ext" / "mentat-agent.vsix"
    if folder.is_dir() and not packed.is_file():
        return lambda name: (folder / name).read_bytes()

    def read(name: str) -> bytes:
        with zipfile.ZipFile(packed) as z:
            return z.read(f"extension/media/{name}")
    return read


SLOTS = {"paletteCssUri": "palette.css", "railCssUri": "rail.css", "cssUri": "panel.css", "settingsCssUri": "settings.css",
         "workerCssUri": "worker.css", "railJsUri": "rail.js", "mdJsUri": "markdown.js", "viewsJsUri": "views.js"}


def page_and_files() -> tuple[Callable[[str, str], str], dict[str, bytes]]:
    read = media()
    files = {name: read(name) for name in SLOTS.values()} | {n: (PAGE / n).read_bytes() for n in ("host.js", "theme.css")}
    html = read("panel.html").decode()
    html = html.replace("<head>", '<head>\n<title>mentat</title>\n<link rel="stylesheet" href="/media/theme.css">', 1)
    html = re.sub(r"<body[^>]*>", lambda m: m.group(0) + '\n<script nonce="{{nonce}}" src="/media/host.js"></script>', html, count=1)
    fixed = {"railCls": "rail-line", "first": "", **{slot: f"/media/{name}" for slot, name in SLOTS.items()}}

    def page(nonce: str, policy: str) -> str:
        values = {**fixed, "nonce": nonce, "csp": policy}
        return re.sub(r"\{\{(\w+)\}\}", lambda m: values[m.group(1)], html)
    return page, files


# ---------- the command ----------

def open_browser(address: str, wsl: bool) -> bool:
    """In Windows' own browser from WSL. False when there is nothing to open it with."""
    if wsl:  # the address goes in by the back door: every account can read a command line
        cmd, cwd = ["powershell.exe", "-NoProfile", "-Command", "Start-Process ([Console]::In.ReadLine())"], "/mnt/c"
    elif os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        cmd, cwd = ["xdg-open", address], "/"  # the door refuses other accounts here, whatever they know
    else:
        return False
    if not shutil.which(cmd[0]):
        return False
    proc = subprocess.Popen(cmd, cwd=cwd if os.path.isdir(cwd) else "/", stdin=subprocess.PIPE if wsl else subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, start_new_session=True, text=True)
    if proc.stdin:
        with contextlib.suppress(OSError), proc.stdin:
            proc.stdin.write(address + "\n")
    return True


def show(address: str, wsl: bool, browser: bool) -> None:
    if browser and open_browser(address, wsl):
        print("  mentat opens in your browser. If it doesn't, open this address within two minutes:")
    else:
        print("  Open this address in your browser within two minutes. It works once:")
    print(f"  {address}", flush=True)


def run(folders: list[Path], wsl: bool, trusted: Callable[[Path], bool], browser: bool = True) -> int:
    """Until Ctrl+C. `trusted` asks about a folder, before anything in it is read or run."""
    bell = web.Bell(Path.home() / ".local" / "share" / "mentat")
    if not bell.held:
        address, _, where = (bell.ask() or "").partition("\n")
        if not address:
            print("  [fail] another `mentat web` is just starting or stopping. Try again in a moment.")
            return 1
        print(f"  mentat's page already runs, for {where}.")
        show(address, wsl, browser)
        return 0
    door = host = None
    try:
        if not all(trusted(f) for f in folders):
            return 1
        page, files = page_and_files()
        host = Host(folders, lambda m: door.publish(m) if door else None)
        try:
            door = web.Door(page, files, host.on_message, wsl)
        except web.PortsTaken as e:
            print(f"  [fail] {e}. mentat's page needs one of them; the chat in the terminal works without it.")
            return 1
        bell.answer(lambda: f"{door.address()}\n{', '.join(map(str, folders))}")
        show(door.address(), wsl, browser)
        print("  Ctrl+C stops mentat. `mentat web` in another terminal opens the page again.", flush=True)
        done = threading.Event()
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, lambda *_: done.set())
        done.wait()
        return 0
    finally:
        bell.close()
        if door:
            door.close()
        if host:
            host.close()
