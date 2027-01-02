"""llama.cpp, its models and mentat's update in the page: what the menus and Settings start, and the line that says how it goes.

What takes long runs as a program of its own (`mentat use`, `mentat update`), so that Stop can end it."""

from __future__ import annotations

import contextlib
import os
import re
import select
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from . import __version__, engine, llamacpp, llm, release, settings, sources, tui, updates
from .system import Runner
from .webfiles import _which

if TYPE_CHECKING:
    from .webhost import Host

FAILED = {"start": "llama.cpp didn't start", "stop": "llama.cpp didn't stop", "unload": "The GPU isn't free"}
LATER = "closedReleases"  # those whose notice was closed (webstate.py)
SEEN = "seenReleases"  # those whose notice after the update was closed, or whose news were opened
READ = "readReleases"  # those whose news were opened: until then the sign on the page is lit
OPENED = "openedNews"  # new features that were opened from What's new
PATIENCE = 1800  # seconds in which a download or an update has to say something new


def power(host: Host, act: str) -> None:
    """Start or stop llama.cpp, or free the GPU."""
    try:
        if act == "stop" and any(llamacpp.busy(m["name"]) for m in engine.models() if m["loaded"]):
            raise RuntimeError("a model is answering. Stop that run first, also in other windows")
        said = {"start": engine.start, "stop": engine.stop, "unload": engine.unload}[act]()
    except (OSError, RuntimeError, ValueError) as e:
        host.notice("engine", "error", str(e) if str(e).startswith(FAILED[act]) else f"{FAILED[act]}: {e}")
        return
    if act == "unload":
        said = "The GPU is free. The model loads again with your next message." if said.startswith("unloaded") else "The GPU was already free."
    host.notice("engine", "info", said)


