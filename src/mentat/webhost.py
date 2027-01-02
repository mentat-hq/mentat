"""`mentat web`: the chat in a browser page. web.py is the door, this is what stands behind it.

`Host` does for the page what a window needs from its computer. It runs `mentat --json`, starts it
again when it stops, and passes messages both ways. From the page only what `_from_page` names gets through, each
rebuilt from the fields it may have: the agent itself trusts what it reads. A yes on a card can be remembered, and
Hands-off takes the folders the page names, as in the panel.

What the agent has no part in is in modules of their own (`Host.parts`): each names its messages in KINDS and answers
them in `handle`, on a thread that may wait for git or a program. The host's lock isn't held there.
"""

from __future__ import annotations

import base64
import contextlib
import json
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path

from . import __version__, chartchip, demo, devchannel, engine, ownterminal, release, settings, starter, tui, web, webnotify, webtry
from .system import detect_os
from .terminal import Terminal
from .webdrop import Drops
from .webengine import Engine
from .webfiles import Files
from .webprojects import ASKS, Projects
from .websettings import Settings
from .webstate import State

HERE = Path(__file__).resolve().parent
PAGE = HERE / "page"  # host.js, theme.css, and app.js with its styles (ui/src/app)
PLAIN = {"clear", "compact", "stats", "list_sessions", "here", "retry", "hands_off_menu", "hosts", "undo", "rollback",
         "list_rules", "open_rules", "reset_rules", "edit_presets", "clear_history", "open_worker_log"}
ENDS = {"done", "cancelled", "error"}
GRACE = 5  # seconds a run may take to stop
LONG = 30  # seconds after which the end of a run is worth a notification
WAITS = {"approve_edit", "approve_command", "approve_access", "ask", "ssh_prompt"}  # it can't go on without an answer


