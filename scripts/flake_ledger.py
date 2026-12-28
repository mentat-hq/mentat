#!/usr/bin/env python3
"""Flake ledger (#416). Run by .github/workflows/flake-ledger.yml after "CI" finishes.

Appends to ledger.jsonl on the `flake-ledger` branch: one line per failed job (kind, step, error, signature) or one
`pass` line, for that run attempt. Then rewrites the branch's README.md with the last 7 days. A commit with both a
failed and a green attempt of one workflow is a FLAKE. A test that the merge queue tried twice (scripts/ci_retry.py) gets a
`retry` line. It files no issues and never runs PR code.

  GITHUB_TOKEN=... GITHUB_REPOSITORY=o/r python3 scripts/flake_ledger.py RUN_ID ATTEMPT [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ci_retry  # noqa: E402
import pr_watch as pw  # noqa: E402  (Api, classify_run, escaping)

BRANCH, DAYS, REPEAT, TRIES = "flake-ledger", 7, 3, 8


def rows_for(api, run_id: int, attempt: int) -> list[dict]:
    """Reads this attempt, not the run's latest one: pr_watch re-runs infra failures within seconds."""
    run = api.get(f"/repos/{api.repo}/actions/runs/{run_id}/attempts/{attempt}")
    if run.get("name") not in pw.WATCHED or run.get("path", "").split("@")[0] != pw.WORKFLOW_FILES[run["name"]]:
        return []
    if run.get("conclusion") not in ("success", "failure", "timed_out"):
        return []  # cancelled or skipped: says nothing about flakiness
    base = {"ts": run["updated_at"], "workflow": run["name"], "run": run_id, "attempt": attempt, "sha": run["head_sha"],
            "event": run.get("event"), "pr": [p["number"] for p in run.get("pull_requests") or []]}
    again = second_tries(api, run_id, attempt, base) if base["event"] == "merge_group" else []
    if run["conclusion"] == "success":
        return [{**base, "result": "pass"}, *again]
    return again + [{**base, "result": "fail", "job": r["job"][:80], "step": r.get("step", "")[:80], "kind": r["kind"],
             "error": r["error_line"][:200], "sig": r["sig"]} for r in pw.classify_run(api, run, attempt)]


def second_tries(api, run_id: int, attempt: int, base: dict) -> list[dict]:
    """One line per test that failed and then passed within one job, from the notes that ci_retry.py left on it."""
    try:
        jobs = api.get(f"/repos/{api.repo}/actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100").get("jobs", [])
        return [{**base, "result": "retry", "job": j["name"][:80], "test": note["message"][:200]}
                for j in jobs if j["name"].startswith("python-and-syntax")
                for note in api.get(f"/repos/{api.repo}/check-runs/{j['id']}/annotations?per_page=100") or [] if note.get("title") == ci_retry.TITLE]
    except OSError as e:  # the run's own line matters more
        print(f"::warning::Could not look for second tries: {e}")
        return []


def parse(lines: list[str]) -> list[dict]:
    """The usable lines: the branch is unprotected, so a hand-edited bad one must not stop the ledger."""
    rows = []
    for line in lines:
        try:
            r = json.loads(line)
            r["when"] = datetime.fromisoformat(r["ts"].replace("Z", "+00:00")).astimezone(timezone.utc)
            need = ("run", "attempt", "sha", "workflow", *{"fail": ("job", "step", "kind", "error", "sig"), "retry": ("job", "test")}.get(r["result"], ()))
            if all(isinstance(r[k], int if k in ("run", "attempt") else str) for k in need):
                rows.append(r)
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return rows


def flakes(rows: list[dict]) -> list[dict]:
    green = {(r["sha"], r["workflow"]) for r in rows if r["result"] == "pass"}
    return [r for r in rows if r["result"] == "fail" and (r["sha"], r["workflow"]) in green]


def cell(text: str, width: int) -> str:
    """Log text in a table cell's code span: no way out of the span, the cell or the row."""
    return "`" + re.sub(r"[`|\s]+", " ", pw.safe(text, width)).strip() + " `"


