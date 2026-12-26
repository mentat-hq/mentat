"""src/mentat/ci_classify.py and scripts/pr_watch.py (#357): sort CI failures, one retry rule, one sticky comment.

Fixtures in tests/fixtures/ci/ are trimmed real job logs from Dec 19 (timestamps kept, as GitHub serves them).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import pr_watch as pw  # noqa: E402
from mentat import ci_classify as cc  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "ci"


def log(name: str) -> str:
    return (FIX / name).read_text()


# ---------- classifier ----------

def test_pytest_failure_is_test_fail_with_the_failed_line():
    r = cc.classify_job(job="checks", conclusion="failure", log=log("pytest-fail.txt"), failed_step="Python tests")
    assert r.kind == "test-fail"
    assert r.error_line.startswith("FAILED tests/test_events.py::test_every_type_in_the_code_is_listed")
    assert not r.may_retry
    assert any(ln.startswith("E ") for ln in r.context), "context shows the assertion detail"
    assert len(r.context) <= 40


def test_timeout_annotation_wins_over_cancelled():
    r = cc.classify_job(job="checks", conclusion="cancelled", log=log("timeout.txt"), failed_step="UI self-test (uicheck)",
                        annotations=["The job has exceeded the maximum execution time of 15m0s", "The operation was canceled."],
                        minutes=15.2)
    assert r.kind == "timeout"
    assert "UI self-test (uicheck)" in r.error_line and "15.2" in r.error_line
    assert not r.may_retry
    assert r.context[-1] == "PASS stall-bar (dark)", "tail shows what was running, not post-job cleanup"


def test_cancelled_near_the_limit_is_a_timeout_without_the_annotation():
    r = cc.classify_job(job="checks", conclusion="cancelled", log=log("timeout.txt"), minutes=14.4, limit_minutes=15)
    assert r.kind == "timeout"


def test_cancelled_early_is_superseded():
    r = cc.classify_job(job="checks", conclusion="cancelled", log=log("timeout.txt"), minutes=3.0, limit_minutes=15)
    assert r.kind == "superseded"
    assert cc.classify_job(job="checks", conclusion="cancelled").kind == "superseded"


def test_fidelity_coverage_gap_is_named_when_every_score_passed():
    text = ("UI fidelity vs approved mockups: 354/354 states at 90.0+\n| a-dark | 100 | 100 | 100 | 100 | 1.0 |  |  |\n"
            "FAIL: shown in no state (add a recipe shot): `#followEye`\n")
    r = cc.classify_job(job="real-vscode", conclusion="failure", log=text, failed_step="UI fidelity vs approved mockups (gate 90)")
    assert r.kind == "fidelity" and r.error_line.startswith("FAIL: shown in no state") and not r.states


def test_fidelity_below_90_names_the_state():
    r = cc.classify_job(job="real-vscode", conclusion="failure", log=log("fidelity-below.txt"),
                        failed_step="UI fidelity vs approved mockups (gate 90)")
    assert r.kind == "fidelity"
    assert r.states == ["steer-mid-run-light-steered"]
    assert r.error_line.startswith("UI fidelity vs approved mockups: 239/240")
    assert not r.may_retry
    assert "re-approv" not in r.why.lower() or "never" in r.why.lower()


def test_state_failing_on_main_too_is_a_stale_approval():
    r = cc.classify_job(job="real-vscode", conclusion="failure", log=log("fidelity-below.txt"),
                        failed_step="UI fidelity vs approved mockups (gate 90)",
                        main_failing_states={"steer-mid-run-light-steered"})
    assert r.kind == "stale-approval"
    assert "never re-approve" in r.why


def test_state_with_no_mockup_is_a_stale_approval():
    r = cc.classify_job(job="real-vscode", conclusion="failure", log=log("fidelity-no-mockup.txt"),
                        failed_step="UI fidelity vs approved mockups (gate 90)")
    assert r.kind == "stale-approval"
    assert r.states == ["settings-version-light-window"]


def test_a_mix_of_stale_and_new_drift_is_still_fidelity():
    r = cc.classify_job(job="real-vscode", conclusion="failure", log=log("fidelity-no-mockup.txt") + "\n" + log("fidelity-below.txt"),
                        failed_step="UI fidelity vs approved mockups (gate 90)")
    assert r.kind == "fidelity"
    assert r.states == ["steer-mid-run-light-steered"], "only the states this PR must fix"


def test_real_vscode_recipe_failure_is_test_fail():
    r = cc.classify_job(job="draw 3/6", conclusion="failure", log=log("real-check-fail.txt"), failed_step="Shard result")
    assert r.kind == "test-fail"
    assert r.error_line == "FAIL settings-unified-menu (dark)"


def test_download_failure_is_infra_and_retryable():
    text = ("2026-12-19T03:42:14.0Z curl: (56) Recv failure: Connection reset by peer\n"
            "2026-12-19T03:42:15.0Z No VS Code .deb (download failed and nothing cached)\n"
            "2026-12-19T03:42:15.1Z ##[error]Process completed with exit code 1.\n")
    r = cc.classify_job(job="draw 1/6", conclusion="failure", log=text, failed_step="Install VS Code and Pillow")
    assert r.kind == "infra"
    assert r.may_retry
    assert "curl: (56)" in r.error_line


def test_a_failing_test_that_mentions_connection_refused_is_not_infra():
    text = ("E   ConnectionRefusedError: Connection refused\n"
            "FAILED tests/test_x.py::test_server - ConnectionRefusedError: Connection refused\n")
    assert cc.classify_job(job="checks", conclusion="failure", log=text).kind == "test-fail"


def test_runner_lost_with_no_log_is_infra():
    assert cc.classify_job(job="checks", conclusion="failure", log="").kind == "infra"


def test_retry_only_for_infra_and_once_per_commit():
    assert cc.may_retry(["infra"], "abc", [])
    assert cc.may_retry(["infra", "infra"], "abc", ["old"])
    assert not cc.may_retry(["infra"], "abc", ["abc"]), "second retry on the same commit"
    assert not cc.may_retry(["infra", "test-fail"], "abc", []), "a real failure is never retried"
    for kind in ("timeout", "fidelity", "stale-approval", "conflict", "test-fail"):
        assert not cc.may_retry([kind], "abc", [])
    assert not cc.may_retry([], "abc", [])


def test_signature_groups_the_same_error_across_prs():
    a = cc.signature("test-fail", "FAILED tests/test_badge.py::test_lit - assert 12.5 == 13 at 0x7f3a")
    b = cc.signature("test-fail", "FAILED tests/test_badge.py::test_lit - assert 11.0 == 13 at 0x7f99")
    assert a == b
    assert a != cc.signature("test-fail", "FAILED tests/test_other.py::test_lit - assert 1 == 2")


def test_cli_prints_json(tmp_path, capsys):
    assert cc.main([str(FIX / "pytest-fail.txt"), "--job-name", "checks"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["kind"] == "test-fail" and out["job"] == "checks"


# ---------- pr_watch: comment state and safety ----------

def _state(results, sha="a" * 40):
    return {"sha": sha, "sections": {"CI": {"results": results}}, "retried": []}


def _result(**kw):
    r = cc.classify_job(job="checks", conclusion="failure", log=log("pytest-fail.txt"), failed_step="Python tests").to_dict()
    r.update(sig=cc.signature(r["kind"], r["error_line"]), url="https://github.com/o/r/actions/runs/1/job/2")
    r.update(kw)
    return r


def test_state_round_trips_through_the_comment():
    st = _state([_result()])
    body = pw.render(st, "now")
    back = pw.parse_state(body)
    assert back["sha"] == st["sha"]
    assert back["sections"]["CI"]["results"][0]["kind"] == "test-fail"
    assert "context" not in back["sections"]["CI"]["results"][0], "logs stay out of the hidden state"


def test_hostile_log_text_cannot_break_out_of_the_marker_or_fence():
    evil = "boom --> <!-- x --> ~~~\n## fake heading @reshdesu"
    st = _state([_result(error_line=evil, context=[evil])])
    body = pw.render(st, "now")
    marker = body.split("\n", 1)[0]
    assert marker.startswith(pw.MARK) and marker.endswith(" -->") and marker.count("-->") == 1
    assert pw.parse_state(body)["sections"]["CI"]["results"][0]["error_line"] == evil
    visible = body.split("\n", 1)[1]
    assert "~~~ " not in visible.replace("~~~text", "") or "~ ~ ~" in visible
    assert visible.count("~~~") % 2 == 0, "every fence closes"
    assert "@reshdesu" not in visible, "no pings from log text"
    assert "<!--" not in visible


def test_green_render_says_so():
    body = pw.render({"sha": "b" * 40, "sections": {"CI": {"results": []}}, "retried": []}, "now")
    assert "no failing checks" in body


# ---------- pr_watch: flow against a fake GitHub ----------

def _queue(state="OPEN", queued=False, left=None) -> dict:
    """GitHub's answer about the merge queue; `left` is when the PR last left it."""
    return {"data": {"repository": {"pullRequest": {"state": state, "isInMergeQueue": queued,
                                                    "timelineItems": {"nodes": [{"createdAt": left}] if left else []}}}}}


