#!/usr/bin/env python3
"""Delete remote branches whose work is on main or whose PR is finished (#440). Run hourly by branch-cleanup.yml.

A branch is deleted when its latest PR is merged or closed AND the branch still points at that PR's last commit (so
nothing pushed after is lost; a closed PR's commits stay reachable at refs/pull/N/head), or when it has no PR and is
fully contained in main. A claude/, agy/ or mentat/ branch with other work and no open PR goes PAUSED_DAYS after its last
push or commit, once its tip is saved as refs/archive/NAME. To keep one, merge main into it or open its PR. Given up on it?
Then say so in its last commit, and it goes after ABANDONED_DAYS (any later commit takes that back):
  git commit --allow-empty -m "Abandoned: WHY" && git push
To get one back:
  git fetch origin refs/archive/NAME:refs/heads/NAME      (all of them: git ls-remote origin 'refs/archive/*')
Never touched: main, fidelity-history, issue-assets, flake-ledger, gh-pages, protected branches, any
branch with an open PR, other people's branches with commits no PR carries.
Prints each decision, so the workflow log is the record of what was deleted.

  GITHUB_TOKEN=... GITHUB_REPOSITORY=o/r python3 scripts/branch_cleanup.py [--dry-run]
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import urllib.error
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pr_watch as pw  # noqa: E402  (Api)

KEEP = {"main", "fidelity-history", "issue-assets", "flake-ledger", "gh-pages"}
QUEUE_PREFIX = "gh-readonly-queue/"  # merge queue's own temporary branches; GitHub creates and deletes them

AGENTS = ("claude/", "agy/", "mentat/")
PAUSED_DAYS = 7
ABANDONED_DAYS = 1
ABANDONED = "Abandoned:"  # how the last commit of a branch that nobody will finish starts


def decide(branch: dict, prs: list[dict], ahead_by: int | None) -> tuple[bool, str]:
    """(delete?, why) for one branch. `prs` are the PRs whose head is this branch (any state), newest first."""
    name = branch["name"]
    if name in KEEP or branch.get("protected"):
        return False, "kept branch"
    if name.startswith(QUEUE_PREFIX):
        return False, "merge queue branch"
    if any(p["state"] == "open" for p in prs):
        return False, "open PR"
    if prs:
        last = prs[0]
        if last["head"]["sha"] == branch["commit"]["sha"]:
            return True, f"PR #{last['number']} {'merged' if last.get('merged_at') else 'closed'}"
        return False, f"commits after PR #{last['number']}"
    if ahead_by == 0:
        return True, "no PR, already in main"
    return False, "no PR, has commits not in main"


def dead(branch: dict, prs: list[dict], last: datetime, now: datetime, message: str = "") -> bool:
    """An agent's branch that decide() keeps for its commits, and that nobody has worked on for long enough. `message` is its
    last commit's."""
    days = ABANDONED_DAYS if message.startswith(ABANDONED) else PAUSED_DAYS
    return (branch["name"].startswith(AGENTS) and branch["name"] not in KEEP and not branch.get("protected")
            and not any(p["state"] == "open" for p in prs) and now - last > timedelta(days=days))


def _last_work(api, name: str, sha: str) -> tuple[datetime, str]:
    """When the branch was last pushed to, or its newest commit made if that is later (an old commit pushed today is new work),
    and that commit's message."""
    pushes = api.get(f"/repos/{api.repo}/activity?ref={urllib.parse.quote('refs/heads/' + name, safe='')}&per_page=1") or []
    commit = api.get(f"/repos/{api.repo}/commits/{sha}")["commit"]
    return max(datetime.fromisoformat(d) for d in (commit["committer"]["date"], *(x["timestamp"] for x in pushes))), commit["message"]


def _pages(api, path: str) -> list[dict]:
    got, page = [], 1
    while True:
        more = api.get(f"/repos/{api.repo}/{path}per_page=100&page={page}") or []
        got += more
        if len(more) < 100:
            return got
        page += 1


def _tip(api, ref: str) -> str:
    """The commit that a ref such as heads/x points at, "" when there is no such ref."""
    try:
        return api.get(f"/repos/{api.repo}/git/ref/{urllib.parse.quote(ref, safe='/')}")["object"]["sha"]
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return ""
        raise


def archive(api, name: str, sha: str) -> str:
    """Save a branch's tip as refs/archive/NAME and return that ref once GitHub shows it with this commit. NAME-SHA when an
    older branch of the same name is there."""
    for ref in (f"archive/{name}", f"archive/{name}-{sha[:10]}"):
        there = _tip(api, ref)
        if not there:
            api.call("POST", f"/repos/{api.repo}/git/refs", {"ref": f"refs/{ref}", "sha": sha})
            there = _tip(api, ref)
        if there == sha:
            return f"refs/{ref}"
    raise ValueError("its archive points at another commit")


def run(api, dry: bool = False) -> int:
    owner = api.repo.split("/")[0]
    branches = _pages(api, "branches?")
    in_use = {p[side]["ref"] for p in _pages(api, "pulls?state=open&") for side in ("head", "base")}  # a stacked PR's base too
    deleted, refused, now = 0, 0, datetime.now(timezone.utc)
    for b in branches:
        name = b["name"]
        if name in KEEP or b.get("protected") or name.startswith(QUEUE_PREFIX):
            continue
        q = urllib.parse.quote(f"{owner}:{name}", safe="")
        prs = [p for p in (api.get(f"/repos/{api.repo}/pulls?state=all&head={q}&per_page=10&sort=created&direction=desc") or [])
               if (p["head"].get("repo") or {}).get("full_name") == api.repo]
        ahead = None
        if not prs:
            ahead = (api.get(f"/repos/{api.repo}/compare/main...{urllib.parse.quote(name, safe='')}") or {}).get("ahead_by")
        go, why = decide(b, prs, ahead)
        sha, old = b["commit"]["sha"], False
        if go and name in in_use:
            go, why = False, "an open PR uses it"
        elif not go and name.startswith(AGENTS) and name not in in_use:
            last, message = _last_work(api, name, sha)
            if old := dead(b, prs, last, now, message):
                go, why = True, f"{why}, {'abandoned, ' if message.startswith(ABANDONED) else ''}last work on {last:%Y-%m-%d}: archived first"
        print(f"{'DELETE' if go else 'keep  '} {name}: {why}")
        if go and not dry:
            try:
                if old:
                    print(f"  saved as {archive(api, name, sha)} at {sha}")
                    if _tip(api, f"heads/{name}") != sha:
                        print("  kept: it just got new commits")
                        continue
                api.call("DELETE", f"/repos/{api.repo}/git/refs/heads/{urllib.parse.quote(name, safe='/')}")
                deleted += 1
            except (urllib.error.HTTPError, ValueError) as e:
                print(f"  refused: {e}")
                refused += old
    print(f"{deleted} branch(es) deleted of {len(branches)}")
    return 1 if refused else 0  # red: an archive that GitHub refuses would otherwise fail every hour unseen


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    repo, token = os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GITHUB_TOKEN", "")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or not token:
        print("set GITHUB_REPOSITORY=owner/repo and GITHUB_TOKEN", file=sys.stderr)
        return 2
    return run(pw.Api(repo, token), a.dry_run)


if __name__ == "__main__":
    sys.exit(main())
