"""Done-gate: work counts as done only when its PRs are merged. `mentat loops done <thread-or-PR>`.

A target is a PR number ("388", "PR 388", "#388") or a thread name. For a thread, the PRs are the `prs` listed on
its open-loops records (`session` == the thread name) and its records must all be closed. Each PR must be merged,
or closed unmerged with a "follow-up #N" in its description. Everything else is a blocker, one line each, with the
PR watch comment's first error line (comment starting `<!-- mentat-pr-watch`) when there is one.
One check per call; no polling. `gh` is called as `gh api repos/{owner}/{repo}/...` from the current repo.
"""
import json
import re
import subprocess
import time
from pathlib import Path
from typing import Callable

from . import loops

FOLLOW_UP = re.compile(r"follow-?up:?\s*#\d+", re.I)


def gh_json(path: str):
    r = subprocess.run(["gh", "api", path], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip().splitlines()[-1:] or ["gh failed"])
    return json.loads(r.stdout)


def parse_pr(target: str) -> int | None:
    m = re.fullmatch(r"(?:pr\s*|#)?(\d+)", target.strip(), re.I)
    return int(m.group(1)) if m else None


def _watch_line(comments: list[dict]) -> str:
    for c in reversed(comments):
        body = c.get("body") or ""
        if body.startswith("<!-- mentat-pr-watch"):
            lines = [ln.strip() for ln in body.splitlines()[1:] if ln.strip() and not ln.startswith("<!--")]
            return lines[0][:160] if lines else ""
    return ""


def pr_blocker(n: int, fetch: Callable = gh_json, stamp: str = "") -> str | None:
    """None when PR n is done, else one line saying why not."""
    try:
        pr = fetch(f"repos/{{owner}}/{{repo}}/pulls/{n}")
    except Exception as e:  # not checked is never reported as done
        return f"PR {n}: not checked ({e}){stamp}"
    if pr.get("merged"):
        return None
    if pr.get("state") == "closed":
        return None if FOLLOW_UP.search(pr.get("body") or "") else f"PR {n}: closed without merging and no follow-up #N{stamp}"
    bits = ["draft" if pr.get("draft") else "open"]
    bits.append("auto-merge armed" if pr.get("auto_merge") else "no auto-merge")
    if pr.get("mergeable_state") == "dirty":
        bits.append("conflict with main")
    elif pr.get("mergeable_state") == "blocked":
        bits.append("checks pending or red")
    try:
        watch = _watch_line(fetch(f"repos/{{owner}}/{{repo}}/issues/{n}/comments?per_page=100"))
    except Exception:
        watch = ""
    return f"PR {n}: {', '.join(bits)}" + (f" ({watch})" if watch else "") + stamp


def check(root: Path, target: str, fetch: Callable = gh_json, now: float | None = None) -> tuple[bool, list[str]]:
    """(done, one line per blocker, or one 'ok' line)."""
    now = time.time() if now is None else now
    stamp = f" (checked {time.strftime('%H:%M', time.gmtime(now))} UTC)"
    pr = parse_pr(target)
    prs, blockers = ([pr] if pr else []), []
    if not pr:
        recs = [r for r in loops.load(root).values() if r.get("session") == target]
        if not recs:
            return False, [f"{target}: no open-loops records for this thread, so nothing proves it is done{stamp}"]
        for r in recs:
            prs += [int(x) for x in r.get("prs") or [] if int(x) not in prs]
            if r.get("state") in ("open", "done", "failed", "stale"):
                blockers.append(f"loop {r['id']} {r['state']}: {r['why']}{stamp}")
        if not prs:
            blockers.append(f"{target}: no PR recorded on its loops{stamp}")
    blockers += [b for n in prs if (b := pr_blocker(n, fetch, stamp))]
    return (not blockers), blockers or [f"{target}: done, PR {', '.join(map(str, prs))} merged{stamp}"]