class Host:
    """`publish` sends a message to the page. `command` starts the agent."""

    def __init__(self, folders: list[Path], publish: Callable[[dict], None], command: list[str] | None = None, state: State | None = None):
        self.publish, self.state = publish, state or State()
        self._command = command
        self.lock = threading.RLock()
        self.proc: subprocess.Popen | None = None
        self._out: queue.SimpleQueue[str | None] = queue.SimpleQueue()  # what the agent still has to read
        self._stop: threading.Timer | None = None
        self.closed = self.stale = False  # stale: the agent runs with older settings
        self.failed = False  # the agent ended before it was ready
        self.draft = ""  # typed in the page and not sent; it stays there when another project opens
        self._work_in(folders)
        self.engine = Engine(self)
        self.projects = Projects(self)
        self.settings = Settings(self)
        self.drops = Drops(self)
        self.parts = [self.projects, self.settings, self.engine, self.drops, Files(self)]
        self.terminal = Terminal(self)
        self._jobs, self._turn = ThreadPoolExecutor(4, "mentat-page"), ThreadPoolExecutor(1, "mentat-in-turn")
        self.port = 0  # the page's
        self.seen, self.shown = False, lambda: True  # you look at the page, as it said last; a browser still shows it

    def _work_in(self, folders: list[Path]) -> None:
        self.empty = not folders  # no project yet: an empty folder of mentat's own, for Settings and such
        if self.empty:
            folders = [Path.home() / ".local" / "share" / "mentat" / "no-folder"]
            folders[0].mkdir(parents=True, exist_ok=True)
        self.folders = folders
        self.sent: set[str] = set()  # messages that the agent hasn't taken up yet
        self.live = False  # it works on one
        self.ready: dict | None = None
        self.up = self.running = self.ghost = False  # ghost: a chat that saves nothing, also after its agent starts again
        self.began = 0.0
        mode, self.preset = self.state.mode(folders[0])
        self.mode: dict | None = self._mode(mode) if mode != "edit" else None  # for an agent that starts
        self.work: Path | None = None  # the chat's own copy of the project, while it has one
        self.began_at: dict[str, str] = {}  # {project: the commit that copy started from}, "" for the only one
        self.early: dict = {}  # a message that came before the agent was ready
        self.queue: dict = {"items": [], "paused": False}

    def _mode(self, mode: str) -> dict:
        return {"type": "set_mode", "mode": mode, **({"preset": self.preset} if mode == "auto" else {})}

    @property
    def command(self) -> list[str]:
        # -P: a folder named mentat in the project must not be run in place of mentat
        return self._command or [sys.executable, "-P", "-m", "mentat", "--json", "--saved", *(a for f in self.folders for a in ("--dir", str(f)))]

    # ---------- for the parts ----------

    def root(self) -> Path:
        """Where the agent works. With several folders that is mentat's own folder with a link to each."""
        return Path((self.ready or {}).get("root") or self.folders[0])

    def busy(self) -> str:
        return "Stop the run first." if self.running else self.terminal.busy() or self.drops.busy()

    def notice(self, name: str, level: str, text: str, **more) -> None:
        """A line at the edge of the page: level is info, warn or error. The same name again changes it."""
        self.publish({"type": "notice", "notice": name, "level": level, "text": text, **more})

    def _link(self, url: object) -> None:
        try:
            starter.open_link(url)
        except ValueError as e:
            self.notice("link", "warn", f"Your browser didn't open {str(url)[:200]}: {e}")

    def _own_terminal(self) -> None:
        try:
            ownterminal.start(self.folders)
        except ValueError as e:
            self.notice("term", "warn", f"Your terminal didn't open: {e}")

    def open(self, folders: list[Path], then: Callable[[], None] = lambda: None) -> str:
        """Work in these, which the person trusts. `then` runs before the page hears more. Gives back why it can't."""
        with self.lock:
            if why := self.busy():
                return why
            then()
            if self.closed or folders == self.folders and not self.empty:
                return ""
            self._kill()
            if self.ghost:
                self.draft = ""  # the page still has the words; here they could be saved, in an update
            self._work_in(folders)
            self.terminal.leave()  # with the new folders in place: a shell that opened a moment ago ends too
            self.state.opened(folders[0])
            self.publish({"type": "cleared", "first": self.first()})
            self.start()
        return ""

    def first(self) -> str:
        """The message that `mentat demo` left for this folder."""
        return demo.prefill(self.folders[0])

    def settings_changed(self) -> None:
        """The agent reads them when it starts: now if it is idle, else before your next message."""
        with self.lock:
            self.stale = self.proc is not None
            if self.stale and not self.running and not self.ghost:
                self._kill()
                self.start()

    # ---------- the agent ----------

    def start(self) -> None:
        with self.lock:
            if self.closed or self.proc:
                return
            self.publish({"type": "starting", "text": "Restarting with new settings" if self.stale else "Starting mentat"})  # until `ready`
            self.stale = self.failed = False
            env = {**os.environ, "MENTAT_PAGE_PORT": str(self.port)}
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
            if self.failed and message.get("type") == "list_sessions":
                return  # the page asks by itself, and gets the chats when mentat is ready
            self.start()
            self._out.put(json.dumps(message) + "\n")

    def tell(self, message: dict) -> None:
        """For an agent that runs: one that starts later reads the files as they are then."""
        with self.lock:
            if self.up:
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
            was_up, self.proc, self.up = self.up, None, False
            self.sent, self.live = set(), False
            self.failed = bool(code) and not was_up
            if self.running and was_up:
                self.running = False
                self.publish({"type": "cancelled", "gone": True, "text": f"mentat's agent stopped unexpectedly (exit code {code}{why}) in the "
                              "middle of the task. Edits it already made are kept. Restarting it now; say \"continue\" to pick up where it stopped."})
                self.start()
            elif code or self.running:
                text = (said[0] if said else f"it gave no reason (exit code {code})").rstrip(".") + "."
                if back := self.running:  # your message came before it was ready, and a new start would end again
                    self.running = False
                    self._stopped()
                    self._give_back(self.early, gone=True)
                    self.early = {}
                    text += " Your message is in the box."
                if code == engine.NOT_READY:  # beside the line about the download, not in the chat: that one comes with the agent
                    self.publish({"type": "cancelled", "gone": True, "idle": True})
                    self.notice("not-ready", "warn" if back else "info", text)
                else:
                    self.publish({"type": "info", "gone": True, "text": f"mentat {'stopped' if was_up else 'did not start'}: {text} "
                                  + ("Send it to start mentat again." if back else "Your next message starts it again.")})

    def _give_back(self, message: dict, **more) -> None:
        """A message that nothing works on goes from the chat back into the box."""
        self.draft = _text(message)  # for a page that loads again
        self.publish({"type": "cancelled", "back": True, "text": self.draft, **more})

    def _works_at(self, tree) -> None:
        if not isinstance(tree, dict) or not (at := _copy(tree)):
            return
        if isinstance(tree.get("trees"), dict):
            self.began_at = {n: str(t.get("base") or "") for n, t in tree["trees"].items() if isinstance(t, dict)}
        elif at != self.work or not tree.get("adopted"):  # adopted: "base" is where the next worker goes on, not where the copy began
            self.began_at = {"": str(tree.get("began") or tree.get("base") or "")}
        self.work = at

    def _kill(self) -> None:
        proc, self.proc = self.proc, None
        self.up = self.running = self.live = False
        self.sent = set()
        self._stopped()
        if proc:
            proc.terminate()
            try:
                proc.wait(3)
            except subprocess.TimeoutExpired:
                proc.kill()

    def close(self) -> None:
        with self.lock:
            self.closed = True
            self._kill()
        self.terminal.end(wait=5)
        self.drops.stop()
        self.settings.tries.close()
        self._turn.shutdown(wait=False, cancel_futures=True)
        self._jobs.shutdown(wait=False, cancel_futures=True)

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
        for part in self.parts:
            if (hear := getattr(part, "hear", None)) and hear(event):
                return
        if event.get("messages"):  # a chat opened again. What the model was told of an undo isn't mentat's answer
            event = {**event, "messages": [m for m in event["messages"] if not m.get("undone")]}
        more = self.sent or not self.queue["paused"] and self.queue["items"]  # another message follows: nothing is over
        news = "mentat is waiting for your answer." if kind in WAITS else ""
        if self.running and not (kind == "cancelled" and event.get("by") != "mentat") and time.monotonic() - self.began >= LONG:
            news = news or {"done": "mentat has finished.", "error": "mentat stopped with an error.", "cancelled": "mentat stopped."}.get("" if more and kind == "done" else kind, "")
        if kind == "taken":
            self.sent.discard(event.get("mid"))
            self.live = self.live or bool(event.get("run"))
            self.running = self.live or bool(self.sent)
            return
        if kind in ENDS:
            if kind == "cancelled":
                self.sent.clear()
            self.live, self.running = False, bool(self.sent)  # the next message is on its way to the agent
            self._stopped()
        elif kind == "steered":
            self.live = self.running = True  # sent at the very end of a run, it began the next one
            taken = event.get("ids") or []
            self.queue["items"] = [t for t in self.queue["items"] if t.get("id") not in taken]
        elif kind == "run_start":  # a second message began it while the first one got its answer
            self.live = self.running = True
        elif kind == "ready":
            if self.mode:
                event = {**event, "mode": self.mode["mode"], "plan": self.mode["mode"] == "ask"}
            self.ready, self.up = event, True
            self.notice("not-ready", "info", "", gone=True)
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
        elif kind == "worktree":
            self._works_at(event)
            if event.get("adopted"):  # the page drew it when it was made
                event = {"type": "worktree", "base": event.get("base")}
        elif kind == "cleared":
            event = {**event, "first": self.first()}
            if not event.get("idle"):
                self.work, self.began_at = None, {}
        elif kind == "restored":
            self._works_at((event.get("chat") or {}).get("worktree"))
            if "run" in event or self.queue["items"]:  # an empty one too: messages can wait without a run, also after an update
                event = {**event, "queue": self.queue["items"], "paused": self.queue["paused"]}
        elif kind == "edit":
            event = {k: v for k, v in event.items() if k != "old"}
        self.publish(event)
        if news and not (self.seen and self.shown()) and settings.load()["notify"] and not self.closed:
            name = "" if self.empty else self.folders[0].name
            self._jobs.submit(webnotify.send, " · ".join(filter(None, ("mentat", name))), news, detect_os() == "wsl")

    # ---------- the page ----------

    def on_message(self, message: dict) -> None:
        kind = message.get("type")
        if not isinstance(kind, str):
            return
        if kind == "context" and message.get("op") == "open":
            kind = "context_open"  # shows a file: the agent has no part in it
        if part := next((p for p in self.parts if kind in p.KINDS), None):
            saves = getattr(part, "saves", None)
            (self._turn if saves and saves(message) else self._jobs).submit(self._answer, part, message)
            return
        if kind in self.terminal.KINDS:
            self.terminal.take(message)
            return
        with self.lock:
            if kind == "webview_ready":
                release.good(__version__)
                self._turn.submit(self.drops.stop)  # of the page before
                if self.terminal.shell:
                    self.terminal.show()
                if self.up and self.ready:
                    self.publish(self.ready)
                    self.send({"type": "attach"})  # the chat, and its run as it stands
                self.start()
                self._jobs.submit(self.engine.newer)
                self._jobs.submit(self.engine.now)
                if self.projects.wanted:  # by a terminal: in a page that just loaded nothing is typed
                    self.draft = ""
                    self.on_message({"type": "project_leave", "say": "yes"})
                if not self.terminal.shell:
                    self.publish({"type": "term", "on": False, "why": ""})  # a page that was cut off may still show one
                if self.draft:
                    self.publish({"type": "insert_input", "text": self.draft})
            elif kind == "seen":
                self.seen = message.get("on") is True
            elif kind == "open_link":
                self._jobs.submit(self._link, message.get("url"))
            elif kind == "term_own" and not self.empty:
                self._jobs.submit(self._own_terminal)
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
            elif kind == "task" and not _text(message).strip() and not _pictures(message):
                pass  # the agent wouldn't answer
            elif kind == "task" and (self.empty or not self.running and "update" in self.engine.work):  # it waits in the box
                self._give_back(message)
                if self.empty:
                    self.publish({"type": "project_needed"})
                else:
                    self.notice("busy", "warn", "Wait for the update first. Your message is in the box.")
            elif allowed := self._from_page(kind, message):
                if kind == "task":
                    if self.stale and not self.running and not self.ghost:
                        self._kill()
                    if not self.running:
                        self.began = time.monotonic()
                    self.draft, self.running = "", True
                    if not self.up:
                        self.early = message
                    if isinstance(mid := allowed.get("mid"), str):
                        self.sent.add(mid)
                self.send(allowed)

    def _answer(self, part, message: dict) -> None:
        try:
            part.handle(message)
        except Exception as e:  # noqa: BLE001  (nobody waits for this thread's result: it must be seen)
            why = f"That didn't work: {str(e).rstrip('.') or type(e).__name__}. Try again. If it stays, report it: {release.ISSUES}"
            self.notice(message["type"], "error", why)
            if isinstance(message.get("id"), str):  # the page waits for an answer with this id
                self.publish({"type": "failed", "id": message["id"], "why": why})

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
                self.mode = self._mode(mode)
                self.state.project(self.folders[0], mode=mode)
            return self.mode
        if kind in ("run_changes", "run_undo") and _mid(m):
            chosen = [p for p in m["paths"] if isinstance(p, str)] if isinstance(m.get("paths"), list) else []
            return {"type": kind, **_mid(m), **({"paths": chosen, "forward": m.get("forward") is True} if kind == "run_undo" else {"brief": m.get("brief") is True})}
        if kind == "chart_open" and all(isinstance(m.get(k), str) and m[k] for k in ("id", "path")) and isinstance(m.get("what"), dict):
            return {"type": kind, **_only(m, "id", "path", "what", "was", "step", "made")}
        if kind in ("chart_file", "chart_build", "chart_filter") and all(isinstance(m.get(k), str) and m[k] for k in ("id", "path")):
            return {"type": kind, **_only(m, "id", "path"), **(_only(m, "at", "kind", "per", "by", "sort", "where", "course") if kind == "chart_build" else _only(m, "where", "cards", "take") if kind == "chart_filter" else {})}
        if kind in ("table_open", "table_rows", "table_bars") and all(isinstance(m.get(k), str) and m[k] for k in ("id", "path")):
            return {"type": kind, **_only(m, "id", "path", "was", *(("from", "to", "columns") if kind == "table_rows" else ("columns",) if kind == "table_bars" else ()))}
        if kind in ("analysis_open", "analysis_run", "analysis_stop") and all(isinstance(m.get(k), str) and m[k] for k in ("id", "path")):
            return {"type": kind, **_only(m, "id", "path", *(("given", "charts", "asked") if kind == "analysis_run" else ()))}
        if kind == "chart_made":
            return chartchip.asked(m)
        if kind == "auto_menu":
            return {"type": "auto_menu", "current": self.preset}
        if kind == "set_auto_preset":
            if m.get("id") == "__edit":
                return {"type": "edit_presets"}
            self.preset = str(m.get("id") or "default")
            self.mode = self._mode("auto")
            self.state.project(self.folders[0], mode="auto", preset=self.preset)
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
        if kind == "revoke_rule":
            return {"type": kind, **_only(m, "scope", "kind", "rule", "host")}
        if kind == "set_profile" and m.get("profile") in ("coder", "ux", "stats", "sysops"):
            return {"type": kind, "profile": m["profile"]}
        if kind == "trust_env":
            return {"type": kind, "on": m.get("on") is True}
        if kind == "add_read_folder" and m.get("path"):
            return {"type": kind, "path": str(m["path"])}
        if kind == "hands_off_add" and isinstance(m.get("folders"), list):
            return {"type": kind, "folders": [str(f) for f in m["folders"]]}
        if kind == "delete_sessions" and isinstance(m.get("ids"), list):
            return {"type": kind, "ids": [str(i) for i in m["ids"]]}
        return None


