"""Hands-off rental evals (bench/remote/evals.py): specs, budget, one-tap approval, and the plan's longer window."""

import importlib.util
import json
import sys
from pathlib import Path

REMOTE = Path(__file__).resolve().parent.parent / "bench" / "remote"
sys.path.insert(0, str(REMOTE))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, REMOTE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ev = _load("evals")
plans = _load("plan")
NOW = 1_800_000_000.0


def test_spec_takes_the_last_block_and_defaults():
    texts = ["intro\n```eval\ncap: 1\n```", "```eval\ntier: 5090\nhours: 2.5  # long one\n"
             "args: --review-eval nemotron-3-nano:4b --repeat 3 --fixup\n```"]
    s, why = ev.parse_spec(ev.spec_block(texts))
    assert why == "" and s["tier"] == "5090" and s["hours"] == 2.5 and s["cap"] == ev.PER_PLAN
    assert ev.run_opts(s["args"]) == ["--review-eval", "nemotron-3-nano:4b", "--repeat", "3", "--fixup"]


def test_spec_refuses_what_could_spend_or_run_more_than_it_says():
    assert ev.parse_spec(None)[0] is None
    assert "not allowed" in ev.parse_spec("args: --allow-cn")[1]
    assert "not allowed" in ev.parse_spec("args: --approve abc")[1]  # a spec never names its own approval
    assert ev.parse_spec("cap: 50")[0] is None
    assert ev.parse_spec("tier: h100")[0] is None
    assert ev.parse_spec("rm: -rf")[0] is None
    assert ev.parse_spec("blocked: needs PR 317")[0]["blocked"]


def test_budget_takes_cheapest_first_and_carries_the_rest():
    items = [{"issue": n, "spec": {"cap": c}} for n, c in ((1, 4), (2, 2), (3, 2), (4, 3))]
    take, wait = ev.fit_budget(items, 7)
    assert [x["issue"] for x in take] == [2, 3, 4] and [x["issue"] for x in wait] == [1]


def test_only_the_owners_later_thumbs_up_approves():
    def r(user, content, when="2027-01-15T08:00:00Z"):
        return {"user": {"login": user}, "content": content, "created_at": when}
    posted = 1_800_000_000.0  # 2027-01-15 08:00 UTC
    assert ev.approval([r("someone", "+1")], "reshdesu", posted) == ""
    assert ev.approval([r("reshdesu", "+1", "2027-01-10T00:00:00Z")], "reshdesu", posted) == ""  # older batch
    assert ev.approval([r("reshdesu", "+1")], "reshdesu", posted) == "yes"
    assert ev.approval([r("reshdesu", "+1"), r("reshdesu", "-1")], "reshdesu", posted) == "no"


def test_run_stays_inside_its_plan():
    s, _ = ev.parse_spec("tier: 5090\ncap: 1.6\nhours: 2.5\nargs: --only a,b\nbench: --compact-at 0.6")
    item = {"issue": 291, "plan": "abc123", "spec": s}
    cmd = ev.run_cmd(item, "12190900")
    assert cmd[:4] == ["run", "--approve", "abc123", "--tier"] and "eval291-12190900" in cmd
    assert cmd[-3:] == ["--", "--compact-at", "0.6"]
    p = ev.plan_cmd(291, "26B vs 12b", s)
    assert p[p.index("--run") + 1] == "eval291-" and p[p.index("--ttl-hours") + 1] == str(ev.TTL_H)


def test_batch_body_shows_every_plan_and_how_to_approve():
    s, _ = ev.parse_spec("cap: 2")
    body = ev.batch_body([{"issue": 5, "title": "t", "text": "GPU rental plan abc", "spec": s}],
                         [{"issue": 6}], ["#7: blocked: x"])
    assert ev.MARK in body and "👍" in body and "GPU rental plan abc" in body and "#6" in body and "#7" in body


def test_result_comment_carries_cost_and_summary(tmp_path):
    (tmp_path / "vast.json").write_text(json.dumps({"cost": 0.83, "end": "done", "offer": {"gpu_name": "RTX 5090"},
                                                    "tasks_done": 10, "destroyed": True}))
    (tmp_path / "summary.md").write_text("| task | pass |")
    s, _ = ev.parse_spec("cap: 2")
    text = ev.result_comment({"plan": "abc", "spec": s}, tmp_path, 0, "")
    assert "$0.83" in text and "RTX 5090" in text and "| task | pass |" in text
    assert "nothing was rented" in ev.result_comment({"plan": "abc", "spec": s}, tmp_path / "none", 2, "refused")