class Engine:
    KINDS = frozenset({"engine", "engine_models", "update", "update_back", "update_later", "update_seen", "news", "notice_stop"})

    def __init__(self, host: Host):
        self.host = host
        self.lock = threading.Lock()
        self.work: dict[str, subprocess.Popen | None] = {}  # what runs, by the name of its notice. None: it is just starting
        self.stopped: set[str] = set()  # those that the person stopped
        self.offered: set[str] = set()  # models that were looked after: one failed or stopped download isn't tried again and again
        self.agent: subprocess.Popen | None = None
        self.reading = False  # a feature was opened from What's new: the page's sign is lit as the way back until that is opened again
        self.newest = ""  # the release that the page's notice is about
        self.ahead: dict = {}  # its words, once they were asked for
        self.asks = threading.Lock()  # one question to GitHub at a time: the page has only a few threads for all its messages
        self.changed = False  # another mentat is installed already: it counts once the page starts again

    def hear(self, event: dict) -> bool:
        if self.host.proc is not self.agent:  # each new agent, also one that ends because its model isn't there
            self.agent = self.host.proc
            self.host._jobs.submit(self.look_after)
        if event.get("type") == "stats" and isinstance(event.get("stats"), dict):
            self.host._jobs.submit(self.stats, event)
            return True
        return False

    def handle(self, m: dict) -> None:
        kind, act, name = m["type"], m.get("act"), m.get("name")
        if kind == "engine_models":
            self.models(m)
        elif kind == "update":
            self.start("update", "Updating mentat", ["update"], self.updated, stop=False)
        elif kind == "update_back":
            if found := release.before(__version__):
                self.start("update", f"Going back to mentat {found[0]}", ["update", "--back"], lambda code, said: self.updated(code, said, found[0]), stop=False)
        elif kind == "update_later":
            if self.newest:
                self.host.state.mark(LATER, self.newest, True)
            self.newer()
        elif kind == "update_seen":
            self.host.state.mark(SEEN, __version__, True)
            self.now()
        elif kind == "news":
            self.news(m)
        elif kind == "notice_stop":
            self.stop(m.get("notice"))
        elif act in FAILED:
            power(self.host, act)
        elif act == "get" and name in [n for n, entry in sources.catalog().items() if entry.get("docker")]:
            self.get(name)
        elif act == "remove" and name in [x["name"] for x in engine.models() + engine.unused()]:
            try:
                self.host.notice("engine", "info", engine.remove(name))
            except (OSError, RuntimeError, ValueError) as e:
                self.host.notice("engine", "error", f"{name} is still there: {e}")
            self.models(m)

    def models(self, m: dict) -> None:
        answer = {"type": "engine_models", "id": m.get("id")}
        try:
            self.host.publish({**answer, "models": [{"name": x["name"], "size": _gb(x)} for x in engine.models() + engine.unused()]})
        except (OSError, RuntimeError, ValueError) as e:
            self.host.publish({**answer, "why": f"mentat can't list the models: {e}. It looks for them in {engine.MODELS}"})

    def stats(self, event: dict) -> None:
        loaded = [{"name": x["name"], "size": _gb(x), "until": ""} for x in engine.models() if x["loaded"]]
        self.host.publish({**event, "stats": {**event["stats"], "ext_version": __version__, "vram": _vram(), "loaded": loaded}})

    # ---------- downloads and the update ----------

    def look_after(self) -> None:
        """mentat's default model and engine install without asking. Any other model you chose, or mistyped, waits for a yes.
        Without the internet until one is missing. A server that you started yourself has its own models."""
        if line := settings.left():
            self.host.notice("model left", "warn", line)  # an info line goes by itself, and this is said once
        if os.environ.get("MENTAT_LLAMACPP_API"):
            return
        from .cli import can_wait, ensure_defaults
        said: list[dict] = []
        ensure_defaults(Runner(), check_only=True, emit=said.append)
        got = {"missing": [], "ask": [], **(said[0] if said else {})}
        with self.lock:
            missing, ask = ([x for x in got[k] if x not in self.offered] for k in ("missing", "ask"))
            self.offered.update(missing, ask)
        for name in ask:
            if (sources.catalog().get(name) or {}).get("docker"):  # `get`: what the page can offer to download
                self.host.notice(f"model {name}", "warn", f"{name} is your model but isn't downloaded. To download it, run: mentat use {name}", get=name)
            else:
                self.host.notice(f"model {name}", "warn", f"mentat doesn't know the model {name}. Pick another one in Settings.")
        later, known = can_wait(missing)
        if missing and not later:
            names = ", ".join(missing)
            self.start("models", f"Downloading {names}", ["models", "ensure"], lambda code, said: self.downloaded("models", names, code, said, missing, known))

    def get(self, name: str) -> None:
        at = f"model {name}"
        self.start(at, f"Downloading {name}", ["use", name], lambda code, said: self.downloaded(at, name, code, said))

    def downloaded(self, at: str, name: str, code: int, said: str, again: Sequence[str] = (), known: bool = False) -> None:
        if code:
            with self.lock:  # the next agent tries once more: there may be internet by then
                self.offered.difference_update(again)
            if known:  # said after an earlier try, and mentat works without it
                self.host.notice(at, "info", "", gone=True)
                return
            if again and set(again) <= set(llm.local_models()):  # the model came, but not its vision file, for example
                self.host.notice(at, "warn", _last(said))
                self.host.settings_changed()
                self.host.start()
                return
            self.host.notice(at, "error", f"{name} wasn't downloaded: {_last(said)}")
            return
        self.host.notice(at, "info", f"Downloaded {name}.")
        self.host.settings_changed()
        self.host.start()  # it had ended without a model

    def updated(self, code: int, said: str, back: str = "") -> None:
        if code:
            self.host.notice("update", "error", (f"mentat didn't go back to {back}" if back else "mentat wasn't updated") + f": {_last(said)}")
        elif "already up to date" in said:
            self.changed = self.changed or bool(updates.out())  # a terminal installed the newer one that this page knows of
            self.host.notice("update", "info", "mentat is up to date.")
        else:
            self.changed = True
            self.host.notice("update", "info", f"mentat {back} is back. It counts once this page starts again." if back else
                             "mentat is updated. The new version counts once this page starts again.")
            if kept := next((line for line in said.splitlines() if release.KEPT in line), ""):
                self.host.notice("python", "warn", _last(kept))
            self.host.settings.state()  # its way back is another one now

    def watch(self) -> None:
        """While the page's server runs: is a newer release out?"""
        while not self.host.closed:
            with contextlib.suppress(Exception):  # the next try may work
                self.look()
            time.sleep(600)  # updates.py asks GitHub every 6 hours at most

    def look(self) -> None:
        updates.look()
        self.newer()

    def newer(self) -> None:
        """Offer it, also to a page that opens later, or take the offer back."""
        with self.lock:  # all of it: another thread's older answer must not come after a newer one
            version = "" if self.changed or "update" in self.work else updates.out()
            if version in self.host.state.names(LATER):
                version = ""
            was, self.newest = self.newest, version
            if version:
                self.host.notice("newer", "info", f"mentat {version} is out", out=version)
            elif was:
                self.host.notice("newer", "info", "", gone=True)

    def news(self, m: dict) -> None:
        """What's new, for the page's box. used: a feature that was shown from there. stays: the person went on with it. film: one whose film it shows. out: the newer release that it is about."""
        if topic := m.get("film"):
            self.host.publish({"type": "news", "id": m.get("id"), "film": updates.film(topic)})
            return
        news = updates.news() or {"notes": [], "older": []}
        if used := m.get("used"):
            if used in [n["topic"] for r in (news, *news["older"]) for n in r["notes"]]:
                self.host.state.mark(OPENED, used, True)
                if m.get("stays"):
                    self.reading = True
                    self.now()
            return
        if not m.get("out"):
            self.reading = False
            for what in (SEEN, READ):
                self.host.state.mark(what, __version__, True)
            self.now()
        from . import websettings
        gone = "" if websettings.has_agents() else "other-agents"  # no row to open
        fits = lambda r: {**r, "notes": [{**n, "where": ""} if gone and n.get("where") == gone else n for n in r["notes"]]}  # noqa: E731
        own = {k: v for k, v in news.items() if k != "older"} | {"version": __version__}
        versions = [fits(r) for r in (own, *news["older"])] if "date" in own else []
        answer = {"type": "news", "id": m.get("id"), "opened": self.host.state.names(OPENED)}
        if m.get("out"):
            self.host.publish({**answer, **self.coming(m["out"], versions)})
            return
        self.host.publish({**answer, **own, **fits(updates.since(news) if versions else own), "versions": versions, "page": updates.notes()})

    def coming(self, version: object, versions: list[dict]) -> dict:
        """What's new in the release that the notice offers (`version`), on top of the `versions` that this mentat knows. later: not installed yet."""
        if not isinstance(version, str) or version != self.newest:
            return {"notes": [], "why": "This version isn't offered any more."}
        page = release.notes(version) if updates.notes() else ""
        if (got := self.ahead).get("version") != version:
            if not self.asks.acquire(blocking=False):
                return {"notes": [], "page": page, "why": "mentat is still waiting for GitHub. Try again in a moment."}
            try:
                got = self.ahead = updates.coming(version)
            except RuntimeError as e:
                return {"notes": [], "page": page, "why": str(e)}
            finally:
                self.asks.release()
        later = [{**{k: v for k, v in r.items() if k != "older"}, "later": True} for r in (got, *got["older"])]
        return {**later[0], **updates.since(got, __version__), "versions": [*later, *versions], "page": page}

    def now(self) -> None:
        """After an update, until What's new was opened: which mentat this is. tried: no words (they were closed), only the page's sign is lit."""
        with self.lock:  # as in `newer`
            unread = __version__ not in self.host.state.names(READ)
            if self.reading:
                self.host.notice("now", "info", "", news=True, tried=True)
            elif not unread:
                self.host.notice("now", "info", "", gone=True)
            elif release.before(__version__) and (news := updates.news()) and ((all_new := updates.since(news))["notes"] or all_new["security"]):
                new = sum(n["kind"] == "new" for n in all_new["notes"])
                self.host.notice("now", "info", f"{new} new in mentat {__version__}" if new else f"mentat is now {__version__}", news=True, tried=__version__ in self.host.state.names(SEEN))

    def start(self, at: str, title: str, words: list[str], done, stop: bool = True) -> None:
        with self.lock:
            if at in self.work or self.host.closed:
                return
            # An update takes mentat's program away for a moment, and what runs would miss it
            why = "Wait for the update first." if "update" in self.work else "" if at != "update" else (
                "Wait for the download first." if self.work else "Wait for Try a PR first." if self.host.settings.tries.busy else self.host.busy())
            if why:
                self.host.notice(at, "warn", why)
                return
            self.work[at] = None
            self.stopped.discard(at)
        # Not one of the host's threads: Python waits for those before it ends
        threading.Thread(target=self.run, args=(at, title, words, done, stop), daemon=True, name=f"mentat {at}").start()

    def run(self, at: str, title: str, words: list[str], done, stop: bool) -> None:
        try:
            if at == "update":
                self.newer()
            self.host.notice(at, "info", title, percent=None, stop=stop)
            env = {**os.environ, "PATH": os.pathsep.join([str(Path.home() / ".local" / "bin"), os.environ.get("PATH") or "/usr/local/bin:/usr/bin:/bin"])}
            if at == "update":
                env["MENTAT_MODEL_ENSURE"] = "off"  # the next start gets a new default model, with its own line
            # In the home folder: uv reads the settings of the project it is started in
            proc = subprocess.Popen([sys.executable, "-P", "-m", "mentat", *words], cwd=Path.home(), env=env, start_new_session=True,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            with self.lock:
                self.work[at] = proc
                gone = at in self.stopped  # before there was anything to stop
            if gone:
                _end(proc)
            said = self.follow(at, title, proc, stop)
            code = proc.wait()
            if at in self.stopped:
                self.host.notice(at, "info", f"Stopped: {title[0].lower()}{title[1:]}.")
            else:
                done(code, said)
        except Exception as e:  # noqa: BLE001  (nobody waits for this thread's result: it must be seen)
            self.host.notice(at, "error", f"{title} didn't work: {e}")
        finally:
            with self.lock:
                self.work.pop(at, None)
            if at == "update":
                self.newer()  # it is still out if this didn't work

    def follow(self, at: str, title: str, proc: subprocess.Popen, stop: bool) -> str:
        """Show how far it is, until it ends. Gives back the end of what it said."""
        said, shown, out = "", None, proc.stdout
        assert out
        while True:
            if not select.select([out], [], [], PATIENCE)[0]:
                if not stop:  # half an update would leave no mentat
                    self.host.notice(at, "warn", f"{title} takes very long. It goes on.", stop=False)
                    with self.lock:
                        self.work.pop(at, None)  # it may hang: nothing waits for it any longer
                    continue
                _end(proc)
                return "it got no further for half an hour, so mentat stopped it. Check your internet connection, then try again"
            if not (new := os.read(out.fileno(), 65536)):
                return said
            said = (said + new.decode("utf-8", "replace"))[-4000:]
            percent = re.findall(r"\((\d{1,3})%\)", said)
            if percent and percent[-1] != shown:
                shown = percent[-1]
                self.host.notice(at, "info", title, percent=min(100, int(shown)), stop=stop)

    def stop(self, at) -> None:
        with self.lock:
            if not isinstance(at, str) or at not in self.work or at == "update":  # half an update would leave no mentat
                return
            self.stopped.add(at)
            proc = self.work[at]
        if proc:
            _end(proc)


def _end(proc: subprocess.Popen) -> None:
    """As Ctrl+C does, so that it deletes its half file."""
    for sign in (signal.SIGINT, signal.SIGKILL):
        if proc.poll() is not None:
            return
        try:
            os.killpg(proc.pid, sign)
            proc.wait(5)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            pass


def _last(said: str) -> str:
    """The last line, without colours and mentat's [fail] or [warn] mark."""
    lines = re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]", "", said).replace("\r", "\n").strip().splitlines() or ["it gave no reason. Try again"]
    return re.sub(r"^\s*\[(fail|warn)\]\s*", "", lines[-1])[:600]  # also the folder to copy, at the end of a failed download


def _gb(model: dict) -> str:
    return f"{model['bytes'] / 1e9:.1f} GB"


def _vram() -> dict | None:
    """The graphics card's memory now."""
    smi = _which("nvidia-smi", [Path(f) for f in tui.trusted_folders()]) or "/usr/lib/wsl/lib/nvidia-smi"
    try:
        out = subprocess.run([smi, "--query-gpu=name,memory.used,memory.total,utilization.gpu", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=3, check=False).stdout
        name, used, total, busy = (x.strip() for x in out.splitlines()[0].split(","))
        return {"name": name, "used_mb": int(used), "total_mb": int(total), "util_pct": int(busy) if busy.isdigit() else 0}
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return None
