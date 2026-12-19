import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import pr_status as ps  # noqa: E402

NOW = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)


def t(**kw):
    return (NOW - timedelta(**kw)).isoformat()


def pr(ms="clean", draft=False, auto=False, idle=None, ref="claude/x", pushed=None):
    return {"number": 1, "draft": draft, "mergeable_state": ms, "auto_merge": {} if auto else None, "head": {"ref": ref},
            "updated_at": t(hours=idle or 0), "head_pushed_at": pushed or t(minutes=1), "created_at": t(days=1)}


def runs(**k):
    return [{"name": n, "conclusion": c} for n, c in k.items()]


def test_clean_pr_with_green_checks_is_ok():
    assert ps.flag_for(pr(), runs(checks="success", **{"real-vscode": "success"}), NOW)[0] == "OK"


def test_conflict_failure_missing_and_idle_are_stalls():
    ok = runs(checks="success", **{"real-vscode": "success"})
    assert "dirty" in ps.flag_for(pr("dirty"), ok, NOW)[1]
    assert "failing: checks" in ps.flag_for(pr(), runs(checks="failure", **{"real-vscode": "success"}), NOW)[1]
    assert "missing required real-vscode" in ps.flag_for(pr(), runs(checks="success"), NOW)[1]
    assert "idle 3 h" in ps.flag_for(pr(auto=True, idle=3), ok, NOW)[1]
    assert ps.flag_for(pr(auto=True, idle=3, ref="mentat/fix"), ok, NOW)[0] == "OK"


def test_no_checks_ten_minutes_after_the_push_is_a_stall_but_not_before():
    assert ps.flag_for(pr(pushed=t(minutes=30)), [], NOW)[0] == "STALL"
    assert ps.flag_for(pr(pushed=t(minutes=3)), [], NOW)[0] == "OK"


def test_pending_checks_and_drafts_are_not_stalls():
    pending = [{"name": "checks", "status": "in_progress", "conclusion": None}]
    assert ps.flag_for(pr(), pending, NOW)[0] == "OK"
    assert ps.flag_for(pr(draft=True, ms="dirty"), [], NOW)[0] == "DRAFT"


def test_table_has_a_timestamp_and_marker():
    out = ps.table(["| #1 | x |"], NOW, [])
    assert out.startswith(ps.MARK) and "2026-12-19 12:00 UTC" in out
