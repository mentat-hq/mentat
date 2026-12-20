"""Verify and repair (#75): after the worker's edits, run the project's checks with no setup.

Checks are found from the project itself: `.mentat/checks` (one command per line) wins; otherwise
syntax checks for the changed files (py_compile, node --check), pytest when the project has tests,
and package.json lint/typecheck/test scripts when JS/TS changed. Commands are the safe test/lint kind
that mentat already runs without asking.
"""

from __future__ import annotations

import json
import shlex
import shutil
from pathlib import Path

MAX_TRIES = 3          # repair rounds before giving up
OUTPUT_TAIL = 3000     # characters of failing output sent back to the model

PY_SUFFIXES = (".py",)
JS_SUFFIXES = (".js", ".mjs", ".cjs")
TS_SUFFIXES = (".ts", ".tsx", ".jsx")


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


def _has_xdist(root: Path) -> bool:
    return 'name = "pytest-xdist"' in _read(root / "uv.lock") and "pytest-xdist" in _read(root / "pyproject.toml")


def _has_pytest(root: Path) -> bool:
    if (root / "pytest.ini").is_file() or (root / "conftest.py").is_file():
        return True
    if "pytest" in _read(root / "pyproject.toml") or "pytest" in _read(root / "setup.cfg"):
        return True
    tests = root / "tests"
    return tests.is_dir() and any(tests.glob("test_*.py"))


def passed(result: str) -> bool:
    return result.startswith("exit code 0")


def failure_note(failures: list[tuple[str, str]], tries_left: int) -> str:
    parts = ["(Automatic note from mentat, not the person.) mentat ran the project's checks after your edits "
             "and some FAILED, so the task is not done yet:"]
    for label, out in failures:
        tail = out if len(out) <= OUTPUT_TAIL else "...(cut)...\n" + out[-OUTPUT_TAIL:]
        parts.append(f"--- {label} ---\n{tail}")
    parts.append("Fix the cause (not the test, unless the test is wrong), then reply again. "
                 f"mentat re-runs the checks; {tries_left} more tr{'y' if tries_left == 1 else 'ies'} before it stops.")
    return "\n".join(parts)