class FakeApi(pw.Api):
    def __init__(self, data: dict, logs: dict | None = None):
        self.repo, self.token = "o/r", "t"
        self.data, self.logs, self.calls = data, logs or {}, []
        self.comments: dict[int, list[dict]] = {}
        self._next = 100
        self.graphql = _queue()

    def call(self, method, path, body=None):
        if path == "/graphql":  # a read, so not in calls
            assert "timelineItems(last: 1, itemTypes: [REMOVED_FROM_MERGE_QUEUE_EVENT])" in body["query"]  # the newest drop
            return self.graphql
        self.calls.append((method, path, body))
        if method == "GET":
            base = path.split("?")[0]
            if base.endswith("/comments") and "/issues/" in base:
                n = int(base.split("/")[-2])
                return self.comments.get(n, []) if "page=1" in path else []
            return self.data.get(base, self.data.get(path, []))
        if method == "POST" and path.endswith("/comments"):
            n = int(path.split("/")[-2])
            self._next += 1
            self.comments.setdefault(n, []).append({"id": self._next, "body": body["body"], "user": {"type": "Bot", "login": "github-actions[bot]"}})
        if method == "PATCH":
            cid = int(path.split("/")[-1])
            for cs in self.comments.values():
                for c in cs:
                    if c["id"] == cid:
                        c["body"] = body["body"]
        if method == "DELETE" and "/comments/" in path:
            cid = int(path.split("/")[-1])
            for n in self.comments:
                self.comments[n] = [c for c in self.comments[n] if c["id"] != cid]
        return None

    def log(self, job_id):
        return self.logs.get(job_id, "")


