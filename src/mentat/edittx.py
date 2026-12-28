"""Edit transactions: every worker edit is checked the moment it is saved, and undone if it broke something.

The Dec 18 review found gemma's worst runs were not missing ideas but edits it couldn't see were broken: 4 of 6
PR tasks left agent.py unimportable (bad indent, `import yaml`, a made-up `import ssh_mod`), and broad rewrites
broke 23 tests, followed by dozens of re-reads instead of an undo. Asking the model to "compile after each edit"
(rule 17) did not stop it. So the harness does it, and keeps an edit only if nothing that worked before broke:

- compile: Python `compile()`, `node --check` for JS, `json.loads` for JSON,
- import: for a module inside a package, `python -c "import pkg.mod"` with the project's python,
- tests: the nearest test file (`tests/test_<stem>.py`), before and after; a test that passed before and fails
  now is a regression. In an edited test file, only a file that no longer collects counts (a new red test is fine).

What starts the project's own code (import, tests, its own ruff) runs in Sietch, like a command that nobody approved.

Only regressions undo an edit: a file that was already broken, or a test that already failed, is left to the model.
An undone edit returns "REVERTED: ..." with the facts (what broke, the first error lines), so the model can make a
smaller, correct edit. MENTAT_EDIT_CHECK=0 turns it off (bench A/B).
"""

from __future__ import annotations

import ast
import atexit
import functools
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import stopping

IMPORT_TIMEOUT = 60
TEST_TIMEOUT = 45   # a slower test file waits for the checks at the end, instead of holding up every edit
TEST_BUDGET = 180  # and so does one that has taken this long in a task, all its runs together
RUFF_TIMEOUT = 5
ERROR_LINES = 12      # lines of the failure shown to the model
JS_SUFFIXES = (".js", ".mjs", ".cjs")
EDIT_TOOLS = ("replace_in_file", "replace_lines", "write_file", "append_file")
# Runtime-crash pyflakes/syntax codes hard-revert; softer F codes (e.g. F401/F841) warn in last_warning.
RUFF_HARD_CODES = {"F821", "F822", "F823", "F701", "F702", "F704", "F706", "F707"}


def ruff_enabled() -> bool:
    return os.environ.get("MENTAT_EDITTX_RUFF", "").strip().lower() not in ("0", "off", "false", "no")


def error_rewind_enabled() -> bool:
    return os.environ.get("MENTAT_ERROR_REWIND", "").strip().lower() not in ("0", "off", "false", "no")


def _worktree_bases(root: Path) -> list[Path]:
    """`root`, plus the parent repo root only when `root` lives inside `.worktrees/<slug>` or `.mentat/worktrees/<slug>`."""
    bases, root = [root], root.resolve()   # a link to a worktree (links.py) counts as the worktree
    for anc in (root, *root.parents):
        if anc.parent.name == ".worktrees":
            bases.append(anc.parent.parent)
            break
        if anc.parent.name == "worktrees" and anc.parent.parent.name == ".mentat":
            bases.append(anc.parent.parent.parent)
            break
    return bases


def _has_project_ruff_config(bases: list[Path]) -> bool:
    for base in bases:
        if (base / "ruff.toml").is_file() or (base / ".ruff.toml").is_file():
            return True
        pp = base / "pyproject.toml"
        if pp.is_file():
            try:
                if "[tool.ruff" in pp.read_text(errors="replace"):
                    return True
            except OSError:
                pass
    return False


