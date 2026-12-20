"""Pure unit tests for scripts/dev/pulse.py (no network / no gh calls)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "dev"))
import pulse  # noqa: E402


def test_classify_pr_labels_first():
    assert pulse.classify_pr({"title": "Add something", "labels": [{"name": "bug"}]}) == "Bug"
    assert pulse.classify_pr({"title": "Fix typo", "labels": [{"name": "enhancement"}]}) == "Feature"
    assert pulse.classify_pr({"title": "Add widget", "labels": [{"name": "chore"}]}) == "Task"
    # Non-type labels fall back to title heuristics
    assert pulse.classify_pr({"title": "Fix crash on startup", "labels": [{"name": "needs-review"}]}) == "Bug"


def test_classify_pr_title_heuristics():
    assert pulse.classify_pr({"title": "fix(ui): align button", "labels": []}) == "Bug"
    assert pulse.classify_pr({"title": "Bug: empty state", "labels": []}) == "Bug"
    assert pulse.classify_pr({"title": 'Revert "something"', "labels": []}) == "Bug"
    assert pulse.classify_pr({"title": "feat: add dark mode", "labels": []}) == "Feature"
    assert pulse.classify_pr({"title": "Feature: export CSV", "labels": []}) == "Feature"
    assert pulse.classify_pr({"title": "Add pulse script", "labels": []}) == "Feature"
    assert pulse.classify_pr({"title": "CI: parallelize uicheck", "labels": []}) == "Task"
    assert pulse.classify_pr({"title": "Docs: update README", "labels": []}) == "Task"


def test_classify_issue_type_and_label_fallback():
    assert pulse.classify_issue({"type": {"name": "Bug"}, "labels": []}) == "Bug"
    assert pulse.classify_issue({"type": {"name": "Feature"}, "labels": []}) == "Feature"
    assert pulse.classify_issue({"type": {"name": "Task"}, "labels": []}) == "Task"
    assert pulse.classify_issue({"type": None, "labels": [{"name": "bug"}]}) == "Bug"
    assert pulse.classify_issue({"labels": [{"name": "enhancement"}]}) == "Feature"
    assert pulse.classify_issue({"labels": [{"name": "feature"}]}) == "Feature"
    assert pulse.classify_issue({"labels": [{"name": "task"}]}) == "Task"
    assert pulse.classify_issue({"labels": [{"name": "P1"}]}) == "Untyped"


def test_classify_stage_all_four():
    assert pulse.classify_stage(60.0, 20.0, 20.0) == "Stage 1 (Prototype)"
    assert pulse.classify_stage(25.0, 40.0, 35.0) == "Stage 2 (Toddler)"
    assert pulse.classify_stage(15.0, 30.0, 55.0) == "Stage 3 (Teenager / Hardening)"
    assert pulse.classify_stage(10.0, 60.0, 30.0) == "Stage 3 (Teenager / Hardening)"
    assert pulse.classify_stage(30.0, 30.0, 40.0) != "Stage 4 (Mature)"
    assert pulse.classify_stage(35.0, 30.0, 35.0) == "Stage 4 (Mature)"


def test_focus_rule_milestones_and_stages():
    m0 = {"milestone": "M0", "pass_rate": 16.4}
    m0_frac = {"milestone": "M0", "pass_rate": 0.164}
    m1 = {"milestone": "M1", "pass_rate": 40.0}
    m2 = {"milestone": "M2", "pass_rate": 55.0}

    assert "M1 >= 35%" in pulse.focus_rule("Stage 4 (Mature)", "Stage 4 (Mature)", {}, m0)
    assert "M1 >= 35%" in pulse.focus_rule("Stage 4 (Mature)", "Stage 4 (Mature)", {}, m0_frac)
    assert "M2 >= 50%" in pulse.focus_rule("Stage 4 (Mature)", "Stage 4 (Mature)", {}, m1)

    mismatch_msg = pulse.focus_rule("Stage 3 (Teenager / Hardening)", "Stage 1 (Prototype)", {}, m2)
    assert "Feature-heavy" in mismatch_msg
    assert "Balanced stage" in pulse.focus_rule("Stage 4 (Mature)", "Stage 4 (Mature)", {}, None)


def test_read_latest_milestone(tmp_path: Path):
    missing = tmp_path / "missing.jsonl"
    assert pulse.read_latest_milestone(missing) is None

    empty = tmp_path / "empty.jsonl"
    empty.write_text("\n  \n", encoding="utf-8")
    assert pulse.read_latest_milestone(empty) is None

    ledger = tmp_path / "milestones.jsonl"
    ledger.write_text(
        json.dumps({"milestone": "M0", "pass_rate": 16.4}) + "\n"
        + json.dumps({"milestone": "M1", "pass_rate": 38.2}) + "\n",
        encoding="utf-8",
    )
    latest = pulse.read_latest_milestone(ledger)
    assert latest == {"milestone": "M1", "pass_rate": 38.2}


def test_format_card_and_main_json(monkeypatch, capsys):
    prs = [
        {"number": 1, "title": "Fix bug", "labels": []},
        {"number": 2, "title": "CI: clean", "labels": []},
        {"number": 3, "title": "CI: lint", "labels": []},
    ]
    issues = [
        {"number": 10, "type": {"name": "Feature"}, "labels": []},
        {"number": 11, "type": {"name": "Feature"}, "labels": []},
        {"number": 12, "type": {"name": "Bug"}, "labels": []},
    ]
    ms = {"milestone": "M0", "pass_rate": 16.4}

    data = pulse.build_pulse("owner/repo", prs, issues, ms)
    card = pulse.format_card(data)
    lines = card.splitlines()
    assert 6 <= len(lines) <= 8
    assert "Repo: owner/repo" in card
    assert "Mismatch:" in card
    assert "North Star: M0 16.4% (--heldout)" in card

    monkeypatch.setattr(pulse, "_fetch_merged_prs", lambda repo, limit: prs)
    monkeypatch.setattr(pulse, "_fetch_open_issues", lambda repo: issues)
    monkeypatch.setattr(pulse, "read_latest_milestone", lambda: ms)
    assert pulse.main(["--repo", "owner/repo", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["repo"] == "owner/repo"
    assert out["merged"]["stage"] == "Stage 3 (Teenager / Hardening)"
    assert out["open"]["stage"] == "Stage 1 (Prototype)"
    assert out["open"]["mismatch"] is True
