"""`mentat pr watch N`: wait for a pull request and say in one line how it ended (#357, docs/plans/pr-watch.md).

Plain code, no model. It only reads, through the user's own `gh`: it never re-runs, repairs or merges anything. It asks
once a minute, then more slowly, for LIMIT seconds at most. Names and log lines come from the pull request, so plain()
keeps them from controlling the terminal. Exit code: 0 merged or ready, 1 anything else, 2 GitHub couldn't be asked.
"""
import json
import subprocess
import sys
import time
from typing import Callable, NamedTuple

from . import ci_classify as cc

FIRST, GROW, MOST, LIMIT = 60.0, 1.2, 300.0, 2 * 3600.0  # seconds between looks: the first, growth, the longest; in all
CONFIRM = 30.0  # GitHub adds a job only when the one it needs has finished, so "all passed" is looked at twice
MISSES = 3      # looks in a row that may fail once GitHub has answered
FAILED = {"failure", "timed_out", "startup_failure", "action_required"}
REPO = "repos/{owner}/{repo}"  # gh fills these in from the folder's git remote


class GhError(Exception):
    """GitHub couldn't be asked; the text is one sentence for the user."""


class Look(NamedTuple):
    end: str  # merged, closed, conflict, red, cancelled, dropped, behind, ready; "" = go on waiting
    text: str  # the final line, or what it waits for
    sha: str = ""


def plain(text, width: int = 240) -> str:
    return " ".join("".join(c if c.isprintable() else " " for c in str(text or "")).split())[:width]


def gh(path: str) -> str:
    try:
        for more in ([], ["--allow-escape-sequences"]):  # a newer gh refuses a log with colors without it, an older one doesn't know it
            r = subprocess.run(["gh", "api", path, *more], capture_output=True, encoding="utf-8", errors="replace", timeout=60)
            if r.returncode == 0 or "--allow-escape-sequences" not in r.stderr:
                break
    except FileNotFoundError:
        raise GhError("This needs GitHub's command line tool, gh. Get it from cli.github.com, then run: gh auth login") from None
    except subprocess.TimeoutExpired:
        raise GhError("GitHub didn't answer.") from None
    if r.returncode == 0:
        return r.stdout
    err = r.stderr.strip()
    if "HTTP 404" in err:
        raise GhError("GitHub doesn't have this pull request in this folder's project, or your account can't see it.")
    if "gh auth login" in err:
        raise GhError("gh isn't signed in to GitHub. Run: gh auth login")
    if "error connecting to" in err or "dial tcp" in err:
        raise GhError("GitHub can't be reached. Check the internet connection.")
    raise GhError(f"gh failed: {plain(err.splitlines()[-1] if err else 'no reason given')}")