SHA = "c" * 40


def _fake(conclusion="failure", jobs=None, logs=None, event="pull_request"):
    run = {"id": 9, "name": "CI", "path": ".github/workflows/ci.yml", "run_attempt": 1, "event": event, "head_sha": SHA, "head_branch": "x", "conclusion": conclusion,
           "pull_requests": [{"number": 5}], "repository": {"default_branch": "main"}}
    pr = {"number": 5, "state": "open", "head": {"sha": SHA}, "mergeable": True}
    jobs = jobs if jobs is not None else [{"id": 1, "name": "checks", "conclusion": "failure", "html_url": "https://github.com/o/r/j/1",
                                          "steps": [{"name": "Python tests", "conclusion": "failure"}],
                                          "started_at": "2026-12-19T07:44:14Z", "completed_at": "2026-12-19T07:45:49Z"}]
    data = {"/repos/o/r/actions/runs/9": run, "/repos/o/r/pulls/5": pr, "/repos/o/r/actions/runs/9/jobs": {"jobs": jobs},
            "/repos/o/r/pulls": [pr], "/repos/o/r/check-runs/1/annotations": []}
    return FakeApi(data, logs if logs is not None else {1: log("pytest-fail.txt")})


def test_failure_posts_one_comment_then_green_edits_it():
    api = _fake()
    pw.run_watch(api, 9)
    assert len(api.comments[5]) == 1
    assert "**test-fail**" in api.comments[5][0]["body"]
    cid = api.comments[5][0]["id"]
    api.data["/repos/o/r/actions/runs/9"]["conclusion"] = "success"
    pw.run_watch(api, 9)
    assert len(api.comments[5]) == 1 and api.comments[5][0]["id"] == cid, "edited in place"
    assert "no failing checks" in api.comments[5][0]["body"]


def test_same_failure_again_edits_new_failure_reposts():
    api = _fake()
    pw.run_watch(api, 9)
    first = api.comments[5][0]["id"]
    pw.run_watch(api, 9)
    assert api.comments[5][0]["id"] == first, "same error: no new notification"
    api.logs[1] = "FAILED tests/test_other.py::test_y - assert 1 == 2\n"
    pw.run_watch(api, 9)
    assert len(api.comments[5]) == 1 and api.comments[5][0]["id"] != first, "new error: fresh comment notifies"


def test_success_with_no_comment_stays_quiet():
    api = _fake(conclusion="success")
    pw.run_watch(api, 9)
    assert 5 not in api.comments


