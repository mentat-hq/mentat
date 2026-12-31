#!/usr/bin/env python3
"""Fast deterministic repo/PR guards that mechanicalize recurring review catches (<0.3s).

Checks:
1. mentat/* self-fix branch lock (cannot edit approved.json, catalog.json, workflows, AGENTS.md, rules.md, size caps)
2. UI mockup approval lock (editing approved.json or growing catalog.json exempt requires `ui-approved` label in CI)
3. Monotonic ratchets vs base (.mentat/agent-size.json max_lines never grows)
4. Default-OFF switch invariant (all switches.NAMES default to False with clean env)
5. Every experimental switch has an end date (switches.ENDS), at most two weeks out, not past and never moved later
6. Empty-string env-parse AST guard (flags int/float(os.environ.get(...)) without `or` fallback in src/ and bench/)
7. Personal-email privacy check on commits in base..HEAD
8. With --pr-body: a change that users get has a note in notes/, or the no-note label (scripts/release_notes.py)
"""
from __future__ import annotations

import argparse
import ast
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_notes  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MAX_TRIAL_DAYS = 14   # docs/self-hosting-benchmark.md, "Every experiment ends"
MENTAT_LOCKED = (
    "scripts/mockups/approved.json",
    "scripts/mockups/catalog.json",
    ".gitleaks.toml",
    "AGENTS.md",
    "scripts/ci_guards.py",
    ".mentat/rules.md",
)
MENTAT_LOCKED_PREFIXES = (".github/workflows/", ".github/actions/")
ALLOWED_EMAIL_RE = re.compile(
    r"(@users\.noreply\.github\.com$|@google\.com$|@anthropic\.com$|@local$|@mentat\.local$|@example\.com$)",
    re.I,
)


def _git(*args: str, cwd: Path = ROOT) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def check_mentat_branch_lock(branch: str, changed: list[str]) -> list[str]:
    if not branch.removeprefix("refs/heads/").startswith("mentat/"):
        return []
    bad = [
        f for f in changed
        if f in MENTAT_LOCKED
        or any(f.startswith(p) for p in MENTAT_LOCKED_PREFIXES)
        or (f.startswith(".mentat/") and f.endswith("-size.json"))
    ]
    if not bad:
        return []
    return [
        "REJECTED: mentat/* branch cannot edit protected governance/mockup files: "
        + ", ".join(bad)
        + ". Keep UI fidelity >= 90 against approved.json, or put new UI designs in scripts/mockups/proposals/."
    ]


def check_monotonic_ratchets(base_ref: str, changed: list[str], labels: set[str] | None = None,
                             cwd: Path = ROOT) -> list[str]:
    errs: list[str] = []
    if ".mentat/agent-size.json" in changed:
        old_raw = _git("show", f"{base_ref}:.mentat/agent-size.json", cwd=cwd)
        new_path = cwd / ".mentat/agent-size.json"
        if old_raw and new_path.is_file():
            old_max = int(json.loads(old_raw).get("max_lines", 0))
            new_max = int(json.loads(new_path.read_text()).get("max_lines", 0))
            if new_max > old_max:
                errs.append(f".mentat/agent-size.json max_lines grew ({old_max} -> {new_max}); ratchets may only shrink")
    if labels is not None:
        needs_ui_label = False
        if "scripts/mockups/approved.json" in changed:
            needs_ui_label = True
        if "scripts/mockups/catalog.json" in changed:
            old_raw = _git("show", f"{base_ref}:scripts/mockups/catalog.json", cwd=cwd)
            new_path = cwd / "scripts/mockups/catalog.json"
            if old_raw and new_path.is_file():
                old_ex = len((json.loads(old_raw).get("exempt") or {}))
                new_ex = len((json.loads(new_path.read_text()).get("exempt") or {}))
                if new_ex > old_ex:
                    needs_ui_label = True
        if needs_ui_label and "ui-approved" not in labels:
            errs.append("Editing approved.json or growing catalog.json exempt requires the `ui-approved` PR label")
    return errs


