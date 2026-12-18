"""The git and pull-request flow, owned by code (#gitflow).

Small models are bad at reading `git status` / `gh pr view` text and at keeping the order branch -> commit ->
push -> PR -> CI -> merge straight. Here the harness reads the facts (`state`), works out the phase and the moves
that are legal from it (`phase`), and runs a move itself (the agent's `git_step` tool). The model only picks a
move from the list. Wrong-branch commits, pushes to main and "merged" claims without a merge can't happen this way.

Facts come from git and the `gh` CLI (no http here). Without a remote or gh, the PR moves are simply not offered.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

MOVES = ("start_branch", "commit", "update_from_main", "push", "open_pr", "auto_merge", "check_ci")
MOVE_HELP = {
    "start_branch": "make a new branch for this work (args: name)",
    "commit": "commit every change (args: message)",
    "update_from_main": "merge the latest main into this branch",
    "push": "run the CI checks locally, then push this branch",
    "open_pr": "open a pull request to main (args: title, body)",
    "auto_merge": "turn on auto-merge: GitHub merges once CI passes",
    "check_ci": "look at the PR's CI again (and the failing log, if one failed)",
}


def _run(cwd: Path, *args: str, timeout: int = 20) -> tuple[int, str]:
    try:
        r = subprocess.run(list(args), cwd=cwd, capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        return 1, str(e)
    return r.returncode, (r.stdout if r.returncode == 0 else (r.stderr or r.stdout)).strip()


def git(cwd: Path, *args: str, timeout: int = 20) -> tuple[int, str]:
    return _run(cwd, "git", *args, timeout=timeout)


def default_branch(root: Path) -> str:
    code, head = git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if code == 0 and head.startswith("origin/"):
        return head.split("/", 1)[1]
    for b in ("main", "master"):
        if git(root, "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{b}")[0] == 0:
            return b
    return "main"


def checks_summary(rollup) -> tuple[str, list[str]]:
    """('none'|'running'|'failed'|'passed', names of failed checks) from gh's statusCheckRollup."""
    if not isinstance(rollup, list) or not rollup:
        return "none", []
    failed, running = [], False
    for c in rollup:
        if not isinstance(c, dict):
            continue
        name = str(c.get("name") or c.get("context") or "check")
        status = str(c.get("status") or "").upper()
        concl = str(c.get("conclusion") or c.get("state") or "").upper()
        if concl in ("FAILURE", "CANCELLED", "TIMED_OUT", "ERROR", "ACTION_REQUIRED", "STARTUP_FAILURE"):
            failed.append(name)
        elif (status and status != "COMPLETED") or concl in ("PENDING", "EXPECTED", "QUEUED", "IN_PROGRESS", ""):
            running = True
    if failed:
        return "failed", failed
    return ("running" if running else "passed"), []


def pr_info(root: Path, branch: str) -> dict | None:
    """The branch's pull request from gh, or None (no PR, no gh, not signed in, offline)."""
    if not shutil.which("gh"):
        return None
    code, out = _run(root, "gh", "pr", "view", branch, "--json",
                     "number,state,url,isDraft,autoMergeRequest,statusCheckRollup,mergeStateStatus", timeout=20)
    if code != 0:
        return None
    try:
        d = json.loads(out)
    except ValueError:
        return None
    checks, failed = checks_summary(d.get("statusCheckRollup"))
    return {"number": d.get("number"), "state": str(d.get("state") or "").lower(), "url": d.get("url"),
            "draft": bool(d.get("isDraft")), "auto_merge": bool(d.get("autoMergeRequest")),
            "checks": checks, "failed_checks": failed,
            "mergeable": str(d.get("mergeStateStatus") or "").lower()}


def state(root: Path, fetch: bool = True, with_pr: bool = True) -> dict:
    """Facts about the branch as short JSON-able data. Never raises."""
    root = Path(root)
    code, branch = git(root, "rev-parse", "--abbrev-ref", "HEAD")
    if code != 0:
        return {"git": False}
    main = default_branch(root)
    has_remote = "origin" in git(root, "remote")[1].split()
    if fetch and has_remote:
        git(root, "fetch", "-q", "origin", main, timeout=30)
    porcelain = git(root, "status", "--porcelain")[1]
    dirty = [ln[3:] for ln in porcelain.splitlines() if ln.strip()]
    base = f"origin/{main}" if git(root, "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{main}")[0] == 0 \
        else main
    behind = ahead = 0
    code, lr = git(root, "rev-list", "--left-right", "--count", f"{base}...HEAD")
    if code == 0 and lr:
        try:
            behind, ahead = (int(x) for x in lr.split()[:2])
        except ValueError:
            pass
    code, upstream = git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    upstream = upstream if code == 0 else ""
    unpushed = ahead
    if upstream:
        code, n = git(root, "rev-list", "--count", f"{upstream}..HEAD")
        unpushed = int(n) if code == 0 and n.isdigit() else ahead
    st = {"git": True, "branch": branch, "main": main, "on_main": branch in (main, "main", "master"),
          "detached": branch == "HEAD", "dirty": dirty[:10], "dirty_count": len(dirty), "ahead": ahead,
          "behind": behind, "upstream": upstream, "unpushed": unpushed, "remote": has_remote,
          "gh": bool(shutil.which("gh")), "pr": None}
    if with_pr and has_remote and branch not in ("HEAD", main):
        st["pr"] = pr_info(root, branch)
    st["phase"], st["moves"] = phase(st)
    return st


