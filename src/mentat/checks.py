"""Verify and repair (#75): after the worker's edits, run the project's checks with no setup.

Checks are found from the project itself: `.mentat/checks` (one command per line) wins; otherwise
syntax checks for the changed files (py_compile, node --check), pytest when the project has tests,
and package.json lint/typecheck/test scripts when JS/TS changed. Commands are the safe test/lint kind
that mentat already runs without asking.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
import json
import os
import re
import shlex
import shutil
import subprocess
import time
from pathlib import Path

from . import links, projects, sietch, skipped, worktrees

MAX_TRIES = 3          # repair rounds before giving up
OUTPUT_TAIL = 3000     # characters of failing output sent back to the model

PY_SUFFIXES = (".py",)
JS_SUFFIXES = (".js", ".mjs", ".cjs")
TS_SUFFIXES = (".ts", ".tsx", ".jsx")


def deadline_low(started: float, now: float | None = None) -> bool:
    """#649: True when MENTAT_DEADLINE (epoch seconds, set by the bench runner) leaves less than a quarter of
    the time this run had when it started (measured from `started`, so a bit under 25% of the bench's own limit),
    so a late retry worker or full-suite run would only run into the wall."""
    try:
        deadline = float(os.environ.get("MENTAT_DEADLINE") or 0)
    except ValueError:
        return False
    if deadline <= 0:
        return False
    now = time.time() if now is None else now
    return deadline - now < 0.25 * max(deadline - started, 0.0)


def _q(paths: list[str]) -> str:
    return " ".join(shlex.quote(p) for p in paths)


def detect(root: Path, changed: list[str], scoped: bool = False) -> list[tuple[str, str]]:
    """(label, command) pairs to run for these changed files (paths relative to root).
    When scoped=True, narrow pytest to the nearest test files for `changed` (falling back to the full suite
    when none match) so unrelated failures elsewhere in the repo don't trap a worker at done (#528)."""
    custom = root / ".mentat" / "checks"
    if custom.is_file():
        out = []
        for ln in custom.read_text(errors="replace").splitlines():
            ln = ln.strip()
            if ln and not ln.startswith("#"):
                out.append((ln.split()[0] if len(ln) < 40 else ln[:40], ln))
        return out
    own = projects.split(root, changed)
    if any(own):   # a folder of projects: each one's checks, run in it
        return [(projects.label_in(name, label) if name else label, projects.command_in(name, cmd) if name else cmd)
                for name, files in own.items()
                for label, cmd in detect(root / name, files, scoped)]
    existing = [c for c in changed if (root / c).is_file()]
    py = [c for c in existing if c.endswith(PY_SUFFIXES)]
    js = [c for c in existing if c.endswith(JS_SUFFIXES)]
    ts = [c for c in existing if c.endswith(TS_SUFFIXES)]
    checks: list[tuple[str, str]] = []
    if py:
        checks.append(("python syntax", f"python3 -m py_compile {_q(py)}"))
    if js and shutil.which("node"):
        for f in js[:10]:
            checks.append((f"node --check {Path(f).name}", f"node --check {shlex.quote(f)}"))
    if py and _has_pytest(root):
        use_uv = (root / "uv.lock").is_file() and bool(shutil.which("uv"))
        if use_uv:
            dev = " --group dev" if "[dependency-groups]" in _read(root / "pyproject.toml") else ""
            base = f"uv run{dev} pytest -q -x"
        else:
            base = "python3 -m pytest -q -x"
        targets: list[str] = []
        if scoped:
            from . import focused
            targets = focused.test_files(root, py)
        if use_uv and (not targets or len(targets) > 1) and _has_xdist(root):
            base += " -n auto --dist worksteal"
        if not targets and not any(Path(c).name in ("cli.py", "test_cli.py", "test_cli_e2e.py") for c in existing):
            for node in _non_tty_deselect_nodes(root):
                base += f" --deselect {shlex.quote(node)}"
        checks.append(("pytest", f"{base} {_q(targets)}" if targets else base))
    if (js or ts) and (root / "package.json").is_file() and shutil.which("npm"):
        try:
            scripts = json.loads(_read(root / "package.json") or "{}").get("scripts") or {}
        except json.JSONDecodeError:
            scripts = {}
        for name in ("lint", "typecheck", "test"):
            body = str(scripts.get(name) or "")
            if body and "watch" not in body and "echo \"Error: no test specified\"" not in body:
                checks.append((f"npm {name}", "npm test" if name == "test" else f"npm run {name}"))
    return checks


def _read(p: Path) -> str:
    try:
        return p.read_text(errors="replace")
    except OSError:
        return ""


_NON_TTY_DESELECT = "test_terminal_ctrl_c_stops_a_reply_and_keeps_the_session"


def _non_tty_deselect_nodes(root: Path) -> list[str]:
    """Interactive Ctrl-C pty test node ids present in root that fail under non-TTY subprocesses."""
    nodes: list[str] = []
    for name in ("test_cli.py", "test_cli_e2e.py"):
        fp = root / "tests" / name
        if fp.is_file() and _NON_TTY_DESELECT in _read(fp):
            nodes.append(f"tests/{name}::{_NON_TTY_DESELECT}")
    return nodes


def _has_xdist(root: Path) -> bool:
    return 'name = "pytest-xdist"' in _read(root / "uv.lock") and "pytest-xdist" in _read(root / "pyproject.toml")


def _has_pytest(root: Path) -> bool:
    if (root / "pytest.ini").is_file() or (root / "conftest.py").is_file():
        return True
    if "pytest" in _read(root / "pyproject.toml") or "pytest" in _read(root / "setup.cfg"):
        return True
    tests = root / "tests"
    return tests.is_dir() and any(tests.glob("test_*.py"))


def _venv_env(ws, project: str = "") -> dict[str, str]:
    """What goes in front of PATH (and PYTHONPATH, so a worktree tests its own code) to make `python3 -m pytest` use
    the project's .venv.

    The command itself stays the allowlisted `python3 -m pytest`, so nothing new is asked, and the model's own
    commands never get this PATH (#827). `project` is its folder in ws.root. {} when no .venv of the project has pytest."""
    here = ws.root / project
    for home in dict.fromkeys(h / project for h in (ws.root, ws.home) if h):
        bin_dir = home / ".venv" / "bin"
        if (bin_dir / "python3").exists() and any((home / ".venv").glob("lib/python*/site-packages/pytest/__init__.py")):
            env = {"PATH": str(bin_dir)}
            if home != here:   # the checkout's .venv may hold an editable install of the checkout's code
                own = [str(d) for d in (here / "src", here) if d.is_dir()]
                env["PYTHONPATH"] = os.pathsep.join(own)
            return env
    return {}


NO_PYTEST = re.compile(r"^(?:\S*python\S*: No module named pytest|error: Failed to spawn: `pytest`)\s*$", re.M)
TESTS_RAN = re.compile(r"\b\d+ (?:passed|failed|errors?|skipped)\b")   # a test may print that line itself


def run(ws, label: str, cmd: str) -> str:
    """One check's result. A pytest that isn't installed is "NOT RUN", never a failure for the model to fix."""
    project, bare = projects.command_of(cmd)
    kind = projects.label_of(label)[1]
    ws.check_env = _venv_env(ws, project) if kind == "pytest" and bare.startswith("python3 ") else {}
    try:
        result = skipped.call(ws.ui, lambda *_: ws.run_command(cmd, timeout=300), "run_command", {"command": cmd})
        again = result.rsplit("\n\nAfter asking: ", 1)[-1]   # the sandbox stopped a write, so it ran once more outside
        if again.startswith(("exit code 0", "FAILED (exit code")):
            result = again
        if kind == "pytest":
            ws.check_zones = ws.ran_in
    finally:
        ws.check_env = {}
    if kind == "pytest" and not passed(result) and NO_PYTEST.search(result) and not TESTS_RAN.search(result):
        from . import prtext
        seen = prtext.check_label(cmd)
        ws.checks_seen.pop(projects.label_in(project, seen) if project else seen, None)   # not a failed test run either
        return "NOT RUN: pytest isn't installed for this project\n" + result
    return result


def passed(result: str) -> bool:
    return result.startswith("exit code 0")


_NAMED_FAILURE = re.compile(r"^(?:FAILED|ERROR) \S", re.M)
_PROGRESS = re.compile(r"^([.sxXFE]+)\s*(?:\[\s*\d+%\])?$", re.M)   # pytest -q while it runs


def leave_unfinished(ws, actions: list[dict], fails: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """`fails` without a run of all tests that only ran out of time, when tests have passed since the last edit.

    They name no failing test, so there is nothing to fix: #311's worker had its fix, its passing tests and its PR
    after 4 minutes, was told "some FAILED", and chased that until the person pressed Stop. The report says it instead."""
    left = []
    for label, out in fails:
        if not ws.tests_passed(projects.label_of(label)[0]) or projects.label_of(label)[1] not in ("pytest", "npm test") \
                or not out.startswith("TIMED OUT") or _NAMED_FAILURE.search(out):
            left.append((label, out))
            continue
        marks = "".join(_PROGRESS.findall(out))
        bad = [f"{n} {word}" for n, word in ((marks.count("F"), "failed"), (marks.count("E"), "had errors")) if n]
        for entry in reversed(actions):
            if entry.get("what") == f"check: {label}" and entry.get("status") == "timed out":
                entry.update(what=f"check: all of {label}", status="unfinished",
                             detail="NOT FINISHED: " + out.split(":", 1)[0].lower()
                             + (f", {' and '.join(bad)} in its last output" if bad else ""))
                break
    return left


def failure_note(failures: list[tuple[str, str]], tries_left: int) -> str:
    parts = ["(Automatic note from mentat, not the person.) mentat ran the project's checks after your edits "
             "and some FAILED, so the task is not done yet:"]
    for label, out in failures:
        tail = out if len(out) <= OUTPUT_TAIL else "...(cut)...\n" + out[-OUTPUT_TAIL:]
        parts.append(f"--- {label} ---\n{tail}")
    parts.append("Fix the cause (not the test, unless the test is wrong), then reply again. "
                 f"mentat re-runs the checks; {tries_left} more tr{'y' if tries_left == 1 else 'ies'} before it stops.")
    return "\n".join(parts)


_LOWER_MOD_RX = re.compile(r"^[a-z_][a-z0-9_]*$")
_TYPE_ALIAS = getattr(ast, "TypeAlias", None)
_MATCH = getattr(ast, "Match", None)
_TRY_STAR = getattr(ast, "TryStar", ast.Try)
_BRIEF_STOP_RX = re.compile(
    r"\n\n(?:Orchestrator notes:|Located code & tests \(verified on disk before Turn 1\):"
    r"|The accepted plan|A previous worker|Previous worker left failing checks:"
    r"|Earlier workers on this request|\(Automatic note from mentat)"
)
_LOCATED_TAIL_RX = re.compile(
    r"\n\nLocated code & tests \(verified on disk before Turn 1\):.*",
    re.DOTALL,
)
_NEGATION_END_RX = re.compile(
    r"(?:\b(?:remov(?:e|ing|ed)|delet(?:e|ing|ed)|drop(?:ping|ped)?|inlin(?:e|ing|ed)"
    r"|renam(?:e|ing|ed)|replac(?:e|ing|ed)|without|instead\s+of)"
    r"|\b(?:do\s+not|don't|never|avoid)(?:\s+(?:add(?:ing)?|expos(?:e|ing)|export(?:ing)?|creat(?:e|ing)|defin(?:e|ing)|implement(?:ing)?|us(?:e|ing)|call(?:ing)?))?)"
    r"(?:\s+(?:the|a|an|any|old|legacy|deprecated|unused|existing|module|function|helper|method|symbol|constant|export))*\s*$",
    re.IGNORECASE,
)


@dataclass
class _ModuleSymbols:
    top_level: set[str] = field(default_factory=set)
    class_methods: dict[str, list[str]] = field(default_factory=dict)
    dataclass_fields: set[tuple[str, str]] = field(default_factory=set)
    nested_defs: dict[str, list[str]] = field(default_factory=dict)
    type_checking_syms: set[str] = field(default_factory=set)


def _extract_user_request(request: str) -> str:
    """Strip orchestrator brief / located-code framing so only the original user request is scanned."""
    marker = "Original request:\n"
    if marker in request:
        body = request.split(marker, 1)[1]
        m = _BRIEF_STOP_RX.search(body)
        return body[: m.start()] if m else body
    return _LOCATED_TAIL_RX.sub("", request)


def _extract_affirmative_refs(user_req: str) -> list[tuple[str | None, str, str]]:
    """Extract module refs from user_req, skipping refs preceded by removal/negation phrases."""
    from . import localise

    valid = set(localise.extract_module_refs(user_req))
    if not valid:
        return []
    affirmative: set[tuple[str | None, str, str]] = set()
    ordered: list[tuple[str | None, str, str]] = []
    for m in localise._MOD_REF_RX.finditer(user_req):
        ref = (m.group(1), m.group(2), m.group(3))
        if ref not in valid:
            continue
        if ref not in ordered:
            ordered.append(ref)
        prefix = user_req[max(0, m.start() - 60) : m.start()]
        clause = re.split(r"[.!?;,\n`]", prefix)[-1]
        if not _NEGATION_END_RX.search(clause):
            affirmative.add(ref)
    return [ref for ref in ordered if ref in affirmative]


def _target_names(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, (ast.Tuple, ast.List)):
        out: list[str] = []
        for elt in node.elts:
            out.extend(_target_names(elt))
        return out
    if isinstance(node, ast.Starred):
        return _target_names(node.value)
    return []


def _all_string_literals(value: ast.AST | None) -> list[str]:
    if isinstance(value, (ast.List, ast.Tuple, ast.Set)):
        return [elt.value for elt in value.elts if isinstance(elt, ast.Constant) and isinstance(elt.value, str)]
    if isinstance(value, ast.BinOp) and isinstance(value.op, ast.Add):
        return _all_string_literals(value.left) + _all_string_literals(value.right)
    return []


def _is_type_checking_guard(test: ast.expr) -> bool:
    if isinstance(test, ast.Name) and test.id == "TYPE_CHECKING":
        return True
    if isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING":
        return True
    return False


def _is_dataclass(node: ast.ClassDef) -> bool:
    for dec in node.decorator_list:
        fn = dec.func if isinstance(dec, ast.Call) else dec
        if (isinstance(fn, ast.Name) and fn.id == "dataclass") or (
            isinstance(fn, ast.Attribute) and fn.attr == "dataclass"
        ):
            return True
    return False


def _collect_nested_defs(fn_node: ast.FunctionDef | ast.AsyncFunctionDef, nested: dict[str, list[str]]) -> None:
    for node in ast.walk(fn_node):
        if node is fn_node:
            continue
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            owners = nested.setdefault(node.name, [])
            if fn_node.name not in owners:
                owners.append(fn_node.name)


def _collect_binding_names(stmts: list[ast.stmt], target: set[str]) -> None:
    """Collect symbol names bound in a statement block (used for TYPE_CHECKING blocks)."""
    for stmt in stmts:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            target.add(stmt.name)
        elif isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                target.update(_target_names(tgt))
        elif isinstance(stmt, (ast.AnnAssign, ast.AugAssign)) and isinstance(stmt.target, ast.Name):
            target.add(stmt.target.id)
        elif _TYPE_ALIAS is not None and isinstance(stmt, _TYPE_ALIAS) and isinstance(stmt.name, ast.Name):
            target.add(stmt.name.id)
        elif isinstance(stmt, ast.Import):
            for alias in stmt.names:
                target.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(stmt, ast.ImportFrom):
            for alias in stmt.names:
                if alias.name != "*":
                    target.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(stmt, ast.If):
            _collect_binding_names(stmt.body, target)
            _collect_binding_names(stmt.orelse, target)
        elif isinstance(stmt, (ast.Try, _TRY_STAR)):
            _collect_binding_names(stmt.body, target)
            for handler in stmt.handlers:
                _collect_binding_names(handler.body, target)
            _collect_binding_names(stmt.orelse, target)
            _collect_binding_names(stmt.finalbody, target)


def _ast_symbols(tree: ast.Module) -> _ModuleSymbols:
    """Collect module top-level exports, direct class members, dataclass fields, and nested defs."""
    syms = _ModuleSymbols()

    def _record_cls(name: str, cls_name: str) -> None:
        owners = syms.class_methods.setdefault(name, [])
        if cls_name not in owners:
            owners.append(cls_name)

    def _collect(stmts: list[ast.stmt]) -> None:
        for stmt in stmts:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                syms.top_level.add(stmt.name)
                if stmt.name == "__getattr__":
                    syms.top_level.add("*")
                _collect_nested_defs(stmt, syms.nested_defs)
            elif isinstance(stmt, ast.ClassDef):
                syms.top_level.add(stmt.name)
                dc = _is_dataclass(stmt)
                for member in stmt.body:
                    if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        _record_cls(member.name, stmt.name)
                    elif isinstance(member, ast.Assign):
                        for tgt in member.targets:
                            for name in _target_names(tgt):
                                _record_cls(name, stmt.name)
                    elif isinstance(member, ast.AnnAssign) and isinstance(member.target, ast.Name):
                        name = member.target.id
                        _record_cls(name, stmt.name)
                        if dc and name.islower():
                            syms.dataclass_fields.add((name, stmt.name))
                    elif _TYPE_ALIAS is not None and isinstance(member, _TYPE_ALIAS) and isinstance(member.name, ast.Name):
                        _record_cls(member.name.id, stmt.name)
            elif isinstance(stmt, ast.Assign):
                for tgt in stmt.targets:
                    for name in _target_names(tgt):
                        syms.top_level.add(name)
                    if isinstance(tgt, ast.Name) and tgt.id == "__all__":
                        syms.top_level.update(_all_string_literals(stmt.value))
            elif isinstance(stmt, ast.AugAssign) and isinstance(stmt.target, ast.Name):
                syms.top_level.add(stmt.target.id)
                if stmt.target.id == "__all__":
                    syms.top_level.update(_all_string_literals(stmt.value))
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                syms.top_level.add(stmt.target.id)
                if stmt.target.id == "__all__":
                    syms.top_level.update(_all_string_literals(stmt.value))
            elif _TYPE_ALIAS is not None and isinstance(stmt, _TYPE_ALIAS) and isinstance(stmt.name, ast.Name):
                syms.top_level.add(stmt.name.id)
            elif isinstance(stmt, ast.Import):
                for alias in stmt.names:
                    syms.top_level.add(alias.asname or alias.name.split(".")[0])
            elif isinstance(stmt, ast.ImportFrom):
                for alias in stmt.names:
                    syms.top_level.add("*" if alias.name == "*" else (alias.asname or alias.name.split(".")[0]))
            elif isinstance(stmt, ast.If):
                if _is_type_checking_guard(stmt.test):
                    _collect_binding_names(stmt.body, syms.type_checking_syms)
                    _collect(stmt.orelse)
                elif (
                    isinstance(stmt.test, ast.UnaryOp)
                    and isinstance(stmt.test.op, ast.Not)
                    and _is_type_checking_guard(stmt.test.operand)
                ):
                    _collect(stmt.body)
                    _collect_binding_names(stmt.orelse, syms.type_checking_syms)
                else:
                    _collect(stmt.body)
                    _collect(stmt.orelse)
            elif isinstance(stmt, (ast.Try, _TRY_STAR)):
                _collect(stmt.body)
                for handler in stmt.handlers:
                    _collect(handler.body)
                _collect(stmt.orelse)
                _collect(stmt.finalbody)
            elif isinstance(stmt, (ast.With, ast.AsyncWith)):
                _collect(stmt.body)
            elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
                _collect(stmt.body)
                _collect(stmt.orelse)
            elif _MATCH is not None and isinstance(stmt, _MATCH):
                for case in stmt.cases:
                    _collect(case.body)

    _collect(tree.body)
    return syms


def _head_class_attrs(tree: ast.Module) -> set[str]:
    """All class members plus any self/cls/super() attribute references across all ClassDef nodes."""
    attrs: set[str] = set()
    for cls_node in ast.walk(tree):
        if not isinstance(cls_node, ast.ClassDef):
            continue
        for member in cls_node.body:
            if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                attrs.add(member.name)
            elif isinstance(member, ast.Assign):
                for tgt in member.targets:
                    attrs.update(_target_names(tgt))
            elif isinstance(member, ast.AnnAssign) and isinstance(member.target, ast.Name):
                attrs.add(member.target.id)
            elif _TYPE_ALIAS is not None and isinstance(member, _TYPE_ALIAS) and isinstance(member.name, ast.Name):
                attrs.add(member.name.id)
        for node in ast.walk(cls_node):
            if not isinstance(node, ast.Attribute):
                continue
            val = node.value
            if isinstance(val, ast.Name) and val.id in {"self", "cls"}:
                attrs.add(node.attr)
            elif isinstance(val, ast.Call) and isinstance(val.func, ast.Name) and val.func.id == "super":
                attrs.add(node.attr)
    return attrs


def _git_base_text(root: Path, base_ref: str, rel: str) -> str | None:
    try:
        proc = subprocess.run(
            sietch.git_words(("show", f"{base_ref}:./{Path(rel).name}"), (root / rel).parent),
            cwd=(root / rel).parent,   # its own repository, which root may only hold
            capture_output=True,
            text=True,
            errors="replace",
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout if proc.returncode == 0 else None


def _record_export_action(agent: object | None, problems: list[str]) -> None:
    if agent is None:
        return
    actions = getattr(agent, "actions", None)
    if not isinstance(actions, list):
        return
    if problems:
        actions.append({
            "kind": "command",
            "what": "check: module exports",
            "status": "failed",
            "detail": problems[0][:80],
        })
        return
    last_st = next(
        (x.get("status") for x in reversed(actions) if isinstance(x, dict) and x.get("what") == "check: module exports"),
        None,
    )
    if last_st == "failed":
        actions.append({
            "kind": "command",
            "what": "check: module exports",
            "status": "ok",
            "detail": "ok",
        })


def verify_exports(
    root: Path,
    request: str,
    changed: list[str],
    agent: object | None = None,
) -> list[tuple[str, str]]:
    """Verify top-level module exports referenced as ``<mod>.<sym>`` in the request (#606). In a folder of links: in each project."""
    if not changed or not request:
        return []

    user_req = _extract_user_request(request)
    refs = _extract_affirmative_refs(user_req)
    if not refs:
        _record_export_action(agent, [])
        return []

    wt = getattr(getattr(agent, "ws", None), "worktree", None) if agent is not None else None
    if links.of(Path(root)):
        trees = wt.trees if isinstance(wt, worktrees.Trees) else {}
        problems = [f"In {name}: {p}" for name, files in projects.split(Path(root), changed).items() if name
                    for p in _export_problems(Path(root) / name, user_req, refs, files, agent, trees.get(name))]
    else:
        problems = _export_problems(Path(root), user_req, refs, changed, agent, wt)
    _record_export_action(agent, problems)
    return [("module exports", "\n".join(problems))] if problems else []


def _export_problems(root: Path, user_req: str, refs: list, changed: list[str], agent: object | None, wt: object | None) -> list[str]:
    from . import localise

    root = root.resolve()
    py_rel_files = [fp.relative_to(root).as_posix() for fp in localise._iter_py_files(root)]
    changed_norm = [c.replace("\\", "/").removeprefix("./") for c in changed]
    changed_py = list(dict.fromkeys(c for c in changed_norm if c.endswith(".py")))

    undo_base: dict[str, str | None] = {}
    if agent is not None:
        ws = getattr(agent, "ws", None)
        undo = getattr(ws, "undo", None) or []
        cps = getattr(agent, "checkpoints", None) or []
        start = cps[-1][1] if cps else 0
        for item in undo[start:]:
            try:
                p, old = item
                rel_p = Path(p).resolve().relative_to(root).as_posix()
            except (TypeError, ValueError, OSError):
                continue
            if rel_p not in undo_base:
                undo_base[rel_p] = old

    base_ref = wt.base if (wt is not None and getattr(wt, "base", None)) else "HEAD"

    cur_cache: dict[str, _ModuleSymbols | None] = {}
    base_cache: dict[str, tuple[_ModuleSymbols, set[str]]] = {}

    resolved_root = root.resolve()

    def _parse_cur(rel: str) -> _ModuleSymbols | None:
        if rel not in cur_cache:
            fp = root / rel
            if not fp.is_file() or fp.is_symlink() or resolved_root not in fp.resolve().parents:
                cur_cache[rel] = None
            else:
                try:
                    cur_cache[rel] = _ast_symbols(ast.parse(fp.read_text(errors="replace"), filename=rel))
                except (OSError, SyntaxError):
                    cur_cache[rel] = None
        return cur_cache[rel]

    def _parse_base(rel: str) -> tuple[_ModuleSymbols, set[str]]:
        if rel not in base_cache:
            if rel in undo_base:
                base_src = undo_base[rel]
            else:
                base_src = _git_base_text(root, base_ref, rel)
            if base_src is not None:
                try:
                    tree = ast.parse(base_src, filename=rel)
                    base_cache[rel] = (_ast_symbols(tree), _head_class_attrs(tree))
                except SyntaxError:
                    base_cache[rel] = (_ModuleSymbols(), set())
            else:
                base_cache[rel] = (_ModuleSymbols(), set())
        return base_cache[rel]

    problems: list[str] = []
    for pkg, mod, sym in refs:
        if pkg is None and _LOWER_MOD_RX.match(sym) and localise.resolve_module_file(root, mod, sym, py_rel_files):
            continue
        rel = localise.resolve_module_file(root, pkg, mod, py_rel_files)
        if not rel:
            continue
        cur = _parse_cur(rel)
        if cur is None:
            continue
        if sym in cur.top_level or "*" in cur.top_level:
            continue
        base_syms, base_cls_attrs = _parse_base(rel)
        if sym in (base_syms.top_level | base_cls_attrs):
            continue

        ref_name = f"{pkg}.{mod}.{sym}" if pkg else f"{mod}.{sym}"

        # 1. Newly added on a class in rel (excluding lowercase dataclass fields & explicit <Cls>.<sym>).
        cls_owners = [
            cls_name
            for cls_name in cur.class_methods.get(sym, ())
            if (sym, cls_name) not in cur.dataclass_fields
            and not re.search(rf"\b{re.escape(cls_name)}\.{re.escape(sym)}\b", user_req)
        ]
        if cls_owners:
            problems.append(
                f"Module {rel} has no top-level `{sym}` (found on class {', '.join(cls_owners)} instead); "
                f"the request specifies `{ref_name}` at module level."
            )
            continue

        # 2. Newly added prefixed (<mod>_<sym>) or private (_<sym>) at top-level in rel.
        prefixed = f"{mod}_{sym}"
        private = f"_{sym}" if not sym.startswith("_") else ""
        if prefixed in cur.top_level and prefixed not in base_syms.top_level:
            problems.append(
                f"Module {rel} has no top-level `{sym}` (found `{prefixed}` instead); "
                f"the request specifies `{ref_name}`."
            )
            continue
        if private and private in cur.top_level and private not in base_syms.top_level:
            problems.append(
                f"Module {rel} has no top-level `{sym}` (found `{private}` instead); "
                f"the request specifies `{ref_name}`."
            )
            continue

        # 3. Newly defined as a nested def/class inside a top-level function in rel.
        nested_owners = cur.nested_defs.get(sym, ())
        if nested_owners and sym not in base_syms.nested_defs:
            problems.append(
                f"Module {rel} has no top-level `{sym}` (found nested inside `{', '.join(nested_owners)}` instead); "
                f"the request specifies `{ref_name}` at module level."
            )
            continue

        # 4. Newly imported/defined only under `if TYPE_CHECKING:` in rel (missing runtime export).
        if sym in cur.type_checking_syms and sym not in base_syms.type_checking_syms:
            problems.append(
                f"Module {rel} has no runtime top-level `{sym}` (only defined under `if TYPE_CHECKING:`); "
                f"the request specifies `{ref_name}`."
            )
            continue

        # 5. Missing re-export: newly defined in another changed .py file.
        for other_rel in changed_py:
            if other_rel == rel:
                continue
            other_cur = _parse_cur(other_rel)
            if other_cur is None:
                continue
            other_base_syms, other_base_cls = _parse_base(other_rel)
            other_new = (other_cur.top_level | set(other_cur.class_methods)) - (
                other_base_syms.top_level | other_base_cls
            )
            if sym in other_new or prefixed in other_new:
                found_name = sym if sym in other_new else prefixed
                problems.append(
                    f"Module {rel} has no top-level `{sym}` (newly defined as `{found_name}` in {other_rel}); "
                    f"the request specifies `{ref_name}`."
                )
                break

    return problems