def _start(cmd: list[str], root: Path, env: dict[str, str], timeout: float, cancel: threading.Event | None = None,
           ui=None, top: Path | None = None, input: str | None = None, writes: bool = True) -> subprocess.CompletedProcess:
    """Run a check in Sietch. OSError when that worked before and doesn't now: then nothing starts. `top`: mentat's folder."""
    from . import approvals, sietch, sites
    top, acc = top or root, getattr(ui, "access", None)
    zones = list(dict.fromkeys([*map(Path, approvals.auto_zones(ui)), top])) if writes else []
    if acc is not None:
        sietch.ROOM.sites[str(acc.root)] = lambda: sites.trusted(acc)
    line = 'PYTHONPYCACHEPREFIX="$TMPDIR/mentat-tx-nocache" ' + shlex.join(cmd)
    had = sietch.repositories(zones) if zones and approvals.sandbox_ready() else set()
    argv = approvals.sandbox_argv(line, zones, root, keep=[top, root, *sietch.opened(ui, line, top), *sietch.named(line, root, Path.home().resolve())])
    if argv is None and sietch.stopped_working():
        raise OSError(sietch.stopped_why())
    try:
        if argv and zones:
            sietch.tell(zones, had)
        return stopping.run(argv or cmd, cwd=root, timeout=timeout, cancel=cancel, env=env, input=input)
    finally:
        if argv and zones and (said := sietch.settle(zones, had)) and ui is not None:
            ui.info(said)


def ruff_bin(root: Path) -> str | None:
    """Locate ruff binary directly (no `uv run` overhead, stays <20ms). Fail-open None if missing."""
    for base in _worktree_bases(root):
        for rel in (".venv/bin/ruff", ".venv/Scripts/ruff.exe"):
            cand = base / rel
            if cand.is_file():
                return str(cand)
    sib = Path(sys.executable).resolve().parent / ("ruff.exe" if os.name == "nt" else "ruff")
    if sib.is_file():
        return str(sib)
    return shutil.which("ruff")


def _changeable(exe: str, root: Path, ui) -> bool:
    """A command can change this program: it is in a folder of the project, by its name or by where that leads."""
    from . import approvals
    places = {x for b in (*_worktree_bases(root), *approvals._own_places(ui)) for x in (b, b.resolve())}
    at, ways = os.path.abspath(exe), []
    while at not in ways and len(ways) < 40:  # each link on the way there
        ways += [at, os.path.realpath(at)]
        at = os.path.abspath(os.path.join(os.path.dirname(at), os.readlink(at))) if os.path.islink(at) else at
    return any(p in places for w in ways for p in Path(w).parents)


def ruff_findings(root: Path, path: Path, content: str, ui=None, top: Path | None = None) -> list[tuple[str, str, int]]:
    """Run <20ms `ruff check --select F,E9` on Python content via stdin; returns [(code, msg, line)]."""
    if path.suffix != ".py" or not ruff_enabled():
        return []
    from .agent import command_env  # late: agent imports this module
    exe = ruff_bin(root)
    if not exe:
        return []
    cmd = [exe, "check", "--select", "F,E9", "--output-format", "json", "--no-cache"]
    if not _has_project_ruff_config(_worktree_bases(root)):
        cmd.append("--isolated")
    cmd.extend(["--stdin-filename", str(path), "-"])
    try:
        if _changeable(exe, root, ui):
            r = _start(cmd, root, command_env(), RUFF_TIMEOUT, ui=ui, top=top, input=content, writes=False)
        else:
            r = subprocess.run(cmd, input=content, capture_output=True, text=True, timeout=RUFF_TIMEOUT, cwd=root if root.is_dir() else None)
    except (OSError, subprocess.SubprocessError):
        return []
    if not r.stdout.strip():
        return []
    try:
        items = json.loads(r.stdout)
    except json.JSONDecodeError:
        return []
    out: list[tuple[str, str, int]] = []
    for it in items if isinstance(items, list) else []:
        code = str(it.get("code") or "")
        msg = str(it.get("message") or "")
        line = int(((it.get("location") or {}).get("row")) or 0)
        if code:
            out.append((code, msg, line))
    return out


def _target_names(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, (ast.Tuple, ast.List)):
        out: list[str] = []
        for e in node.elts:
            out.extend(_target_names(e))
        return out
    if isinstance(node, ast.Starred):
        return _target_names(node.value)
    return []


def _expr_uses_dynamic_exports(node: ast.AST) -> bool:
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            fn = sub.func
            if isinstance(fn, ast.Name) and fn.id == "globals":
                return True
            if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name) and fn.value.id == "__all__":
                return True
    return False


