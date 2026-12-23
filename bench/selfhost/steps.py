"""How the files change during a bench run (#709), for replaying a run step by step afterwards.

`StepLog` watches mentat's event stream from the outside: after each finished tool call that can change files it takes a
git tree of the clone and writes one line to `steps.jsonl` when the files changed or a test ran:

    {"n": 3, "t": 41.2, "tool": "replace_lines", "what": "src/a.py", "status": "ok", "tree": "<id>", "paths": [...],
     "diff": "<binary-safe diff from the step before>"}      plus "test": "1 failed, 4 passed in 0.8s" for a test run

Applying the diffs in order to the task's start commit gives every state of the run (`replay`). The work happens on its own
thread, with its own index and object folder, so mentat, its model and the clone's git state never notice it. `"behind": k`
means k more tool calls had already finished when the tree was taken, so this step may hold their changes too.
"""

from __future__ import annotations

import json
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
from collections.abc import Iterator
from pathlib import Path

WRITERS = {"replace_in_file", "replace_lines", "write_file", "append_file", "run_command"}
SUMMARY = re.compile(r"^[= ]*((?:\d+ \w+(?:, )?)+ in [\d.]+s\b)")
MAX_DIFF = 2_000_000


class StepLog:
    def __init__(self, clone: Path, rev: str, out: Path) -> None:
        self.clone, self.prev = clone, rev
        self.tmp = Path(tempfile.mkdtemp(prefix="mentat-steps-"))
        (self.tmp / "objects").mkdir()
        objects = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-path", "objects"], cwd=clone,
                                 capture_output=True, text=True).stdout.strip()
        self.env = {**os.environ, "GIT_INDEX_FILE": str(self.tmp / "index"), "GIT_OBJECT_DIRECTORY": str(self.tmp / "objects"),
                    "GIT_ALTERNATE_OBJECT_DIRECTORIES": objects, "GIT_OPTIONAL_LOCKS": "0"}
        self.file = out.open("w")
        self.n, self.what, self.test = 0, "", ""
        self.q: queue.Queue = queue.Queue()
        self.thread = threading.Thread(target=self._work, daemon=True)
        self.thread.start()

    def event(self, t: float, e: dict) -> None:
        """One event from mentat. Never blocks and never raises: the run goes on whatever happens here."""
        kind, text = e.get("type"), str(e.get("text", ""))
        if kind == "tool_start":
            self.what, self.test = str(e.get("detail", ""))[:2000], ""
        elif kind in ("tool_output", "info"):   # the first lines of a command's output come as info
            if m := SUMMARY.match(text):
                self.test = m.group(1)
        elif kind == "tool_end" and e.get("name") in WRITERS:
            self.q.put({"t": round(t, 2), "tool": e["name"], "what": self.what, "status": e.get("status"),
                        "result": str(e.get("detail", ""))[:200], **({"test": self.test} if self.test else {})})
            self.test = ""

    def close(self, t: float) -> None:
        """Record the state the run ended in, then stop."""
        self.q.put({"t": round(t, 2), "tool": "end", "what": "", "status": ""})
        self.q.put(None)
        self.thread.join(timeout=60)
        self.file.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _git(self, *args: str) -> bytes:
        return subprocess.run(["git", *args], cwd=self.clone, env=self.env, capture_output=True, check=True, timeout=30).stdout

    def _work(self) -> None:
        try:
            self._git("read-tree", self.prev)
            self.prev = self._git("rev-parse", f"{self.prev}^{{tree}}").decode().strip()
        except (OSError, subprocess.SubprocessError):
            pass   # each step below then reports its own error
        while (step := self.q.get()) is not None:
            try:
                behind = self.q.qsize()
                self._git("add", "-A", "--", ".", ":(exclude).mentat")
                tree = self._git("write-tree").decode().strip()
                if tree == self.prev and "test" not in step:
                    continue
                rec = {"n": self.n, **step, "tree": tree, **({"behind": behind} if behind and step["tool"] != "end" else {})}
                if tree != self.prev:
                    rec["paths"] = self._git("diff", "--name-only", "-z", self.prev, tree).decode(errors="replace").split("\0")[:-1]
                    diff = self._git("diff", "--binary", "--no-renames", "--no-ext-diff", self.prev, tree)
                    rec["diff"] = diff.decode("utf-8", "surrogateescape") if len(diff) <= MAX_DIFF else None
                self.prev = tree
            except (OSError, subprocess.SubprocessError) as err:
                rec = {"n": self.n, **step, "error": str(err)[:300]}
            self.file.write(json.dumps(rec) + "\n")
            self.file.flush()
            self.n += 1


def replay(clone: Path, steps: Path) -> Iterator[dict]:
    """Walk a clean clone at the task's start commit through a run: yields each step once its files are in place."""
    for line in steps.read_text().splitlines():
        step = json.loads(line)
        if "error" in step or ("diff" in step and step["diff"] is None):
            raise ValueError(f"step {step['n']} was not recorded in full: {step.get('error', 'diff too large')}")
        if step.get("diff"):
            subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=clone, check=True,
                           input=step["diff"].encode("utf-8", "surrogateescape"))
        yield step
