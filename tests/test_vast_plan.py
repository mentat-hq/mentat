"""Rented-GPU spend plans: nothing rents without an approved plan, runs stay inside it (bench/remote)."""

import argparse
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REMOTE = Path(__file__).resolve().parent.parent / "bench" / "remote"


def _load(name):
    sys.path.insert(0, str(REMOTE))
    spec = importlib.util.spec_from_file_location(name, REMOTE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


vast = _load("vast")
plans = vast.plans  # the same module object vast.py uses, so monkeypatching reaches it
NOW = 1_800_000_000.0


def _plan(**kw):
    args = dict(why="screen switches, own GPU busy", what="run.py --only a,b", tier="high", prefix="screen-", cap=1.0,
                hours=2.0, boxes=2, ceiling=None, model="gemma4:12b", interruptible=False, commit="b659c1a" * 6,
                credit=6.0, reserve=1.0, price=0.4, dl_cost=0.03, now=NOW)
    args.update(kw)
    return plans.make_plan(**args)


def _run_args(**kw):
    a = dict(tier="high", run="screen-x", cap=1.0, hours=2.0, model="gemma4:12b", interruptible=False, now=NOW + 60)
    a.update(kw)
    return a


def test_plan_shows_everything_the_person_needs():
    p, why = _plan()
    assert why == "" and p["ceiling"] == 2.0
    text = plans.render(p)
    for part in (p["id"], "Why: screen switches", "What runs: run.py", "tier high", "up to 2 box",
                 "cap $1.00", "2.0 h", "ceiling: $2.00", "Likely cost: ~$", "Credit now: $6.00", "Results by:",
                 "expires"):
        assert part in text


def test_plan_refuses_what_would_eat_the_reserve_or_has_no_reason():
    assert _plan(boxes=6)[0] is None  # $6 ceiling of $6 credit, $1 reserve
    assert "reserve" in _plan(boxes=6)[1]
    assert _plan(why=" ")[0] is None
    assert _plan(ceiling=0.5)[0] is None


def test_plan_id_binds_what_the_person_saw(tmp_path):
    p, _ = _plan()
    assert _plan()[0]["id"] == p["id"]
    assert _plan(cap=1.5)[0]["id"] != p["id"]
    assert _plan(what="something else")[0]["id"] != p["id"]
    plans.save(p, tmp_path)
    assert plans.load(p["id"], tmp_path)[0] == p
    edited = dict(p, ceiling=50)
    (tmp_path / f"{p['id']}.json").write_text(json.dumps(edited))
    got, why = plans.load(p["id"], tmp_path)
    assert got is None and "edited" in why
    assert plans.load("nope", tmp_path)[0] is None


def test_run_must_fit_the_plan():
    p, _ = _plan()
    assert plans.check_run(p, **_run_args()) == []
    assert plans.check_run(p, **_run_args(cap=0.5, hours=1)) == []  # smaller is fine
    for bad in (dict(tier="low"), dict(run="other"), dict(cap=1.5), dict(hours=3), dict(model="qwen3:4b"),
                dict(interruptible=True), dict(now=NOW + 25 * 3600)):
        assert plans.check_run(p, **_run_args(**bad)), bad


def test_relaunches_fit_until_the_ceiling(tmp_path):
    p, _ = _plan(boxes=2, ceiling=2.4)
    alive = {1, 2}
    is_alive = lambda pid: pid in alive  # noqa: E731
    r = lambda pid, cap=1.0: plans.reserve(p, run="screen-a", cap=cap, pid=pid, now=NOW,  # noqa: E731
                                           root=tmp_path, alive=is_alive)
    assert r(1) == "" and r(2) == ""
    assert "2 of 2" in r(3)  # concurrency
    # box 1 crashed at launch, recorded a small cost: a relaunch fits (person's OK, Dec 18)
    plans.update(p["id"], 1, root=tmp_path, ended=NOW, cost=0.05)
    alive.discard(1)
    alive.add(3)
    assert r(3, cap=0.4) == ""  # 0.05 + 1.0 (running) + 0.4 = 1.45
    alive.discard(3)  # killed -9, no cost recorded: counts its full cap
    alive.add(4)
    assert "ceiling" in r(4, cap=1.0)  # 0.05 + 1.0 + 0.4 + 1.0 > 2.4
    assert r(4, cap=0.5) == ""  # 0.05 + 1.0 + 0.4 + 0.5 = 1.95
    state = json.loads((tmp_path / f"{p['id']}.state.json").read_text())
    assert state["launches"][0]["cost"] == 0.05


def test_a_decision_test_for_another_model_never_rents(tmp_path, monkeypatch):
    (tmp_path / "plan.py").write_text("MODEL = 'qwen3.8:27b-q3'\n")
    monkeypatch.setattr(vast, "gate", lambda a: ({"id": "x"}, ""))
    monkeypatch.setattr(vast, "credit", lambda: pytest.fail("must refuse before touching Vast"))
    assert vast.run(argparse.Namespace(ladder=str(tmp_path / "plan.py"), model="gemma4:12b", hours=5.0)) == 2
    (tmp_path / "plan.py").write_text("MODEL = 'gemma4:12b'\nHOURS = 4\n")  # would be cut off before its verdict
    assert vast.run(argparse.Namespace(ladder=str(tmp_path / "plan.py"), model="gemma4:12b", hours=4.0)) == 2


def test_the_time_limit_follows_from_what_runs(tmp_path, capsys):
    (tmp_path / "plan.py").write_text("HOURS = 3.75\n")
    def hours(**kw):
        return vast.own_hours(argparse.Namespace(**{"only": None, **kw}))
    assert hours(install_test=True) == 0.75
    assert hours(only="pr201") == 1.1 and hours(only="pr201,pr206,pr261") == 2.3
    assert hours(ladder=str(tmp_path / "plan.py")) == 5
    (tmp_path / "plan.py").write_text("HOURS = 3.75\nARMS = {'a': {}, 'b': {}}\n")
    assert hours(ladder=str(tmp_path / "plan.py")) == 5 and hours(ladder=str(tmp_path / "plan.py"), only="pr201-42") == 2.45  # one pair
    assert vast.test_hours(argparse.Namespace(ladder=str(tmp_path / "plan.py"), only=None, _go_on=True, _used=1.5)) == 2.25  # a lost box's time is gone
    (tmp_path / "plan.py").write_text("HOURS = 'nan'\n")
    assert hours(ladder=str(tmp_path / "plan.py")) > 1e6  # refused, not guessed
    assert hours(only="pr201", cells="x") is None
    assert vast.run(argparse.Namespace(hours=None, only=None)) == 2  # the full suite: whoever starts it says how long
    assert "pass --hours" in capsys.readouterr().out
    for plan in (vast.Path(vast.__file__).parents[1] / "ladder").glob("*.py"):  # the plans we have fit GitHub's 5 hours
        limit = hours(ladder=str(plan))
        assert limit <= 5 and limit * vast.WIND_DOWN >= vast.ladder_says(str(plan), "HOURS") + 0.25


def test_run_refuses_without_an_approved_plan(tmp_path, monkeypatch):
    monkeypatch.setattr(plans, "PLANS", tmp_path)
    monkeypatch.delenv("MENTAT_VAST_PLAN", raising=False)
    monkeypatch.setattr(vast, "credit", lambda: pytest.fail("must refuse before touching Vast"))
    a = argparse.Namespace(approve=None, tier="high", run="screen-x", cap=1.0, hours=2.0, model="gemma4:12b",
                           interruptible=False)
    assert vast.run(a) == 2
    a.approve = "0000000000"
    assert vast.run(a) == 2
    p, _ = _plan(now=__import__("time").time())
    plans.save(p, tmp_path)
    a.approve, a.cap = p["id"], 5.0
    assert vast.gate(a)[0] is None
    a.cap = 1.0
    assert vast.gate(a)[0]["id"] == p["id"]
    a.approve = None
    monkeypatch.setenv("MENTAT_VAST_PLAN", p["id"])
    assert vast.gate(a)[0]["id"] == p["id"]


def test_gate_refuses_a_pre_approved_plan_over_the_limit(tmp_path, monkeypatch):
    """With no weekly cap, the size limit is checked again at rent time, not only when the plan is made."""
    monkeypatch.setattr(plans, "PLANS", tmp_path)
    monkeypatch.setattr(plans, "WEEKLY", float("inf"))
    for cap, ok in ((5.0, True), (6.0, False)):
        p, _ = _plan(now=__import__("time").time(), cap=cap, boxes=1, credit=50.0, auto=True)
        plans.save(p, tmp_path)
        a = argparse.Namespace(approve=p["id"], tier="high", run="screen-x", cap=cap, hours=2.0, model="gemma4:12b",
                               interruptible=False)
        got, why = vast.gate(a)
        assert (got is not None) == ok, why


def test_cost_ignores_account_wide_credit_drop_with_other_boxes(monkeypatch):
    """PR 222 stays fixed: six parallel boxes must not each count all six."""
    monkeypatch.setattr(vast, "_hold_back", lambda *_: None)  # not this machine's real rate-limit state
    monkeypatch.setattr(vast, "credit", lambda **_: 4.0)  # $2 drop account-wide
    monkeypatch.setattr(vast, "listing", lambda since=None: [{"id": 1}, {"id": 2}])
    assert vast.spent({"dph_total": 0.4}, started=__import__("time").time() - 360, dph=0.4, credit0=6.0) < 0.1
    monkeypatch.setattr(vast, "listing", lambda since=None: [{"id": 1}])
    # the other box is gone, but Vast bills it in arrears: this run's drop still isn't its own
    assert vast.spent({"dph_total": 0.4}, started=__import__("time").time() - 360, dph=0.4, credit0=6.0) < 0.1
    # a run that never saw another box counts the drop
    monkeypatch.setattr(vast, "credit", lambda **_: 5.0)
    assert vast.spent({"dph_total": 0.4}, started=__import__("time").time() - 360, dph=0.4, credit0=7.0) == 2.0


def test_sweep_finds_only_unwatched_old_boxes(tmp_path):
    proc = tmp_path / "proc"
    (proc / "77").mkdir(parents=True)
    (proc / "77" / "cmdline").write_bytes(b"/usr/bin/python3\x00/tmp/x/vast200.py\x00reap\x00111\x00179.0\x00")
    (proc / "78").mkdir()
    (proc / "78" / "cmdline").write_bytes(b"python3\x00other.py\x00reap\x00222\x00")
    guarded = plans.reaper_iids(proc)
    assert guarded == {111}
    insts = [{"id": 111, "label": "mentat-bench-a", "start_date": NOW - 3600},  # watched
             {"id": 222, "label": "mentat-bench-b", "start_date": NOW - 3600},  # leftover
             {"id": 333, "label": "mentat-bench-c", "start_date": NOW - 60},  # just rented
             {"id": 444, "label": "someone-else", "start_date": NOW - 9999},  # not ours
             {"id": 555, "label": "mentat-bench-d"}]  # unknown age
    assert [i["id"] for i in plans.orphans(insts, guarded, "mentat-bench", NOW)] == [222]


def test_failed_rent_is_recorded_under_the_plan_at_no_cost(tmp_path, monkeypatch):
    import time
    monkeypatch.setattr(plans, "PLANS", tmp_path / "plans")
    monkeypatch.setattr(vast, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(vast, "credit", lambda: 6.0)
    monkeypatch.setattr(vast, "ensure_key", lambda: None)
    monkeypatch.setattr(vast, "engine_missing", lambda *a, **k: "")  # no real commit here
    monkeypatch.setattr(vast, "offers", lambda *a, **k: [{"id": 9, "_price": 0.4, "min_bid": 0.3, "gpu_name": "RTX 4090",
                                                          "gpu_ram": 24000, "geolocation": "X"}])
    monkeypatch.setattr(vast, "show_offers", lambda *a: None)
    monkeypatch.setattr(vast.signal, "signal", lambda *a: None)  # run() ignores SIGINT while destroying
    monkeypatch.setattr(vast, "vast", lambda *a, **k: {"success": False})  # offer vanished
    p, _ = _plan(now=time.time())
    plans.save(p)
    a = argparse.Namespace(approve=p["id"], tier="high", run="screen-x", cap=1.0, hours=2.0, model="gemma4:12b",
                           interruptible=False, commit=None, allow_cn=False, bench=[], only=None)
    assert vast.run(a) == 3
    (launch,) = json.loads((tmp_path / "plans" / f"{p['id']}.state.json").read_text())["launches"]
    assert launch["ended"] and launch["cost"] == 0.0 and launch["run"] == "screen-x"
    assert json.loads((tmp_path / "results" / "screen-x-vast-high" / "vast.json").read_text())["plan"] == p["id"]


def test_high_tier_ranks_by_cost_per_run(monkeypatch):
    """A 5090 at $0.50/h beats a 4090 at $0.40/h: 1.5x faster, so cheaper per run (Dec 18)."""
    rows = [{"id": 1, "gpu_name": "RTX 4090", "dph_total": 0.40, "geolocation": "MY"},
            {"id": 2, "gpu_name": "RTX 5090", "dph_total": 0.50, "geolocation": "KR"},
            {"id": 3, "gpu_name": "RTX 5090", "dph_total": 0.70, "geolocation": "US"}]
    monkeypatch.setattr(vast, "vast", lambda *a, **k: [dict(r) for r in rows])
    got = [o["id"] for o in vast.offers("high", False, 3.0)]
    assert got == [2, 1, 3]
    assert "RTX_5090" in vast.TIERS["high"]


def test_run_winds_down_and_pulls_before_the_reaper_cap():
    vast = _load("vast")
    lim = vast.limits(cap=1.0, started=0.0, deadline=3 * 3600.0)
    assert lim["soft_cost"] < lim["hard_cost"] < 1.0  # the reaper destroys at 1.0, after the final pull
    assert lim["soft_time"] < lim["hard_time"] < 3 * 3600.0
    assert 3 * 3600.0 - lim["hard_time"] == vast.HARD_SECS
    short = vast.limits(cap=1.0, started=0.0, deadline=600.0)  # a short run keeps most of its time
    assert short["hard_time"] >= 600.0 * vast.HARD


def test_the_github_launcher_owns_only_its_boxes_and_never_touches_the_account(monkeypatch, tmp_path):
    monkeypatch.setenv("MENTAT_LAUNCHER", "gh-51")
    monkeypatch.setenv("MENTAT_VAST_CREDIT", "2")
    gh = _load("vast")
    monkeypatch.setattr(gh, "KEY", tmp_path / ".ssh" / "k")
    asked, said = [], ["{'success': True}", ""]
    rows = [{"id": 1, "label": "mentat-bench-x"}, {"id": 2, "label": "mentat-gh-51-y"}, {"id": 3, "label": None},
            {"id": 4, "label": "mentat-gh-512-y"}, {"id": 5, "label": "mentat-gh-50-y"}]
    monkeypatch.setattr(gh, "vast", lambda *a, **_: asked.append(a) or (rows if a[0] == "show" else said.pop(0)))
    assert [i["id"] for i in gh.instances()] == [2]
    assert not vast.LABEL.startswith(gh.LABEL) and not gh.LABEL.startswith(vast.LABEL)
    gone = []
    monkeypatch.setattr(gh, "destroy", lambda iid: gone.append(iid) or True)
    monkeypatch.setattr(gh.sys, "argv", ["vast.py", "kill"])
    assert gh.main() == 0 and gone == [2]  # not a PC's, nor another run's
    asked.clear()
    gh.KEY.parent.mkdir()
    gh.KEY.write_text("x")
    gh.KEY.with_suffix(".pub").write_text("ssh-ed25519 AAA mentat-bench\n")
    gh.ensure_key()
    assert gh.credit() == 2.0
    assert gh.attach_key(2)
    assert not gh.attach_key(2)  # no answer is not a yes
    assert asked[0] == ("attach", "ssh", "2", "ssh-ed25519 AAA mentat-bench")


def test_only_the_boxes_of_ended_github_runs_are_swept(monkeypatch):
    rows = [{"id": n, "label": x} for n, x in enumerate(["mentat-gh-50-x", "mentat-gh-51-x", "mentat-gh-52-x", "mentat-bench-50-x", "mentat-github-50-x", None], 1)]
    said = {"50": (0, "completed\n"), "51": (0, "in_progress\n"), "52": (1, "completed\n")}
    gone = []
    monkeypatch.setattr(vast, "instances", lambda mine_only=True: rows)
    monkeypatch.setattr(vast, "destroy", lambda iid: gone.append(iid) or True)
    monkeypatch.setattr(vast.subprocess, "run", lambda cmd, **_: subprocess.CompletedProcess(cmd, *said[cmd[2].split("/")[-1]]))
    monkeypatch.setattr(vast.sys, "argv", ["vast.py", "sweep", "--github", "--dry-run"])
    assert vast.main() == 0 and gone == []
    monkeypatch.setattr(vast.sys, "argv", ["vast.py", "sweep", "--github"])
    assert vast.main() == 0 and gone == [1]
    monkeypatch.setattr(vast, "destroy", lambda _iid: False)
    assert vast.main() == 1  # a card that stays is not hidden: the run stops before it rents


def test_a_decision_plan_is_read_and_never_run(tmp_path):
    plan = tmp_path / "plan.py"
    plan.write_text(f'MODEL = "qwen3.8:27b-q3"\nopen({str(tmp_path / "ran")!r}, "w")\n')
    assert vast.ladder_says(str(plan), "MODEL") == "qwen3.8:27b-q3" and not (tmp_path / "ran").exists()
    plan.write_text("MODEL = pick()\n")
    assert vast.ladder_says(str(plan), "MODEL") is None


def test_evals_offers_every_tier():
    """A tier that only one of the two knows is refused after a minute of checks, or can't be picked."""
    line = next(x for x in (REMOTE.parents[1] / ".github/workflows/evals.yml").read_text().splitlines() if x.strip().startswith("tier:"))
    assert set(line.split("options: [")[1].split("]")[0].replace('"', "").split(", ")) == set(vast.TIERS)


def test_a_tier_can_ask_for_more_than_every_tier_does(monkeypatch):
    asked = []
    monkeypatch.setattr(vast, "vast", lambda *a, **k: asked.append(a[2]) or [])
    vast.offers("cores", False, 1.0)
    assert asked[0].index("inet_down>=200") < asked[0].index("inet_down>=500")  # vastai keeps the last one


def test_no_tier_asks_for_less_than_every_tier_must():
    floor = {x for x in vast.COMMON.split() if "inet_down" not in x}
    for name, tier in vast.TIERS.items():
        assert not {x.split("=")[0].rstrip("<>") for x in floor} & {x.split("=")[0].rstrip("<>") for x in tier.split()}, name
        assert all(int(x.split(">=")[1]) >= 200 for x in tier.split() if x.startswith("inet_down>=")), name
