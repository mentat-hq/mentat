"""Test failures that were there before the task (#430, #528). Always on, no model call.

From the Sonnet-vs-mentat bench (#366): one unrelated pytest failure sent the worker reading unrelated files until
the time limit. Haiku instead checked that the failing test already failed on base. So does the done-gate:

A failing test is left alone, whatever else fails, only when it fails on base with the same message, is not in the
changed files' test files and the task doesn't name it: a test the task is about must pass. The full pytest is re-run and
may fail in those tests only, and the final reply names them. pytest's own --deselect would also leave out every test
whose name starts the same (test_old, test_older). A failure that isn't old is run once more on the changed code,
after the change's own tests: one that passes there failed only beside others (a full machine, something left behind). It is
left alone too, and named apart, because such a break can still be the change's. Base = where the worker started (its own commits count as the change),
checked out in a throwaway detached worktree (the working tree is never touched, so a kill or a second worker can't
lose edits). Both runs get the write sandbox the failing check had: some tests fail only in there (#311).

Tests run with the project's python (edittx.python_cmd), outside the model's command path (not logged as its
test run), with the worktree's code first on PYTHONPATH for base runs.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import edittx, projects, sietch, stopping, worktree

MAX_FILES = 8       # focused test files per run
TIMEOUT = 240       # seconds per test run (under the bench's 300 s silence limit)
LINE = re.compile(r"^(PASSED|FAILED|ERROR) (\S+::[^\[\n]*?(?:\[.*?\])?)(?: - (.*))?$", re.M)


@dataclass
class Run:
    ok: bool | None                                       # None: no result (pytest itself failed, timeout)
    passed: set[str] = field(default_factory=set)
    failed: dict[str, str] = field(default_factory=dict)  # node id -> short message
    unseen: bool = False                                  # more failed than the summary lines name


def parse(output: str) -> Run:
    """Results from pytest's `-rA` short summary. ok is None when there is no test result at all."""
    run = Run(ok=None)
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


def diff_files(root: Path, base: str = "") -> list[str]:
    """Files that differ from HEAD (tracked and untracked) or were committed since base, from git, not the action log."""
    try:
        r = subprocess.run(sietch.git_words(("status", "--porcelain", "--untracked-files=all"), root), cwd=root,
                           capture_output=True, text=True, timeout=30)
        since = subprocess.run(sietch.git_words(("diff", "--name-only", base, "HEAD"), root), cwd=root, capture_output=True, text=True,
                               timeout=30).stdout.splitlines() if base else []
    except (OSError, subprocess.SubprocessError):
        return []
    names = [ln[3:].split(" -> ")[-1].strip('"') for ln in r.stdout.splitlines()]
    names += [n for n in since if n not in names]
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


def pytest(root: Path, args: list[str], code_root: Path | None = None, *, skip_non_tty: bool = True,
           zones: list | None = None, cancel: threading.Event | None = None) -> Run:
    """pytest with the project's python, in code_root (default root), in the write sandbox when it has zones."""
    from . import checks as checks_mod
    env = edittx._env()
    if code_root is not None:   # the worktree's code wins over an editable install of the real tree
        extra = [str(code_root / "src"), str(code_root)] if (code_root / "src").is_dir() else [str(code_root)]
        env["PYTHONPATH"] = os.pathsep.join(extra + [x for x in env.get("PYTHONPATH", "").split(os.pathsep) if x])
    py = edittx.python_cmd(root)
    if os.path.isabs(py[0]):   # as `uv run` does: a test that starts `python3` gets the project's, not the system's (#311)
        env["PATH"] = os.pathsep.join(x for x in (os.path.dirname(py[0]), env.get("PATH", "")) if x)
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
    if zones:
        from . import approvals, sietch
        own = [code_root, code_root.parent] if code_root is not None else []
        # edittx's cache folder is in /tmp, read-only in there: 11 of mentat's own tests failed on that alone (#311).
        line = 'PYTHONPYCACHEPREFIX="$TMPDIR/mentat-tx-nocache" ' + shlex.join(cmd)
        cmd = approvals.sandbox_argv(line, type(zones)([*zones, *own]), code_root or root,
                                     keep=[Path(root), *sietch.named(line, Path(root), Path.home().resolve())]) or (cmd if not sietch.stopped_working() else [])
        if not cmd:
            return Run(ok=None)
    try:
        r = stopping.run(cmd, cwd=code_root or root, timeout=TIMEOUT, cancel=cancel, env=env)
    except (OSError, subprocess.SubprocessError):
        return Run(ok=None)
    run = parse(f"exit code {r.returncode}\n{r.stdout}{r.stderr}")
    if run.ok and r.returncode != 0:
        run.ok = False   # something failed that the summary lines don't show
    named = sum(kind != "PASSED" for kind, *_ in LINE.findall(r.stdout))
    last = (r.stdout.strip().splitlines() or [""])[-1]
    run.unseen = (sum(map(int, re.findall(r"\b(\d+) (?:failed|errors?)\b", last))) != named
                  or re.search(r"^!{3,} .* !{3,}$", r.stdout, re.M) is not None)   # "!!! stopping after 1 failures !!!"
    return run