def _plan(**kw):
    args = dict(why="eval", what="x", tier="high", prefix="eval1-", cap=2.0, hours=2.0, boxes=1, ceiling=None,
                model="gemma4:12b", interruptible=False, commit="a" * 40, credit=40.0, reserve=1.0, price=0.4,
                dl_cost=0.03, now=NOW)
    args.update(kw)
    return plans.make_plan(**args)[0]


def test_batch_plans_stay_open_a_week_and_the_window_is_bound():
    p = _plan(ttl_h=168)
    run = dict(tier="high", run="eval1-x", cap=2.0, hours=2.0, model="gemma4:12b", interruptible=False)
    assert plans.check_run(p, now=NOW + 6 * 86400, **run) == []
    assert plans.check_run(_plan(), now=NOW + 2 * 86400, **run)  # the usual 24 h one has expired
    assert p["id"] != _plan(ttl_h=24)["id"] and _plan()["id"] == _plan(ttl_h=None)["id"]
    p["expires"] = NOW + 30 * 86400  # editing the shown expiry doesn't stretch a bound window
    assert plans.check_run(p, now=NOW + 8 * 86400, **run)


def test_week_starts_monday_midnight_new_york():
    # 2027-01-15 08:00 UTC is a Friday, 03:00 in New York; that week began Mon Jan 11 00:00 EST = 05:00 UTC
    assert plans.week_start(NOW) == 1_799_643_600.0


def test_five_dollars_is_pre_approved_with_no_weekly_cap(tmp_path):
    for i in range(5):  # $25 of open pre-approved plans
        plans.save(_plan(auto=True, cap=5.0, prefix=f"e{i}-", now=NOW + i), tmp_path)
    week = plans.week_spend(NOW + 10, root=tmp_path)
    assert week["held"] == 25.0 and plans.auto_ok(5.0, week) == "" and "above" in plans.auto_ok(5.01, week)
    assert "no weekly cap" in plans.week_text(week) and "inf" not in plans.week_text(week)
    text = plans.render(_plan(auto=True))
    assert "pre-approved: $5 or less)" in text and "week" not in text.splitlines()[0]
    assert _plan(auto=True, cap=5.0, credit=5.5) is None  # the prepaid credit, less the reserve, is the ceiling


def test_an_optional_weekly_cap_still_holds(tmp_path, monkeypatch):
    monkeypatch.setattr(plans, "WEEKLY", 10.0)
    week = plans.week_spend(NOW, root=tmp_path)
    assert week["left"] == plans.WEEKLY and plans.auto_ok(2.0, week) == ""
    assert "above" in plans.auto_ok(5.5, week)  # bigger plans always ask
    for i in range(5):  # five open $2 pre-approved plans hold the whole $10
        p = _plan(auto=True, prefix=f"e{i}-", now=NOW + i)
        assert p["auto"] and "pre-approved" in plans.render(p)
        plans.save(p, tmp_path)
    week = plans.week_spend(NOW + 10, root=tmp_path)
    assert week["held"] == 10.0 and "left" in plans.auto_ok(1.0, week)
    p = json.loads(next(tmp_path.glob("*.json")).read_text())
    assert plans.reserve(p, run=p["prefix"] + "x", cap=2.0, pid=4242, now=NOW + 20, root=tmp_path,
                         alive=lambda _p: False) == ""
    plans.update(p["id"], 4242, root=tmp_path, ended=NOW + 30, cost=0.5)
    plans.close(p["id"], root=tmp_path)  # finished: counts its $0.50, not its $2 ceiling
    week = plans.week_spend(NOW + 40, root=tmp_path)
    assert week["committed"] == 0.5 and week["held"] == 8.0 and week["left"] == 1.5
    assert "Week from" in plans.week_text(week)
    assert plans.week_spend(NOW + 8 * 86400, root=tmp_path)["left"] == plans.WEEKLY  # a new week starts clean