def summary(rows: list[dict], now: datetime, repo: str) -> str:
    rows = [r for r in rows if r["when"] >= now - timedelta(days=DAYS)]
    by: dict[str, dict[tuple, dict]] = {}  # signature -> one entry per commit: a blip on 3 shards is one flake
    for r in flakes(rows):
        by.setdefault(r["sig"], {})[r["sha"], r["workflow"]] = r
    failed = [r for r in rows if r["result"] == "fail"]
    out = ["# Flake ledger", "", f"Last {DAYS} days, updated {now:%Y-%m-%d %H:%M} UTC: "
           f"{len({(r['run'], r['attempt']) for r in rows})} finished runs, {len(failed)} failed jobs, "
           f"{sum(map(len, by.values()))} flakes (a commit that failed and also passed).", ""]
    twice: dict[str, list[dict]] = {}
    for r in rows:
        if r["result"] == "retry":
            twice.setdefault(r["test"], []).append(r)
    if twice:
        out += ["Failed in the merge queue and passed on a second try. Each needs an issue and a repair within 48 hours (docs/merge-queue.md):", "",
                "| Times | Test | Last run |", "|---|---|---|"]
        out += [f"| {len(hits)} | {cell(name, 200)} | [{hits[-1]['run']}](https://github.com/{repo}/actions/runs/{hits[-1]['run']}) |"
                for name, hits in sorted(twice.items(), key=lambda x: -len(x[1]))] + [""]
    if by:
        out += [f"**Bold** = flaked {REPEAT} or more times: worth an issue.", "",
                "| Flakes | Job | Step | Kind | Last error | Last run |", "|---|---|---|---|---|---|"]
    for hits in sorted(by.values(), key=len, reverse=True):
        n, r = len(hits), list(hits.values())[-1]
        out.append(f"| {f'**{n}**' if n >= REPEAT else n} | {cell(r['job'], 60)} | {cell(r['step'], 60)} | "
                   f"{pw.ident(r['kind'])} | {cell(r['error'], 120)} | [{r['run']}](https://github.com/{repo}/actions/runs/{r['run']}) |")
    return "\n".join(out) + "\n"


def git(cwd: Path, *args: str, ok: tuple = (0,)) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=120)
    if r.returncode not in ok:
        raise RuntimeError(f"git {args[0]} failed: {r.stderr.strip()[-300:]}")
    return r


def push(rows: list[dict], remote: str, now: datetime, repo: str) -> None:
    """Append the rows on top of the branch's newest state; if another run pushed first, start over from its state."""
    with tempfile.TemporaryDirectory() as d:
        w = Path(d)
        git(w, "init", "-q", "-b", BRANCH)
        for k, v in (("user.name", pw.BOT), ("user.email", f"41898282+{pw.BOT}@users.noreply.github.com"),
                     # read from the environment, so the token is never on disk or in a process list
                     ("credential.https://github.com.helper", '!f() { echo username=x-access-token; echo "password=$GITHUB_TOKEN"; }; f')):
            git(w, "config", k, v)
        ledger = w / "ledger.jsonl"
        for n in range(TRIES):
            ledger.unlink(missing_ok=True)  # left over from a lost race
            if git(w, "ls-remote", "--exit-code", remote, f"refs/heads/{BRANCH}", ok=(0, 2)).returncode == 0:
                git(w, "fetch", "-q", "--depth=1", remote, BRANCH)
                git(w, "reset", "-q", "--hard", "FETCH_HEAD")
            lines = ledger.read_text().splitlines() if ledger.exists() else []
            if any((r["run"], r["attempt"]) == (rows[0]["run"], rows[0]["attempt"]) for r in parse(lines)):
                return  # this job was re-run
            lines += [json.dumps(r, sort_keys=True) for r in rows]
            ledger.write_text("\n".join(lines) + "\n")
            (w / "README.md").write_text(summary(parse(lines), now, repo))
            git(w, "add", "-A")
            git(w, "commit", "-q", "-m", f"ledger: run {rows[0]['run']} attempt {rows[0]['attempt']}")
            if git(w, "push", "-q", remote, f"HEAD:refs/heads/{BRANCH}", ok=(0, 1)).returncode == 0:
                return
            git(w, "update-ref", "-d", "HEAD")  # lost the race: drop our commit
            time.sleep(random.uniform(0, 2 + n))
    raise RuntimeError(f"could not push the ledger in {TRIES} tries")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run_id", type=int)
    ap.add_argument("attempt", type=int)
    ap.add_argument("--dry-run", action="store_true", help="print the lines, push nothing")
    a = ap.parse_args()
    repo = os.environ["GITHUB_REPOSITORY"]
    rows = rows_for(pw.Api(repo, os.environ["GITHUB_TOKEN"]), a.run_id, a.attempt)
    print("\n".join(json.dumps(r, sort_keys=True) for r in rows) or "nothing to record")
    if rows and not a.dry_run:
        push(rows, f"https://github.com/{repo}", datetime.now(timezone.utc), repo)
    return 0


if __name__ == "__main__":
    sys.exit(main())