def test_run_for_an_old_commit_is_ignored():
    api = _fake()
    api.data["/repos/o/r/pulls/5"]["head"]["sha"] = "d" * 40
    pw.run_watch(api, 9)
    assert 5 not in api.comments


def test_superseded_run_says_nothing():
    jobs = [{"id": 1, "name": "checks", "conclusion": "cancelled", "steps": [{"name": "Python tests", "conclusion": "cancelled"}],
             "started_at": "2026-12-19T07:44:14Z", "completed_at": "2026-12-19T07:46:00Z"}]
    api = _fake(conclusion="cancelled", jobs=jobs, logs={1: ""})
    pw.run_watch(api, 9)
    assert 5 not in api.comments


def test_infra_is_rerun_once_per_commit():
    api = _fake(logs={1: "curl: (6) Could not resolve host: update.code.visualstudio.com\n"})
    pw.run_watch(api, 9)
    reruns = [c for c in api.calls if c[0] == "POST" and c[1].endswith("/rerun-failed-jobs")]
    assert len(reruns) == 1
    assert "yes, once (re-ran)" in api.comments[5][0]["body"]
    api.data["/repos/o/r/actions/runs/9"]["run_attempt"] = 2
    pw.run_watch(api, 9)  # the re-run failed the same way
    reruns = [c for c in api.calls if c[0] == "POST" and c[1].endswith("/rerun-failed-jobs")]
    assert len(reruns) == 1, "never a second retry on the same commit"


def test_test_failure_is_never_rerun():
    api = _fake()
    pw.run_watch(api, 9)
    assert not [c for c in api.calls if c[1].endswith("/rerun-failed-jobs")]


def test_conflict_scan_labels_comments_and_clears():
    api = _fake()
    api.data["/repos/o/r/pulls/5"]["mergeable"] = False
    pw.conflict_scan(api, False)
    assert "**conflict**" in api.comments[5][0]["body"] and "CI won't run" in api.comments[5][0]["body"]
    assert ("POST", "/repos/o/r/issues/5/labels", {"labels": ["conflict"]}) in api.calls
    api.data["/repos/o/r/pulls/5"]["labels"] = [{"name": "conflict"}]
    n = len(api.calls)
    pw.conflict_scan(api, False)
    assert not [c for c in api.calls[n:] if "/comments" in c[1]], "unchanged: no comment reads"
    api.data["/repos/o/r/pulls/5"]["mergeable"] = True
    pw.conflict_scan(api, False)
    assert "**conflict**" not in api.comments[5][0]["body"]
    assert ("DELETE", "/repos/o/r/issues/5/labels/conflict", None) in api.calls


def test_conflict_scan_repolls_while_mergeable_is_unknown(monkeypatch):
    api = _fake()
    seq = [None, None, False]
    real = api.call
    def call(method, path, body=None):
        if method == "GET" and path == "/repos/o/r/pulls/5":
            api.calls.append((method, path, body))
            return {**api.data[path], "mergeable": seq.pop(0) if len(seq) > 1 else seq[0]}
        return real(method, path, body)
    api.call = call
    sleeps = []
    monkeypatch.setattr(pw, "SLEEP", sleeps.append)
    pw.conflict_scan(api, False)
    assert len(sleeps) == 2 and "**conflict**" in api.comments[5][0]["body"]


def test_conflict_scan_leaves_a_still_unknown_pr_alone(monkeypatch):
    api = _fake()
    api.data["/repos/o/r/pulls/5"]["mergeable"] = None
    monkeypatch.setattr(pw, "SLEEP", lambda s: None)
    pw.conflict_scan(api, False)
    assert 5 not in api.comments


def test_a_main_push_run_no_longer_scans():
    api = _fake(event="push")
    api.data["/repos/o/r/actions/runs/9"]["head_branch"] = "main"
    api.data["/repos/o/r/pulls/5"]["mergeable"] = False
    api.data["/repos/o/r/actions/runs/9"]["repository"] = {}  # workflow_run payloads carry no default_branch (the old crash)
    pw.run_watch(api, 9)
    assert 5 not in api.comments


def test_unwatched_workflow_is_ignored():
    api = _fake()
    api.data["/repos/o/r/actions/runs/9"]["name"] = "Secret scan"
    pw.run_watch(api, 9)
    assert 5 not in api.comments


def test_infra_rerun_never_from_a_second_attempt_even_if_the_comment_is_lost():
    api = _fake(logs={1: "curl: (6) Could not resolve host: update.code.visualstudio.com\n"})
    api.data["/repos/o/r/actions/runs/9"]["run_attempt"] = 2
    pw.run_watch(api, 9)
    assert not [c for c in api.calls if c[1].endswith("/rerun-failed-jobs")]


