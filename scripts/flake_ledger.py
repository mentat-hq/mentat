#!/usr/bin/env python3
"""Flake ledger (#416). Run by .github/workflows/flake-ledger.yml.

`record RUN_ID --out FILE`: after "CI" or "real-vscode" completes, append one JSON line per failed job (kind, step,
error line, signature) and one `pass` line for a green run, to FILE (the `flake-ledger` branch, ledger.jsonl).
`weekly --ledger FILE`: a commit that has both a failed and a green run of the same workflow is a FLAKE (a re-run fixed
it). Posts the week's summary to the issue labelled `flake-ledger` and files a bug for each signature that flaked 3+
times and has no open bug yet. Reads runs through the API only; never runs PR code. Log text is escaped (pw.safe).

  GITHUB_TOKEN=... GITHUB_REPOSITORY=o/r python3 scripts/flake_ledger.py record RUN_ID --out ledger.jsonl
  GITHUB_TOKEN=... GITHUB_REPOSITORY=o/r python3 scripts/flake_ledger.py weekly --ledger ledger.jsonl [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pr_watch as pw  # noqa: E402  (Api, classify_run)

MIN_FLAKES_FOR_BUG = 3
LABEL_LEDGER, LABEL_FLAKE = "flake-ledger", "flake"


def rows_for(run: dict, results: list[dict]) -> list[dict]:
    base = {"ts": run.get("updated_at") or datetime.now(timezone.utc).isoformat(), "workflow": run.get("name"),
            "run": run["id"], "attempt": run.get("run_attempt", 1), "sha": run.get("head_sha"), "branch": run.get("head_branch"),
            "event": run.get("event"), "pr": [p["number"] for p in run.get("pull_requests") or []]}
    if run.get("conclusion") == "success":
        return [{**base, "result": "pass"}]
    return [{**base, "result": "fail", "job": r["job"], "step": r.get("step", ""), "kind": r["kind"],
             "error": r.get("error_line", "")[:200], "sig": r["sig"]} for r in results if r.get("kind") != "superseded"]


def record(api, run_id: int, out: Path) -> int:
    run = api.get(f"/repos/{api.repo}/actions/runs/{run_id}")
    if run.get("name") not in pw.WATCHED or run.get("path", "").split("@")[0] != pw.WORKFLOW_FILES[run["name"]]:
        print(f"not a watched workflow: {run.get('name')}")
        return 0
    if run.get("conclusion") not in ("success", "failure", "timed_out"):
        return 0  # cancelled or skipped: says nothing about flakiness
    results = [] if run["conclusion"] == "success" else pw.classify_run(api, run)
    rows = rows_for(run, results)
    with out.open("a") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")
    print(f"recorded {len(rows)} row(s) for run {run_id}")
    return 0


def load(path: Path, since: datetime) -> list[dict]:
    rows = []
    for line in path.read_text().splitlines() if path.exists() else []:
        try:
            r = json.loads(line)
            if datetime.fromisoformat(r["ts"].replace("Z", "+00:00")) >= since:
                rows.append(r)
        except (ValueError, KeyError):
            continue
    return rows


def flakes(rows: list[dict]) -> list[dict]:
    """Failure rows whose commit (same workflow) also has a green run: a re-run fixed it."""
    green = {(r["sha"], r["workflow"]) for r in rows if r["result"] == "pass"}
    return [r for r in rows if r["result"] == "fail" and (r["sha"], r["workflow"]) in green]


def offenders(fl: list[dict]) -> list[tuple[str, int, dict]]:
    by: dict[str, list[dict]] = {}
    for r in fl:
        by.setdefault(r["sig"], []).append(r)
    return sorted(((s, len(v), v[-1]) for s, v in by.items()), key=lambda t: -t[1])


def summary(rows: list[dict], days: int = 7) -> str:
    fails = [r for r in rows if r["result"] == "fail"]
    fl = flakes(rows)
    runs = len({r["run"] for r in rows})
    lines = [f"**Flake ledger, last {days} days:** {runs} finished runs, {len(fails)} failed jobs, {len(fl)} of them flakes "
             f"(the same commit passed on a re-run).", ""]
    if fl:
        lines += ["| flakes | job | step | kind | error |", "|---|---|---|---|---|"]
        for sig, n, last in offenders(fl)[:8]:
            lines.append(f"| {n} | {last['job']} | {pw.safe(last['step'], 60)} | {last['kind']} | `{pw.safe(last['error'], 120)}` |")
    else:
        lines.append("No flakes this week.")
    kinds: dict[str, int] = {}
    for r in fails:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    if kinds:
        lines += ["", "Failures by kind: " + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items(), key=lambda kv: -kv[1]))]
    return "\n".join(lines) + "\n"


def find_issue(api, label: str, sig: str | None = None) -> dict | None:
    for i in api.get(f"/repos/{api.repo}/issues?state=open&per_page=100&labels={label}") or []:
        if "pull_request" not in i and (sig is None or f"sig:{sig}" in (i.get("body") or "")):
            return i
    return None


def ensure_label(api, name: str) -> None:
    try:
        api.call("POST", f"/repos/{api.repo}/labels", {"name": name, "color": "fbca04"})
    except Exception:  # already exists
        pass


def weekly(api, ledger: Path, dry: bool = False) -> int:
    since = datetime.now(timezone.utc) - timedelta(days=7)
    rows = load(ledger, since)
    text = summary(rows)
    todo = [(s, n, r) for s, n, r in offenders(flakes(rows)) if n >= MIN_FLAKES_FOR_BUG]
    if dry:
        print(text)
        for s, n, r in todo:
            print(f"would file a bug: {n} flakes of {r['job']} / {r['step']}: {r['error']} [{s}]")
        return 0
    for lb in (LABEL_LEDGER, LABEL_FLAKE):
        ensure_label(api, lb)
    led = find_issue(api, LABEL_LEDGER)
    if led:
        api.call("POST", f"/repos/{api.repo}/issues/{led['number']}/comments", {"body": text})
    else:
        api.call("POST", f"/repos/{api.repo}/issues", {"title": "Flake ledger (weekly)", "body": text, "labels": [LABEL_LEDGER, "no-issue"]})
    for sig, n, r in todo:
        if find_issue(api, LABEL_FLAKE, sig):
            continue
        body = (f"Flaked {n} times in the last 7 days (the same commit failed, then passed on a re-run).\n\n"
                f"- job: {r['job']}\n- step: {pw.safe(r['step'], 80)}\n- kind: {r['kind']}\n- last error: `{pw.safe(r['error'], 200)}`\n"
                f"- last run: {r['run']}\n\nFound by the flake ledger (scripts/flake_ledger.py). Fix the cause, don't just re-run.\n\n<!-- sig:{sig} -->")
        api.call("POST", f"/repos/{api.repo}/issues", {"title": f"Flaky: {r['job']} / {pw.safe(r['step'], 50) or 'job'}", "body": body, "labels": [LABEL_FLAKE, "bug"]})
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("run_id", type=int)
    r.add_argument("--out", type=Path, required=True)
    w = sub.add_parser("weekly")
    w.add_argument("--ledger", type=Path, required=True)
    w.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    repo, token = os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GITHUB_TOKEN", "")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or not token:
        print("set GITHUB_REPOSITORY=owner/repo and GITHUB_TOKEN", file=sys.stderr)
        return 2
    api = pw.Api(repo, token)
    return record(api, a.run_id, a.out) if a.cmd == "record" else weekly(api, a.ledger, a.dry_run)


if __name__ == "__main__":
    sys.exit(main())
