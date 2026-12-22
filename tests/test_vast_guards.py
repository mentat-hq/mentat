"""Money guards for rented GPUs (bench/remote/guards.py): plans that can finish, early abort of slow boxes,
host ranking by whole-run cost, and the after-run report. The Dec 18 waste was all three."""

import importlib.util
import json
import sys
from pathlib import Path

REMOTE = Path(__file__).resolve().parent.parent / "bench" / "remote"


def _load(name):
    sys.path.insert(0, str(REMOTE))
    spec = importlib.util.spec_from_file_location(name, REMOTE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


guards = _load("guards")
vast = _load("vast")
plans = vast.plans


def _result(root, run, tier="high", setup_s=600, rented_s=3000, tasks=4, cost=0.4, plan="p1", **extra):
    d = root / f"{run}-vast-{tier}"
    d.mkdir(parents=True)
    (d / "vast.json").write_text(json.dumps({"run": run, "tier": tier, "instance": 1, "plan": plan, "setup_s": setup_s,
                                             "rented_s": rented_s, "cost": cost, "offer": {"_price": 0.5,
                                                                                         "gpu_name": "RTX 4090"},
                                             **extra}))
    if tasks:
        (d / "summary.json").write_text(json.dumps({"results": [{"id": f"t{i}", "wall_s": 500} for i in range(tasks)]}))
    return d


def test_measured_cost_comes_from_past_runs_not_price_times_hours(tmp_path):
    _result(tmp_path, "a", setup_s=600, rented_s=3000, tasks=4)  # 2400 s for 4 tasks
    _result(tmp_path, "b", setup_s=1500, rented_s=1500, tasks=0)  # a slow box that never ran a task
    (tmp_path / "x-vast-high").mkdir()
    (tmp_path / "x-vast-high" / "vast.json").write_text(json.dumps({"run": "x", "tier": "high"}))  # never rented
    rows = guards.history(tmp_path)
    assert len(rows) == 2
    m = guards.measured(rows, "high")
    assert m["source"] == "measured" and m["task_s"] == 600
    assert m["setup_s"] == 1500  # plans for the slow box, not the lucky one
    assert guards.measured(rows, "low")["source"] == "prior"


def test_plan_refuses_a_cap_that_cannot_finish_the_tasks():
    m = {"setup_s": 900, "task_s": 600, "runs": 3, "source": "measured"}
    bad, info = guards.check_cap(price=0.5, dl_cost=0.02, cap=0.5, hours=3, tasks=10, m=m, partial_ok=False)
    assert bad and "cap $0.50" in bad[0] and "--partial-ok" in bad[-1]
    assert info["need_cap"] > 0.5 and info["fit"] < 10
    ok, info = guards.check_cap(price=0.5, dl_cost=0.02, cap=info["need_cap"], hours=info["need_hours"], tasks=10,
                                m=m, partial_ok=False)
    assert ok == [] and info["fit"] >= 10
    flagged, info = guards.check_cap(price=0.5, dl_cost=0.02, cap=0.5, hours=3, tasks=10, m=m, partial_ok=True)
    assert flagged == [] and info["fit"] < 10


def test_plan_text_shows_measured_cost_and_flags_a_partial_cap():
    m = {"setup_s": 900, "task_s": 600, "runs": 3, "source": "measured"}
    _, fit = guards.check_cap(price=0.5, dl_cost=0.02, cap=0.5, hours=3, tasks=10, m=m, partial_ok=True)
    p, _ = plans.make_plan(why="w", what="x", tier="high", prefix="s-", cap=0.5, hours=3, boxes=1, ceiling=None,
                             model="gemma4:12b", interruptible=False, commit="a" * 40, credit=50, reserve=1,
                             price=0.5, dl_cost=0.02, now=1.8e9, tasks=10, fit=fit)
    text = plans.render(p)
    assert "measured from 3 past run(s)" in text and "NOT all" in text
    assert p["likely"] <= 0.5
    old, _ = plans.make_plan(why="w", what="x", tier="high", prefix="s-", cap=0.5, hours=3, boxes=1, ceiling=None,
                             model="gemma4:12b", interruptible=False, commit="a" * 40, credit=50, reserve=1,
                             price=0.5, dl_cost=0.02, now=1.8e9)
    assert "tasks" not in old and plans.plan_id(old) == old["id"]  # plans made before --tasks keep their ids
    assert p["id"] != old["id"]


def test_slow_download_host_ranks_below_a_slightly_cheaper_slow_one():
    fast = {"_price": 0.40, "inet_down": 2000, "reliability2": 0.995}
    slow = {"_price": 0.37, "inet_down": 210, "reliability2": 0.995}
    assert guards.expected_cost(fast, 1.0) < guards.expected_cost(slow, 1.0)
    flaky = {"_price": 0.40, "inet_down": 2000, "reliability2": 0.9}
    assert guards.expected_cost(fast, 1.0) < guards.expected_cost(flaky, 1.0)


def test_offers_are_sorted_by_whole_run_cost(monkeypatch):
    rows = [{"id": 1, "gpu_name": "RTX 4090", "dph_total": 0.37, "inet_down": 210, "reliability2": 0.995},
            {"id": 2, "gpu_name": "RTX 4090", "dph_total": 0.40, "inet_down": 3000, "reliability2": 0.995}]
    monkeypatch.setattr(vast, "vast", lambda *a, **k: [dict(r) for r in rows])
    assert [o["id"] for o in vast.offers("high", False, 1.0)] == [2, 1]


def _probe(phase, gb, rc=None):
    return {"phase": phase, "bytes": int(gb * 1e9), "rc": rc}


def test_probe_output_parses():
    st = guards.parse_probe("rc=\n\nPHASE pull\nbytes=123456\n")
    assert st == {"rc": None, "phase": "pull", "bytes": 123456}
    assert guards.parse_probe("rc=0\n\nPHASE ready\nbytes=8000000000\n")["rc"] == 0


def test_early_abort_drops_a_crawling_download_but_not_a_fast_one():
    slow = [(t, _probe("pull", t * 0.005)) for t in range(0, 121, 15)]  # 5 MB/s
    assert "MB/s" in guards.early_abort(slow, 120, 0)
    fast = [(t, _probe("pull", t * 0.08)) for t in range(0, 121, 15)]  # 80 MB/s
    assert guards.early_abort(fast, 120, 0) == ""
    young = [(t, _probe("pull", 0)) for t in range(0, 61, 15)]  # too soon to judge
    assert guards.early_abort(young, 60, 0) == ""
    installing = [(t, _probe("install", 0)) for t in range(0, 300, 15)]  # no pull yet: only the clock applies
    assert guards.early_abort(installing, 300, 0) == ""
    assert guards.pull_rate(fast) == 80.0


def test_early_abort_drops_a_box_not_ready_in_time():
    samples = [(700, _probe("mentat", 8.1))]
    assert guards.early_abort(samples, 700, 0) == ""
    assert "not ready" in guards.early_abort(samples, guards.READY_WITHIN + 1, 0)


def test_report_counts_spend_tasks_and_waste(tmp_path):
    _result(tmp_path, "s-a", setup_s=600, rented_s=2600, tasks=4, cost=0.40)  # 600 + 4x500 = all used
    _result(tmp_path, "s-b", setup_s=1500, rented_s=1500, tasks=0, cost=0.20, aborted="model download at 3 MB/s")
    _result(tmp_path, "other", plan="p2")
    rows = [r for r in guards.history(tmp_path) if r["plan"] == "p1"]
    text, facts = guards.report({"id": "p1", "prefix": "s-", "likely": 0.5, "tasks": 4}, rows)
    assert facts["spent"] == 0.6 and facts["tasks_done"] == 4 and facts["wasted"] == 0.2 and facts["aborted"] == 1
    assert "spent $0.60 of ~$0.50 estimated (+20%)" in text
    assert "Bought nothing: $0.20" in text and "dropped" in text


def test_wasted_counts_the_cut_off_tail():
    row = {"cost": 1.0, "rented_s": 4000, "setup_s": 600, "task_wall_s": 1400, "tasks_done": 2}
    assert guards.wasted(row) == 0.5
    assert guards.wasted({"cost": 0.3, "rented_s": 900, "tasks_done": 0}) == 0.3


def _fake_box(monkeypatch, mbs, rc_at=None, watchdog_log="12:00:00 watchdog: id=42 key=yes deadline=9 stale=1800\n"):
    """A box whose model pull runs at `mbs` MB/s; setup ends with rc 0 at `rc_at` seconds."""
    clock = {"t": 1000.0}
    monkeypatch.setattr(vast.time, "sleep", lambda s: clock.__setitem__("t", clock["t"] + s))
    monkeypatch.setattr(vast.time, "time", lambda: clock["t"])
    sent = []

    def ssh(target, cmd, timeout=600, quiet=False):
        sent.append(cmd)
        if "MENTAT_SETUP_EOF" in cmd:
            return 0, "launched\n"
        if cmd == "cat /root/watchdog.log":
            return 0, watchdog_log
        if cmd == guards.PROBE:
            el = clock["t"] - 1000.0
            done = rc_at is not None and el >= rc_at
            return 0, f"rc={'0' if done else ''}\n\nPHASE {'ready' if done else 'pull'}\nbytes={int(el * mbs * 1e6)}\n"
        return 0, "setup log\n"

    monkeypatch.setattr(vast, "ssh", ssh)
    return sent


def _args():
    import argparse
    return argparse.Namespace(model="gemma4:12b", ready_within=720, min_mbs=20.0)


def test_setup_on_a_crawling_host_is_abandoned_within_two_minutes(monkeypatch, tmp_path):
    _fake_box(monkeypatch, mbs=4)
    meta = {}
    try:
        vast.setup(("root@h", 22), _args(), "a" * 40, 1000.0, meta, lambda where: None, tmp_path)
    except vast.Stop as e:
        assert "early abort" in str(e) and "MB/s" in str(e)
    else:
        raise AssertionError("a 4 MB/s pull must be abandoned")
    assert meta["aborted"] and meta["pull_mbs"] == 4.0
    assert vast.time.time() - 1000.0 <= 120


def test_setup_on_a_fast_host_finishes(monkeypatch, tmp_path):
    sent = _fake_box(monkeypatch, mbs=90, rc_at=240)
    meta = {}
    out = vast.setup(("root@h", 22), _args(), "a" * 40, 1000.0, meta, lambda where: None, tmp_path)
    assert out == "setup log\n" and (tmp_path / "setup.log").exists() and "aborted" not in meta
    assert "ollama show" in sent[0] and "PHASE pull" in sent[0]  # a prebuilt image skips the pull


def test_setup_starts_the_on_box_watchdog_first(monkeypatch, tmp_path):
    sent = _fake_box(monkeypatch, mbs=90, rc_at=240)
    meta = {}
    vast.setup(("root@h", 22), _args(), "a" * 40, 1000.0, meta, lambda where: None, tmp_path)
    assert sent[0].index("watchdog.sh") < sent[0].index("setup.sh")  # it guards the setup too
    assert "CONTAINER_API_KEY" in sent[0] and "key=yes" in meta["watchdog"]


def test_a_box_without_an_instance_key_is_given_up(monkeypatch, tmp_path):
    _fake_box(monkeypatch, mbs=90, rc_at=240, watchdog_log="12:00:00 watchdog: id= key=no deadline=9 stale=1800\n")
    try:
        vast.setup(("root@h", 22), _args(), "a" * 40, 1000.0, {}, lambda where: None, tmp_path)
    except vast.Stop as e:
        assert "watchdog" in str(e)
    else:
        raise AssertionError("a box that can't destroy itself must not run unwatched")


def test_sources_choice_reaches_the_setup(monkeypatch, tmp_path):
    for pick, line in (("", ""), ("ollama", "export MENTAT_MODEL_SOURCES=ollama")):
        sent = _fake_box(monkeypatch, mbs=90, rc_at=240)
        a = _args()
        a.sources = pick
        vast.setup(("root@h", 22), a, "a" * 40, 1000.0, {}, lambda where: None, tmp_path)
        assert f"echo PHASE pull\n{line}\n" in sent[0]


def test_extra_models_and_ollama_env_reach_the_setup(monkeypatch, tmp_path):
    sent = _fake_box(monkeypatch, mbs=90, rc_at=240)
    a = _args()
    a.pull, a.ollama_env = "qwen3.5:4b,nemotron-3-nano:4b", "OLLAMA_MAX_LOADED_MODELS=1"
    vast.setup(("root@h", 22), a, "a" * 40, 1000.0, {}, lambda where: None, tmp_path)
    assert " qwen3.5:4b nemotron-3-nano:4b; do" in sent[0] and "OLLAMA_MAX_LOADED_MODELS=1" in sent[0]
    assert "python -m mentat.sources install $m" in sent[0]  # the same install path as users (#408)


def test_a_box_that_never_came_up_gets_one_more_try_elsewhere(monkeypatch):
    import argparse
    calls = []

    def fake_run(a):
        calls.append(set(getattr(a, "_avoid", None) or ()))
        if len(calls) == 1:
            a._start_failed = 777
            return 1
        return 0

    monkeypatch.setattr(vast, "run", fake_run)
    monkeypatch.setattr(vast, "log", lambda m: None)
    assert vast.run_with_retry(argparse.Namespace()) == 0 and calls == [set(), {777}]


def test_rate_limits_are_waited_out(monkeypatch):
    import subprocess
    replies = iter(["429 Too Many Requests", "[]"])
    monkeypatch.setattr(vast.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, next(replies), ""))
    monkeypatch.setattr(vast.time, "sleep", lambda s: None)
    assert vast.vast("show", "instances") == []