def test_rerun_happens_after_the_comment_is_written():
    api = _fake(logs={1: "curl: (6) Could not resolve host: x\n"})
    pw.run_watch(api, 9)
    kinds = [(m, p.rsplit("/", 1)[-1]) for m, p, _ in api.calls if m == "POST"]
    assert kinds == [("POST", "comments"), ("POST", "rerun-failed-jobs")]


def test_a_comment_from_another_bot_or_a_person_is_not_trusted():
    api = _fake()
    forged = pw.render({"sha": SHA, "sections": {}, "retried": [SHA]}, "now")
    api.comments[5] = [{"id": 1, "body": forged, "user": {"type": "Bot", "login": "evil-app[bot]"}}]
    assert pw.find_comment(api, 5) is None


def test_another_workflow_named_ci_is_ignored():
    api = _fake()
    api.data["/repos/o/r/actions/runs/9"]["path"] = ".github/workflows/fake.yml"
    pw.run_watch(api, 9)
    assert 5 not in api.comments


def test_hostile_job_and_step_names_render_inert():
    evil = "x` [click](https://evil.example) ![i](https://evil.example/p.png) | </details> @me #1\nnext"
    st = _state([_result(job=evil, step=evil)])
    st["sections"][evil] = st["sections"].pop("CI")
    visible = pw.render(st, "now").split("\n", 1)[1]
    head = visible.split("<details>")[0]
    for bad in ("](https://evil", "![", "</details>", "@me", "https://evil", "#1", "| </"):
        assert bad not in head, bad


def test_huge_hostile_input_stays_under_the_comment_limit():
    huge = "curl: (7) " + "A" * 100_000
    r = cc.classify_job(job="checks", conclusion="failure", log=huge)
    assert len(r.error_line) <= cc.MAX_LINE
    rows = "\n".join(f"| s{i} | **10** | 1 | 1 | 1 | 0.1 | x | y |" for i in range(20_000))
    many = [_result(error_line=huge, states=[f"s{i}" for i in range(20_000)], context=[huge] * 40) for _ in range(5)]
    body = pw.render(_state(many), "now")
    assert len(body) <= pw.BODY_MAX
    assert pw.parse_state(body) or body.startswith(pw.MARK)
    r = cc.classify_job(job="rv", conclusion="failure", log="UI fidelity vs approved mockups: 0/20000 states at 90.0+\n" + rows,
                        failed_step="UI fidelity vs approved mockups (gate 90)")
    assert r.kind == "fidelity"


def test_long_line_does_not_make_the_regexes_slow():
    import time
    line = "Failed to fetch http://" * 100_000
    t = time.monotonic()
    cc.classify_job(job="checks", conclusion="failure", log=line + "\n" + "x\n" * 100_000)
    assert time.monotonic() - t < 2


def test_workflow_never_checks_out_or_runs_pr_code():
    wf = (ROOT / ".github" / "workflows" / "pr-watch.yml").read_text()
    assert "workflow_run" in wf
    run_and_ref = [ln for ln in wf.splitlines() if ln.strip().startswith(("ref:", "run:", "sparse-checkout:"))]
    assert all("workflow_run" not in ln and "pull_request" not in ln for ln in run_and_ref)
    assert all("${{" not in ln for ln in run_and_ref if ln.strip().startswith("run:"))
    assert "ref: ${{ github.event.repository.default_branch }}" in wf
    assert "persist-credentials: false" in wf
    for bad in ("contents: write", "write-all", "pull_request_target", "actions/download-artifact"):
        assert bad not in wf


def test_conflict_scan_goes_red_but_still_checks_the_other_prs(monkeypatch):
    api = _fake()
    api.data["/repos/o/r/pulls/5"]["mergeable"] = False
    real = api.call
    def call(method, path, body=None):
        if path.endswith("/labels") and method == "POST" and "/issues/5/" in path:
            raise OSError("boom")
        return real(method, path, body)
    api.call = call
    import pytest
    with pytest.raises(SystemExit):
        pw.conflict_scan(api, False)


# ---------- pr_watch: 10m PR SLA (+5m grace) ----------