def _pages(ask: Callable, path: str, key: str = "", most: int = 10) -> list[dict]:
    out: list[dict] = []
    for page in range(1, most + 1):
        got = json.loads(ask(f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}"))
        out += got[key] if key else got
        if len(out) < 100 * page:
            break
    return out


def _explain(ask: Callable, run: dict) -> tuple[str, str]:
    """(kind, first error line) of one check that didn't pass."""
    title = (run.get("output") or {}).get("title")
    if (run.get("app") or {}).get("slug") != "github-actions" or run["conclusion"] == "action_required":
        return "unknown", title or "GitHub gives no reason"  # another service's check has no job log here

    def read(path: str) -> str:
        try:
            return ask(f"{REPO}/{path}")
        except GhError:
            return ""
    job = json.loads(read(f"actions/jobs/{run['id']}") or "{}")
    notes = [a.get("message") or "" for a in json.loads(read(f"check-runs/{run['id']}/annotations") or "[]")]
    log, step = read(f"actions/jobs/{run['id']}/logs"), cc.failed_step(job)
    if run["conclusion"] == "failure" and not log and not step:
        return "unknown", "its log couldn't be read"
    r = cc.classify_job(job=run["name"], conclusion=run["conclusion"], log=log, failed_step=step,
                        annotations=notes, minutes=cc.minutes(job))
    return r.kind, r.error_line


def _checks(ask: Callable, sha: str) -> list[dict]:
    """The newest run of every check on this commit, with old-style commit statuses in the same shape."""
    runs = cc.latest_check_runs(_pages(ask, f"{REPO}/commits/{sha}/check-runs?filter=latest", "check_runs"))
    for s in _pages(ask, f"{REPO}/commits/{sha}/status", "statuses"):
        done = s["state"] != "pending"
        runs.append({"name": s["context"], "status": "completed" if done else "pending", "completed_at": s.get("updated_at"),
                     "conclusion": ("success" if s["state"] == "success" else "failure") if done else None,
                     "output": {"title": s.get("description")}})
    return runs


def look(n: int, ask: Callable = gh) -> Look:
    """One look at pull request n."""
    pr = json.loads(ask(f"{REPO}/pulls/{n}"))
    name, sha, state = f"Pull request {n}", pr["head"]["sha"], pr.get("mergeable_state")
    base = plain(pr["base"]["ref"], 60)
    if pr.get("merged"):
        return Look("merged", f"{name} is merged.", sha)
    if pr["state"] == "closed":
        return Look("closed", f"{name} was closed without merging.", sha)
    if pr.get("mergeable") is False or state == "dirty":
        return Look("conflict", f"{name} has a conflict with {base}. It can't merge until that is resolved.", sha)

    runs = _checks(ask, sha)
    bad = sorted((r for r in runs if r["status"] == "completed" and r["conclusion"] in FAILED | {"cancelled"}),
                 key=lambda r: r.get("completed_at") or "")
    running = sum(r["status"] != "completed" for r in runs)
    failed = sum(r["conclusion"] in FAILED for r in bad)
    for r in bad:
        if running and r["conclusion"] == "cancelled":
            continue  # the running ones may replace it; a time limit is told at the end
        kind, line = _explain(ask, r)
        if kind == "superseded":  # cancelled, and not by its time limit
            continue
        more = failed - (r["conclusion"] in FAILED)
        return Look("red", f"{name} is red. {plain(r['name'], 80)} failed ({kind}): {plain(line)}"
                    + (" (running it again can help)" if kind == "infra" else "")
                    + (f" (and {more} more failed)" if more else ""), sha)
    if running:
        return Look("", f"{running} of {len(runs)} checks", sha)
    if bad:
        return Look("cancelled", f"{name} isn't ready. {plain(bad[0]['name'], 80)} was cancelled, so it has to run again.", sha)
    if state == "behind":
        return Look("behind", f"{name} isn't ready. Its branch is behind {base} and has to be updated first.", sha)
    if state == "blocked" and (not runs or pr.get("auto_merge")):
        return Look("", "a check to start, or a review that GitHub asks for", sha)
    if pr.get("auto_merge"):
        return Look("", "GitHub to merge it, all checks passed", sha)
    queue = [e for e in _pages(ask, f"{REPO}/issues/{n}/events")
             if e["event"] in ("added_to_merge_queue", "removed_from_merge_queue")][-1:]
    if queue and queue[0]["event"] == "added_to_merge_queue":
        return Look("", "the merge queue, all checks passed", sha)
    if queue and queue[0]["created_at"] > max((r.get("completed_at") or "" for r in runs), default=""):  # no newer push
        return Look("dropped", f"{name} isn't merged. The merge queue took it out, often because a check failed there.", sha)
    if pr.get("mergeable") is None:
        return Look("", "GitHub to say whether it can merge", sha)
    passed = sum(r["conclusion"] == "success" for r in runs)
    what = f"{passed} check{'s' * (passed != 1)} passed and none failed" if passed else "it has no check that ran"
    notes = [" It is still a draft."] * bool(pr.get("draft"))
    if state == "blocked":
        notes.append(" GitHub still blocks the merge, for example until someone reviews it.")
    return Look("ready", f"{name} is ready: {what}.{''.join(notes)}", sha)


def watch(n: int, ask: Callable = gh, sleep: Callable = time.sleep, clock: Callable = time.monotonic,
          say: Callable = lambda s: print(s, file=sys.stderr, flush=True)) -> tuple[int, str]:
    """(exit code, the one line that says how it ended)."""
    start, wait, misses, said = clock(), FIRST, 0, False
    last: Look | None = None
    while True:
        try:
            now, misses = look(n, ask), 0
        except (GhError, ValueError, KeyError, TypeError) as e:
            misses += 1
            if last is None or misses >= MISSES:
                return 2, str(e) if isinstance(e, GhError) else "GitHub's answer couldn't be read. Is something in between, like a sign-in page?"
            now = last._replace(end="")  # a short break in the connection
        settled = last is not None and (now.end, now.sha) == (last.end, last.sha)
        if now.end and (now.end in ("merged", "closed", "conflict", "red") or settled):
            return int(now.end not in ("merged", "ready")), now.text
        if not said and not now.end:
            said = True
            say(f"Watching pull request {n}, waiting for {now.text}. Ctrl+C stops.")
        pause = CONFIRM if now.end else wait
        if clock() - start + pause > LIMIT:
            return 1, f"Stopped watching after {LIMIT / 3600:g} hours. Pull request {n} is still open, waiting for {now.text}."
        if not now.end:
            wait = min(wait * GROW, MOST)
        last = now
        sleep(pause)