def _copy(tree) -> Path | None:
    return Path(str(tree["path"]), str(tree.get("prefix") or "")) if isinstance(tree, dict) and tree.get("path") else None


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

SLOTS = {"paletteCssUri": "palette.css", "railCssUri": "rail.css", "cssUri": "panel.css", "settingsCssUri": "settings.css",
         "workerCssUri": "worker.css", "railJsUri": "rail.js", "mdJsUri": "markdown.js", "viewsJsUri": "views.js"}


# Esc while a page loads is the browser's Stop: it cuts every connection and can leave a page without its scripts. No script can
# prevent that, so the page loads itself again, at most 5 times in 10 seconds. First in the page: host.js may be what's missing.
RELOAD = """<script nonce="{{nonce}}">{
let asked = 0;
window.mentatReload = () => {
  const now = Date.now(), at = JSON.parse(sessionStorage.getItem("mentat-reloads") || "[]").filter((t) => now - t < 10000);
  if (now - asked < 3000) return true;  // under way, unless another Esc stopped that too
  if (at.length > 4) return false;
  asked = now;
  sessionStorage.setItem("mentat-reloads", JSON.stringify([...at, now]));
  location.reload();
  return true;
};
const whole = setInterval(() => {  // Stop drops the load event as well
  if (window.acquireVsCodeApi) clearInterval(whole);
  else if (document.readyState === "complete") window.mentatReload();
}, 100);
}</script>"""