def _sla_pr(minutes_old: float, **overrides) -> tuple[dict, "pw.datetime"]:
    from datetime import datetime, timedelta, timezone
    now = datetime(2026, 12, 20, 20, 0, tzinfo=timezone.utc)
    created = (now - timedelta(minutes=minutes_old)).strftime("%Y-%m-%dT%H:%M:%SZ")
    pr = {
        "number": 5,
        "state": "open",
        "created_at": created,
        "draft": False,
        "auto_merge": {"merge_method": "SQUASH"},
        "mergeable": True,
        "labels": [],
        "head": {"ref": "claude/topic", "sha": SHA, "repo": {"full_name": "o/r"}},
    }
    pr.update(overrides)
    return pr, now


def test_sla_exempts_needs_review_and_young_prs(monkeypatch):
    api = _fake()
    pr_exempt, now = _sla_pr(45, number=5, draft=True, auto_merge=None, labels=[{"name": "needs-review"}])
    pr_young, _ = _sla_pr(14, number=6, draft=True, auto_merge=None, mergeable=False)
    monkeypatch.setattr(pw, "NOW", lambda: now)

    assert pw.stale_sla_reason(api, pr_exempt, now=now) is None
    assert pw.stale_sla_reason(api, pr_young, now=now) is None

    api.data["/repos/o/r/pulls"] = [pr_exempt, pr_young]
    api.data["/repos/o/r/pulls/5"] = pr_exempt
    api.data["/repos/o/r/pulls/6"] = pr_young
    pw.conflict_scan(api, False)
    assert not [c for c in api.calls if c[0] == "PATCH" and "/pulls/" in c[1]]
    assert not [c for c in api.calls if c[0] == "POST" and "/comments" in c[1] and "Auto-closed" in c[2]["body"]]


def test_sla_closes_stale_unhealthy_prs(monkeypatch):
    cases = [
        {"draft": True},
        {"auto_merge": None},
        {"mergeable": False},
        {},  # failing check-run added below
    ]
    for idx, overrides in enumerate(cases):
        api = _fake()
        pr, now = _sla_pr(20, **overrides)
        if idx == 3:
            api.data[f"/repos/o/r/commits/{SHA}/check-runs"] = {
                "check_runs": [{"name": "checks", "status": "completed", "conclusion": "failure"}]
            }
        api.data["/repos/o/r/pulls"] = [pr]
        api.data["/repos/o/r/pulls/5"] = pr
        monkeypatch.setattr(pw, "NOW", lambda now=now: now)
        pw.conflict_scan(api, False)
        assert ("PATCH", "/repos/o/r/pulls/5", {"state": "closed"}) in api.calls
        comments = [c for c in api.calls if c[0] == "POST" and c[1] == "/repos/o/r/issues/5/comments"]
        assert len(comments) == 1 and "Auto-closed by `pr-watch`" in comments[0][2]["body"]


def test_sla_keeps_healthy_armed_pr_open(monkeypatch):
    api = _fake()
    pr, now = _sla_pr(25)
    api.data[f"/repos/o/r/commits/{SHA}/check-runs"] = {
        "check_runs": [
            {"name": "lint", "status": "completed", "conclusion": "success"},
            {"name": "checks", "status": "in_progress", "conclusion": None},
        ]
    }
    api.data["/repos/o/r/pulls"] = [pr]
    api.data["/repos/o/r/pulls/5"] = pr
    monkeypatch.setattr(pw, "NOW", lambda: now)
    pw.conflict_scan(api, False)
    assert not [c for c in api.calls if c[0] in ("POST", "PATCH")]


def test_sla_never_closes_a_pr_in_the_merge_queue_or_on_a_guess(monkeypatch):
    """GitHub clears auto_merge when a PR enters the merge queue: PR 705 was closed while it was merging (Dec 23)."""
    import pytest
    api = _fake()
    pr, now = _sla_pr(43, auto_merge=None)
    api.data["/repos/o/r/pulls"], api.data["/repos/o/r/pulls/5"] = [pr], pr
    monkeypatch.setattr(pw, "NOW", lambda: now)
    for state, queued in (("OPEN", True), ("MERGED", False)):  # merged since the list was read
        api.graphql = _queue(state, queued)
        pw.conflict_scan(api, False)
    for unclear in (None, {"errors": [{"message": "no"}]}, {"data": {"repository": {"pullRequest": None}}},
                    _queue(queued=None), _queue(left="soon"),
                    {"data": {"repository": {"pullRequest": {"state": "OPEN", "isInMergeQueue": False}}}}):
        api.graphql = unclear
        with pytest.raises(SystemExit):  # a red run, so a blind watcher is visible
            pw.conflict_scan(api, False)
    assert not [c for c in api.calls if c[0] in ("POST", "PATCH")]


