"""The flake ledger (#416): what it records, what counts as a flake, and pushes that race."""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import flake_ledger as fl  # noqa: E402

NOW = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)


def row(sha, result="fail", run=1, wf="CI", **extra):
    base = {"ts": NOW.isoformat(), "workflow": wf, "run": run, "attempt": 1, "sha": sha, "result": result}
    return base | ({"job": "checks", "step": "Tests", "kind": "infra", "error": "boom", "sig": "s1"} if result == "fail" else {}) | extra


class Api:
    repo = "o/r"

    def __init__(self, conclusion, name="CI"):
        self.asked, self.run = [], {"id": 9, "name": name, "path": ".github/workflows/ci.yml", "conclusion": conclusion,
                                    "updated_at": "2026-12-22T11:00:00Z", "head_sha": "a", "pull_requests": [{"number": 5}]}

    def get(self, path):
        self.asked.append(path)
        if "/jobs" in path:
            return {"jobs": [{"id": 1, "name": "checks", "conclusion": "failure",
                              "steps": [{"name": "Tests", "conclusion": "failure"}]}]}
        return [] if "annotations" in path else self.run

    def log(self, job_id):
        return "FAILED tests/test_x.py::test_y - assert 1 == 2\n"


def test_it_records_the_attempt_it_was_told_about():
    api = Api("failure")
    (r,) = fl.rows_for(api, 9, 1)
    assert (r["result"], r["job"], r["step"], r["attempt"], r["pr"]) == ("fail", "checks", "Tests", 1, [5]) and r["sig"]
    assert all("/attempts/1" in p for p in api.asked if "/actions/runs/" in p)  # a re-run may already be going
    assert [r["result"] for r in fl.rows_for(Api("success"), 9, 2)] == ["pass"]
    assert fl.rows_for(Api("cancelled"), 9, 1) == [] and fl.rows_for(Api("failure", "Other"), 9, 1) == []


def test_a_test_that_passed_on_the_second_try_in_the_queue_is_named():
    api = Api("success")
    get, api.run["event"] = api.get, "merge_group"
    notes = [{"title": fl.ci_retry.TITLE, "message": "tests/test_x.py::test_y[a|b]"}, {"title": "Other", "message": "no"}]
    jobs = {"jobs": [{"id": 1, "name": "python-and-syntax (2/3)"}, {"id": 2, "name": "uicheck (1)"}]}
    api.get = lambda path: jobs if "/jobs" in path else notes if "annotations" in path else get(path)
    rows = fl.rows_for(api, 9, 1)
    assert [(r["result"], r.get("test")) for r in rows] == [("pass", None), ("retry", "tests/test_x.py::test_y[a|b]")]
    said = summary([row("a") | r | {"ts": NOW.isoformat()} for r in rows])
    assert "| 1 | ` tests/test_x.py::test_y[a b] `".replace("` t", "`t") in said and "0 failed jobs, 0 flakes" in said
    assert fl.parse([json.dumps(rows[1] | {"test": None})]) == []
    api.run["conclusion"] = "failure"
    api.log = lambda job_id: ""
    assert "retry" in [r["result"] for r in fl.rows_for(api, 9, 1)]

    def refuse(path):
        if "annotations" in path:
            raise OSError("503")
        return jobs if "/jobs" in path else get(path)
    api.run["conclusion"] = "success"
    works, api.get = api.get, refuse
    assert [r["result"] for r in fl.rows_for(api, 9, 1)] == ["pass"]
    api.get, api.run["event"] = works, "pull_request"
    assert [r["result"] for r in fl.rows_for(api, 9, 1)] == ["pass"]


def test_a_flake_is_a_failure_whose_commit_also_passed_the_same_workflow():
    rows = [row("a"), row("a", "pass"), row("b"), row("c", wf="real-vscode"), row("c", "pass")]
    assert [r["sha"] for r in fl.flakes(rows)] == ["a"]


def summary(rows):
    return fl.summary(fl.parse([json.dumps(r) for r in rows]), NOW, "o/r")


def test_old_and_broken_lines_are_left_out():
    bad = ["not json", "123", "[]", *(json.dumps(row("a") | x) for x in ({"ts": 5}, {"run": "1"}, {"sig": None}))]
    assert [r["sha"] for r in fl.parse([*bad, json.dumps(row("b"))])] == ["b"]
    assert fl.parse([json.dumps(row("c", ts="2026-12-22T11:00:00"))])  # no time zone
    old = (NOW - timedelta(days=30)).isoformat()
    assert "0 finished runs" in summary([row("a", ts=old), row("a", "pass", ts=old)])


def test_one_blip_on_three_shards_is_one_flake():
    assert "| 1 |" in summary([row("a", job=f"draw {i}") for i in range(3)] + [row("a", "pass")])


def test_the_summary_puts_repeat_flakes_first_and_escapes_log_text():
    evil = "x` | <!-- @me\n| y"
    rows = [row("z", sig="s2", error=evil, job="a|[b](http://e) www.evil.example"), row("z", "pass")]
    rows += [r for i in range(3) for r in (row(f"c{i}", run=i), row(f"c{i}", "pass", run=i))]
    table = [x for x in summary(rows).splitlines() if x.startswith("| ")][1:]
    assert len(table) == 2 and table[0].startswith("| **3** |") and table[1].startswith("| 1 |")
    assert table[1].count("|") == 7 and table[1].count("`") == 6 and "<!--" not in table[1] and "@me" not in table[1]
    assert "| ` a [b](http://e) www.evil.example ` |".replace("` a", "`a") in table[1]  # inert inside a code span


def test_runs_that_finish_together_all_land_once(tmp_path, monkeypatch):
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    monkeypatch.setattr(fl.time, "sleep", lambda s: None)
    monkeypatch.setattr(fl, "TRIES", 50)

    def push(n):  # the first one also creates the branch; every run is recorded twice, as when the job is re-run
        fl.push([row("a", "pass" if n % 4 else "fail", run=n % 4)], str(remote), NOW, "o/r")

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(push, range(8)))

    def show(name):
        return subprocess.run(["git", "-C", str(remote), "show", f"{fl.BRANCH}:{name}"], check=True,
                              capture_output=True, text=True).stdout
    assert sorted(json.loads(x)["run"] for x in show("ledger.jsonl").splitlines()) == [0, 1, 2, 3]
    assert "4 finished runs, 1 failed jobs, 1 flakes" in show("README.md")


def test_a_push_that_fails_for_good_is_an_error(tmp_path):
    with pytest.raises(RuntimeError, match="git ls-remote failed"):
        fl.push([row("a")], str(tmp_path / "missing"), NOW, "o/r")