def check_switches_default_off() -> list[str]:
    sys.path.insert(0, str(ROOT / "src"))
    from mentat import switches
    errs: list[str] = []
    saved = {k: os.environ.pop(k) for k in list(os.environ) if k.startswith("MENTAT_")}
    try:
        for name in switches.NAMES:
            if switches.on(name):
                errs.append(f"Switch {name} defaults to ON; new/unproven switches must default OFF")
    finally:
        os.environ.update(saved)
    return errs


def _ends_in(source: str) -> dict[str, str]:
    """The ENDS dict in the text of a switches.py; {} when it has none."""
    for node in ast.parse(source).body:
        targets = node.targets if isinstance(node, ast.Assign) else [getattr(node, "target", None)]
        if any(getattr(t, "id", "") == "ENDS" for t in targets) and getattr(node, "value", None):
            try:
                return ast.literal_eval(node.value)
            except ValueError:   # not a plain dict on main: nothing to compare with
                return {}
    return {}


def check_switches_end(today: datetime.date | None = None, base: dict[str, str] | None = None) -> list[str]:
    """Every experimental switch has an end date at most two weeks out, never later than in `base` (main's ENDS)."""
    sys.path.insert(0, str(ROOT / "src"))
    from mentat import switches
    today = today or datetime.datetime.now(datetime.timezone.utc).date()
    errs: list[str] = []
    for name, end in switches.ENDS.items():
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", end):   # one form, so dates compare as text
                raise ValueError(end)
            left = (datetime.date.fromisoformat(end) - today).days
        except (TypeError, ValueError):
            errs.append(f"Switch {name}: end date {end!r} in switches.ENDS must be YYYY-MM-DD")
            continue
        if left < 0:
            errs.append(f"Switch {name} ended {end}: delete it (docs/switch-graveyard.md), or turn it on for good if "
                        "its test passed")
        elif left > MAX_TRIAL_DAYS:
            errs.append(f"Switch {name} ends {end}, {left} days away; the limit is {MAX_TRIAL_DAYS}")
        elif base and end > str(base.get(name, end)):
            errs.append(f"Switch {name}: its end date moved from {base[name]} to {end}; an end date never moves later")
    return errs


def check_empty_env_parse(paths: list[Path]) -> list[str]:
    """Flag int(os.environ.get(...)) / float(os.environ.get(...)) without an `or` fallback."""
    errs: list[str] = []
    for p in paths:
        if not p.is_file() or p.suffix != ".py":
            continue
        try:
            tree = ast.parse(p.read_text(errors="replace"), filename=str(p))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if not (isinstance(node.func, ast.Name) and node.func.id in ("int", "float") and node.args):
                continue
            arg0 = node.args[0]
            if isinstance(arg0, ast.Call) and isinstance(arg0.func, ast.Attribute) and arg0.func.attr == "get":
                src = ast.unparse(arg0.func.value)
                if src in ("os.environ", "environ", "env"):
                    rel = p.relative_to(ROOT) if p.is_relative_to(ROOT) else p
                    errs.append(f"{rel}:{node.lineno}: {node.func.id}({src}.get(...)) crashes on empty env var; use `or` fallback")
    return errs


def check_commit_emails(base_ref: str, cwd: Path = ROOT) -> list[str]:
    if not base_ref:
        return []
    raw = _git("log", "--no-merges", "--format=%H %ae", f"{base_ref}..HEAD", cwd=cwd)
    errs: list[str] = []
    for ln in raw.splitlines():
        parts = ln.strip().split(None, 1)
        if len(parts) == 2 and not ALLOWED_EMAIL_RE.search(parts[1]):
            errs.append(f"Commit {parts[0][:8]} uses personal email {parts[1]!r}; use repo-local noreply identity (e.g. <user>@users.noreply.github.com or mentat@mentat.local)")
    return errs


CLOSES_ISSUE_RE = re.compile(r"(close[sd]?|fix(e[sd])?|resolve[sd]?) +#[0-9]+", re.I)
REFS_ISSUE_RE = re.compile(r"(refs?|related to) +#[0-9]+", re.I)
LEFT_ON_ISSUE_RE = re.compile(r"left on #[0-9]+", re.I)


