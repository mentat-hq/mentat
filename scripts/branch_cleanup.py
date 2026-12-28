#!/usr/bin/env python3
"""Delete remote branches whose work is on main or whose PR is finished (#440). Run hourly by branch-cleanup.yml.

A branch is deleted when its latest PR is merged or closed AND the branch still points at that PR's last commit (so
nothing pushed after is lost; a closed PR's commits stay reachable at refs/pull/N/head), or when it has no PR and is
fully contained in main. Never touched: main, fidelity-history, issue-assets, flake-ledger, gh-pages, protected branches, any
branch with an open PR, any branch with commits no PR carries (e.g. work pushed before its PR is opened).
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
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pr_watch as pw  # noqa: E402  (Api)

KEEP = {"main", "fidelity-history", "issue-assets", "flake-ledger", "gh-pages"}
QUEUE_PREFIX = "gh-readonly-queue/"  # merge queue's own temporary branches; GitHub creates and deletes them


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


def run(api, dry: bool = False) -> int:
    owner = api.repo.split("/")[0]
    branches, page = [], 1
    while True:
        got = api.get(f"/repos/{api.repo}/branches?per_page=100&page={page}") or []
        branches += got
        if len(got) < 100:
            break
        page += 1
    deleted = 0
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
        print(f"{'DELETE' if go else 'keep  '} {name}: {why}")
        if go and not dry:
            try:
                api.call("DELETE", f"/repos/{api.repo}/git/refs/heads/{urllib.parse.quote(name, safe='/')}")
                deleted += 1
            except urllib.error.HTTPError as e:
                print(f"  refused: {e}")
    print(f"{deleted} branch(es) deleted of {len(branches)}")
    return 0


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
