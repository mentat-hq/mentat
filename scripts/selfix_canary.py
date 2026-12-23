#!/usr/bin/env python3
"""Self-fix canary: let mentat fix one of its own issues on the idle odin GPU, then score it later.

Each attempt runs bench/selfhost/drive.py through the GPU queue (gpu-run.sh), finds the self-fix PR it
opened (label needs-review, never auto-merged), and appends one row to experiments.jsonl (exp.py format,
suite "selfix-canary"). `--tally` re-reads GitHub and fills in per attempt:
  ci_green           every check on the PR head passed
  zero_edit_merge    merged, and the merged head is still the agent's last pushed commit (no human edits)
plus a summary row with both rates.

    python3 scripts/selfix_canary.py run [--issue N | --task TEXT] [--dry-run]

The task is the issue's own title and body (capped at ISSUE_TEXT_MAX), plus the ask to open a PR, because the
canary scores the PR: a bare "fix issue #N" left the agent guessing what the issue says (#652).
    python3 scripts/selfix_canary.py tally [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exp  # noqa: E402

REPO = exp.REPO_ROOT
SUITE = "selfix-canary"
GPU_RUN = Path.home() / ".cache/mentat/gpu-run.sh"
DRIVE = REPO / "bench/selfhost/drive.py"
AGENT_TRAILER = "co-authored-by: mentat"
ISSUE_TEXT_MAX = 4000
REFUSED = 3  # no attempt was made: a self-fix PR is open (pr_sla.REFUSED) or RAM is low (gpu-run.sh)


def sh(cmd: list[str], cwd: Path = REPO) -> str:
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True).stdout


def gh_json(args: list[str]):
    return json.loads(sh(["gh", *args]) or "null")


def find_drive() -> Path | None:
    return DRIVE if DRIVE.is_file() else None


def pick_issue() -> int:
    issues = gh_json(["issue", "list", "--label", "good-for-mentat", "--state", "open",
                      "--json", "number", "--limit", "20"]) or []
    if not issues:
        raise SystemExit("no open good-for-mentat issue to try")
    return min(i["number"] for i in issues)


def task_text(n: int, title: str, body: str) -> str:
    """What the agent is asked: the issue itself, then how to hand it in (the trailer and the needs-review
    label are added by mentat itself on commit and `gh pr create`)."""
    body = (body or "").strip()
    if len(body) > ISSUE_TEXT_MAX:
        body = body[:ISSUE_TEXT_MAX].rstrip() + "\n[issue text cut]"
    return (f"Fix issue #{n}: {title.strip()}\n\n{body}\n\n"
            f"When the fix works and its tests pass: commit it on a branch, push the branch, and open a PR "
            f"with `gh pr create` whose body says `Closes #{n}`. Do not merge it.")


def issue_task(n: int) -> str:
    v = gh_json(["issue", "view", str(n), "--json", "title,body"]) or {}
    return task_text(n, str(v.get("title") or ""), str(v.get("body") or ""))


def drive_cmd(drive: Path, task: str, stem: Path) -> list[str]:
    return [str(GPU_RUN), "selfix-canary", sys.executable, str(drive), "--dir", str(REPO), "--task", task,
            "--log", f"{stem}.jsonl", "--ctl", f"{stem}.ctl", "--new-chat"]  # each attempt starts cold


def find_pr(since: str) -> dict | None:
    prs = gh_json(["pr", "list", "--label", "needs-review", "--state", "all", "--json",
                   "number,createdAt,headRefOid", "--limit", "20"]) or []
    new = [p for p in prs if p.get("createdAt", "") >= since]
    return max(new, key=lambda p: p["createdAt"]) if new else None


def attempt_row(task: str, ts: str, pr: dict | None) -> dict:
    return {"exp_id": f"{SUITE}/{ts}", "ts": ts, "suite": SUITE, "agent": "mentat", "task": task.split("\n", 1)[0],
            "pr": pr["number"] if pr else None, "agent_head": pr.get("headRefOid", "") if pr else "",
            "ci_green": None, "zero_edit_merge": None}


def last_agent_commit(commits: list[dict]) -> str:
    """oid of the newest commit carrying mentat's Co-Authored-By trailer ('' if none)."""
    for c in reversed(commits or []):
        text = f"{c.get('messageHeadline', '')}\n{c.get('messageBody', '')}".lower()
        if AGENT_TRAILER in text:
            return str(c.get("oid") or "")
    return ""