def _expr_named_targets(node: ast.AST) -> set[str]:
    out: set[str] = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.NamedExpr) and isinstance(sub.target, ast.Name):
            out.add(sub.target.id)
    return out


def _collect_match_pattern_names(pat: ast.AST, defined: set[str]) -> None:
    if hasattr(ast, "MatchAs") and isinstance(pat, ast.MatchAs):
        if pat.name:
            defined.add(pat.name)
        if pat.pattern is not None:
            _collect_match_pattern_names(pat.pattern, defined)
    elif hasattr(ast, "MatchStar") and isinstance(pat, ast.MatchStar):
        if pat.name:
            defined.add(pat.name)
    elif hasattr(ast, "MatchMapping") and isinstance(pat, ast.MatchMapping):
        if pat.rest:
            defined.add(pat.rest)
        for p in pat.patterns:
            _collect_match_pattern_names(p, defined)
    elif hasattr(ast, "MatchSequence") and isinstance(pat, ast.MatchSequence):
        for p in pat.patterns:
            _collect_match_pattern_names(p, defined)
    elif hasattr(ast, "MatchOr") and isinstance(pat, ast.MatchOr):
        for p in pat.patterns:
            _collect_match_pattern_names(p, defined)
    elif hasattr(ast, "MatchClass") and isinstance(pat, ast.MatchClass):
        for p in (*pat.patterns, *pat.kwd_patterns):
            _collect_match_pattern_names(p, defined)


