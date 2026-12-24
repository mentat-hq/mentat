"""One open self-fix PR at a time, and only green ones wait for review (#567). Used by drive.py.

Before an issue is started: refuse while a `mentat/*` PR is open. After the agent is done: watch its PR for up to
10 minutes. A required check failing or a conflict then = close it (the branch stays) and say why on the issue, so the next fresh
attempt starts from the reason. Green, or still running, = leave it open for review. Never merges, never re-runs.
"""
from __future__ import annotations

import re
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import pr_watch as pw  # noqa: E402

WATCH_S, POLL_S = 600, 30
REQUIRED = {"checks", "real-vscode"}  # main's required checks
REFUSED = 3  # drive.py's exit code: no attempt was made


def api_for(folder: str) -> pw.Api:
    def out(*cmd: str) -> str:
        return subprocess.run(cmd, cwd=folder, check=True, capture_output=True, text=True, timeout=30).stdout.strip()
    url = out("git", "remote", "get-url", "origin").removesuffix(".git").replace(":", "/")
    return pw.Api("/".join(url.split("/")[-2:]), out("gh", "auth", "token"))


def open_prs(api: pw.Api) -> list[dict]:
    """Open PRs from this repo's `mentat/*` branches, newest first (a fork's branch name can't block the queue)."""
    found: list[dict] = []
    for page in range(1, 11):
        prs = api.get(f"/repos/{api.repo}/pulls?state=open&per_page=100&page={page}") or []
        found += [p for p in prs if p["head"]["ref"].startswith("mentat/")
                  and (p["head"].get("repo") or {}).get("full_name") == api.repo]
        if len(prs) < 100:
            break
    return found


def own_pr(api: pw.Api, issue: int, since: datetime | None) -> dict | None:
    """This run's PR: it names the issue and is no older than the run. Anyone else's is never touched."""
    for p in open_prs(api):
        made = datetime.fromisoformat(p["created_at"].replace("Z", "+00:00"))
        if re.search(rf"#{issue}\b", p.get("body") or "") and (since is None or made >= since - timedelta(minutes=1)):
            return p
    return None


def state(api: pw.Api, number: int) -> tuple[str, dict, list[str]]:
    """("green" | "red" | "conflict" | "pending" | "closed", the PR, names of the failing required checks)"""
    pr = api.get(f"/repos/{api.repo}/pulls/{number}")
    if pr["state"] != "open":
        return "closed", pr, []
    if pr.get("mergeable") is False:
        return "conflict", pr, []
    got = api.get(f"/repos/{api.repo}/commits/{pr['head']['sha']}/check-runs?per_page=100&filter=latest") or {}
    runs = [r for r in pw.cc.latest_check_runs(got.get("check_runs") or []) if r["name"] in REQUIRED]
    if bad := [r["name"] for r in runs if r.get("conclusion") in pw.FAIL_CONCLUSIONS]:
        return "red", pr, bad
    done = {r["name"] for r in runs if r.get("conclusion") == "success"}
    return ("green" if done == REQUIRED else "pending"), pr, []


def failures(api: pw.Api, sha: str) -> list[dict]:
    runs = (api.get(f"/repos/{api.repo}/actions/runs?head_sha={sha}&per_page=100") or {}).get("workflow_runs", [])
    return [r for run in runs if run.get("name") in pw.WATCHED and run.get("conclusion") in pw.FAIL_CONCLUSIONS
            for r in pw.classify_run(api, run)]


def watch(api: pw.Api, issue: int, since: datetime | None, say) -> str:
    """Wait for the PR's checks, close it if it is still failing after WATCH_S. Returns the final state."""
    pr = own_pr(api, issue, since)
    if pr is None:
        say("this run left no open PR to watch")
        return "none"
    n, end = pr["number"], time.time() + WATCH_S
    say(f"watching PR #{n} for up to {WATCH_S // 60} min")
    now, bad = "pending", []
    while True:
        try:
            now, pr, bad = state(api, n)
        except OSError as e:  # URLError, HTTPError and timeouts: an old answer must not close a PR
            now = "pending"
            say(f"PR #{n}: could not read its checks: {e}")
        if now in ("green", "closed") or time.time() >= end:
            break
        time.sleep(POLL_S)
    if now not in ("red", "conflict"):
        say(f"PR #{n}: {now}, left as it is")
        return now
    why = "- merge conflict with main"
    if now == "red":
        got = failures(api, pr["head"]["sha"])
        if got and all(r["kind"] == "infra" for r in got):
            say(f"PR #{n}: only runner or network failures, left as it is")
            return "infra"
        why = "\n".join(f"- {pw.ident(r['job'])} / {pw.ident(r['step'])} ({pw.ident(r['kind'])}): "
                        f"`{pw.safe(r['error_line'], 200).replace('`', ' ')}`" for r in got) or f"- failing: {', '.join(bad)}"
    note = (f"mentat's attempt in #{n} is being closed by the self-fix driver: not mergeable {WATCH_S // 60} minutes after "
            f"the agent finished.\n\n" + why + f"\n\nThe branch `{pw.ident(pr['head']['ref'], 100)}` is kept.")
    api.call("POST", f"/repos/{api.repo}/issues/{issue}/comments", {"body": note})  # first: no close without a reason
    api.call("PATCH", f"/repos/{api.repo}/pulls/{n}", {"state": "closed"})
    say(f"PR #{n}: {now}, closed; reason posted on #{issue}")
    return now
