#!/usr/bin/env python3
"""Codebase Stage Card: classify merged PRs, open issues, and milestone progress."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

TYPES = ("Feature", "Bug", "Task")
_BUG_RE = re.compile(r"^(?:fix|bug|revert)(?:\([^)]*\))?(?:[:\s-]|$)", re.I)
_FEAT_RE = re.compile(r"^(?:feat|feature)(?:\([^)]*\))?(?:[:\s-]|$)|^add\s+", re.I)


def _gh(*args: str) -> str:
    res = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=60)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or f"gh {' '.join(args[:2])} failed")
    return res.stdout


def detect_repo() -> str:
    return _gh("repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner").strip()


def _label_names(item: dict) -> list[str]:
    names = []
    for lbl in item.get("labels") or []:
        raw = lbl.get("name", "") if isinstance(lbl, dict) else str(lbl)
        if raw:
            names.append(raw.strip().lower())
    return names


def classify_pr(pr: dict) -> str:
    """Classify a PR as Feature, Bug, or Task using labels first, then title."""
    for name in _label_names(pr):
        if name in {"bug", "fix", "regression", "defect"}:
            return "Bug"
        if name in {"feature", "enhancement", "feat"}:
            return "Feature"
        if name in {"task", "chore", "docs", "ci", "refactor", "test", "bench"}:
            return "Task"
    title = (pr.get("title") or "").strip()
    if _BUG_RE.match(title):
        return "Bug"
    if _FEAT_RE.match(title):
        return "Feature"
    return "Task"


def classify_issue(issue: dict) -> str:
    """Classify an open issue using GitHub type.name, falling back to labels."""
    issue_type = (issue.get("type") or {}).get("name")
    if issue_type in TYPES:
        return issue_type
    for name in _label_names(issue):
        if name == "bug":
            return "Bug"
        if name in {"enhancement", "feature"}:
            return "Feature"
        if name == "task":
            return "Task"
    return "Untyped"


def _counts_and_pcts(items: list[str]) -> tuple[dict[str, int], dict[str, float]]:
    counts = {k: 0 for k in TYPES}
    for kind in items:
        if kind in counts:
            counts[kind] += 1
    total = sum(counts.values())
    if total == 0:
        return counts, {k: 0.0 for k in TYPES}
    pcts = {k: round(counts[k] * 100.0 / total, 1) for k in TYPES}
    return counts, pcts


def classify_stage(feature_pct: float, bug_pct: float, task_pct: float) -> str:
    """Classify codebase stage from Feature/Bug/Task percentages."""
    if feature_pct >= 55:
        return "Stage 1 (Prototype)"
    if bug_pct >= 35 and feature_pct >= 20:
        return "Stage 2 (Toddler)"
    if task_pct >= 40 or (bug_pct + task_pct >= 80):
        return "Stage 3 (Teenager / Hardening)"
    return "Stage 4 (Mature)"


def read_latest_milestone(path: Path = Path("bench/milestones.jsonl")) -> dict | None:
    """Read the latest milestone entry from bench/milestones.jsonl if present."""
    if not path.is_file():
        return None
    latest = None
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            latest = json.loads(line)
    return latest


def focus_rule(merged_stage: str, open_stage: str, open_counts: dict[str, int], milestone: dict | None) -> str:
    """Return the actionable focus rule for the current stage and milestone."""
    del open_counts
    if milestone and milestone.get("pass_rate") is not None:
        rate = float(milestone["pass_rate"])
        if rate > 1.0:
            rate /= 100.0
        if rate < 0.35:
            return "Hold Features < 15%, run 100% Bug + Task until M1 >= 35% (park open Features)."
        if rate < 0.50:
            return "Keep Features <= 25%; prioritize Bug + Task toward M2 >= 50%."
    if merged_stage == "Stage 3 (Teenager / Hardening)" and open_stage == "Stage 1 (Prototype)":
        return "Open queue is Feature-heavy for a Hardening phase; park non-essential Features and focus on Bug + Task."
    return "Balanced stage — target ~1 Feature per 2 Bug/Task PRs."


def _fetch_merged_prs(repo: str, limit: int) -> list[dict]:
    out = _gh("pr", "list", "--repo", repo, "--state", "merged", "--limit", str(limit), "--json", "number,title,labels,mergedAt")
    return json.loads(out or "[]")


def _fetch_open_issues(repo: str) -> list[dict]:
    out = _gh("api", "--paginate", "--slurp", f"repos/{repo}/issues?state=open&per_page=100")
    pages = json.loads(out or "[]")
    items = [item for page in pages for item in (page if isinstance(page, list) else [page])]
    return [item for item in items if "pull_request" not in item]


def build_pulse(repo: str, prs: list[dict], issues: list[dict], milestone: dict | None) -> dict:
    pr_kinds = [classify_pr(pr) for pr in prs]
    m_counts, m_pcts = _counts_and_pcts(pr_kinds)
    merged_stage = classify_stage(m_pcts["Feature"], m_pcts["Bug"], m_pcts["Task"])

    issue_kinds = [classify_issue(issue) for issue in issues]
    o_counts, o_pcts = _counts_and_pcts(issue_kinds)
    o_counts["Untyped"] = sum(1 for k in issue_kinds if k == "Untyped")
    open_stage = classify_stage(o_pcts["Feature"], o_pcts["Bug"], o_pcts["Task"])

    return {
        "repo": repo,
        "merged": {"count": len(prs), "counts": m_counts, "pcts": m_pcts, "stage": merged_stage},
        "open": {"count": len(issues), "counts": o_counts, "pcts": o_pcts, "stage": open_stage, "mismatch": open_stage != merged_stage},
        "milestone": milestone,
        "focus_rule": focus_rule(merged_stage, open_stage, o_counts, milestone),
    }


def format_card(pulse: dict) -> str:
    m, o, ms = pulse["merged"], pulse["open"], pulse["milestone"]
    mp, oc = m["pcts"], o["counts"]
    lines = [
        "Codebase Stage Card",
        f"Repo: {pulse['repo']}",
        f"Merged (last {m['count']} PRs): {m['stage']} — {mp['Feature']:.0f}% Feature / {mp['Bug']:.0f}% Bug / {mp['Task']:.0f}% Task",
        f"Open Queue ({o['count']} issues): {o['stage']} — {oc['Feature']} Feature / {oc['Bug']} Bug / {oc['Task']} Task / {oc['Untyped']} Untyped",
    ]
    if o["mismatch"] and o["count"] > 0:
        lines.append(f"Mismatch: Open queue ({o['stage']}) != Merged ({m['stage']})")
    if ms and ms.get("pass_rate") is not None:
        pct = float(ms["pass_rate"])
        if pct <= 1.0:
            pct *= 100.0
        lines.append(f"North Star: {ms.get('milestone', 'M?')} {pct:.1f}% (--heldout)")
    lines.append(f"Focus: {pulse['focus_rule']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Show Codebase Stage Card for a GitHub repo.")
    ap.add_argument("--repo", help="GitHub owner/repo (defaults to current repo via gh)")
    ap.add_argument("--prs", type=int, default=30, help="Number of recent merged PRs to inspect (default: 30)")
    ap.add_argument("--json", action="store_true", dest="as_json", help="Emit machine-readable JSON")
    args = ap.parse_args(argv)

    repo = args.repo or detect_repo()
    pulse = build_pulse(repo, _fetch_merged_prs(repo, args.prs), _fetch_open_issues(repo), read_latest_milestone())
    print(json.dumps(pulse, indent=2) if args.as_json else format_card(pulse))
    return 0


if __name__ == "__main__":
    sys.exit(main())