def on_base(root: Path, args: list[str], base: str = "", zones: list | None = None,
            cancel: threading.Event | None = None) -> Run:
    """Run these tests on base (default HEAD) in a throwaway detached worktree. Run(ok=None) when that isn't possible."""
    if not (root / ".git").exists():
        return Run(ok=None)
    tmp = Path(tempfile.mkdtemp(prefix="mentat-430-base-"))
    wt = tmp / "base"
    try:
        r = subprocess.run(sietch.git_words(("-c", "core.hooksPath=/dev/null", "worktree", "add", "-q", "--detach", str(wt), base or "HEAD"), root), cwd=root,
                           capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            return Run(ok=None)
        run = pytest(root, args, code_root=wt, zones=zones, cancel=cancel)
        run.failed = {t: m.replace(str(wt), str(root)) for t, m in run.failed.items()}
        return run
    except (OSError, subprocess.SubprocessError):
        return Run(ok=None)
    finally:
        for c in (["worktree", "remove", "--force", str(wt)], ["worktree", "prune"]):
            try:
                subprocess.run(sietch.git_words(tuple(c), root), cwd=root, capture_output=True, timeout=60)
            except (OSError, subprocess.SubprocessError):
                pass
        shutil.rmtree(tmp, ignore_errors=True)


def _head(root: Path) -> str:
    try:
        r = subprocess.run(sietch.git_words(("rev-parse", "HEAD"), root), cwd=root, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


CLOCK = re.compile(r"\d+\.\d{5,}")   # a clock reading in a message, different in every run


def same_failure(a: str | None, b: str) -> bool:
    """The same short message, apart from temporary folders (random names), clock readings and pytest's cut at the end."""
    if a is None:
        return False
    tmp = re.escape(tempfile.gettempdir()) + r"/[^\s'\"]*"
    cut = a.endswith("...") or b.endswith("...")
    x, y = (m.removesuffix("...").rstrip() for m in (a, b))
    long = min(len(x), len(y)) >= 20
    if a.endswith("..."):   # the cut can go through a clock reading
        x = re.sub(r"\d+\.\d+$", "N", x)
    if b.endswith("..."):
        y = re.sub(r"\d+\.\d+$", "N", y)
    x, y = (CLOCK.sub("N", re.sub(tmp, "TMP", m)).rstrip() for m in (x, y))
    return x == y or (cut and long and (x.startswith(y) or y.startswith(x)))


def _summary(failed: dict[str, str]) -> str:
    return "\n".join(["exit code 1", *(f"FAILED {t}{' - ' + m if m else ''}" for t, m in failed.items())])


class Focused:
    """Per task: the tests that the done-gate left out."""

    def __init__(self, task: str = "", root: Path | None = None) -> None:
        self.task = task
        # {project: the base when there is no worktree}; "" is mentat's own folder, others are in a folder of projects
        self.start = {name: _head(root / name) for name in ("", *projects.inside(root))} if root is not None else {}
        self.skipped: list[str] = []     # node ids the done-gate left out
        self.crowded: list[str] = []     # and those that failed in the full run only
        self.before: dict[str, dict[str, str]] = {}   # {project: what failed on base and how}, the same for the whole task

    def gate(self, agent, fails: list[tuple[str, str]], trip: Callable[[str], None]) -> list[tuple[str, str]]:
        """Done-gate: a pytest failure made only of exempt tests (module doc) is dropped once nothing else fails in the
        full suite. With others beside them, the model is told about those others only."""
        left = []
        if any(projects.label_of(label)[1] == "pytest" for label, _ in fails):
            self.skipped, self.crowded = [], []
        for label, result in fails:
            if projects.label_of(label)[1] == "pytest":
                result = self._without_old(agent, label, result, trip)
                if not result:
                    continue
            left.append((label, result))
        return left

    def _without_old(self, agent, label: str, result: str, trip: Callable[[str], None]) -> str:
        """"" when only exempt tests fail, the result as it is when none does, else a result with the others."""
        project = projects.label_of(label)[0]
        root, known = agent.ws.root / project, self.before.setdefault(project, {})
        now = parse(result)
        if not now.failed or agent.cancel.is_set():
            return result
        bases = {name: base for name, _, base in worktree.parts(agent.ws.worktree, root)}
        start, zones = bases.get(project) or self.start.get(project, ""), agent.ws.check_zones
        diff = diff_files(root, start)
        mine = set(test_files(root, diff)) | {f for f in diff if edittx.is_test_file(Path(f))}
        old: set[str] = set()
        crowded: set[str] = set()
        new_fails, said, complete = dict(now.failed), result, False
        for _ in range(3):   # -x in _run_checks stops at the first failure; the full run may show more
            others = {t: m for t, m in new_fails.items()
                      if t.partition("::")[0] not in mine and t.split("::")[-1].split("[")[0] not in self.task}
            if ask := [t for t, m in others.items() if not same_failure(known.get(t), m)]:
                agent.ui.info(f"→ check on base: {len(ask)} failing test(s)")
                known |= on_base(root, ask, start, zones, agent.cancel).failed
            old |= {t for t, m in others.items() if same_failure(known.get(t), m)}
            left = {t: m for t, m in new_fails.items() if t not in old | crowded}
            if again := [t for t in left if t in others]:
                agent.ui.info(f"→ check: {len(again)} failing test(s) again, without the rest of the suite")
                own = sorted(f for f in mine if (root / f).is_file())   # first, so that what they leave behind still shows
                run = pytest(root, ["--maxfail=0", *own, *again], zones=zones, cancel=agent.cancel)
                crowded |= (run.passed - run.failed.keys()) & set(again)   # one that breaks while it cleans up is in both
                left = {t: m for t, m in left.items() if t not in crowded}
            if left:   # the change's own, or it touched them
                if not old | crowded:
                    return result
                return self._without(_summary(left) if crowded or not said else said, old, crowded)
            if complete:
                return self._leave(agent, project, label, old, crowded, trip)
            agent.ui.info(f"→ check: pytest without {len(old | crowded)} failure(s) left aside")
            skip_non_tty = (
                _NON_TTY_DESELECT not in self.task
                and not any(Path(f).name in ("test_cli.py", "test_cli_e2e.py") for f in mine)
            )
            rest = pytest(root, ["--maxfail=0"], skip_non_tty=skip_non_tty, zones=zones,
                          cancel=agent.cancel)
            if rest.ok is True or (rest.failed and not rest.unseen and (old | crowded).issuperset(rest.failed)):
                return self._leave(agent, project, label, old, crowded, trip)
            complete = not rest.unseen
            new_fails = {t: m for t, m in rest.failed.items() if t not in old | crowded}
            if rest.ok is None or not new_fails:
                return self._without("exit code 1\nThe full run gave no clear result: it ran out of time, could not start, "
                                     "or more tests failed than it names.", old, crowded)
            said = ""
        return self._without(_summary(new_fails), old, crowded)

    def _leave(self, agent, project: str, label: str, old: set[str], crowded: set[str], trip: Callable[[str], None]) -> str:
        """Nothing is left for the model to fix: note which tests were left out, for the report."""
        why = []
        for tests, names, guard, text in ((crowded, self.crowded, "crowded_skipped", "failed in the full run and passed when run again"),
                                          (old, self.skipped, "pre_existing_skipped", "that failed before the change")):
            if tests:
                names += sorted(f"{project}/{t}" if project else t for t in tests)
                trip(guard)
                why.append(f"{len(tests)} {text}")
        agent.actions.append({"kind": "command", "what": f"check: {label}", "status": "ok", "detail": "all but " + " and ".join(why)})
        return ""

    @staticmethod
    def _without(said: str, old: set[str], crowded: set[str]) -> str:
        if old:
            said += f"\nLeave these alone, they failed the same way before your change: {', '.join(sorted(old))}"
        if crowded:
            said += f"\nLeave these alone, they passed when run again without the rest of the suite: {', '.join(sorted(crowded))}"
        return said

    def disclosure(self) -> str:
        """What the final reply says about the tests that were left out."""
        crowded = (f"Note: {len(self.crowded)} test(s) failed when the whole suite ran and passed when run again without it: "
                   f"{', '.join(self.crowded)}. That is often a full machine, but this change can still be the cause.\n\n") if self.crowded else ""
        if not self.skipped:
            return crowded
        return crowded + (f"Note: the full test suite passes apart from {len(self.skipped)} test(s) that fail the same way "
                f"on the base commit, so this change didn't cause them: {', '.join(self.skipped)}.\n\n")