def missing_exports(path: Path, content: str) -> set[str]:
    """Pure-AST (<1ms) check: names listed in a static module-level `__all__` that are neither defined nor imported."""
    if path.suffix != ".py":
        return set()
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return set()
    declared: list[str] | None = None
    defined: set[str] = set()
    type_alias_cls = getattr(ast, "TypeAlias", None)
    try_star_cls = getattr(ast, "TryStar", None)
    match_cls = getattr(ast, "Match", None)
    bail = False

    def walk_stmts(stmts: list[ast.stmt]) -> None:
        nonlocal declared, bail
        for node in stmts:
            if bail:
                return
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if node.name == "__getattr__":
                    bail = True
                    return
                defined.add(node.name)
            elif type_alias_cls is not None and isinstance(node, type_alias_cls):
                defined.add(node.name.id)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    defined.add(alias.asname or alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name == "*":
                        bail = True
                        return
                    defined.add(alias.asname or alias.name)
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                if node.value is not None:
                    if _expr_uses_dynamic_exports(node.value):
                        bail = True
                        return
                    defined.update(_expr_named_targets(node.value))
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for t in targets:
                    if _expr_uses_dynamic_exports(t):
                        bail = True
                        return
                    names = _target_names(t)
                    defined.update(names)
                    if isinstance(t, ast.Name) and t.id == "__all__":
                        if isinstance(node.value, (ast.List, ast.Tuple)):
                            vals = [e.value for e in node.value.elts
                                    if isinstance(e, ast.Constant) and isinstance(e.value, str)]
                            declared = vals if len(vals) == len(node.value.elts) else None
                        else:
                            declared = None
            elif isinstance(node, ast.AugAssign):
                if _expr_uses_dynamic_exports(node.value) or _expr_uses_dynamic_exports(node.target):
                    bail = True
                    return
                defined.update(_expr_named_targets(node.value))
                names = _target_names(node.target)
                if "__all__" in names:
                    bail = True
                    return
                defined.update(names)
            elif isinstance(node, ast.Expr):
                if _expr_uses_dynamic_exports(node.value):
                    bail = True
                    return
                defined.update(_expr_named_targets(node.value))
            elif isinstance(node, ast.If):
                if _expr_uses_dynamic_exports(node.test):
                    bail = True
                    return
                defined.update(_expr_named_targets(node.test))
                walk_stmts(node.body)
                walk_stmts(node.orelse)
            elif isinstance(node, ast.Try) or (try_star_cls is not None and isinstance(node, try_star_cls)):
                walk_stmts(node.body)
                for h in node.handlers:
                    if h.name:
                        defined.add(h.name)
                    walk_stmts(h.body)
                walk_stmts(node.orelse)
                walk_stmts(node.finalbody)
            elif isinstance(node, (ast.With, ast.AsyncWith)):
                for item in node.items:
                    if _expr_uses_dynamic_exports(item.context_expr):
                        bail = True
                        return
                    defined.update(_expr_named_targets(item.context_expr))
                    if item.optional_vars is not None:
                        defined.update(_target_names(item.optional_vars))
                walk_stmts(node.body)
            elif isinstance(node, (ast.For, ast.AsyncFor)):
                if _expr_uses_dynamic_exports(node.iter):
                    bail = True
                    return
                defined.update(_expr_named_targets(node.iter))
                defined.update(_target_names(node.target))
                walk_stmts(node.body)
                walk_stmts(node.orelse)
            elif isinstance(node, ast.While):
                if _expr_uses_dynamic_exports(node.test):
                    bail = True
                    return
                defined.update(_expr_named_targets(node.test))
                walk_stmts(node.body)
                walk_stmts(node.orelse)
            elif match_cls is not None and isinstance(node, match_cls):
                if _expr_uses_dynamic_exports(node.subject):
                    bail = True
                    return
                defined.update(_expr_named_targets(node.subject))
                for case in node.cases:
                    _collect_match_pattern_names(case.pattern, defined)
                    walk_stmts(case.body)

    walk_stmts(tree.body)
    if bail or declared is None:
        return set()
    return {name for name in declared if name not in defined}


def _call_target_path(tcall: dict) -> str:
    fn = tcall.get("function") or {}
    args = fn.get("arguments")
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except json.JSONDecodeError:
            return ""
    if not isinstance(args, dict):
        return ""
    raw = str(args.get("path") or "").strip()
    return Path(raw).as_posix().lstrip("./") if raw else ""


def splice_failed_edit_turns(messages: list[dict], min_idx: int,
                             checkpoints: list[tuple[int, int]] | None = None,
                             rereads=None, reads=None,
                             keep_paths: set[str] | None = None,
                             max_gap: int = 10) -> int:
    """#395 Ephemeral error rewind: once a clean edit succeeds, splice recent superseded failed/reverted
    single-edit (assistant, tool) retry pairs out of `messages[min_idx : cur_asst_idx]`.
    Never splices before `min_idx`, never splices unresolved edits for paths in `keep_paths` or `[stop]`
    refusals, and stops after `max_gap` intervening kept messages so deep warm KV-cache prefixes stay intact."""
    cur_asst = len(messages) - 1
    while cur_asst > min_idx and messages[cur_asst].get("role") != "assistant":
        cur_asst -= 1
    if cur_asst <= min_idx:
        return 0
    keep_norm = {Path(p).as_posix().lstrip("./") for p in (keep_paths or set()) if p}
    drop: set[int] = set()
    floor = max(1, min_idx)
    gap = 0
    i = cur_asst - 1
    while i >= floor:
        if i - 1 >= floor:
            m_asst, m_tool = messages[i - 1], messages[i]
            tcalls = m_asst.get("tool_calls") or []
            if (m_asst.get("role") == "assistant" and len(tcalls) == 1
                    and m_tool.get("role") == "tool" and m_tool.get("tool_name") in EDIT_TOOLS):
                text = str(m_tool.get("content") or "").lstrip()
                low = text.lower()
                is_fail = text.startswith("REVERTED:") or (low.startswith("error:") and not low.startswith("error: [stop]"))
                target = _call_target_path(tcalls[0])
                if is_fail and (not target or target not in keep_norm):
                    drop.add(i - 1)
                    drop.add(i)
                    i -= 2
                    continue
        gap += 1
        if gap > max_gap:
            break
        i -= 1
    if not drop:
        return 0
    for idx in sorted(drop, reverse=True):
        removed = messages.pop(idx)
        if rereads is not None:
            rereads.masked(removed)
        if reads is not None:
            reads.masked(removed)
        if checkpoints:
            for ci, (m_idx, u_idx) in enumerate(checkpoints):
                if m_idx > idx:
                    checkpoints[ci] = (m_idx - 1, u_idx)
    return len(drop) // 2


def enabled() -> bool:
    return os.environ.get("MENTAT_EDIT_CHECK", "1").strip().lower() not in ("0", "off", "false", "no")


@dataclass
class Result:
    """One check of one file state. ok=None means the check couldn't run (timed out, no tool): never a reason to undo.
    With an `error` it won't run next time either."""
    ok: bool | None
    error: str = ""
    passed: set[str] = field(default_factory=set)
    failed: dict[str, str] = field(default_factory=dict)   # test id -> first lines of its failure
    collect_error: str = ""


def _tail(text: str, n: int = ERROR_LINES) -> str:
    lines = [ln for ln in str(text).strip().splitlines() if ln.strip()]
    return "\n".join(lines[-n:])


# ---------------------------------------------------------------- compile

def compile_error(path: Path, content: str | None) -> str | None:
    """The syntax error in this content, '' when it compiles, None when this kind of file isn't checked."""
    if content is None:
        return ""
    suf = path.suffix.lower()
    if suf == ".py":
        try:
            compile(content, str(path), "exec", dont_inherit=True)
        except SyntaxError as e:  # IndentationError and TabError are SyntaxErrors
            return f"{type(e).__name__} on line {e.lineno}: {e.msg}"
        except ValueError as e:  # null bytes
            return str(e)
        return ""
    if suf == ".json":
        try:
            json.loads(content)
        except json.JSONDecodeError as e:
            return f"JSON error on line {e.lineno}: {e.msg}"
        return ""
    if suf in JS_SUFFIXES and shutil.which("node"):
        with tempfile.NamedTemporaryFile("w", suffix=suf, delete=False) as fh:
            fh.write(content)
            tmp = fh.name
        try:
            r = subprocess.run(["node", "--check", tmp], capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return None
        finally:
            os.unlink(tmp)
        if r.returncode == 0:
            return ""
        return _tail((r.stderr or r.stdout).replace(tmp, path.name), 6) or "node --check failed"
    return None


# ---------------------------------------------------------------- import

def python_cmd(root: Path) -> list[str]:
    """The project's python: its .venv, else `uv run` for a uv project, else the one running mentat."""
    venvs = [root / ".venv"] + ([root.parent.parent / ".venv"] if root.parent.name == ".worktrees" else [])
    for venv in venvs:  # a mentat worktree sits in <home>/.worktrees/<name> and shares the home's .venv
        exe = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if exe.is_file():
            return [str(exe)]
    if (root / "uv.lock").is_file() and shutil.which("uv"):
        dev = ["--group", "dev"] if "[dependency-groups]" in _read(root / "pyproject.toml") else []
        return ["uv", "run", *dev, "python"]
    return [sys.executable]


def _read(p: Path) -> str:
    try:
        return p.read_text(errors="replace")
    except OSError:
        return ""


def module_name(root: Path, path: Path) -> tuple[str, Path] | None:
    """(dotted module, sys.path entry) for a .py file inside a package, else None. Top-level scripts are not
    imported: importing one runs it."""
    if path.suffix != ".py" or not (path.parent / "__init__.py").is_file() or is_test_file(path):
        return None
    parts = [] if path.stem == "__init__" else [path.stem]
    d = path.parent
    while (d / "__init__.py").is_file() and (d == root or root in d.parents):
        parts.insert(0, d.name)
        d = d.parent
    if path.stem == "__main__":
        return None
    return ".".join(parts), d


@functools.cache
def _no_pyc() -> str:
    """An empty folder of this run's own, instead of a name in /tmp that another user could make first."""
    folder = tempfile.mkdtemp(prefix="mentat-tx-")
    atexit.register(shutil.rmtree, folder, ignore_errors=True)
    return folder


def _env(extra_path: Path | None = None) -> dict[str, str]:
    from .agent import command_env  # late: agent imports this module
    env = command_env()
    if extra_path is not None:
        env["PYTHONPATH"] = os.pathsep.join([str(extra_path)] + [x for x in env.get("PYTHONPATH", "").split(os.pathsep) if x])
    env.pop("MENTAT_EDIT_CHECK", None)
    # Never trust a cached .pyc: an edit made within the same second that keeps the file's size (`a + b` ->
    # `a - b`) looks unchanged to Python's mtime+size check, so the old code would be tested.
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPYCACHEPREFIX"] = _no_pyc()
    return env


def import_check(root: Path, path: Path, cancel: threading.Event | None = None, ui=None, top: Path | None = None) -> Result:
    mod = module_name(root, path)
    if mod is None:
        return Result(ok=None)
    name, syspath = mod
    try:
        r = _start([*python_cmd(root), "-c", f"import {name}"], root, _env(syspath), IMPORT_TIMEOUT, cancel, ui, top)
    except (OSError, subprocess.SubprocessError):
        return Result(ok=None)
    if r.returncode == 0:
        return Result(ok=True)
    return Result(ok=False, error=_tail(r.stderr or r.stdout, 6))


# ---------------------------------------------------------------- tests

def is_test_file(path: Path) -> bool:
    return path.suffix == ".py" and (path.name.startswith("test_") or path.stem.endswith("_test"))


def nearest_tests(root: Path, path: Path) -> Path | None:
    """The test file for this file: itself when it is one, else test_<stem>.py beside it or in a tests/ folder."""
    if path.suffix != ".py":
        return None
    if is_test_file(path):
        return path if path.is_file() else None
    name = f"test_{path.stem}.py"
    for d in (path.parent, path.parent / "tests", root / "tests", root / "test"):
        cand = d / name
        if cand.is_file():
            return cand
    return None


def pytest_cmd(root: Path) -> list[str]:
    return [*python_cmd(root), "-m", "pytest"]


def run_tests(root: Path, test_file: Path, cancel: threading.Event | None = None, ui=None, top: Path | None = None) -> Result:
    """Run one test file; which tests passed and which failed, from pytest's junit XML."""
    from . import approvals
    # A folder that Sietch may write in. Without Sietch the usual one: a project's tests may refuse any write in the home, as mentat's own do.
    fd, xml = tempfile.mkstemp(prefix="mentat-tx-", suffix=".xml", dir=approvals.sandbox_ready() and approvals._sandbox_tmp() or None)
    os.close(fd)
    try:
        try:
            r = _start([*pytest_cmd(root), "-q", "-p", "no:cacheprovider", f"--junitxml={xml}", str(test_file.relative_to(root))],
                       root, _env(), TEST_TIMEOUT, cancel, ui, top)
        except subprocess.TimeoutExpired:
            return Result(ok=None, error=f"didn't finish in {TEST_TIMEOUT} s")
        except (OSError, subprocess.SubprocessError):
            return Result(ok=None)
        if r.returncode not in (0, 1, 2):   # 5 = no tests, 3/4 = pytest itself failed: no signal
            return Result(ok=None)
        try:
            tree = ET.parse(xml)
        except (ET.ParseError, OSError):
            return Result(ok=None, error="left no result to read")
    finally:
        try:
            os.unlink(xml)
        except OSError:
            pass
    res = Result(ok=True)
    for tc in tree.iter("testcase"):
        tid = f"{tc.get('classname', '')}::{tc.get('name', '')}"
        bad = next((c for c in tc if c.tag in ("failure", "error")), None)
        if bad is None:
            if not any(c.tag == "skipped" for c in tc):
                res.passed.add(tid)
            continue
        text = (bad.text or bad.get("message") or "").strip()
        if not tc.get("name"):  # a collection error is a testcase with no name
            res.collect_error = _tail(text)
        else:
            res.failed[tid] = _tail(text, 8)
    if res.collect_error or res.failed:
        res.ok = False
    out = r.stdout + r.stderr
    if r.returncode == 2 and not res.collect_error:
        res.collect_error = _tail(out)
        res.ok = False
    return res


# ---------------------------------------------------------------- the transaction

def _count_asserts(text: str) -> int | None:
    """Count assert statements, pytest.raises, and unittest assert* calls in a Python test file."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None
    n = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            n += 1
        elif isinstance(node, ast.Call):
            fn = node.func
            if (isinstance(fn, ast.Attribute) and (fn.attr == "raises" or fn.attr.startswith("assert"))) or (
                isinstance(fn, ast.Name) and fn.id == "raises"
            ):
                n += 1
    return n


class EditCheck:
    """Baselines per file and test file, kept between edits of one run. `generation` is bumped by every kept
    edit, so a baseline is reused only while nothing else changed."""

    def __init__(self, root: Path, info: Callable[[str], None] | None = None, top: Path | None = None, ui=None):
        self.root, self.ui = root, ui
        self.top = top or root   # mentat's folder, which the paths in messages start from
        self.info = info or (lambda _t: None)
        self.cancel: threading.Event | None = None  # Stop
        self.generation = 0
        self._tests: dict[Path, tuple[int, Result]] = {}
        self._spent: dict[Path, float] = {}
        self._left: set[Path] = set()    # test files that run only in the checks at the end
        self.reverted: list[dict] = []   # {path, why} for the summary's facts
        self.kept = 0
        self.last_warning = ""           # non-fatal test failure note attached to the kept edit result

    def _run(self, tf: Path) -> Result:
        t0 = time.monotonic()
        res = run_tests(self.root, tf, self.cancel, self.ui, self.top)
        self._spent[tf] = self._spent.get(tf, 0) + time.monotonic() - t0
        if self._spent[tf] > TEST_BUDGET:
            self._leave(tf, f"has taken over {TEST_BUDGET} s by now")
        return res

    def _leave(self, tf: Path, why: str) -> None:
        if tf not in self._left:
            self._left.add(tf)
            self.info(f"(edit check: {tf.relative_to(self.top).as_posix()} {why}, so it now waits for the checks at the end)")

    def _baseline_tests(self, tf: Path) -> Result:
        hit = self._tests.get(tf)
        if hit and hit[0] == self.generation:
            return hit[1]
        self.info(f"→ edit check: baseline {tf.relative_to(self.top).as_posix()}")
        res = self._run(tf)
        if self.cancel is None or not self.cancel.is_set():  # a stopped run says nothing about the file
            self._tests[tf] = (self.generation, res)
            if res.error:
                self._leave(tf, res.error)
        return res

    def _new_module(self, path: Path) -> Result:
        """A new module must import if its package does (so `import ssh_mod` in a new file is caught too)."""
        if module_name(self.root, path) is None:
            return Result(ok=None)
        return import_check(self.root, path.parent / "__init__.py", self.cancel, self.ui, self.top)

    def before(self, path: Path, old: str | None) -> dict:
        """Measure the file as it is now, before the write."""
        state: dict = {"compile": compile_error(path, old) if old is not None else "",
                       "import": import_check(self.root, path, self.cancel, self.ui, self.top) if old is not None else self._new_module(path),
                       "asserts": _count_asserts(old) if (old is not None and is_test_file(path)) else None,
                       "ruff": {(c, m) for c, m, _ in ruff_findings(self.root, path, old, self.ui, self.top)} if old is not None else set(),
                       "exports": missing_exports(path, old) if old is not None else set(),
                       "tests": None, "test_file": None}
        tf = nearest_tests(self.root, path)   # for an existing test file: itself (does it still collect?)
        if tf is not None and tf not in self._left:
            state["test_file"] = tf
            state["tests"] = self._baseline_tests(tf)
        return state

    def after(self, path: Path, new: str, state: dict) -> str:
        """'' when the edit is kept (any failing unit tests or soft ruff warnings go into `self.last_warning`),
        else the facts of what it broke (syntax, import, ruff hard error, missing export, collection error, or
        deleted test assertions) so the caller undoes it."""
        self.last_warning = ""
        rel = path.relative_to(self.top).as_posix() if self.top in path.parents else path.name
        err = compile_error(path, new)
        if err and not state["compile"]:
            return f"{rel} no longer compiles: {err}"
        if state.get("asserts") is not None and not err:
            now_asserts = _count_asserts(new)
            if now_asserts is not None and now_asserts < state["asserts"]:
                dropped = state["asserts"] - now_asserts
                return (f"{rel} dropped {dropped} existing assertion{'s' if dropped > 1 else ''} "
                        f"({state['asserts']} -> {now_asserts}); keep existing test coverage intact")
        if state["import"].ok and not err:
            now = import_check(self.root, path, self.cancel, self.ui, self.top)
            if now.ok is False:
                return f"`import {module_name(self.root, path)[0]}` worked before and fails now:\n{now.error}"
        if not err and not state["compile"] and path.suffix == ".py":
            new_missing = missing_exports(path, new) - set(state.get("exports") or set())
            if new_missing:
                names = ", ".join(sorted(new_missing)[:5])
                return f"{rel} lists undefined name(s) in `__all__`: {names}"
            base_ruff = set(state.get("ruff") or set())
            new_ruff = [(c, m, ln) for c, m, ln in ruff_findings(self.root, path, new, self.ui, self.top) if (c, m) not in base_ruff]
            hard = [(c, m, ln) for c, m, ln in new_ruff if c.startswith("E9") or c in RUFF_HARD_CODES]
            if hard:
                detail = "\n".join(f"  line {ln}: {c} {m}" for c, m, ln in hard[:4])
                return f"{rel} introduced ruff error(s):\n{detail}"
            if new_ruff:
                detail = "; ".join(f"line {ln}: {c} {m}" for c, m, ln in new_ruff[:3])
                self.last_warning = f"\nRuff warning ({rel}): {detail}"
        tf = state["test_file"] if path.suffix == ".py" else None
        if tf is None and is_test_file(path) and path.is_file():
            tf = path    # a new test file: it must at least collect
        if tf is not None and tf not in self._left and not err:
            before = state["tests"] or Result(ok=None)
            self.info(f"→ edit check: {tf.relative_to(self.top).as_posix()}")
            now = self._run(tf)
            trel = tf.relative_to(self.top).as_posix()
            if now.ok is not None:
                if now.collect_error and not before.collect_error:
                    return f"{trel} no longer runs (collection error):\n{now.collect_error}"
                if tf != path:
                    broke = sorted(t for t in before.passed if t in now.failed)
                    if broke:
                        names = ", ".join(t.split("::")[-1] for t in broke[:5]) + (f" and {len(broke) - 5} more"
                                                                                  if len(broke) > 5 else "")
                        self.last_warning += (
                            f"\nTests failing after edit ({trel}): {names}\n{now.failed[broke[0]]}\n"
                            "Fix the code or update obsolete test mocks.")
                        kept_base = Result(ok=now.ok, error=now.error, passed=now.passed | set(broke),
                                           failed={k: v for k, v in now.failed.items() if k not in broke},
                                           collect_error=now.collect_error)
                        self._tests[tf] = (self.generation + 1, kept_base)
                    else:
                        self._tests[tf] = (self.generation + 1, now)
                else:
                    self._tests[tf] = (self.generation + 1, now)
            elif before.ok is not None and now.error:   # the edit after this one is held against the last result there was
                self.last_warning += f"\n{trel} finished before this edit. After it, it {now.error}."
                self._tests[tf] = (self.generation + 1, before)
        self.generation += 1
        self.kept += 1
        return ""

    def note(self, rel: str, why: str) -> str:
        lines = [ln.strip() for ln in why.strip().splitlines() if ln.strip()]
        short = lines[0].rstrip(":") + (f" ({lines[-1]})" if len(lines) > 1 else "")
        self.reverted.append({"path": rel, "why": short[:200]})
        return (f"REVERTED: mentat undid this edit to {rel}, because {why}\n"
                f"The file is back exactly as it was before the edit. Make a smaller edit that keeps it working.")