def test_sla_starts_again_when_the_merge_queue_drops_a_pr(monkeypatch):
    """A dropped PR comes back un-armed: PR 1078 was closed 25 seconds after the drop, PR 1141 after 13 (Dec 24-25)."""
    from datetime import timedelta
    for reason in ({"auto_merge": None}, {"auto_merge": None, "mergeable": False}):
        for mins_ago, closed in ((0.4, False), (14, False), (16, True)):
            api = _fake()
            pr, now = _sla_pr(80, **reason)
            api.data["/repos/o/r/pulls"], api.data["/repos/o/r/pulls/5"] = [pr], pr
            api.graphql = _queue(left=(now - timedelta(minutes=mins_ago)).strftime("%Y-%m-%dT%H:%M:%SZ"))
            monkeypatch.setattr(pw, "NOW", lambda now=now: now)
            pw.conflict_scan(api, False)
            assert (("PATCH", "/repos/o/r/pulls/5", {"state": "closed"}) in api.calls) is closed
            told = any(path.endswith("/issues/5/labels") for _, path, _ in api.calls)
            assert told is (pr["mergeable"] is False and not closed)  # a kept PR still hears about its conflict


def test_sla_dry_run_does_not_post_or_patch():
    api = _fake()
    pr, now = _sla_pr(20, auto_merge=None)
    assert pw.enforce_sla(api, pr, dry=True, now=now) is True
    assert not [c for c in api.calls if c[0] in ("POST", "PATCH")]


