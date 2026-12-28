"""Try a PR in Settings: the list of mentat's own green pull requests, and one of them in a window of its own.

The same as `mentat try` in a terminal (devchannel.py), which also decides what may be tried. Your own mentat stays as it
is. The tried one runs until it is stopped here, another one is tried, or this page's server ends. It opens on a demo
project of its own: two mentats on one project would write over each other's chat.
"""

from __future__ import annotations

import contextlib
import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

from . import demo, devchannel, tui, web
from .webengine import _end, _last

if TYPE_CHECKING:
    from .webhost import Host

UP = 20  # seconds in which its page should be there
LIST, INSTALL = 60, 900  # seconds that GitHub's list and an install may take


class Tries:
    def __init__(self, host: Host, tell):
        self.host, self.tell = host, tell
        self.lock, self.saying = threading.Lock(), threading.Lock()
        self.closed = self.listing = self.stopped = self.looked = False
        self.busy = ""  # what is being installed or opened: "main" or a number
        self.jobs: dict[str, subprocess.Popen] = {}  # "list" and "try": the programs that this waits for
        self.proc: subprocess.Popen | None = None  # the tried one's page
        self.which: dict = {}  # what it is
        self.known: dict = {}  # the last list

    def handle(self, m: dict) -> None:
        kind, ref = m.get("type"), m.get("ref")
        if kind == "pr_stop":
            self.stop()
        elif kind == "pr_list":
            self._thread(self.list)
        elif isinstance(ref, str) and (ref == "main" or ref in {str(p["number"]) for p in self.known.get("prs", [])}):
            self._thread(self.go, ref)
        else:
            self.say({"type": "pr_done", "ref": str(ref)[:20], "error": "Refresh the list"})

    @staticmethod
    def _thread(work, *args) -> None:
        """Not one of the host's threads: they are few, and Python waits for those before it ends."""
        threading.Thread(target=work, args=args, daemon=True, name="mentat try").start()

    def say(self, answer: dict, listed: dict | None = None, ended: bool = False) -> None:
        """Every answer says what runs and what is being installed, and they arrive in the order in which it was so."""
        with self.saying:
            if ended:
                self.busy = ""
            self.tell({**answer, "current": self.current(listed), "busy": self.busy})

    def current(self, listed: dict | None = None) -> dict:
        """The one whose window is open. `listed`: what the list says of it, such as its newest commit."""
        with self.lock:
            here = self.which if self.proc and self.proc.poll() is None else {}
        return {**(listed or {}), **here} if here and (listed or here).get("sha") == here.get("sha") else here

    def _why_not(self) -> str:
        """An update takes mentat's program away for a moment."""
        return "Wait for the update first" if "update" in self.host.engine.work else ""

    def list(self) -> None:
        with self.lock:
            if self.listing or self.closed:
                return
            self.listing = True
        try:
            self._leftover()
            got = {"error": why} if (why := self._why_not()) else self.ask("list", LIST, "--list")
        except Exception as e:  # noqa: BLE001  (nobody waits for this thread's result: it must be seen)
            got = {"error": str(e) or type(e).__name__}
        finally:
            with self.lock:
                self.listing = False
        if not got.get("error"):
            self.known = got
        listed = got.pop("current", None)
        self.say({"type": "prs", **got}, listed)

    def go(self, ref: str) -> None:
        with self.lock:
            free = not self.busy and not self.closed
            if free:
                self.busy, self.stopped = ref, False
        if not free:
            self.say({"type": "pr_done"})
            return
        try:
            self._leftover()
            got = {"error": why} if (why := self._why_not()) else self.ask("try", INSTALL, ref)
            why = got.get("error") or self.open(got["current"])
        except Exception as e:  # noqa: BLE001  (as above)
            why = str(e) or type(e).__name__
        self.say({"type": "pr_done", "ref": ref, **({"error": why} if why and not self.stopped and not self.closed else {})}, ended=True)

    def open(self, new: dict) -> str:
        """Its page, on its own demo project. Why it didn't open, or ""."""
        command = [new["cli"], "web", "--dir", str(project())]
        if self.current().get("sha") == new.get("sha"):  # it runs: this only opens its window once more
            code, _ = self.wait("try", 60, command)
            return "Its window didn't open" if code else ""
        self._end_page()
        home = Path(new["cli"]).parents[2]
        bell = web.Bell(home)
        if bell.held:  # else a terminal runs the same one
            bell.path.unlink(missing_ok=True)  # left by one that was killed
        bell.close()
        said: list[str] = []
        proc = self._start(command)
        with self.lock:
            self.proc, self.which, late = proc, new, self.closed or self.stopped
        if late:
            _end(proc)
        else:
            _pid().write_text(str(proc.pid))
        reader = threading.Thread(target=_keep, args=(proc, said), daemon=True, name="mentat tried says")
        reader.start()
        end = time.monotonic() + UP
        while proc.poll() is None and time.monotonic() < end and not bell.path.exists():
            time.sleep(0.1)
        if proc.poll() is None:
            self._thread(self.watch, proc)
        elif proc.returncode:
            reader.join(1)
            return f"Its page didn't open: {_last(''.join(said))}"
        return ""  # ended with 0: a terminal runs the same one, and it opened that

    def watch(self, proc: subprocess.Popen) -> None:
        proc.wait()
        with self.lock:
            mine = self.proc is proc and not self.busy and not self.closed
        if mine:
            self.say({"type": "pr_done"})

    def stop(self) -> None:
        """The install, if there is one. The one that runs goes on then, and a second stop ends it."""
        with self.lock:
            job = self.jobs.get("try")
            self.stopped = True
        if job:
            _end(job)
        else:
            self._end_page()

    def _end_page(self) -> None:
        with self.lock:
            proc = self.proc
        if proc:
            _end(proc)
            with contextlib.suppress(OSError):
                if _pid().read_text() == str(proc.pid):  # the next one may have written its own by now
                    _pid().unlink()

    def close(self) -> None:
        with self.lock:
            self.closed, jobs = True, [*self.jobs.values()]
        for job in jobs:
            _end(job)
        self._end_page()

    def _leftover(self) -> None:
        """The tried one of a mentat that was killed still runs, and nothing here could stop it."""
        with self.lock:
            looked, self.looked = self.looked, True
        if looked:
            return
        with contextlib.suppress(OSError, ValueError):
            pid = int(_pid().read_text())
            proc = Path("/proc", str(pid), "cmdline")
            for sign in (signal.SIGINT, signal.SIGKILL):
                if str(devchannel.dev_dir()).encode() not in proc.read_bytes():  # empty once it has ended
                    break
                os.killpg(pid, sign)
                end = time.monotonic() + 5
                while proc.exists() and proc.read_bytes() and time.monotonic() < end:
                    time.sleep(0.05)
        _pid().unlink(missing_ok=True)

    def _start(self, command: list[str]) -> subprocess.Popen:
        """In the home folder: uv reads the settings of the project it is started in."""
        env = {**os.environ, "PATH": os.pathsep.join([str(Path.home() / ".local" / "bin"), os.environ.get("PATH") or "/usr/local/bin:/usr/bin:/bin"])}
        return subprocess.Popen(command, cwd=Path.home(), env=env, start_new_session=True, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")

    def wait(self, name: str, most: int, command: list[str]) -> tuple[int, str]:
        """(exit code, what it said) of a program that `stop` or the end of this page can end. TimeoutError after `most` seconds."""
        proc = self._start(command)
        with self.lock:
            self.jobs[name] = proc
            late = self.closed or name == "try" and self.stopped
        try:
            if late:
                _end(proc)
            said = proc.communicate(timeout=most)[0]
            return proc.returncode, said
        except subprocess.TimeoutExpired:
            _end(proc)
            raise TimeoutError(f"It took more than {most // 60} min") from None
        finally:
            with self.lock:
                self.jobs.pop(name, None)

    def ask(self, name: str, most: int, *words: str) -> dict:
        """What `mentat try` says."""
        _, said = self.wait(name, most, [sys.executable, "-P", "-m", "mentat", "try", *words, "--json"])
        for line in reversed(said.strip().splitlines()):
            with contextlib.suppress(ValueError):
                if isinstance(got := json.loads(line), dict):
                    return got
        return {"error": _last(said)}


def _pid() -> Path:
    return devchannel.dev_dir() / "page.pid"


def _keep(proc: subprocess.Popen, said: list[str]) -> None:
    """The last lines of the tried one's page, in memory: the address of its window is among them."""
    for line in proc.stdout or ():
        said[:] = [*said[-9:], line]


def folder() -> Path:
    """The tried one's demo project. Not ~/mentat-demo: `mentat demo` opens that one in your own mentat."""
    return (Path.home() / "mentat-dev-demo").resolve()


def project() -> Path:
    """The same, written and trusted if it isn't there."""
    at = folder()
    if not at.is_dir() or not any(at.iterdir()):
        demo.write(at)
        note = at / "TRY.md"
        note.write_text(note.read_text(encoding="utf-8").replace("`mentat demo --reset`, then", "an empty folder: delete this one, try the PR again and"), encoding="utf-8")
        tui.remember_trust(at)
    return at
