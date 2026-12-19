import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import flake_ledger as fl  # noqa: E402

NOW = datetime.now(timezone.utc)


def fail(sha, sig="s1", job="checks", wf="CI", run=1, kind="infra"):
    return {"ts": NOW.isoformat(), "workflow": wf, "run": run, "attempt": 1, "sha": sha, "result": "fail", "job": job,
            "step": "Python tests", "kind": kind, "error": "boom", "sig": sig}


def ok(sha, wf="CI", run=2):
    return {"ts": NOW.isoformat(), "workflow": wf, "run": run, "attempt": 2, "sha": sha, "result": "pass"}


def test_a_flake_is_a_failure_whose_commit_later_passed():
    rows = [fail("a"), ok("a"), fail("b", run=3)]
    assert [r["sha"] for r in fl.flakes(rows)] == ["a"]
    assert fl.flakes([fail("a", wf="real-vscode"), ok("a", wf="CI")]) == [], "another workflow's green does not count"


def test_rows_for_green_and_failed_runs():
    run = {"id": 9, "name": "CI", "run_attempt": 2, "head_sha": "a", "head_branch": "x", "event": "pull_request",
           "pull_requests": [{"number": 5}], "conclusion": "success", "updated_at": NOW.isoformat()}
    assert fl.rows_for(run, []) == [{**{k: v for k, v in fl.rows_for(run, [])[0].items()}, "result": "pass"}]
    run["conclusion"] = "failure"
    rows = fl.rows_for(run, [{"job": "checks", "step": "t", "kind": "infra", "error_line": "e", "sig": "s"}])
    assert rows[0]["result"] == "fail" and rows[0]["pr"] == [5] and rows[0]["sig"] == "s"


def test_summary_lists_top_offenders_and_escapes_the_error():
    rows = [fail("a"), ok("a"), fail("b", run=3), ok("b", run=4), fail("c", sig="s2", run=5)]
    rows[0]["error"] = "<!-- evil -->"
    out = fl.summary(rows)
    assert "3 failed jobs, 2 of them flakes" in out and "<!--" not in out


def test_load_ignores_old_and_broken_lines(tmp_path):
    p = tmp_path / "l.jsonl"
    old = {**fail("a"), "ts": (NOW - timedelta(days=30)).isoformat()}
    import json
    p.write_text(json.dumps(old) + "\nnot json\n" + json.dumps(fail("b")) + "\n")
    assert [r["sha"] for r in fl.load(p, NOW - timedelta(days=7))] == ["b"]


def test_weekly_files_a_bug_only_for_three_flakes_and_only_once(tmp_path):
    import json
    rows = []
    for i in range(3):
        rows += [fail(f"s{i}", run=i * 2), ok(f"s{i}", run=i * 2 + 1)]
    p = tmp_path / "l.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")

    class Api:
        repo = "o/r"
        def __init__(self, existing): self.calls, self.existing = [], existing
        def get(self, path): return self.existing if path.endswith("labels=flake") else []
        def call(self, m, path, body=None): self.calls.append((m, path, body))

    api = Api([])
    fl.weekly(api, p)
    bugs = [c for c in api.calls if c[1].endswith("/issues") and "Flaky" in c[2]["title"]]
    assert len(bugs) == 1 and "<!-- sig:s1 -->" in bugs[0][2]["body"]
    api = Api([{"body": "x <!-- sig:s1 -->"}])
    fl.weekly(api, p)
    assert not [c for c in api.calls if c[2] and "Flaky" in str(c[2].get("title", ""))]
