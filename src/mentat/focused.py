"""Focused tests and pre-existing failures (#430). Switch FOCUSED_DONE, off by default (switches.py).

From the Sonnet-vs-mentat bench (#366): in checks-bash the fix was on disk by 110 s, then one pytest failure sent
the worker reading unrelated files until the 600 s limit. Haiku instead checked that the failing test already
failed on base. Both steps here are code, no model call:

1. After a turn that saved an edit, run the tests of the changed files (edittx.nearest_tests). When they pass, the
   diff is non-empty and there is a sign of progress (a test that fails on base passes now, or a test file was
   edited), say it can finish now.
2. Base = HEAD, checked out in a throwaway detached worktree (the working tree is never touched, so a kill or a
   second worker can't lose edits). In the done-gate, a failing test is left alone only when it fails on base with
   the same message, is not in the changed files' test files and the task doesn't name it: a test the task is
   about must pass. The full pytest is re-run with those tests deselected, and the final reply names them.

Tests run with the project's python (edittx.python_cmd), outside the model's command path (not logged as its
test run), with the worktree's code first on PYTHONPATH for base runs.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import edittx

NOTE = "(Automatic note from mentat, not the person.) "
MAX_FILES = 8       # focused test files per run
MAX_OFFERS = 2      # "you can finish now" notes per task
TIMEOUT = 240       # seconds per test run (under the bench's 300 s silence limit)
TAIL = 1500         # characters of failing output in a note
LINE = re.compile(r"^(PASSED|FAILED|ERROR) (\S+::\S+)(?: - (.*))?$", re.M)


@dataclass
class Run:
    ok: bool | None                                       # None: no result (pytest itself failed, timeout)
    passed: set[str] = field(default_factory=set)
    failed: dict[str, str] = field(default_factory=dict)  # node id -> short message
    output: str = ""


def parse(output: str) -> Run:
    """Results from pytest's `-rA` short summary. ok is None when there is no test result at all."""
    run = Run(ok=None, output=output)
    for kind, tid, msg in LINE.findall(output or ""):
        if kind == "PASSED":
            run.passed.add(tid)
        else:
            run.failed.setdefault(tid, (msg or "").strip()[:200])
    if run.passed or run.failed:
        run.ok = not run.failed
    return run


def test_files(root: Path, changed: list[str]) -> list[str]:
    """The test files of these changed files (paths relative to root), as the edit check maps them."""
    out: list[str] = []
    for c in changed:
        tf = edittx.nearest_tests(root, root / c)
        rel = tf.relative_to(root).as_posix() if tf is not None else ""
        if rel and rel not in out:
            out.append(rel)
    return out[:MAX_FILES]


def diff_files(root: Path) -> list[str]:
    """Files that differ from HEAD (tracked and untracked), from git itself, not the action log."""
    try:
        r = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=root,
                           capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return []
    names = [ln[3:].split(" -> ")[-1].strip('"') for ln in r.stdout.splitlines()]
    return [n for n in names if n and not n.startswith(".mentat/")]


_TWO_ARG_FLAGS = frozenset({
    "--deselect", "-k", "-m", "-n", "--dist", "-p", "-c", "-o", "--rootdir", "--junitxml", "--basetemp",
})
_NON_TTY_DESELECT = "test_terminal_ctrl_c_stops_a_reply_and_keeps_the_session"


def _positional_targets(args: list[str]) -> list[str]:
    targets: list[str] = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in _TWO_ARG_FLAGS:
            i += 2
            continue
        if a.startswith("-"):
            i += 1
            continue
        targets.append(a)
        i += 1
    return targets


def pytest(root: Path, args: list[str], code_root: Path | None = None, *, skip_non_tty: bool = True) -> Run:
    """pytest with the project's python, in code_root (default root)."""
    from . import checks as checks_mod
    env = edittx._env()
    if code_root is not None:   # the worktree's code wins over an editable install of the real tree
        extra = [str(code_root / "src"), str(code_root)] if (code_root / "src").is_dir() else [str(code_root)]
        env["PYTHONPATH"] = os.pathsep.join(extra + [x for x in env.get("PYTHONPATH", "").split(os.pathsep) if x])
    py = edittx.python_cmd(root)
    targets = _positional_targets(args)
    extra_args: list[str] = []
    has_project_py = (
        py[0] == "uv"
        or py[0] != sys.executable
        or (root / ".venv").is_dir()
        or (root.parent.name == ".worktrees" and (root.parent.parent / ".venv").is_dir())
    )
    if ((not targets or (len(targets) > 1 and not any("::" in t for t in targets)))
            and not any(a == "-n" or a.startswith("-n") for a in args)
            and checks_mod._has_xdist(code_root or root)
            and has_project_py):
        extra_args += ["-n", "auto", "--dist", "worksteal"]
    if skip_non_tty and not targets:
        for node in checks_mod._non_tty_deselect_nodes(code_root or root):
            if node not in args:
                extra_args += ["--deselect", node]
    cmd = [*py, "-m", "pytest", "-q", "-rA", "-p", "no:cacheprovider", *extra_args, *args]
    try:
        r = subprocess.run(cmd, cwd=code_root or root, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=TIMEOUT, env=env)
    except (OSError, subprocess.SubprocessError):
        return Run(ok=None)
    return parse(f"exit code {r.returncode}\n{r.stdout}{r.stderr}")