def phase(st: dict) -> tuple[str, list[str]]:
    """The phase of the flow and the legal moves from it, from facts alone."""
    if not st.get("git"):
        return "not_git", []
    if st.get("detached"):
        return "detached", ["start_branch"]
    pr = st.get("pr") or {}
    if pr.get("state") in ("merged", "closed") and st.get("unpushed"):
        pr = {}  # new commits after the PR ended: they need a new one
    if st.get("on_main"):
        return "on_main", ["start_branch"]
    if st.get("dirty_count"):
        return "uncommitted", ["commit"]
    if pr.get("state") == "merged":
        return "merged", []
    if st.get("ahead", 0) == 0 and not pr:
        return "no_changes", []
    moves: list[str] = []
    if st.get("unpushed") or not st.get("upstream"):
        moves = ["push"] if st.get("remote") else []
        if st.get("behind") and st.get("remote"):
            moves.append("update_from_main")
        return "ready_to_push", moves
    if st.get("behind") and pr.get("mergeable") in ("behind", "dirty"):
        moves.append("update_from_main")
    if pr.get("state") == "closed":
        return "pr_closed", (["open_pr"] if st.get("gh") else []) + moves
    if not pr:
        return "ready_for_pr", (["open_pr"] if st.get("gh") else []) + moves
    checks = pr.get("checks")
    if checks == "failed":
        return "ci_failed", ["check_ci"] + moves
    if not pr.get("auto_merge") and not pr.get("draft"):
        moves = ["auto_merge"] + moves
    if checks == "running":
        return "ci_running", moves + ["check_ci"]
    return ("waiting_for_merge" if pr.get("auto_merge") else "ci_passed"), moves + ["check_ci"]


PHASE_HINT = {
    "on_main": "main only changes through a pull request: start a branch first.",
    "uncommitted": "commit the changes.",
    "no_changes": "nothing to ship: the branch has no commits beyond main.",
    "ready_to_push": "push runs the CI checks locally first; fix anything they find.",
    "ready_for_pr": "open the pull request.",
    "ci_running": "CI is running; GitHub merges when it passes if auto-merge is on. Don't say it is merged.",
    "ci_failed": "CI failed: read the failure (check_ci), fix it, then commit and push again.",
    "ci_passed": "CI passed: turn on auto-merge.",
    "waiting_for_merge": "auto-merge is on; GitHub merges by itself. It is NOT merged yet.",
    "merged": "the pull request is merged. Done.",
    "pr_closed": "the pull request was closed without merging.",
    "detached": "not on a branch: start one.",
}


def brief(st: dict) -> str:
    """The state as one short JSON line plus the legal moves, for the model."""
    if not st.get("git"):
        return json.dumps({"git": False})
    keep = {k: st[k] for k in ("branch", "main", "dirty_count", "dirty", "ahead", "behind", "unpushed", "phase",
                               "moves") if k in st}
    pr = st.get("pr")
    if pr:
        keep["pr"] = {k: pr[k] for k in ("number", "state", "checks", "failed_checks", "auto_merge", "url") if pr.get(k)}
    hint = PHASE_HINT.get(st.get("phase", ""), "")
    moves = ", ".join(f"{m} ({MOVE_HELP[m]})" for m in st.get("moves", []))
    return json.dumps(keep) + (f"\nNext: {hint}" if hint else "") + \
        (f"\nLegal moves for git_step: {moves}" if moves else "\nNo git_step move is legal now.")


def chip(st: dict) -> str:
    """A few words for the panel, e.g. 'PR 173 · CI running'."""
    pr = st.get("pr") or {}
    if pr.get("number"):
        what = {"merged": "merged", "closed": "closed"}.get(pr.get("state"), "")
        if not what:
            what = {"running": "CI running", "failed": "CI failed", "passed": "CI passed", "none": "no CI"}.get(
                pr.get("checks"), "open")
            if pr.get("auto_merge") and pr.get("checks") != "failed":
                what += " · auto-merge on"
        return f"PR {pr['number']} · {what}"
    ph = st.get("phase", "")
    return {"uncommitted": f"{st.get('dirty_count', 0)} uncommitted", "ready_to_push": f"{st.get('unpushed', 0)} to push",
            "ready_for_pr": "pushed · no PR"}.get(ph, "")


def slug_branch(text: str) -> str:
    w = re.findall(r"[a-z0-9]+", str(text or "").lower())[:5] or ["task"]
    return "mentat/" + "-".join(w)[:40].strip("-")
