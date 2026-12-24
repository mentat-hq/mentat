"""Sort a failed CI job into one kind of failure, and say whether a retry can help (#357).

Kinds (the `kind` field):
  timeout         the job hit its time limit (cancelled at or near timeout-minutes). Never retried: a slow
                  suite is slow again. Look at what got slower.
  fidelity        UI fidelity under 90 for at least one state this PR changed. Fix the UI, never re-approve.
  stale-approval  the states under 90 have no mockup yet, or fail the same way on main: the approval is
                  old, not this PR's fault. Only the person approves a new look (docs/mockups.md).
  conflict        the PR has a merge conflict with main, so checks can't run and auto-merge waits silently.
  test-fail       a test, syntax check or real VS Code recipe failed.
  infra           the runner, network or a download broke (GitHub, CDN, apt). The only kind that may be
                  retried, at most once per commit (see may_retry).
  superseded      cancelled because a newer push replaced the run. Not a failure: say nothing.

Pure stdlib, no network, no other mentat module: `mentat pr watch` (prwatch.py) and this repo's CI (scripts/pr_watch.py,
which runs without mentat installed) fetch jobs and logs and call classify_job(). Offline use:
  uv run python -m mentat.ci_classify JOB_LOG.txt [--job-name NAME] [--conclusion failure] [--minutes 15.2]
prints the result as JSON (mentat and agent threads can run it on a downloaded log).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime

KINDS = ("timeout", "fidelity", "stale-approval", "conflict", "test-fail", "infra", "superseded")

# A job cancelled within this many minutes of a known limit counts as a timeout even without the annotation.
NEAR_LIMIT_MIN = 1.0

TIMEOUT_TEXT = re.compile(r"exceeded the maximum execution time|has timed out|timeout-minutes", re.I)

# Runner, network and download failures: nothing in the PR can cause or fix these.
INFRA_PATTERNS = [
    r"Could not resolve host",
    r"curl: \(\d+\)",
    r"Connection (?:reset|refused|timed out)",
    r"ECONNRESET|ETIMEDOUT|EAI_AGAIN|socket hang up",
    r"\b(?:502|503|504) (?:Bad Gateway|Service Unavailable|Gateway Time-?out)",
    r"Internal Server Error",
    r"API rate limit exceeded|secondary rate limit|toomanyrequests",
    r"No space left on device",
    r"The runner has received a shutdown signal",
    r"lost communication with the server",
    r"The hosted runner encountered an error",
    r"Unable to download artifact|Failed to (?:download|upload) artifact|Artifact download failed",
    r"fatal: unable to access 'https://",
    r"Failed to fetch https?://[^\s]*(?:archive|security)\.ubuntu\.com",
    r"No VS Code \.deb \(download failed",
    r"Error: getaddrinfo",
]
INFRA_RE = re.compile("|".join(f"(?:{p})" for p in INFRA_PATTERNS), re.I)

# First lines worth showing, best first. Each is tried over the whole log before the next.
ERROR_LINE_PATTERNS = [
    re.compile(r"^FAILED \S+"),                                # pytest summary line: test name + reason
    re.compile(r"^E\s+\S"),                                    # pytest assertion detail
    re.compile(r"^FAIL \S"),                                   # vscode-real-check / uicheck recipe
    re.compile(r"^UI fidelity vs approved mockups: .*"),
    re.compile(r"\b(?:SyntaxError|TypeError|ReferenceError|ImportError|ModuleNotFoundError|NameError)\b"),
    re.compile(r"^\s*File \".*\", line \d+"),
    re.compile(r"^(?:Error|error|ERROR)[:\s]"),
    re.compile(r"^::error::|^##\[error\](?!Process completed with exit code)"),
]

TS_PREFIX = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z ?")
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|\[(?:\d+;)*\d+m")
FID_SUMMARY = re.compile(r"UI fidelity vs approved mockups: (\d+)/(\d+) states at ([\d.]+)\+")
FID_ROW = re.compile(r"^\| ([a-z0-9][\w.-]*) \| \**([\d.]+)\** \|(.*)$")


@dataclass
class Result:
    kind: str
    job: str
    step: str = ""
    error_line: str = ""
    may_retry: bool = False
    why: str = ""
    states: list[str] = field(default_factory=list)   # fidelity / stale-approval: states under the gate
    context: list[str] = field(default_factory=list)  # ~40 log lines around the error, for a model or a person

    def to_dict(self) -> dict:
        return asdict(self)


MAX_LINE = 2000      # chars per line: logs are PR-controlled, and long lines make regexes slow
MAX_LINES = 50_000   # keep the last lines of a huge log


def clean_lines(log: str) -> list[str]:
    """Log text without GitHub's timestamps and ANSI colours, bounded in size."""
    return [ANSI.sub("", TS_PREFIX.sub("", ln[:MAX_LINE])).rstrip() for ln in log.splitlines()[-MAX_LINES:]]