def check_pr_body(body: str, labels: set[str] | None = None) -> list[str]:
    """Validate PR body against .github/workflows/pr-issue-link.yml rules locally (<0.1s)."""
    if labels and "no-issue" in labels:
        return []
    if CLOSES_ISSUE_RE.search(body):
        return []
    if REFS_ISSUE_RE.search(body):
        if LEFT_ON_ISSUE_RE.search(body):
            return []
        return [
            "A 'Refs #N' PR must add a 'Left on #N: ...' line saying what remains, "
            "or use 'Closes #N' if this PR finishes it."
        ]
    return ["Add 'Closes #N' or 'Refs #N' to the PR body, or the no-issue label."]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pr-body", default=None, help="PR body text (or '-' for stdin) to validate issue-link rules")
    ap.add_argument("--label", action="append", default=[], help="PR label(s), repeatable or comma-separated")
    ap.add_argument("--mentat-branch-lock", action="store_true", help="Only check the mentat/* branch lock")
    args = ap.parse_args(argv)

    branch = os.environ.get("GITHUB_HEAD_REF") or _git("rev-parse", "--abbrev-ref", "HEAD")
    if args.mentat_branch_lock:
        if not branch.removeprefix("refs/heads/").startswith("mentat/"):
            print("ci_guards: ok")
            return 0
        raw_base = os.environ.get("CI_BASE_REF") or (f"origin/{os.environ['GITHUB_BASE_REF']}" if os.environ.get("GITHUB_BASE_REF") else "origin/main")
        base_ref = _git("merge-base", raw_base, "HEAD") or (raw_base if os.environ.get("CI_BASE_REF") and _git("rev-parse", "--verify", raw_base) else "")
        changed = _git("diff", "--name-only", "--no-renames", "-z", base_ref, "HEAD").split("\0") if base_ref else []
        errs = check_mentat_branch_lock(branch, changed) if base_ref else [f"REJECTED: mentat/* branch cannot be checked without base ref {raw_base!r}"]
        if errs:
            for e in errs:
                print(f"ci_guards: FAIL: {e}", file=sys.stderr)
            return 1
        print("ci_guards: ok")
        return 0

    raw_base = os.environ.get("CI_BASE_REF") or "origin/main"
    base_ref = _git("merge-base", raw_base, "HEAD") or (raw_base if os.environ.get("CI_BASE_REF") else "")
    changed = _git("diff", "--name-only", base_ref, "HEAD").splitlines() if base_ref else []
    pr_labels_raw = os.environ.get("PR_LABELS")
    labels: set[str] | None = (
        {x.strip() for x in pr_labels_raw.split(",") if x.strip()} if pr_labels_raw is not None else None
    )
    if args.label:
        cli_labels = {x.strip() for item in args.label for x in item.split(",") if x.strip()}
        labels = (labels or set()) | cli_labels

    errs: list[str] = []
    if args.pr_body is not None:
        body = sys.stdin.read() if args.pr_body == "-" else args.pr_body
        errs.extend(check_pr_body(body, labels=labels))
        if release_notes.needs(changed, labels or set()):
            errs.append(release_notes.NEED)
    errs.extend(check_mentat_branch_lock(branch, changed))
    if base_ref:
        errs.extend(check_monotonic_ratchets(base_ref, changed, labels=labels))
        errs.extend(check_commit_emails(base_ref))
    errs.extend(check_switches_default_off())
    old = _git("show", f"{base_ref}:src/mentat/switches.py") if base_ref else ""
    errs.extend(check_switches_end(base=_ends_in(old)))
    py_changed = [ROOT / f for f in changed if f.endswith(".py") and (f.startswith("src/") or f.startswith("bench/"))]
    errs.extend(check_empty_env_parse(py_changed))

    if errs:
        for e in errs:
            print(f"ci_guards: FAIL: {e}", file=sys.stderr)
        return 1
    print("ci_guards: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