def test_bundle_marks_pre_approved_plans_and_asks_only_for_the_rest():
    s, _ = ev.parse_spec("cap: 2")
    big, _ = ev.parse_spec("cap: 4")
    assert ev.plan_cmd(1, "t", s, auto=True)[-1] == "--auto" and "--auto" not in ev.plan_cmd(1, "t", s)
    body = ev.batch_body([{"issue": 1, "title": "a", "text": "plan a", "spec": s, "auto": True},
                          {"issue": 2, "title": "b", "text": "plan b", "spec": big, "auto": False}], [], [])
    assert "Needs your 👍" in body and "Pre-approved" in body and "up to $4.00" in body
    only_auto = ev.batch_body([{"issue": 1, "title": "a", "text": "plan a", "spec": s, "auto": True}], [], [])
    assert "React 👍" not in only_auto


def test_tick_runs_pre_approved_now_and_the_rest_after_the_thumbs_up(tmp_path, monkeypatch):
    s, _ = ev.parse_spec("cap: 2")
    monkeypatch.setattr(ev, "STATE", tmp_path)
    monkeypatch.setattr(ev, "RESULTS", tmp_path)
    ran, reacts = [], []
    monkeypatch.setattr(ev, "vast", lambda args, **_k: (ran.append(args[:3]) or (0, "ok")))
    monkeypatch.setattr(ev.plans, "close", lambda pid: None)

    def gh(*args, stdin=None):
        if args[:2] == ("issue", "view"):
            return '{"state": "OPEN"}'
        if args[0] == "api":
            return json.dumps(reacts)
        return ""
    monkeypatch.setattr(ev, "gh", gh)
    items = [{"issue": 1, "title": "a", "plan": "pa", "spec": s, "hash": "h1", "auto": True},
             {"issue": 2, "title": "b", "plan": "pb", "spec": s, "hash": "h2", "auto": False}]
    ev.save_state({"evals": {}, "batches": [{"issue": 9, "posted": 1_800_000_000.0, "status": "posted", "items": items}]})
    ev.cmd_tick(None)
    assert [r for r in ran if r[0] == "run"] == [["run", "--approve", "pa"]]
    assert ev.load_state()["batches"][0]["status"] == "posted"
    reacts.append({"user": {"login": ev.OWNER}, "content": "+1", "created_at": "2027-01-15T09:00:00Z"})
    ev.cmd_tick(None)
    assert [r for r in ran if r[0] == "run"][-1] == ["run", "--approve", "pb"]
    st = ev.load_state()
    assert st["batches"][0]["status"] == "done" and set(st["evals"]) == {"1", "2"}


def test_watch_flags_topups_outside_spend_and_foreign_boxes():
    week = {"week_start": NOW, "committed": 2.0}
    s = [{"t": NOW + h * 3600, "credit": c} for h, c in enumerate([6.0, 5.0, 15.0, 14.0, 5.0, 15.0])]
    keys = dict(plans.watch_flags(s, week, []))
    assert any(k.startswith("topups-2") for k in keys)  # two $10 top-ups
    assert any(k.startswith("outside-") for k in keys)  # $11 fell, runs explain $2
    one = [{"t": NOW, "credit": 6.0}, {"t": NOW + 3600, "credit": 5.0}, {"t": NOW + 7200, "credit": 15.0}]
    assert [k for k, _ in plans.watch_flags(one, week, [])] == ["topups-1"]  # credit is the ceiling: flag each one
    old = [{"t": NOW - 99999, "credit": 50.0}] + one  # last week's samples don't count
    assert [k for k, _ in plans.watch_flags(old, week, [])] == ["topups-1"]
    assert plans.watch_flags(one[:2], week, []) == []
    assert "isn't a mentat-bench box" in plans.watch_flags(one, week, [{"id": 7, "label": "x", "gpu_name": "H100"}])[-1][1]


def test_the_ledger_starts_dec_18_evening_and_its_first_period_ends_dec_28():
    assert plans.week_start(plans.LEDGER_START + 86400) == plans.LEDGER_START  # Dec 19: earlier spend not counted
    dec28 = 1_798_434_000.0  # Mon Dec 28 00:00 EST
    assert plans.week_start(dec28 - 60) == plans.LEDGER_START and plans.week_start(dec28 + 60) == dec28