def _command_echo(ln: str) -> bool:
    # GitHub echoes each `run:` script line (cyan in the raw log) after ##[group]Run; those are commands, not output.
    return ln.startswith("##[group]") or ln.startswith("##[endgroup]")


def _before_cleanup(lines: list[str]) -> list[str]:
    """The log up to GitHub's post-job cleanup: after a timeout, its tail shows what was still running."""
    cut = next((i for i, ln in enumerate(lines) if ln.startswith(("Post job cleanup", "##[error]The operation was canceled"))), len(lines))
    return [ln for ln in lines[:cut] if ln.strip() and not ln.startswith("##[")]


def first_error_line(lines: list[str]) -> tuple[str, int]:
    """(line, index) of the most telling error line, or ("", -1)."""
    for pat in ERROR_LINE_PATTERNS:
        for i, ln in enumerate(lines):
            if not _command_echo(ln) and pat.search(ln):
                return ln.strip(), i
    return "", -1


def context_around(lines: list[str], idx: int, before: int = 10, after: int = 30) -> list[str]:
    """~40 lines around the error, without GitHub's step headers, echoed commands or post-job cleanup."""
    if idx < 0:
        return _before_cleanup(lines)[-(before + after):]
    keep = [ln for ln in lines[max(0, idx - before): idx + after + 20]]
    cut = next((i for i, ln in enumerate(keep) if ln.startswith("Post job cleanup")), len(keep))
    return [ln for ln in keep[:cut] if not ln.startswith(("##[", "[command]", "shell: "))][: before + after]


def fidelity_states(lines: list[str], gate: float = 90.0) -> dict[str, str]:
    """{state: defects} for every state scored under the gate in a fidelity.mjs table."""
    out: dict[str, str] = {}
    for ln in lines:
        m = FID_ROW.match(ln)
        if not m:
            continue
        try:
            score = float(m.group(2))
        except ValueError:
            continue
        if score < gate:
            cells = [c.strip() for c in m.group(3).split("|")]
            out[m.group(1)] = cells[4] if len(cells) > 4 else ""  # Structure, Layout, Style, SSIM, Defects
    return out


def signature(kind: str, error_line: str) -> str:
    """Same cause on several PRs -> same signature, so it gets one fix (#357 rule 1). Numbers, hex and paths vary."""
    s = re.sub(r"0x[0-9a-f]+|\b[0-9a-f]{7,40}\b", "#", error_line.lower())
    s = re.sub(r"\d+(?:\.\d+)?", "N", s)
    s = re.sub(r"/[\w./-]+/", "/…/", s)
    return f"{kind}:{s[:160]}"


