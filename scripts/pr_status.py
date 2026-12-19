#!/usr/bin/env python3
"""Hourly PR status table (#419): replaces the hourly Claude "stalled PRs" task. Run by .github/workflows/pr-status.yml.

One issue titled TITLE holds a timestamped table of every open PR (number, branch, mergeable, checks, age, flag),
edited in place, so anyone (a person, a Claude thread, the coordinator) reads live state with one call.
STALL = non-draft PR that conflicts or is behind, has a failing required check, has run no checks 10+ minutes after
its last push, is missing a required check once CI has finished, or has auto-merge armed and has been idle 2+ hours.
Branches `mentat/*` (self-fix PRs, reviewed by hand) are listed but never flagged for being idle.
A failed run shows red in Actions; the table's own timestamp says when it last worked.

  GITHUB_TOKEN=... GITHUB_REPOSITORY=o/r python3 scripts/pr_status.py [--dry-run]
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pr_watch as pw  # noqa: E402  (Api, the GitHub client)

TITLE = "PR status (auto, hourly)"
MARK = "<!-- mentat-pr-status -->"
REQUIRED = ("checks", "real-vscode")
IDLE_H, NOCHECKS_MIN = 2, 10
PENDING = ("queued", "in_progress", "pending", "waiting")
BAD = ("failure", "cancelled", "timed_out", "action_required")


def parse_t(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def flag_for(pr: dict, runs: list[dict], now: datetime) -> tuple[str, str]:
    """(flag, why). flag is OK, STALL or DRAFT."""
    state = {r["name"]: (r.get("conclusion") or r.get("status") or "") for r in runs}
    if pr.get("draft"):
        return "DRAFT", ""
    why = []
    if pr.get("mergeable_state") in ("dirty", "behind"):
        why.append(f"{pr['mergeable_state']}: needs main merged in")
    pushed = parse_t((pr.get("head_pushed_at") or pr["updated_at"]))
    if not runs and (now - pushed).total_seconds() > NOCHECKS_MIN * 60:
        why.append(f"no checks {int((now - pushed).total_seconds() // 60)} min after the push")
    if any(v in BAD for v in state.values()):
        why.append("failing: " + ", ".join(k for k, v in state.items() if v in BAD))
    if runs and not any(v in PENDING for v in state.values()):
        missing = [r for r in REQUIRED if r not in state]
        if missing:
            why.append("missing required " + ", ".join(missing))
    auto = pr.get("auto_merge") is not None
    idle_h = (now - parse_t(pr["updated_at"])).total_seconds() / 3600
    if auto and idle_h >= IDLE_H and not str(pr["head"]["ref"]).startswith("mentat/"):
        why.append(f"auto-merge armed, idle {idle_h:.0f} h")
    return ("STALL" if why else "OK"), "; ".join(why)


def table(rows: list[str], now: datetime, notes: list[str]) -> str:
    head = f"{MARK}\nUpdated {now:%Y-%m-%d %H:%M} UTC by .github/workflows/pr-status.yml (hourly). Don't edit: the next run overwrites this.\n\n"
    body = "| PR | branch | mergeable | checks | age | flag |\n|---|---|---|---|---|---|\n" + "\n".join(rows)
    return head + (body if rows else "No open PRs.") + ("\n\n" + "\n".join(notes) if notes else "") + "\n"


def collect(api, now: datetime) -> tuple[list[str], list[str]]:
    prs = [api.get(f"/repos/{api.repo}/pulls/{p['number']}") for p in api.get(f"/repos/{api.repo}/pulls?state=open&per_page=100") or []]
    rows, notes = [], []
    for pr in sorted(prs, key=lambda p: p["number"]):
        runs = (api.get(f"/repos/{api.repo}/commits/{pr['head']['sha']}/check-runs?per_page=100") or {}).get("check_runs", [])
        if not runs:  # the push time is the head commit's date (updated_at moves with every comment)
            c = api.get(f"/repos/{api.repo}/commits/{pr['head']['sha']}") or {}
            pr["head_pushed_at"] = ((c.get("commit") or {}).get("committer") or {}).get("date") or pr["updated_at"]
        flag, why = flag_for(pr, runs, now)
        counts = {}
        for r in runs:
            k = r.get("conclusion") or r.get("status") or "?"
            counts[k] = counts.get(k, 0) + 1
        checks = ", ".join(f"{v} {k}" for k, v in sorted(counts.items())) or "none"
        age = (now - parse_t(pr["created_at"])).total_seconds() / 3600
        ms = pr.get("mergeable_state") or "unknown"
        rows.append(f"| #{pr['number']} | `{pr['head']['ref']}` | {ms}{' (auto-merge)' if pr.get('auto_merge') else ''} | {checks} | "
                    f"{age / 24:.1f} d | {flag}{': ' + why if why else ''} |")
    return rows, notes


def find_issue(api) -> dict | None:
    for i in api.get(f"/repos/{api.repo}/issues?state=open&per_page=100&labels=pr-status") or []:
        if "pull_request" not in i and (i.get("body") or "").startswith(MARK):
            return i
    return None


def run(api, dry: bool = False) -> int:
    now = datetime.now(timezone.utc)
    rows, notes = collect(api, now)
    body = table(rows, now, notes)
    if dry:
        print(body)
        return 0
    issue = find_issue(api)
    if issue:
        api.call("PATCH", f"/repos/{api.repo}/issues/{issue['number']}", {"body": body})
    else:
        try:
            api.call("POST", f"/repos/{api.repo}/labels", {"name": "pr-status", "color": "ededed", "description": "Auto-updated PR table"})
        except Exception:  # already exists
            pass
        api.call("POST", f"/repos/{api.repo}/issues", {"title": TITLE, "body": body, "labels": ["pr-status", "no-issue"]})
    print(f"{sum('STALL' in r for r in rows)} stalled of {len(rows)} open PRs")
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