# The app's icon in the light theme's colors, for a browser that is light. App menus always show the dark one
LIGHT_ICON = "<style>@media (prefers-color-scheme: light) { rect { fill: #ebe5da; stroke: #cfc6b5 } g { stroke: #b0500c } }</style>"


def tab_icon() -> str:
    """The icon of the browser's tab, inside the page: its policy lets no picture load from an address."""
    icon = (PAGE / "icons" / "mentat.svg").read_text(encoding="utf-8").replace("</svg>", LIGHT_ICON + "</svg>")
    return f'<link rel="icon" type="image/svg+xml" href="data:image/svg+xml;base64,{base64.b64encode(icon.encode()).decode()}">'


def page_and_files(first: Callable[[], str] = str) -> tuple[Callable[[str, str], str], dict[str, bytes]]:
    media = PAGE / "media"
    files = {name: (media / name).read_bytes() for name in SLOTS.values()} | {f.name: f.read_bytes() for f in PAGE.iterdir() if f.suffix in (".js", ".css")}
    styles = "".join(f'<link rel="stylesheet" href="/media/{n}">\n' for n in sorted(files) if n.endswith(".css") and n not in SLOTS.values() and n != "theme.css")
    html = (media / "panel.html").read_text(encoding="utf-8")
    html = html.replace("<head>", f'<head>\n{RELOAD}\n<title>mentat</title>\n{tab_icon()}\n<link rel="stylesheet" href="/media/theme.css">', 1)
    html = html.replace("</head>", styles + "</head>", 1)  # after the panel's own
    html = re.sub(r"<body[^>]*>", lambda m: m.group(0)[:-1] + ' data-theme="{{theme}}"' + (' data-links="windows">' if detect_os() == "wsl" else ">") + "".join(f'\n<script nonce="{{{{nonce}}}}" src="/media/{n}"></script>' for n in ("host.js", "app.js")), html, count=1)
    fixed = {**{slot: f"/media/{name}" for slot, name in SLOTS.items()}}

    def page(nonce: str, policy: str) -> str:
        now = settings.load()
        values = {**fixed, "nonce": nonce, "csp": policy, "first": escape(first(), quote=False), "railCls": f"rail-{now['railStyle']}", "theme": now["theme"]}
        return re.sub(r"\{\{(\w+)\}\}", lambda m: values[m.group(1)], html)
    return page, files