def classify_job(
    *,
    job: str,
    conclusion: str,
    log: str = "",
    failed_step: str = "",
    annotations: list[str] | None = None,
    minutes: float | None = None,
    limit_minutes: float | None = None,
    main_failing_states: set[str] | None = None,
) -> Result:
    """Classify one job that did not succeed.

    conclusion: the job's GitHub conclusion (failure, cancelled, timed_out).
    annotations: the job's check-run annotation messages (GitHub writes the timeout note there).
    minutes / limit_minutes: how long it ran and its timeout-minutes, when known.
    main_failing_states: fidelity states under the gate on main's latest scored run (stale approvals).
    """
    notes = annotations or []
    lines = clean_lines(log)
    text = "\n".join(lines)

    timed_out = conclusion == "timed_out" or any(TIMEOUT_TEXT.search(a) for a in notes)
    if not timed_out and conclusion == "cancelled" and minutes is not None and limit_minutes:
        timed_out = minutes >= limit_minutes - NEAR_LIMIT_MIN
    if timed_out:
        err = f"hit the time limit during '{failed_step or '?'}'" + (f" (ran {minutes:.1f} min)" if minutes else "")
        return Result("timeout", job, failed_step, err, False,
                      "A slow run is slow again: find what got slower (compare with main's run time).",
                      context=_before_cleanup(lines)[-20:])
    if conclusion == "cancelled":
        return Result("superseded", job, failed_step, "", False, "Cancelled by a newer run. Nothing to do.")

    fid = FID_SUMMARY.search(text)
    if fid or "fidelity" in failed_step.lower():
        under = fidelity_states(lines)
        err, idx = first_error_line(lines)
        if fid and not under and fid.group(1) == fid.group(2) and (gap := next((ln for ln in lines if ln.startswith("FAIL: ")), "")):
            # every score passed: fidelity.mjs also fails when an element shows in no state at all (coverage)
            return Result("fidelity", job, failed_step, gap, False, "Every score passed, but this isn't in any picture yet. "
                          "Add a recipe shot that shows it; a re-run can't help.", context=context_around(lines, lines.index(gap), 4))
        if fid:
            err = fid.group(0)
        states = sorted(under)
        no_mockup = [s for s, d in under.items() if "no mockup" in d]
        on_main = [s for s in states if main_failing_states and s in main_failing_states]
        rest = [s for s in states if s not in no_mockup and s not in on_main]
        if states and not rest:
            why = []
            if no_mockup:
                why.append(f"{len(no_mockup)} state(s) have no approved mockup yet")
            if on_main:
                why.append(f"{len(on_main)} fail the same way on main")
            return Result("stale-approval", job, failed_step, err, False,
                          "; ".join(why) + ". Only the person approves a new look (scripts/mockups/approve.mjs); "
                          "never re-approve to make a PR green.", states, context_around(lines, idx, 0))
        return Result("fidelity", job, failed_step, err, False,
                      "This PR's UI drifted from the approved mockup. Fix the UI; a re-run re-scores the same "
                      "screenshots and can't help.", rest or states, context_around(lines, idx, 0))

    err, idx = first_error_line(lines)
    infra = INFRA_RE.search(text)
    # An infra line counts only if no test failure is visible: a failing test that also printed "Connection
    # refused" (a mocked server) is still a test failure.
    test_seen = any(p.search(ln) for p in ERROR_LINE_PATTERNS[:3] for ln in lines)
    if infra and not test_seen:
        line = next((ln.strip() for ln in lines if INFRA_RE.search(ln) and not _command_echo(ln)), infra.group(0))
        i = next((k for k, ln in enumerate(lines) if ln.strip() == line), -1)
        return Result("infra", job, failed_step, line, True,
                      "Runner, network or download problem, not the PR. One re-run per commit.", context=context_around(lines, i))
    if not log.strip() and not failed_step:
        return Result("infra", job, failed_step, "job failed with no log and no failed step (runner lost)", True,
                      "The runner went away. One re-run per commit.")
    # Context starts at the earliest error line (pytest's E lines come before its FAILED summary).
    first = next((i for i, ln in enumerate(lines) if not _command_echo(ln) and any(p.search(ln) for p in ERROR_LINE_PATTERNS[:3])), idx)
    return Result("test-fail", job, failed_step, err or (f"step '{failed_step}' failed" if failed_step else "job failed"),
                  False, "Reproduce locally, fix, push. A re-run gives the same result.", context=context_around(lines, first))


def failed_step(job: dict) -> str:
    for s in job.get("steps") or []:
        if s.get("conclusion") in ("failure", "cancelled", "timed_out"):
            return s.get("name", "")
    for s in job.get("steps") or []:
        if s.get("status") == "in_progress":
            return s.get("name", "")
    return ""


def minutes(job: dict) -> float | None:
    try:
        a = datetime.fromisoformat(job["started_at"].replace("Z", "+00:00"))
        b = datetime.fromisoformat(job["completed_at"].replace("Z", "+00:00"))
        return (b - a).total_seconds() / 60
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def latest_check_runs(runs: list[dict]) -> list[dict]:
    """Keep only the latest check-run per (app_id, name) so retried infra jobs never trigger false closes."""
    latest: dict[tuple[object, str], dict] = {}
    for r in runs:
        key = ((r.get("app") or {}).get("id"), str(r.get("name") or ""))
        prev = latest.get(key)
        if prev is None or int(r.get("id") or 0) >= int(prev.get("id") or 0):
            latest[key] = r
    return list(latest.values())


def conflict_result(pr: int) -> Result:
    return Result("conflict", "merge", "", f"PR #{pr}: merge conflict with main, CI won't run", False,
                  "Checks can't run and auto-merge waits silently. Merge main into the branch and resolve.")


def may_retry(kinds: list[str], sha: str, retried_shas: list[str] | set[str]) -> bool:
    """The one retry rule, in code: every failure is infra, and this commit was not re-run before."""
    return bool(kinds) and all(k == "infra" for k in kinds) and sha not in set(retried_shas)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("log", help="a job log file (as downloaded from GitHub)")
    ap.add_argument("--job-name", default="job")
    ap.add_argument("--conclusion", default="failure")
    ap.add_argument("--step", default="", help="the failed step's name")
    ap.add_argument("--minutes", type=float)
    ap.add_argument("--limit", type=float, help="the job's timeout-minutes")
    a = ap.parse_args(argv)
    with open(a.log, encoding="utf-8", errors="replace") as f:
        log = f.read()
    r = classify_job(job=a.job_name, conclusion=a.conclusion, log=log, failed_step=a.step,
                     minutes=a.minutes, limit_minutes=a.limit)
    print(json.dumps(r.to_dict(), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
