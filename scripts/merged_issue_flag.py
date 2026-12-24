#!/usr/bin/env python3
"""Ask "what is left?" on open issues whose linked PRs have all merged. Run daily by merged-issue-flag.yml.

Many fixes land as `Refs #N` PRs, so nobody writes `Closes` and the issue stays open after its last PR merged. This
only flags, and never closes or files issues. A linked PR is one that mentions the issue (GitHub's cross-reference on
the issue timeline). Closed-but-unmerged PRs are ignored. Any open PR (even an outsider's mention) means work is still
going, so no flag. A flag also waits until the newest merge is QUIET_DAYS old, so it means "forgotten", not
"mid-flight". One comment per issue until another PR merges after it; at most MAX_FLAGS comments per run.

  GITHUB_TOKEN=... GITHUB_REPOSITORY=o/r python3 scripts/merged_issue_flag.py [--dry-run]
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pr_watch as pw  # noqa: E402  (Api)

MARK = "<!-- merged-issue-flag -->"
BOT = "github-actions[bot]"
MAX_FLAGS = 10  # per run, so the first run cannot bury the repo in comments
QUIET_DAYS = 3


def linked_prs(events: list[dict], repo: str) -> dict[int, dict]:
    """{number: pr} for PRs of this repo that mention the issue, from its timeline events."""
    prs: dict[int, dict] = {}
    for e in events:
        src = (e.get("source") or {}).get("issue") or {}
        if e.get("event") == "cross-referenced" and src.get("pull_request") \
                and (src.get("repository") or {}).get("full_name") == repo:
            prs[src["number"]] = src
    return prs


def _when(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def last_merge(prs: dict[int, dict]) -> datetime | None:
    """When the newest PR merged, if the issue qualifies (some merged, none open), else None."""
    if any(p["state"] == "open" for p in prs.values()):
        return None
    merged = [_when(p["pull_request"]["merged_at"]) for p in prs.values() if (p["pull_request"] or {}).get("merged_at")]
    return max(merged) if merged else None


def due(events: list[dict], repo: str, now: datetime) -> list[int]:
    """The merged PR numbers to flag, or [] (not qualifying, still fresh, or already flagged since the last merge)."""
    prs = linked_prs(events, repo)
    last = last_merge(prs)
    if last is None or now - last < timedelta(days=QUIET_DAYS):
        return []
    for e in events:
        if e.get("event") == "commented" and (e.get("body") or "").startswith(MARK) \
                and (e.get("actor") or {}).get("login") == BOT and _when(e["created_at"]) >= last:
            return []
    return sorted(n for n, p in prs.items() if (p["pull_request"] or {}).get("merged_at"))


def comment(nums: list[int]) -> str:
    refs = ", ".join(f"#{n}" for n in nums)
    return (f"{MARK}\nEvery PR that mentions this issue has merged ({refs}), but it is still open.\n\n"
            "**What is left?** If nothing, close this issue. If something, say what here, or file it as its own issue.")


def run(api, dry: bool = False, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    issues, page = [], 1
    while True:
        got = api.get(f"/repos/{api.repo}/issues?state=open&per_page=100&page={page}") or []
        issues += [i for i in got if "pull_request" not in i]
        if len(got) < 100:
            break
        page += 1
    flagged = 0
    for i in issues:
        n = i["number"]
        events, pg = [], 1
        while True:
            got = api.get(f"/repos/{api.repo}/issues/{n}/timeline?per_page=100&page={pg}") or []
            events += got
            if len(got) < 100:
                break
            pg += 1
        nums = due(events, api.repo, now)
        if not nums:
            continue
        if flagged >= MAX_FLAGS:
            print(f"stop: {MAX_FLAGS} flags this run, the rest wait for the next one")
            break
        print(f"{'would flag' if dry else 'flag'}  #{n}: PRs {nums}")
        if not dry:
            api.call("POST", f"/repos/{api.repo}/issues/{n}/comments", {"body": comment(nums)})
            time.sleep(1)  # GitHub asks for a pause between writes
        flagged += 1
    print(f"{flagged} issue(s) flagged of {len(issues)} open")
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