# ---------- the command ----------

def show(address: str, wsl: bool, browser: bool) -> None:
    if browser and starter.open_window(address, wsl):
        print("  mentat opens in a window. If it doesn't, open this address within two minutes:")
    else:
        print("  Open this address in your browser within two minutes. It works once:")
    print(f"  {address}", flush=True)


def last_project() -> list[Path]:
    """The project you had open last, if it is still there and trusted. Else none: the page asks."""
    rows = State().projects().items()
    return next(([Path(f)] for f, r in rows if Path(f) != webtry.folder() and not r.get("gone") and Path(f).is_dir() and tui.is_trusted(Path(f))), [])


def run(folders: list[Path], wsl: bool, browser: bool = True, quiet: bool = False) -> int:
    """Until Ctrl+C or a signal. The person trusts `folders`; none: the page asks for a project. quiet: started without a
    person (starter.py), so no address is made or printed until somebody rings the bell."""
    left = web.left_over()
    bell = web.Bell(devchannel.my_dir() if (tried := devchannel.is_me()) else Path.home() / ".local" / "share" / "mentat", *([left["lock"]] if left else []))
    if not bell.held:
        address, where, waits = web.told(bell.ask(folders))
        if not address:
            print("  [fail] another `mentat web` is just starting or stopping. Try again in a moment.")
            return 1
        if waits:
            print(f"  {waits}")
        if not quiet and waits != ASKS:  # a new window would end the page with the question
            print(f"  mentat's page already runs, for {where}." if where else "  mentat's page already runs.")
            show(address, wsl, browser)
        return 0
    door = host = None
    again, done, stopped, file = threading.Event(), threading.Event(), [], None  # again: mentat was updated
    try:
        host = Host(folders, lambda m: door.publish(m) if door else None)
        page, files = page_and_files(host.first)
        try:
            port = settings.load()["webPort"]
            ports = (0,) if tried else tuple(dict.fromkeys((*([port] if port else []), *web.PORTS)))  # a tried one never takes yours
            door = web.Door(page, files, host.on_message, wsl, ports, left)
        except web.PortsTaken as e:
            print(f"  [fail] {e}. Give mentat's page another port with: mentat config webPort 7000. The chat in the terminal works without it.")
            return 1
        door.on_piece = host.drops.piece
        host.port, host.shown = door.server_port, lambda: door._tab is not None
        if folders and not tried:  # your own mentat would open a tried one's demo project at its next start
            host.state.opened(folders[0])

        if left:
            host.draft, host.queue = str(left.get("draft") or ""), {**host.queue, **(left.get("queue") or {})}

        def goes_on() -> None:
            again.set()
            done.set()

        def address(wanted: list[str]) -> str:
            if folders := [Path(f) for f in wanted if isinstance(f, str) and Path(f).is_dir() and tui.is_trusted(Path(f))]:
                waits = host.projects.want(folders)
            else:
                waits = ""
            return f"{door.address()}\n{'' if host.empty else ', '.join(map(str, host.folders))}\n{waits}"
        bell.answer(address, goes_on if quiet else None, host.busy)
        if not quiet:
            show(door.address(), wsl, browser)
            print("  Ctrl+C stops mentat. `mentat web` in another terminal opens the page again.", flush=True)
        elif not tried and starter.reopens() and not left:  # asked in any case: that word is for one start
            threading.Thread(target=starter.open_window, args=(door.address(), wsl), daemon=True, name="mentat window").start()
        threading.Thread(target=host.engine.watch, daemon=True, name="mentat updates").start()
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, lambda *_: (stopped.append(1), done.set()))
        while not done.wait(1):
            pass  # a signal can reach another thread, and Python handles it only once this one wakes
        if again.is_set() and not stopped:
            file = door.hand(bell._lock.fileno(), **({} if host.ghost else {"draft": host.draft, "queue": host.queue}))
    finally:
        with contextlib.ExitStack() as ends:  # the last one first, and each of them, also when another fails
            if host:
                ends.callback(host.close)
            if door and file is None:
                ends.callback(door.close)
            ends.callback(bell.close, file is not None)
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP) if file else ():
        signal.signal(sig, signal.SIG_DFL)  # from here on it ends this process at once
    if file is None or stopped:  # stopped meanwhile
        return 0
    starter.become(file)
    return 1  # it didn't start: systemd tries again