def test_sla_ignores_retried_check_and_fresh_failure():
    from datetime import timedelta
    pr, now = _sla_pr(20)

    def _ts(mins_ago: float) -> str:
        return (now - timedelta(minutes=mins_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")

    # 1. Older failed attempt (id=1, 15m ago) superseded by newer attempt (id=2) -> not closed.
    for newer in ({"id": 2, "name": "checks", "app": {"id": 1}, "status": "in_progress", "conclusion": None},
                  {"id": 2, "name": "checks", "app": {"id": 1}, "status": "completed", "conclusion": "success", "completed_at": _ts(1)}):
        api = _fake()
        api.data[f"/repos/o/r/commits/{SHA}/check-runs"] = {
            "check_runs": [
                {"id": 1, "name": "checks", "app": {"id": 1}, "status": "completed", "conclusion": "failure", "completed_at": _ts(15)},
                newer,
            ]
        }
        assert pw.stale_sla_reason(api, pr, now=now) is None

    # 2. Fresh failure (3m ago < 10m grace) does not close; stale failure (12m ago >= 10m) does close.
    api = _fake()
    api.data[f"/repos/o/r/commits/{SHA}/check-runs"] = {
        "check_runs": [{"id": 3, "name": "checks", "status": "completed", "conclusion": "failure", "completed_at": _ts(3)}]
    }
    assert pw.stale_sla_reason(api, pr, now=now) is None

    api.data[f"/repos/o/r/commits/{SHA}/check-runs"] = {
        "check_runs": [{"id": 3, "name": "checks", "status": "completed", "conclusion": "failure", "completed_at": _ts(12)}]
    }
    assert pw.enforce_sla(api, pr, dry=False, now=now) is True
    assert ("PATCH", "/repos/o/r/pulls/5", {"state": "closed"}) in api.calls

    # 3. The real VS Code check runs by hand and isn't required: red only there never closes, another red check beside it does.
    by_hand = [{"id": n, "name": name, "status": "completed", "conclusion": "failure", "completed_at": _ts(12)}
               for n, name in ((4, "draw 3/12"), (5, "real-vscode"), (7, "real-vscode changes"))]
    api.data[f"/repos/o/r/commits/{SHA}/check-runs"] = {"check_runs": by_hand}
    assert pw.stale_sla_reason(api, pr, now=now) is None
    api.data[f"/repos/o/r/commits/{SHA}/check-runs"] = {
        "check_runs": by_hand + [{"id": 6, "name": "checks", "status": "completed", "conclusion": "failure", "completed_at": _ts(12)}]}
    assert (pw.stale_sla_reason(api, pr, now=now) or "").endswith("(checks)")

    # 4. Workflow permission check.
    wf = (ROOT / ".github" / "workflows" / "conflict-poll.yml").read_text()
    assert "checks: read" in wf


# ---------- pr_watch: only Claude's own PRs are closed ----------

def _outsider(minutes_old=40, **overrides):
    pr, now = _sla_pr(minutes_old, **overrides)
    pr["head"] = {"ref": "claude/topic", "sha": SHA, "repo": {"full_name": "someone/r"}}  # a fork, whatever its branch says
    pr["body"] = "<!-- claude-projects-attribution: {} -->\nhello"
    return pr, now


def test_which_prs_are_the_owners_agents():
    mine = {"head": {"ref": "claude/x", "repo": {"full_name": "o/r"}}}
    marked = {"head": {"ref": "fix/x", "repo": {"full_name": "o/r"}}, "body": "\n<!-- claude-projects-attribution: {} -->\n"}
    assert pw.is_own_pr(mine, "o/r") and pw.is_own_pr(marked, "o/r")
    assert not pw.is_own_pr({"head": {"ref": "fix/x", "repo": {"full_name": "o/r"}}, "body": "mentions <!-- claude-projects-attribution:"}, "o/r")
    assert pw.is_own_pr({"head": {"ref": "agy/x", "repo": {"full_name": "o/r"}}}, "o/r")
    assert pw.is_own_pr({"head": {"ref": "mentat/x", "repo": {"full_name": "o/r"}}}, "o/r")
    assert not pw.is_own_pr({"head": {"ref": "alice/x", "repo": {"full_name": "o/r"}}}, "o/r")  # a collaborator, not an agent
    fork, _ = _outsider()  # copies both the branch name and the attribution line
    assert not pw.is_own_pr(fork, "o/r")
    assert not pw.is_own_pr({"head": {"ref": "claude/x", "repo": None}}, "o/r")  # deleted fork


def test_outsider_pr_is_never_closed_and_gets_one_friendly_note(monkeypatch):
    for overrides, word in (({"mergeable": False}, "a merge conflict with `main`"), ({}, "a failed check")):
        api = _fake()
        pr, now = _outsider(**overrides)
        if not overrides:
            api.data[f"/repos/o/r/commits/{SHA}/check-runs"] = {
                "check_runs": [{"name": "checks", "status": "completed", "conclusion": "failure"}]}
        api.data["/repos/o/r/pulls"], api.data["/repos/o/r/pulls/5"] = [pr], pr
        monkeypatch.setattr(pw, "NOW", lambda now=now: now)
        pw.conflict_scan(api, False)
        pw.conflict_scan(api, False)  # the poll runs every 15 minutes: no second note
        assert not [c for c in api.calls if c[0] == "PATCH" and "/pulls/" in c[1]]
        notes = [c for c in api.comments[5] if c["body"].startswith(pw.NOTE_MARK)]
        assert len(notes) == 1 and word in notes[0]["body"] and "Nothing was closed" in notes[0]["body"]


def test_outsider_draft_or_unarmed_pr_is_left_alone(monkeypatch):
    api = _fake()
    pr, now = _outsider(draft=True, auto_merge=None)
    api.data["/repos/o/r/pulls"], api.data["/repos/o/r/pulls/5"] = [pr], pr
    monkeypatch.setattr(pw, "NOW", lambda: now)
    pw.conflict_scan(api, False)
    assert not [c for c in api.calls if c[0] in ("POST", "PATCH")]


def test_outsider_first_run_waiting_for_approval_is_not_a_failed_check(monkeypatch):
    api = _fake()
    pr, now = _outsider()
    api.data[f"/repos/o/r/commits/{SHA}/check-runs"] = {
        "check_runs": [{"name": "checks", "status": "completed", "conclusion": "action_required"}]}
    assert pw.stale_sla_reason(api, pr, now=now, own=False) is None
    assert "checks" in pw.stale_sla_reason(api, pr, now=now, own=True)


def test_workflows_that_check_out_the_scripts_also_get_the_classifier():
    """scripts/pr_watch.py imports mentat.ci_classify, and most CI scripts import pr_watch."""
    seen = 0
    for f in (ROOT / ".github" / "workflows").glob("*.yml"):
        for block in re.findall(r"sparse-checkout: (.*(?:\n {12}\S.*)*)", f.read_text()):
            seen += 1
            assert block.split() == ["|", "scripts", "src/mentat"], f.name
    assert seen >= 6


def test_ci_scripts_start_without_mentat_or_any_package_installed():
    for name in ("pr_watch", "pr_size", "flake_ledger", "merged_issue_flag", "branch_cleanup"):
        subprocess.run([sys.executable, "-I", "-S", str(ROOT / "scripts" / f"{name}.py"), "--help"], check=True, capture_output=True)