def score_pr(row: dict) -> dict:
    if not row.get("pr"):
        return {**row, "ci_green": False, "zero_edit_merge": False}
    v = gh_json(["pr", "view", str(row["pr"]), "--json", "state,headRefOid,statusCheckRollup,commits"]) or {}
    # The agent may push again after the run first saw the PR: trust its last trailer commit, not first-seen head.
    row = {**row, "agent_head": last_agent_commit(v.get("commits") or []) or row.get("agent_head", "")}
    checks = v.get("statusCheckRollup") or []
    ok = {"SUCCESS", "NEUTRAL", "SKIPPED"}
    green = bool(checks) and all((c.get("conclusion") or c.get("state")) in ok for c in checks)
    zero = v.get("state") == "MERGED" and bool(row.get("agent_head")) and v.get("headRefOid") == row["agent_head"]
    return {**row, "ci_green": green, "zero_edit_merge": zero}


def summary(rows: list[dict]) -> dict:
    att = [r for r in rows if r.get("suite") == SUITE and "task" in r]
    n = len(att)
    rate = lambda k: round(100.0 * sum(1 for r in att if r.get(k)) / n, 1) if n else 0.0  # noqa: E731
    return {"exp_id": f"{SUITE}/summary", "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "suite": SUITE, "agent": "mentat", "n_tasks": n, "ci_green_rate": rate("ci_green"),
            "zero_edit_merge_rate": rate("zero_edit_merge")}


def write_registry(rows: list[dict], reg: Path) -> None:
    reg.parent.mkdir(parents=True, exist_ok=True)
    reg.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows))


def cmd_run(args) -> int:
    reg = args.registry or exp.default_registry_path()
    if args.task:
        task = args.task
    elif args.dry_run:
        task = task_text(args.issue or 0, "(dry run)", "")
    else:
        task = issue_task(args.issue or pick_issue())
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    drive = find_drive() or Path("bench/selfhost/drive.py")
    stem = exp.bench_dir() / "canary" / ts.replace(":", "")
    cmd = drive_cmd(drive, task, stem)
    if args.dry_run:
        print("would run:", " ".join(cmd))
        print("would record:", json.dumps(attempt_row(task, ts, None)))
        return 0
    if not find_drive():
        raise SystemExit(f"drive.py not found: {DRIVE}")
    stem.parent.mkdir(parents=True, exist_ok=True)
    if subprocess.run(cmd, cwd=REPO, check=False).returncode == REFUSED:
        print("not started: see the reason above; no attempt recorded")
        return REFUSED
    rows = exp.load_registry(reg) + [attempt_row(task, ts, find_pr(ts))]
    write_registry(rows, reg)
    print(json.dumps(rows[-1]))
    return 0


def cmd_tally(args) -> int:
    reg = args.registry or exp.default_registry_path()
    rows = [r for r in exp.load_registry(reg) if r.get("exp_id") != f"{SUITE}/summary"]
    out = [score_pr(r) if r.get("suite") == SUITE and not args.dry_run else r for r in rows]
    s = summary(out)
    print(json.dumps(s))
    if not args.dry_run:
        write_registry(out + [s], reg)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--registry", type=Path, default=None, help="experiments.jsonl path")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="one canary attempt")
    r.add_argument("--issue", type=int, default=0, help="issue to try (default: oldest good-for-mentat issue)")
    r.add_argument("--task", default="", help="raw task text instead of an issue")
    r.add_argument("--dry-run", action="store_true", help="print, touch no GitHub/GPU")
    t = sub.add_parser("tally", help="recompute rates from GitHub")
    t.add_argument("--dry-run", action="store_true", help="rates from stored rows only, no GitHub")
    args = ap.parse_args(argv)
    return cmd_run(args) if args.cmd == "run" else cmd_tally(args)


if __name__ == "__main__":
    raise SystemExit(main())