def on_base(root: Path, args: list[str]) -> Run:
    """Run these tests on HEAD in a throwaway detached worktree. Run(ok=None) when that isn't possible."""
    if not (root / ".git").exists():
        return Run(ok=None)
    tmp = Path(tempfile.mkdtemp(prefix="mentat-430-base-"))
    wt = tmp / "base"
    try:
        r = subprocess.run(["git", "worktree", "add", "-q", "--detach", str(wt), "HEAD"], cwd=root,
                           capture_output=True, text=True, timeout=60)
        return pytest(root, args, code_root=wt) if r.returncode == 0 else Run(ok=None)
    except (OSError, subprocess.SubprocessError):
        return Run(ok=None)
    finally:
        for c in (["worktree", "remove", "--force", str(wt)], ["worktree", "prune"]):
            try:
                subprocess.run(["git", *c], cwd=root, capture_output=True, timeout=60)
            except (OSError, subprocess.SubprocessError):
                pass
        shutil.rmtree(tmp, ignore_errors=True)


class Focused:
    """Per task: base results per test file, offers made, tests deselected in the done-gate."""

    def __init__(self, task: str = "") -> None:
        self.task = task
        self.tested_at = -1
        self.offers = 0
        self.base: dict[str, Run] = {}   # test file -> its result on HEAD
        self.skipped: list[str] = []     # node ids the done-gate deselected

    def _base(self, agent, files: list[str]) -> Run:
        merged = Run(ok=True)
        for f in files:
            if f not in self.base:
                agent.ui.info(f"→ focused tests on base: {f}")
                self.base[f] = on_base(agent.ws.root, [f])   # a test file new in this task: no result, fine
            merged.passed |= self.base[f].passed
            merged.failed.update(self.base[f].failed)
        return merged

    def after_turn(self, agent, trip: Callable[[str], None]) -> str:
        """The note to add after a tool turn, or ''. Runs only when the edit count moved since the last run."""
        if agent.plan or not agent.auto_checks or len(agent.ws.undo) == self.tested_at or agent.cancel.is_set():
            return ""
        self.tested_at = len(agent.ws.undo)
        diff = diff_files(agent.ws.root)
        files = test_files(agent.ws.root, diff)
        if not files:
            return ""
        base = self._base(agent, files)
        agent.ui.info(f"→ focused tests: {', '.join(files)}")
        now = pytest(agent.ws.root, files)
        if now.ok is None or agent.cancel.is_set():
            return ""   # no result (timeout, pytest broken): say nothing rather than a false FAIL
        if not now.ok:
            trip("focused_failed")
            same = [t for t, m in now.failed.items() if base.failed.get(t) == m]
            tail = now.output if len(now.output) <= TAIL else "...(cut)...\n" + now.output[-TAIL:]
            return (NOTE + f"Focused tests for your change ({', '.join(files)}) FAIL: {', '.join(now.failed)}."
                    + (f" These fail the same way on the base commit, so your change has not affected them (yet): "
                       f"{', '.join(same)}." if same else "") + f"\n{tail}")
        flipped = sorted(t for t in base.failed if t in now.passed)
        if self.offers >= MAX_OFFERS or not (flipped or any(f in diff for f in files)):
            return ""
        self.offers += 1
        trip("focused_pass")
        why = f"{', '.join(flipped)} failed before your change and pass now" if flipped else "they pass"
        return (NOTE + f"Focused tests ({', '.join(files)}): {why}, and the diff is in place. If that covers the "
                "task, stop editing and reply with your short summary now; mentat runs the full checks then. "
                "Don't open unrelated files.")

    def gate(self, agent, fails: list[tuple[str, str]], trip: Callable[[str], None]) -> list[tuple[str, str]]:
        """Done-gate: a pytest failure made only of exempt tests (module doc) is dropped once the suite passes
        with them deselected. Anything else is returned unchanged."""
        return [(label, result) for label, result in fails
                if label != "pytest" or not self._only_pre_existing(agent, result, trip)]

    def _only_pre_existing(self, agent, result: str, trip: Callable[[str], None]) -> bool:
        now = parse(result)
        if not now.failed or agent.cancel.is_set():
            return False
        diff = diff_files(agent.ws.root)
        mine = set(test_files(agent.ws.root, diff)) | {f for f in diff if edittx.is_test_file(Path(f))}
        skip = set(self.skipped)
        new_fails = dict(now.failed)
        for _ in range(3):   # -x in _run_checks stops at the first failure; deselecting it may uncover more
            if any(t.partition("::")[0] in mine or t.split("::")[-1].split("[")[0] in self.task for t in new_fails):
                return False
            agent.ui.info(f"→ check on base: {len(new_fails)} failing test(s)")
            base = on_base(agent.ws.root, list(new_fails))
            if any(base.failed.get(t) != m for t, m in new_fails.items()):
                return False   # passes on base, or fails differently: the change touched it
            skip |= set(new_fails)
            agent.ui.info(f"→ check: pytest without {len(skip)} pre-existing failure(s)")
            skip_non_tty = (
                _NON_TTY_DESELECT not in self.task
                and not any(Path(f).name in ("test_cli.py", "test_cli_e2e.py") for f in mine)
            )
            rest = pytest(agent.ws.root, [x for t in sorted(skip) for x in ("--deselect", t)], skip_non_tty=skip_non_tty)
            if rest.ok is True:
                self.skipped = sorted(skip)
                trip("pre_existing_skipped")
                agent.actions.append({"kind": "command", "what": "check: pytest", "status": "ok",
                                      "detail": f"passes apart from pre-existing: {', '.join(self.skipped)}"[:80]})
                return True
            new_fails = {t: m for t, m in rest.failed.items() if t not in skip}
            if rest.ok is None or not new_fails:
                return False
        return False

    def disclosure(self) -> str:
        if not self.skipped:
            return ""
        return (f"Note: the full test suite passes apart from {len(self.skipped)} test(s) that fail the same way "
                f"on the base commit, so this change didn't cause them: {', '.join(self.skipped)}.\n\n")
