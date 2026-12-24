#!/usr/bin/env python3
"""Keep ONE sticky comment on a PR that says why its checks failed (#357). Run by .github/workflows/pr-watch.yml.

Called after a "CI" or "real-vscode" run completes. It reads that run's jobs, annotations and logs through
the GitHub API (never the PR's code), sorts each failure with scripts/ci_classify.py, and upserts one comment:
failing job, first error line, kind, whether a retry can help, ~40 log lines, and other open PRs with the same
error. Infra failures are re-run once per commit, in code; nothing else is retried. `--scan` (run by
.github/workflows/conflict-poll.yml on every push to main and every 15 minutes) checks every open PR for a merge
conflict, labels it `conflict` and comments: a conflicting PR never starts CI, so no workflow_run would ever fire.

A new failure deletes the old comment and posts a fresh one, so whoever watches the PR is notified; anything
else (green again, same error) edits it in place.

  GITHUB_TOKEN=... GITHUB_REPOSITORY=owner/repo python3 scripts/pr_watch.py RUN_ID [--dry-run]
  GITHUB_TOKEN=... GITHUB_REPOSITORY=owner/repo python3 scripts/pr_watch.py --scan [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ci_classify as cc  # noqa: E402

MARK = "<!-- mentat-pr-watch "
WATCHED = ("CI", "real-vscode")
LOG_TAIL = 2_000_000  # bytes of each job log to keep (the end)
LOG_MAX = 50_000_000  # stop downloading a log past this
BODY_MAX = 60_000     # GitHub's comment limit is 65,536
BOT = "github-actions[bot]"
WORKFLOW_FILES = {"CI": ".github/workflows/ci.yml", "real-vscode": ".github/workflows/real-vscode.yml"}
MAX_RESULTS = 5
API = "https://api.github.com"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):  # job logs redirect to blob storage, which must not get our token
        return None


class Api:
    def __init__(self, repo: str, token: str):
        self.repo, self.token = repo, token
        self._raw = urllib.request.build_opener(_NoRedirect)

    def _req(self, method: str, path: str, body: dict | None = None):
        url = f"{API}{path}"  # the token only ever goes to api.github.com
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "mentat-pr-watch"})
        return req

    def call(self, method: str, path: str, body: dict | None = None):
        with urllib.request.urlopen(self._req(method, path, body), timeout=60) as r:
            raw = r.read()
        return json.loads(raw) if raw else None

    def get(self, path: str):
        return self.call("GET", path)

    def log(self, job_id: int) -> str:
        try:
            with self._raw.open(self._req("GET", f"/repos/{self.repo}/actions/jobs/{job_id}/logs"), timeout=60) as r:
                return _tail(r)  # served directly (no redirect)
        except urllib.error.HTTPError as e:
            loc = e.headers.get("Location") if e.code in (301, 302, 303, 307, 308) else None
            if not loc or not loc.startswith("https://"):
                return ""
        except OSError:
            return ""
        req = urllib.request.Request(loc, headers={"User-Agent": "mentat-pr-watch"})  # no token to blob storage
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return _tail(r)
        except OSError:
            return ""


def _tail(resp) -> str:
    """The last LOG_TAIL bytes of a streamed log, giving up past LOG_MAX."""
    buf, total = b"", 0
    while chunk := resp.read(1 << 20):
        total += len(chunk)
        buf = (buf + chunk)[-LOG_TAIL:]
        if total > LOG_MAX:
            break
    return buf.decode("utf-8", "replace")


# ---------- comment state ----------

def parse_state(body: str) -> dict:
    if not body.startswith(MARK):
        return {}
    end = body.find(" -->")
    try:
        return json.loads(body[len(MARK):end])
    except (ValueError, IndexError):
        return {}


def dump_state(state: dict) -> str:
    """State for the hidden marker. Log text can't end the HTML comment early: < > - are \\u-escaped (they only
    occur inside JSON strings here). Log context is left out (it's shown only on the run that found it)."""
    lean = {**state, "sections": {k: {"results": [{f: v for f, v in r.items() if f != "context"} for r in sec.get("results", [])]}
                                  for k, sec in state.get("sections", {}).items()}}
    s = json.dumps(lean, separators=(",", ":"))
    return s.replace("<", "\\u003c").replace(">", "\\u003e").replace("-", "\\u002d")


def ident(text: str, width: int = 60) -> str:
    """Job, step and workflow names: a PR can edit them, and they render outside a fence, so plain chars only."""
    return re.sub(r"[^\w .,()/+-]", "", str(text))[:width]  # no ":" either, so no bare-URL autolinks


def safe(text: str, width: int = 300) -> str:
    """Log text is untrusted: no fence breaks, no HTML comments, no @mentions, bounded length."""
    text = text.replace("~~~", "~ ~ ~").replace("<!--", "< !--").replace("-->", "-- >").replace("@", "@\u200b")
    return text[:width]


def render(state: dict, now: str) -> str:
    """The comment, kept under GitHub's size limit: drop log context first, then later results."""
    body = _render(state, now)
    if len(body) <= BODY_MAX:
        return body
    lean = json.loads(json.dumps(state))
    for sec in lean.get("sections", {}).values():
        for r in sec.get("results", []):
            r.pop("context", None)
    body = _render(lean, now)
    while len(body) > BODY_MAX and any(sec.get("results") for sec in lean["sections"].values()):
        for sec in lean["sections"].values():
            if len(sec.get("results", [])) > 1:
                sec["results"].pop()
                break
        else:
            for sec in lean["sections"].values():
                for r in sec.get("results", []):
                    r["error_line"], r["states"] = r.get("error_line", "")[:100], r.get("states", [])[:5]
            body = _render(lean, now)[:BODY_MAX]
            break
        body = _render(lean, now)
    return body


def _render(state: dict, now: str) -> str:
    sha = state.get("sha", "")[:7]
    sections = state.get("sections", {})
    red = {k: v for k, v in sections.items() if v.get("results")}
    head = (f"### PR watch: {sum(len(v['results']) for v in red.values())} failing at `{sha}`" if red
            else f"### PR watch: no failing checks so far at `{sha}`")
    out = [MARK + dump_state(state) + " -->", head, ""]
    if red:
        out += ["| Check | Kind | Retry can help? |", "|---|---|---|"]
        for name, sec in red.items():
            for r in sec["results"]:
                retry = "yes, once (re-ran)" if r.get("retried") else ("yes, once" if r["may_retry"] else "no")
                kind = r["kind"] if r.get("kind") in cc.KINDS else "unknown"
                out.append(f"| {ident(name)} / {ident(r['job'])} | **{kind}** | {retry} |")
        out.append("")
        for name, sec in red.items():
            for r in sec["results"]:
                step = f" · step `{ident(r['step'], 80)}`" if r.get("step") else ""
                link = f" · [log]({r['url']})" if r.get("url", "").startswith("https://github.com/") else ""
                out += [f"**{ident(name)} / {ident(r['job'])}**{step}{link}", "~~~text",
                        safe(r["error_line"]) or "(no error line found)", "~~~", safe(r.get("why", ""), 400)]
                if r.get("states"):
                    out.append("States: " + ", ".join(f"`{ident(s, 80)}`" for s in r["states"][:12])
                               + (f" and {len(r['states']) - 12} more" if len(r["states"]) > 12 else ""))
                if r.get("same_as"):
                    out.append("Same error on " + ", ".join(f"#{int(n)}" for n in r["same_as"]) + ": fix it once.")
                if r.get("context"):
                    out += ["<details><summary>Log around the error</summary>", "", "~~~text",
                            *[safe(ln, 200) for ln in r["context"][:40]], "~~~", "</details>"]
                out.append("")
    green = [k for k, v in sections.items() if not v.get("results")]
    if green:
        out.append("Green: " + ", ".join(ident(g) for g in green))
    out += ["", f"_Updated {now} by `.github/workflows/pr-watch.yml`; kinds in `scripts/ci_classify.py`. "
            "A fidelity failure is never fixed by re-approving mockups (only the person approves)._"]
    return "\n".join(out)


# ---------- GitHub reads ----------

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


def main_failing_states(api: Api) -> set[str]:
    """States under the gate on main's latest scored real-vscode run: those approvals are stale, not the PR's fault."""
    runs = api.get(f"/repos/{api.repo}/actions/runs?branch=main&event=push&status=completed&per_page=20") or {}
    for run in runs.get("workflow_runs", []):
        if run.get("name") != "real-vscode":
            continue
        jobs = api.get(f"/repos/{api.repo}/actions/runs/{run['id']}/jobs?per_page=100").get("jobs", [])
        agg = next((j for j in jobs if j.get("name") == "real-vscode"), None)
        if not agg:
            continue
        fid = next((s for s in agg.get("steps") or [] if "fidelity" in s.get("name", "").lower()), None)
        if not fid or fid.get("conclusion") == "skipped":
            continue  # that main commit changed no UI: look further back
        if fid.get("conclusion") == "success":
            return set()
        return set(cc.fidelity_states(cc.clean_lines(api.log(agg["id"]))))
    return set()


def classify_run(api: Api, run: dict, attempt: int | None = None) -> list[dict]:
    at = f"/attempts/{attempt}" if attempt else ""  # default: the latest attempt
    jobs = api.get(f"/repos/{api.repo}/actions/runs/{run['id']}{at}/jobs?per_page=100").get("jobs", [])
    bad = [j for j in jobs if j.get("conclusion") in ("failure", "cancelled", "timed_out")]
    main_states: set[str] | None = None
    results = []
    for j in bad:
        step = failed_step(j)
        if j.get("name") == "real-vscode" and step == "Every shard passed" and len(bad) > 1:
            continue  # only echoes a failed draw job, which is reported itself
        if j.get("name") == "checks" and step == "Verify required checks passed" and len(bad) > 1:
            continue  # only echoes a failed python-and-syntax / uicheck / changes job
        notes = [a.get("message", "") for a in api.get(f"/repos/{api.repo}/check-runs/{j['id']}/annotations") or []]
        log = api.log(j["id"])
        if "fidelity" in step.lower() and main_states is None:
            main_states = main_failing_states(api)
        r = cc.classify_job(job=j.get("name", "?"), conclusion=j["conclusion"], log=log, failed_step=step,
                            annotations=notes, minutes=minutes(j), main_failing_states=main_states)
        if r.kind == "superseded":
            continue
        d = r.to_dict()
        d["error_line"] = d["error_line"][:300]
        d["states"] = d["states"][:50]
        d["url"] = j.get("html_url", "")
        d["sig"] = cc.signature(r.kind, r.error_line)
        results.append(d)
    return results[:MAX_RESULTS]


def prs_for_run(api: Api, run: dict) -> list[dict]:
    nums = [p["number"] for p in run.get("pull_requests") or []]
    if not nums:  # fork PRs aren't listed on the run: match by head commit and head repository
        head_repo = (run.get("head_repository") or {}).get("id")
        for p in api.get(f"/repos/{api.repo}/pulls?state=open&per_page=100") or []:
            if p["head"]["sha"] == run["head_sha"] and ((p["head"].get("repo") or {}).get("id")) == head_repo:
                nums.append(p["number"])
    return [api.get(f"/repos/{api.repo}/pulls/{n}") for n in nums]


def find_comment(api: Api, pr: int, pages: int = 10) -> dict | None:
    for page in range(1, pages + 1):
        cs = api.get(f"/repos/{api.repo}/issues/{pr}/comments?per_page=100&page={page}") or []
        for c in cs:
            if (c.get("body") or "").startswith(MARK) and (c.get("user") or {}).get("login") == BOT:
                return c
        if len(cs) < 100:
            return None
    return None


def other_signatures(api: Api, skip: int) -> dict[str, list[int]]:
    """signature -> open PRs whose watch comment shows it (#357 rule 1: one cause, one fix)."""
    out: dict[str, list[int]] = {}
    for p in (api.get(f"/repos/{api.repo}/pulls?state=open&per_page=30") or []):
        if p["number"] == skip:
            continue
        c = find_comment(api, p["number"], pages=2)
        st = parse_state(c["body"]) if c else {}
        for sec in st.get("sections", {}).values():
            for r in sec.get("results", []):
                out.setdefault(r.get("sig", ""), []).append(p["number"])
    return out


# ---------- writes ----------

def upsert(api: Api, pr: int, state: dict, old: dict | None, notify: bool, dry: bool) -> str:
    body = render(state, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    if dry:
        print(f"--- PR #{pr} ({'new' if notify or not old else 'edit'}) ---\n{body}")
        return body
    if old and not notify:
        api.call("PATCH", f"/repos/{api.repo}/issues/comments/{old['id']}", {"body": body})
    else:  # post the new one first, so a failed post never loses the state
        api.call("POST", f"/repos/{api.repo}/issues/{pr}/comments", {"body": body})
        if old:
            api.call("DELETE", f"/repos/{api.repo}/issues/comments/{old['id']}")
    return body


def sigs(state: dict) -> set[str]:
    return {r.get("sig", "") for s in state.get("sections", {}).values() for r in s.get("results", [])}


def handle_pr(api: Api, pr: dict, run: dict, dry: bool) -> None:
    sha = run["head_sha"]
    if pr["head"]["sha"] != sha:
        print(f"PR #{pr['number']}: run is for an old commit, skipping")
        return
    old = find_comment(api, pr["number"])
    prev = parse_state(old["body"]) if old else {}
    state = {"sha": sha, "sections": dict(prev.get("sections", {})) if prev.get("sha") == sha else {},
             "retried": list(prev.get("retried", []))[-20:]}
    if "conflict" in prev.get("sections", {}) and pr.get("mergeable") is not False:
        state["sections"].pop("conflict", None)
    name = run["name"]
    if run.get("conclusion") == "success":
        if not old:
            return  # never failed: stay quiet
        state["sections"][name] = {"results": []}
        upsert(api, pr["number"], state, old, notify=False, dry=dry)
        return
    results = classify_run(api, run)
    if not results:
        print(f"PR #{pr['number']}: only superseded/cancelled jobs, nothing to say")
        return
    # One retry, in code: infra only, once per commit (state), and only from a first attempt (the run itself says
    # so, which no comment can forge; a lost comment can't loop re-runs).
    retry = run.get("run_attempt", 1) == 1 and cc.may_retry([r["kind"] for r in results], sha, state["retried"])
    if retry:
        for r in results:
            r["retried"] = True
        state["retried"].append(sha)
    others = other_signatures(api, pr["number"])
    for r in results:
        same = sorted(set(others.get(r["sig"], [])))
        if same:
            r["same_as"] = same
    state["sections"][name] = {"results": results}
    notify = sigs(state) - sigs(prev) != set() or prev.get("sha") != sha
    upsert(api, pr["number"], state, old, notify=notify, dry=dry)
    if retry and not dry:  # only after the comment (which records the retry) is written
        try:
            api.call("POST", f"/repos/{api.repo}/actions/runs/{run['id']}/rerun-failed-jobs")
        except urllib.error.HTTPError as e:
            print(f"re-run refused: {e}")


LABEL = "conflict"
SLA_GRACE_MIN = 15.0  # 10m agent SLA + 5m grace
SLA_FAIL_GRACE_MIN = 10.0  # grace after a check actually fails before auto-close
SLA_EXEMPT_LABELS = {"needs-review"}
OWN_BRANCHES = ("claude/", "agy/", "mentat/")  # the owner's agents: Claude threads, agy, mentat's self-fix
CLAUDE_MARK = "<!-- claude-projects-attribution:"  # first line of every PR a Claude thread opens
NOTE_MARK = "<!-- mentat-pr-watch-note -->"  # one friendly note per PR that is not Claude's
FAIL_CONCLUSIONS = {"failure", "timed_out", "action_required"}
SLEEP = time.sleep
NOW = lambda: datetime.now(timezone.utc)  # noqa: E731


def read_open_prs(api: Api, tries: int = 6, wait: float = 10) -> list[dict]:
    """Every open PR with `mergeable` filled in. GitHub computes it lazily (null at first), so re-read until it is
    known, up to tries x wait seconds. A PR still unknown after that is returned with mergeable None."""
    prs = [api.get(f"/repos/{api.repo}/pulls/{p['number']}") for p in api.get(f"/repos/{api.repo}/pulls?state=open&per_page=100") or []]
    for _ in range(tries):
        if not any(pr.get("mergeable") is None for pr in prs):
            break
        SLEEP(wait)
        prs = [api.get(f"/repos/{api.repo}/pulls/{pr['number']}") if pr.get("mergeable") is None else pr for pr in prs]
    return prs


def set_label(api: Api, pr: dict, want: bool, dry: bool) -> None:
    has = LABEL in {lb.get("name") for lb in pr.get("labels") or []}
    if has == want or dry:
        return
    try:
        if want:
            try:
                api.call("POST", f"/repos/{api.repo}/labels", {"name": LABEL, "color": "d93f0b", "description": "Merge conflict with main: CI will not run"})
            except urllib.error.HTTPError as e:
                if e.code != 422:  # 422 = already exists
                    raise
            api.call("POST", f"/repos/{api.repo}/issues/{pr['number']}/labels", {"labels": [LABEL]})
        else:
            api.call("DELETE", f"/repos/{api.repo}/issues/{pr['number']}/labels/{LABEL}")
    except urllib.error.HTTPError as e:
        print(f"label change refused for #{pr['number']}: {e}")


def _age_minutes(iso_ts: str | None, now: datetime | None = None) -> float | None:
    if not iso_ts:
        return None
    try:
        ts = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    return ((now or NOW()) - ts).total_seconds() / 60.0


def sla_age_minutes(pr: dict, now: datetime | None = None) -> float | None:
    return _age_minutes(pr.get("created_at"), now=now)


def _latest_check_runs(runs: list[dict]) -> list[dict]:
    """Keep only the latest check-run per (app_id, name) so retried infra jobs never trigger false closes."""
    latest: dict[tuple[object, str], dict] = {}
    for r in runs:
        key = ((r.get("app") or {}).get("id"), str(r.get("name") or ""))
        prev = latest.get(key)
        if prev is None or int(r.get("id") or 0) >= int(prev.get("id") or 0):
            latest[key] = r
    return list(latest.values())


def is_own_pr(pr: dict, repo: str) -> bool:
    """A PR one of the owner's agents opened (Claude threads, agy, mentat). The author is the owner's login for all of
    them, so that cannot tell. A branch of this repo can only be pushed by someone with write access, so a fork (an
    outsider) never counts, whatever its branch or body says; from such a branch, an agent's branch name or the
    attribution line on the first line of the body marks it."""
    head = pr.get("head") or {}
    if (head.get("repo") or {}).get("full_name") != repo:
        return False
    return (head.get("ref") or "").startswith(OWN_BRANCHES) or (pr.get("body") or "").lstrip().startswith(CLAUDE_MARK)


def stale_sla_reason(api: Api, pr: dict, now: datetime | None = None,
                     grace_min: float = SLA_GRACE_MIN,
                     fail_grace_min: float = SLA_FAIL_GRACE_MIN, own: bool = True) -> str | None:
    """Return a close reason when a non-exempt open PR violates the 10m PR SLA (+5m grace), else None.
    Armed non-draft PRs with active green/in-progress CI are exempted so healthy runs never thrash-close.
    Draft and not-armed only count for the owner's PRs: others cannot arm auto-merge and a draft is theirs to keep."""
    labels = {lb.get("name") for lb in pr.get("labels") or []}
    if labels & SLA_EXEMPT_LABELS:
        return None
    cur = now or NOW()
    age = sla_age_minutes(pr, now=cur)
    if age is None or age < grace_min:
        return None
    if own and pr.get("draft"):
        return f"draft PR open {int(age)}m (>15m SLA; keep WIP on branches, not draft PRs)"
    if own and pr.get("auto_merge") is None:
        return f"auto-merge not armed after {int(age)}m (>15m SLA; arm `gh pr merge --auto --squash` on open)"
    if pr.get("mergeable") is False:
        return f"merge conflict unresolved after {int(age)}m (>15m SLA)"
    sha = (pr.get("head") or {}).get("sha") or ""
    if sha:
        res = api.get(f"/repos/{api.repo}/commits/{sha}/check-runs?per_page=100&filter=latest")
        raw_runs = (res.get("check_runs") if isinstance(res, dict) else None) or []
        failing = []
        fails = FAIL_CONCLUSIONS if own else FAIL_CONCLUSIONS - {"action_required"}  # a first-time contributor's run waits for approval
        for r in _latest_check_runs(raw_runs):
            if r.get("status") != "completed" or r.get("conclusion") not in fails:
                continue
            fail_age = _age_minutes(r.get("completed_at"), now=cur)
            if fail_age is None or fail_age >= fail_grace_min:
                failing.append(r.get("name", "?"))
        if failing:
            names = ", ".join(failing[:4])
            return f"failing check(s) unresolved after {int(age)}m ({names})"
    return None


def merging(api: Api, n: int) -> bool:
    """Is the PR in the merge queue, or no longer open? GitHub clears `auto_merge` when a PR enters it, so there "not armed" means "merging".
    REST has no such field. No clear answer raises, so a PR is never closed on a guess."""
    owner, name = api.repo.split("/")
    res = api.call("POST", "/graphql", {
        "query": "query($o: String!, $r: String!, $n: Int!) { repository(owner: $o, name: $r) { pullRequest(number: $n) { state isInMergeQueue } } }",
        "variables": {"o": owner, "r": name, "n": n}})
    try:
        pr = res["data"]["repository"]["pullRequest"]
        state, queued = pr["state"], pr["isInMergeQueue"]
    except (KeyError, TypeError):
        state = queued = None
    if not isinstance(state, str) or not isinstance(queued, bool):
        raise OSError(f"merge queue state unknown, not closing: {str(res)[:200]}")
    return queued or state != "OPEN"


def note_outsider(api: Api, pr: dict, reason: str, dry: bool) -> None:
    """One friendly comment on a PR that is not the owner's agents'. Nothing is closed, and it is never repeated.
    Names no check (on a fork they come from the PR's own files); PR watch's own comment has the details."""
    n = pr["number"]
    if dry:
        print(f"[dry-run] note on PR #{n}: {reason}")
        return
    for page in range(1, 4):
        cs = api.get(f"/repos/{api.repo}/issues/{n}/comments?per_page=100&page={page}") or []
        if any((c.get("body") or "").startswith(NOTE_MARK) and (c.get("user") or {}).get("login") == BOT for c in cs):
            return
        if len(cs) < 100:
            break
    what = "a merge conflict with `main`" if reason.startswith("merge conflict") else "a failed check"
    api.call("POST", f"/repos/{api.repo}/issues/{n}/comments", {"body": (
        f"{NOTE_MARK}\nThanks for the pull request! Something needs a look: {what}. The PR watch comment or the Checks "
        "tab has the details. Nothing was closed; a maintainer will follow up, and questions are welcome here.")})
    print(f"PR #{n}: friendly note ({reason})")


def enforce_sla(api: Api, pr: dict, dry: bool, now: datetime | None = None) -> bool:
    """Auto-close the owner's agents' PR that breached the 15m backstop SLA; returns True if closed (or would close in
    dry-run). Anyone else's PR is never closed: it gets one friendly note at most."""
    own = is_own_pr(pr, api.repo)
    reason = stale_sla_reason(api, pr, now=now, own=own)
    if not reason:
        return False
    n = pr["number"]
    if merging(api, n):
        print(f"PR #{n}: in the merge queue or already merged, left alone ({reason})")
        return False
    if not own:
        note_outsider(api, pr, reason, dry)
        return False
    branch = (pr.get("head") or {}).get("ref") or "?"
    sha = ((pr.get("head") or {}).get("sha") or "")[:7]
    note = (
        f"Auto-closed by `pr-watch` (10m PR SLA + 5m grace): {reason}.\n"
        f"Branch `{branch}` (`{sha}`) is preserved — fix locally, pre-verify with `scripts/prepush.sh`, and re-open when ready."
    )
    if dry:
        print(f"[dry-run] close PR #{n}: {reason}")
        return True
    api.call("POST", f"/repos/{api.repo}/issues/{n}/comments", {"body": note})
    api.call("PATCH", f"/repos/{api.repo}/pulls/{n}", {"state": "closed"})
    print(f"PR #{n}: auto-closed ({reason})")
    return True


def conflict_scan(api: Api, dry: bool) -> None:
    """Flag every open PR that conflicts with main and auto-close PRs breaching the 15m SLA backstop."""
    failed = []
    for pr in read_open_prs(api):
        try:
            if enforce_sla(api, pr, dry):
                continue
        except (OSError, urllib.error.URLError) as e:
            print(f"PR #{pr['number']} SLA check: {e}")
            failed.append(pr["number"])
            continue
        if pr.get("mergeable") is None:
            print(f"PR #{pr['number']}: mergeable still unknown, next poll will retry")
            continue
        dirty = pr.get("mergeable") is False
        if dirty == (LABEL in {lb.get("name") for lb in pr.get("labels") or []}):
            continue  # nothing changed since the last poll: no comment reads, no spam, few API calls
        try:
            set_label(api, pr, dirty, dry)
            old = find_comment(api, pr["number"], pages=3)
            prev = parse_state(old["body"]) if old else {}
            has = "conflict" in prev.get("sections", {})
            if dirty and not has:
                r = cc.conflict_result(pr["number"]).to_dict()
                r["sig"] = cc.signature("conflict", "merge conflict")
                sections = dict(prev.get("sections", {})) if prev.get("sha") == pr["head"]["sha"] else {}
                sections["conflict"] = {"results": [r]}
                state = {"sha": pr["head"]["sha"], "sections": sections, "retried": prev.get("retried", [])}
                upsert(api, pr["number"], state, old, notify=True, dry=dry)
            elif not dirty and has:
                prev["sections"].pop("conflict")
                upsert(api, pr["number"], prev, old, notify=False, dry=dry)
        except (OSError, urllib.error.URLError) as e:  # one PR's failure must not hide the others, or the run
            print(f"PR #{pr['number']}: {e}")
            failed.append(pr["number"])
    if failed:
        raise SystemExit(f"scan failed for PRs {failed}")  # red run, so a dead watcher is visible


def run_watch(api: Api, run_id: int, dry: bool = False) -> None:
    run = api.get(f"/repos/{api.repo}/actions/runs/{run_id}")
    if run.get("name") not in WATCHED or run.get("path", "").split("@")[0] != WORKFLOW_FILES[run["name"]]:
        print(f"not a watched workflow: {run.get('name')} {run.get('path')}")
        return
    if run.get("event") != "pull_request":  # conflicts are found by `--scan` (conflict-poll.yml), not here
        return
    for pr in prs_for_run(api, run):
        if pr.get("state") == "open":
            handle_pr(api, pr, run, dry)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run_id", type=int, nargs="?")
    ap.add_argument("--scan", action="store_true", help="scan every open PR for a merge conflict instead of reading one run")
    ap.add_argument("--dry-run", action="store_true", help="print the comment instead of posting it")
    a = ap.parse_args(argv)
    repo, token = os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GITHUB_TOKEN", "")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or not token:
        print("set GITHUB_REPOSITORY=owner/repo and GITHUB_TOKEN", file=sys.stderr)
        return 2
    if a.scan:
        conflict_scan(Api(repo, token), a.dry_run)
    elif a.run_id:
        run_watch(Api(repo, token), a.run_id, a.dry_run)
    else:
        ap.error("give a RUN_ID or --scan")
    return 0


if __name__ == "__main__":
    sys.exit(main())
