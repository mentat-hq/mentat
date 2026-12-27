#!/usr/bin/env python3
"""Let the merge queue take over the CI pass of a pull request when nothing at all differs (docs/merge-queue.md).

  ci_pass.py find REF             print the run id whose pass covers this queue commit, or nothing
  ci_pass.py tree                 print the git tree of the commit checked out here

GitHub runs a PR's checks on the PR merged into main. If main hasn't moved since, the queue commit holds exactly the
same files: the same git tree. The PR's job `checks` leaves an artifact `ci-pass-<tree>` once all it needs passed.
`find` accepts it only from ci.yml's own run on the PR's current head, in this repo (never a fork's), that passed at the
first try (a second one means a shaky test, so the queue tries it again), at most 6 hours ago and on the same UTC day
(tests/test_ci_guards.py goes red the day after an experiment's end date). Any doubt, an API error included, finds nothing, and the queue runs everything.
Needs GITHUB_REPOSITORY and GITHUB_TOKEN.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pr_watch as pw  # noqa: E402

WORKFLOW = pw.WORKFLOW_FILES["CI"]
FRESH = timedelta(hours=6)


def tree(root: str | Path = ".") -> str:
    return subprocess.run(["git", "rev-parse", "HEAD^{tree}"], cwd=root, capture_output=True, text=True, check=True, timeout=30).stdout.strip()


def find(api: pw.Api, ref: str, want: str, now: datetime | None = None) -> int | None:
    if not re.fullmatch(r"[0-9a-f]{40}", want):
        return None
    now = now or datetime.now(timezone.utc)
    for r in queued(api, ref):
        began = datetime.fromisoformat(r["run_started_at"].replace("Z", "+00:00"))
        if r["run_attempt"] == 1 and began.date() == now.date() and timedelta(0) <= now - began < FRESH and left(api, r, f"ci-pass-{want}"):
            return r["id"]
    return None


def queued(api: pw.Api, ref: str) -> list[dict]:
    """This repo's own runs that passed on the head commit of the pull request behind this queue branch, never a fork's."""
    m = re.fullmatch(r"(?:refs/heads/)?gh-readonly-queue/main/pr-(\d+)-[0-9a-f]{40}", ref)
    if not m:
        return []
    sha = api.get(f"/repos/{api.repo}/pulls/{m[1]}")["head"]["sha"]
    runs = api.get(f"/repos/{api.repo}/actions/workflows/{WORKFLOW.rsplit('/', 1)[1]}/runs?head_sha={sha}&event=pull_request&status=success&per_page=20")
    return [r for r in runs["workflow_runs"]
            if (r["head_sha"], r["event"], r["conclusion"], r["path"].split("@")[0]) == (sha, "pull_request", "success", WORKFLOW)
            and (r.get("head_repository") or {}).get("full_name") == api.repo]


def left(api: pw.Api, run: dict, name: str) -> bool:
    """Did this run leave this artifact?"""
    found = api.get(f"/repos/{api.repo}/actions/runs/{run['id']}/artifacts?name={name}")["artifacts"]
    return any(a["name"] == name and not a["expired"] for a in found)


def main(argv: list[str]) -> int:
    if argv == ["tree"]:
        print(tree())
        return 0
    if len(argv) != 2 or argv[0] != "find":
        print(__doc__, file=sys.stderr)
        return 2
    try:
        print(find(pw.Api(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]), argv[1], tree()) or "")
    except Exception as e:  # noqa: BLE001  the workflow warns and runs everything
        print(f"could not look for a pass: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