def test_an_import_that_frees_the_download_cache_is_not_a_slow_host():
    # A Docker Hub layer is downloaded into ~/.cache/mentat, then imported into Ollama and deleted: du drops.
    pull = lambda b: {"phase": "pull", "bytes": b}
    samples = [(0, pull(0)), (30, pull(4e9)), (60, pull(9e9)), (90, pull(5e9)), (120, pull(5e9))]
    assert guards.early_abort(samples, 120, 0) == ""
    slow = [(t, pull(t * 1e6)) for t in (0, 30, 60, 90, 120)]  # 1 MB/s, no drop
    assert "MB/s" in guards.early_abort(slow, 120, 0)


def test_row_and_report_count_tasks_inside_cell_subfolders(tmp_path):
    d = _result(tmp_path, "hb5-s1", tier="5090", setup_s=900, rented_s=9900, tasks=0, cost=1.20, plan="p538")
    for cell, ids in (("baseline", ["pr342", "pr201", "pr204"]), ("full", ["pr342", "pr206"])):
        (d / cell).mkdir()
        (d / cell / "summary.json").write_text(json.dumps({
            "results": [{"id": tid, "wall_s": 600} for tid in ids]
        }))
    rows = guards.history(tmp_path)
    assert len(rows) == 1
    assert rows[0]["tasks_done"] == 5 and rows[0]["task_wall_s"] == 3000 and rows[0]["suite"] == "heldout"
    text, facts = guards.report({"id": "p538", "prefix": "hb5-", "likely": 1.2, "tasks": 5}, rows)
    assert facts["tasks_done"] == 5 and facts["wasted"] < 1.2
    assert "Tasks finished: 5 of 5" in text


def test_measured_separates_heldout_and_repo_suites(tmp_path):
    _result(tmp_path, "repo1", tier="5090", setup_s=600, rented_s=1200, tasks=10)  # 60s/task fast repo run
    rows = guards.history(tmp_path)
    # Without heldout history, heldout uses its own prior rather than pooling fast 60s repo tasks.
    m_prior = guards.measured(rows, "5090", suite="heldout")
    assert m_prior["source"] == "prior" and m_prior["task_s"] == 480 and m_prior["setup_s"] == 600
    assert guards.measured(rows, "5090", suite="repo")["task_s"] == 60

    # Once a heldout run exists (in a cell folder), heldout calibration measures only heldout runs.
    d = _result(tmp_path, "hb1", tier="5090", setup_s=800, rented_s=5800, tasks=0)
    (d / "baseline").mkdir()
    (d / "baseline" / "summary.json").write_text(json.dumps({
        "results": [{"id": f"pr{200 + i}", "wall_s": 500} for i in range(10)]
    }))
    rows = guards.history(tmp_path)
    m_ho = guards.measured(rows, "5090", suite="heldout")
    assert m_ho["source"] == "measured" and m_ho["task_s"] == 500
    assert guards.measured(rows, "5090", suite="repo")["task_s"] == 60
