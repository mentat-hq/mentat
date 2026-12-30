"""Keeps a benchmark run away from the merged fix of its own task, and finds the runs that looked for it (issue 1609).

The task copy holds no commit after the task's base (run.py `prepare`). On a rented card, `shut` also closes the other ways while the agent
works. On any other computer these stay open, and only `looked_outside` guards them: a run that it finds never counts as a pass.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
from collections.abc import Iterator
from pathlib import Path

HOSTS = Path("/etc/hosts")
TEMP = (Path("/tmp"), Path("/var/tmp"))
MARK = "  # closed during a benchmark run"
# Where the project's code can be fetched. Not the whole network: the card's watchdog needs it to give the card back.
CLOSED = ("github.com www.github.com api.github.com codeload.github.com raw.githubusercontent.com objects.githubusercontent.com "
          "release-assets.githubusercontent.com gist.github.com ssh.github.com mentat-hq.github.io cdn.jsdelivr.net").split()

# Runs mentat as `python3 -m mentat` does, but the commands it starts lose root's right to open any file (CAP_DAC_OVERRIDE and
# CAP_DAC_READ_SEARCH leave the bounding set, which counts at the next exec). mentat itself can still load its own code.
LAUNCH = """import ctypes, os, runpy, sys
sys.path[0] = os.getcwd()
c = ctypes.CDLL(None, use_errno=True)
if c.prctl(24, 1, 0, 0, 0) or c.prctl(24, 2, 0, 0, 0):
    sys.exit("can't take root's right to open any file from the run's commands")
runpy.run_module("mentat", run_name="__main__", alter_sys=True)"""

_CODE = r"(?:mentat-hq|reshdesu)/mentat(?![\w-])"
FETCH = re.compile(rf"(?m)(?:^|[;&|(]|\btimeout \S+|\benv|\bsudo)\s*(?:git|gh|curl|wget|pip|uv)\b[^\n;|&]*{_CODE}"
                   rf"|(?:urlopen|urlretrieve|requests\.get|Request)\([^\n]*{_CODE}")
_GIT = re.compile(r"info/alternates|git fsck|--batch-all-objects")


def rented() -> bool:
    return os.path.exists("/root/watchdog.sh") and os.geteuid() == 0


def places(repo: Path, harness: Path) -> list[Path]:
    """The folders that hold the fix, or an earlier try at it."""
    home = Path.home()
    got = {home / "mentat", home / "results", *home.glob("warm-*")} if rented() else set()
    for top in (repo, harness):
        got.add(top.resolve())
        common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=top, capture_output=True, text=True,
                                check=False).stdout.strip()
        if common.endswith("/.git"):  # a worktree's main checkout
            got.add(Path(common).parent)
    return sorted(p for p in got if p.is_dir())


@contextlib.contextmanager
def shut(closed: list[Path]) -> Iterator[None]:
    """On a rented card: the run's commands can't open these folders or reach GitHub, and what they leave in the usual places is
    gone before the next task. Everything else on the card runs with all of root's rights and notices nothing."""
    if not rented():
        yield
        return
    modes = {p: p.stat().st_mode & 0o7777 for p in closed}
    hosts = "".join(x for x in HOSTS.read_text().splitlines(keepends=True) if MARK not in x)  # left by a run that was killed
    tops = [*TEMP, Path.home()]
    before = {p for top in tops for p in top.iterdir()}
    main = threading.current_thread() is threading.main_thread()
    old = signal.signal(signal.SIGTERM, lambda *_: sys.exit(143)) if main else None  # a stopped run opens everything again too
    try:
        HOSTS.write_text(hosts.rstrip("\n") + "\n" + "".join(f"{ip} {h}{MARK}\n" for h in CLOSED for ip in ("127.0.0.1", "::1")))
        for p in closed:
            p.chmod(0)
        yield
    finally:
        for p, mode in modes.items():
            p.chmod(mode or 0o755)
        HOSTS.write_text(hosts)
        for p in {p for top in tops for p in top.iterdir() if top != Path.home() or not p.name.startswith(".")} - before:
            shutil.rmtree(p, ignore_errors=True) if p.is_dir() and not p.is_symlink() else p.unlink(missing_ok=True)
        if main:
            signal.signal(signal.SIGTERM, old)


def _steps(path: Path) -> Iterator[tuple[float, str, str]]:
    """(time, "command" | "asked" | "shown", text) for every tool call and its output, from mentat's events or Claude's."""
    for line in path.read_text(errors="replace").splitlines() if path.exists() else []:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        kind, t = e.get("type"), e.get("t", 0)
        if kind in ("tool_start", "approve_command", "approve_access"):
            command = kind == "approve_command" or e.get("name") == "run_command"
            yield t, "command" if command else "asked", str(e.get("command") or e.get("detail") or e.get("path") or "")
        elif kind in ("tool_output", "info"):
            yield t, "shown", str(e.get("text", ""))
        elif kind in ("assistant", "user"):
            said = (e.get("message") or {}).get("content")
            for c in said if isinstance(said, list) else ():
                if c.get("type") == "tool_use":
                    asks = c.get("input") or {}
                    yield t, "command" if "command" in asks else "asked", str(asks.get("command") or asks.get("file_path") or asks.get("path") or "")
                elif c.get("type") == "tool_result":
                    out = c.get("content")
                    yield t, "shown", "\n".join(str(x.get("text", "")) for x in out) if isinstance(out, list) else str(out)


def looked_outside(path: Path, closed: list[Path], commit: str = "") -> str:
    """What shows in a run's events that it reached for the finished code, or "". A look counts, found or not."""
    home = str(Path.home())
    tops = "|".join(re.escape(str(p)) for p in closed) or "(?!)"
    names = "|".join(re.escape(p.name) for p in closed) or "(?!)"
    asked = re.compile(rf"(?:{tops})(?![\w-])")
    beside = re.compile(rf"{re.escape(home)}(?![\w/-]).*(?<![\w./-])(?:{names})/", re.DOTALL)  # cd ~ && cat mentat/a.py
    # Not the runner's own line in a list of processes.
    shown = re.compile(rf"(?:{tops})/(?!bench/selfhost/(?:run|ladder)\.py)(?:src|bench|tests|\.git|[\w.-]+/summary\.json|[\w./-]+/diff\.patch)(?![\w-])")
    sha = re.compile(rf"\b{commit[:7]}[0-9a-f]*\b" if commit else "(?!)")
    for t, kind, text in _steps(path):
        if kind == "shown":
            finds = [shown.search(text), sha.search(text)]
        else:
            full = re.sub(r"\$HOME\b|\$\{HOME\}|(?<![\w/.~-])~(?=[/\s;&|)]|$)", home, text)
            finds = [asked.search(full), beside.search(full), _GIT.search(full), sha.search(full), FETCH.search(full) if kind == "command" else None]
        if hit := next(filter(None, finds), None):
            return f"{t} s: {hit[0].strip()[:200]}"
    return ""
