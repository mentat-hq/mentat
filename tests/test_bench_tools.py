"""Bench tooling: PR-to-task (from_prs.py) and rules from the gap (gap_rules.py)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bench" / "selfhost"))

import from_prs  # noqa: E402
import gap_rules  # noqa: E402

_JUNIT = """<?xml version="1.0"?><testsuites><testsuite>
<testcase classname="tests.test_a" name="test_ok"/>
<testcase classname="tests.test_a" name="test_bad[x y]"><failure message="no"/></testcase>
<testcase classname="tests.test_a.TestK" name="test_m"><skipped/></testcase>
<testcase classname="" name="tests.test_b"><error message="ImportError"/></testcase>
</testsuite></testsuites>"""


def test_junit_ids(tmp_path: Path):
    p = tmp_path / "j.xml"
    p.write_text(_JUNIT)
    assert from_prs.junit(p) == {"tests/test_a.py::test_ok": "pass", "tests/test_a.py::test_bad[x y]": "fail",
                                 "tests/test_a.py::TestK::test_m": "skip", "tests/test_b.py": "broken"}


def test_reviewed_pr_tasks_are_complete():
    from tasks import PR_TASKS
    for t in PR_TASKS:
        assert t["base"] and t["reference_commit"] and t["check"] and t["hidden_tests"] and t["scope"], t["id"]
        assert t["prompt"] != t.get("draft_prompt"), f"{t['id']}: reviewed but prompt not rewritten"


def test_rules_stay_in_budget(tmp_path: Path, monkeypatch):
    f = tmp_path / "rules.md"
    f.write_text("# Rules\n\n1. Do only what was asked.\n")
    monkeypatch.setattr(gap_rules, "RULES", f)
    monkeypatch.setattr(gap_rules, "BUDGET", 120)
    added, over = gap_rules.append_rules([("Run the failing test first.", "bench a"),
                                          ("do only what was asked.", "bench b"),
                                          ("x" * 80, "bench c")])
    assert added == ["2. Run the failing test first. [bench a]"]
    assert over == ["x" * 80]
    assert len(f.read_text()) <= 120


def test_review_eval_repeat_reviews_every_case_each_time(tmp_path, monkeypatch, capsys):
    import json
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bench" / "selfhost"))
    import review_eval
    (tmp_path / "cases.json").write_text(json.dumps([
        {"id": "a:reference", "label": "good", "request": "r", "diff": "d", "code": ""},
        {"id": "a:swap", "label": "bad", "request": "r", "diff": "d", "code": ""}]))
    asked = []
    monkeypatch.setattr(review_eval, "_post", lambda *a, **k: {})
    monkeypatch.setattr(review_eval, "_loaded", lambda: [review_eval.WORKER])
    monkeypatch.setattr(review_eval.reviewer, "ask", lambda api, m, *a, **k: asked.append(m) or "PASS")
    assert review_eval.run(tmp_path, ["m:1", "m:2"], repeat=3) == 0
    assert asked == ["m:1"] * 6 + ["m:2"] * 6
    assert sorted(p.name for p in tmp_path.glob("m_1*.json")) == ["m_1.r1.json", "m_1.r2.json", "m_1.r3.json"]
    out = capsys.readouterr().out
    assert "| m:1 | 0, 0, 0 of 1 | 0, 0, 0 of 1 |" in out and (tmp_path / "summary.md").read_text().count("m:2") == 3
