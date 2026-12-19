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
                         [{"issue": 6}], ["#7: blocked: x"], 10)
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
