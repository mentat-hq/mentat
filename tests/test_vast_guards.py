"""Money guards for rented GPUs (bench/remote/guards.py): plans that can finish, early abort of slow boxes,
host ranking by whole-run cost, and the after-run report. The Dec 18 waste was all three."""

import argparse
import fcntl
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

REMOTE = Path(__file__).resolve().parent.parent / "bench" / "remote"


def _load(name):
    sys.path.insert(0, str(REMOTE))
    spec = importlib.util.spec_from_file_location(name, REMOTE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


guards = _load("guards")
vast = _load("vast")


@pytest.fixture(autouse=True)
def _no_manifests(monkeypatch):
    """Model sizes come from Docker Hub manifests: here every model is 8 GB, unless a test says otherwise."""
    from mentat import engine
    monkeypatch.setattr(engine, "_wanted", lambda model: {"m.gguf": ("repo", {"size": 8 * 10**9})})
    vast.model_gb.cache_clear()
    yield
    vast.model_gb.cache_clear()
plans = vast.plans


@pytest.fixture(autouse=True)
def _cache_in_tmp(monkeypatch, tmp_path):
    monkeypatch.setattr(vast, "CACHE", tmp_path / "shared" / "instances.json")  # never the real ~/.cache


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
    slow = {"_price": 0.39, "inet_down": 210, "reliability2": 0.995}
    assert guards.expected_cost(fast, 1.0) < guards.expected_cost(slow, 1.0)
    flaky = {"_price": 0.40, "inet_down": 2000, "reliability2": 0.9}
    assert guards.expected_cost(fast, 1.0) < guards.expected_cost(flaky, 1.0)


def test_offers_are_sorted_by_whole_run_cost(monkeypatch):
    rows = [{"id": 1, "gpu_name": "RTX 4090", "dph_total": 0.39, "inet_down": 210, "reliability2": 0.995},
            {"id": 2, "gpu_name": "RTX 4090", "dph_total": 0.40, "inet_down": 3000, "reliability2": 0.995}]
    monkeypatch.setattr(vast, "vast", lambda *a, **k: [dict(r) for r in rows])
    assert [o["id"] for o in vast.offers("high", False, 1.0)] == [2, 1]


def _sizes(monkeypatch, sizes):
    """Manifests without a network: model name to GB; a name that is not in `sizes` can't be read."""
    from mentat import engine
    asked, logs = [], []

    def wanted(model):
        asked.append(model)
        return {"m.gguf": ("repo", {"size": int(sizes[model] * 1e9)})}

    monkeypatch.setattr(engine, "_wanted", wanted)
    monkeypatch.setattr(vast, "log", logs.append)
    vast.model_gb.cache_clear()
    return asked, logs


def test_the_download_is_what_the_run_fetches(monkeypatch, tmp_path):
    asked, _ = _sizes(monkeypatch, {"q": 14.07, "g": 8})
    assert vast.download_gb(argparse.Namespace(model="q")) == pytest.approx(15.07)
    assert vast.download_gb(argparse.Namespace(model="q", pull="g,q")) == pytest.approx(23.07)
    assert asked == ["q", "g"]  # each read once, a repeated model counted once
    plan = tmp_path / "plan.py"
    plan.write_text("DOWNLOAD_GB = 37.3\n")
    a = argparse.Namespace(model="q", ladder=str(plan), ready_within=None)
    assert vast.download_gb(a) == pytest.approx(52.37)
    assert vast.ready_within(a) == pytest.approx(720, abs=2)  # the plan's own files come after the setup
    a.pull = "g"
    assert vast.ready_within(a) == pytest.approx(720 + 8.07 * 1000 / 44)
    a.ready_within = 600
    assert vast.ready_within(a) == 600
    plan.write_text('DOWNLOAD_GB = "big"\n')
    assert vast.download_gb(a) == pytest.approx(23.07)


def test_an_unreadable_manifest_counts_the_fallback(monkeypatch):
    _, logs = _sizes(monkeypatch, {})
    for _ in range(2):
        assert vast.download_gb(argparse.Namespace(model="nope")) == vast.FALLBACK_GB + vast.PACKAGES_GB
    assert len(logs) == 1 and "nope" in logs[0]


def test_a_big_download_counts_the_fee_per_gb_and_the_real_speed():
    cheap = {"_price": 0.30, "inet_down": 2000, "inet_down_cost": 0.0195}
    dear = {"_price": 0.40, "inet_down": 2000, "inet_down_cost": 0.0026}
    assert guards.expected_cost(dear, 1.0, gb=52) < guards.expected_cost(cheap, 1.0, gb=52)
    at = {mb: guards.expected_cost({"_price": 0.4, "inet_down": mb}, 1.0, gb=52) for mb in (200, 700, 2000, 5000)}
    assert at[200] > at[2000] and at[700] == at[2000] == at[5000]


@pytest.mark.parametrize("model, extra, disk, need", [("q", 0, 40, 29), ("none", 37.3, 59, 52), ("q", 37.3, 73, 66)])
def test_the_disk_follows_the_download(monkeypatch, tmp_path, model, extra, disk, need):
    _sizes(monkeypatch, {"q": 14.07, "gemma4:12b": 14.07})
    plan = tmp_path / "plan.py"
    plan.write_text(f"MODEL = 'gemma4:12b'\nHOURS = 1\nDOWNLOAD_GB = {extra}\n")
    a = argparse.Namespace(model=model, ladder=str(plan))
    assert vast.disk_gb(a) == disk
    for install in (False, True):
        a.install_test = install
        assert f'-ge {need} ] || bad' in vast.setup_script(a, "c" * 40)
    if model == "q":  # the real run() asks the search and the rent for the same disk
        asked = []
        _boot(monkeypatch, tmp_path, lambda iid: None, ladder=str(plan),
              create=lambda *args, **k: asked.append(args) or {"success": False})
        assert asked[0][asked[0].index("--disk") + 1] == str(disk)


def test_offers_ask_for_the_disk(monkeypatch):
    asked = []
    monkeypatch.setattr(vast, "vast", lambda *a, **k: asked.append(a) or [])
    vast.offers("high", False, 1.0)
    vast.offers("high", False, 1.0, disk=73)
    assert [a[2].split("disk_space>=")[1] for a in asked] == [str(vast.MIN_DISK_GB), "73"]


@pytest.mark.parametrize("df, free", [("echo H; echo /dev/x 9 9 90000000 9% /", None),
                                      ("echo H; echo /dev/x 9 9 26400000 9% /", 27),
                                      (":", None), ("echo 'df: 12 garbage'", None), ("echo H; echo a b c d e f", None),
                                      ("return 1", None)])
def test_a_box_with_too_little_disk_goes_back_before_any_download(monkeypatch, df, free):
    _sizes(monkeypatch, {"gemma4:12b": 37.3})
    for install in (False, True):
        s = vast.setup_script(argparse.Namespace(model="gemma4:12b", install_test=install), "c" * 40)
        check = s[s.index("echo PHASE check"):s.index("touch ~/.no_auto_tmux")]
        fakes = "set -eu; nvidia-smi() { :; }; getent() { :; }; sleep() { :; }; timeout() { shift; \"$@\"; }\n"
        r = subprocess.run(["bash", "-c", fakes + f"df() {{ {df}; }}\n" + check], capture_output=True, text=True, check=False)
        assert r.returncode == (76 if free else 0), r.stderr
        assert (f"CHECK FAILED: only {free} GB of disk are free, this run needs 52" in r.stdout) == bool(free)


@pytest.mark.parametrize("pull, starts", [("", False), ("qwen3.5:4b", True)])
def test_a_box_for_no_model_downloads_and_probes_none(pull, starts):
    s = vast.setup_script(argparse.Namespace(model="none", pull=pull), "c" * 40)
    assert f"for m in '' {pull or chr(39) * 2}; do" in s and "engine get none" not in s
    assert "engine_probe" not in s and "model is not on the GPU" not in s
    assert "mentat engine install" in s and ("mentat engine start" in s) == starts
    assert subprocess.run(["bash", "-n"], input=s, text=True, check=False).returncode == 0
    assert vast.model_gb("none") == 0


@pytest.mark.parametrize("body", [None, "MODEL = 'none'\nHOURS = 1\n"])
def test_no_model_needs_a_plan_with_its_own_run(monkeypatch, tmp_path, body):
    monkeypatch.setattr(vast, "gate", lambda a: ({"id": "x"}, ""))
    monkeypatch.setattr(vast, "credit", lambda: pytest.fail("must refuse before touching Vast"))
    if body:
        (tmp_path / "plan.py").write_text(body)
    a = argparse.Namespace(model="none", ladder=str(tmp_path / "plan.py") if body else None, hours=2.0)
    assert vast.run(a) == 2
    if body:  # with a run() of its own it gets as far as the account
        (tmp_path / "plan.py").write_text(body + "def run(arm, task, seed, env, folder):\n    pass\n")
        with pytest.raises(pytest.fail.Exception):
            vast.run(a)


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


def test_a_finished_download_is_not_a_slow_host():
    # The checksum and the tool-call test follow the download inside phase "pull": 5 min with nothing arriving.
    for gb_s, size in ((0.025, 8.1), (0.06, 8.1), (0.11, 8.1), (0.08, 1.0)):
        samples = []
        for t in range(0, 700, 15):
            samples.append((t, _probe("pull", min(size, t * gb_s))))
            assert guards.early_abort(samples, t, 0) == "", (gb_s, size, t)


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
        if cmd.startswith("cat /root/watchdog.log"):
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
    assert "mentat engine get" in sent[0] and "PHASE pull" in sent[0]


def test_setup_starts_the_on_box_watchdog_first(monkeypatch, tmp_path):
    sent = _fake_box(monkeypatch, mbs=90, rc_at=240)
    meta = {}
    vast.setup(("root@h", 22), _args(), "a" * 40, 1000.0, meta, lambda where: None, tmp_path)
    assert sent[0].index("watchdog.sh") < sent[0].index("setup.sh")  # it guards the setup too
    assert "CONTAINER_API_KEY" in sent[0] and "key=yes" in meta["watchdog"]


@pytest.mark.parametrize("log", ["12:00:00 watchdog: id= key=no deadline=9 stale=1800\n",
                                 "12:00:00 watchdog: id=42 key=yes deadline=9 stale=1800\nNOT RUNNING\n"])
def test_a_box_without_a_working_watchdog_is_given_up(monkeypatch, tmp_path, log):
    _fake_box(monkeypatch, mbs=90, rc_at=240, watchdog_log=log)
    with pytest.raises(vast.Stop, match="watchdog"):  # a box that can't destroy itself must not run unwatched
        vast.setup(("root@h", 22), _args(), "a" * 40, 1000.0, {}, lambda where: None, tmp_path)


def test_extra_models_reach_the_setup(monkeypatch, tmp_path):
    sent = _fake_box(monkeypatch, mbs=90, rc_at=240)
    a = _args()
    a.pull = "qwen3.5:4b,qwen3:8b"
    vast.setup(("root@h", 22), a, "a" * 40, 1000.0, {}, lambda where: None, tmp_path)
    assert " qwen3.5:4b qwen3:8b; do" in sent[0]
    assert "uv run -q mentat engine get $m" in sent[0]  # the same install path as users


def test_a_box_that_never_came_up_is_replaced_twice_elsewhere(monkeypatch, tmp_path):
    import argparse
    calls = []

    def fake_run(a):
        calls.append((a._avoid, a.cap))
        a._start_failed = [(777, "Kentucky, US"), (8, None), (9, None)][len(calls) - 1]
        a._first = (0.1 * len(calls), True)  # what all boxes cost so far
        return 1

    monkeypatch.setattr(vast, "run", fake_run)
    monkeypatch.setattr(vast, "log", lambda m: None)
    monkeypatch.setattr(vast, "RESULTS", tmp_path)
    assert vast.run_with_retry(argparse.Namespace(cap=1.0, hours=1.0, run="x", tier="high")) == 1
    assert calls == [((), 1.0), (((777, "Kentucky, US"),), 0.9), (((777, "Kentucky, US"), (8, None)), 0.8)]
    found = [{"id": i, "machine_id": m, "geolocation": g, "dph_total": 0.1} for i, (m, g) in enumerate(
        [(777, "Kentucky, US"), (5, "Kentucky, US"), (6, "Quebec, CA"), (7, None)])]
    monkeypatch.setattr(vast, "vast", lambda *a, **k: found)
    monkeypatch.setattr(vast.guards, "expected_cost", lambda *a: 0)
    assert [o["id"] for o in vast.offers("high", False, 1.0, avoid=calls[1][0])] == [2, 3]
    assert [o["id"] for o in vast.offers("high", False, 1.0, avoid=((777, None), (6, None)))] == [1, 3]
    del found[2:]
    assert [o["id"] for o in vast.offers("high", False, 1.0, avoid=calls[1][0])] == [1]  # nowhere else: another machine there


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


# ---------------------------------------------------------------- one shared API quota (#683)

BOX = {"id": 42, "label": "mentat-bench-x", "actual_status": "running", "dph_total": 0.5}


def _clock(monkeypatch):
    """Only the test's own thread moves it: one that an earlier test left behind really sleeps, or it would use up the hours."""
    clock, mine, really = {"t": 100_000.0}, threading.get_ident(), time.sleep
    monkeypatch.setattr(vast.time, "time", lambda: clock["t"])
    monkeypatch.setattr(vast.time, "sleep", lambda s: clock.__setitem__("t", clock["t"] + s) if threading.get_ident() == mine else really(s))
    return clock


def _api(monkeypatch, *boxes):
    """A fake `vastai`. Set api["limited"] to answer like 1.15.1 does on 429: exit 0, only stderr."""
    api = {"limited": False, "rows": list(boxes), "calls": []}

    def run(cmd, **_):
        api["calls"].append(cmd)
        if api["limited"]:
            return subprocess.CompletedProcess(cmd, 0, "", '{"error": true, "status_code": 429, "msg": "slow down"}')
        return subprocess.CompletedProcess(cmd, 0, json.dumps(api["rows"]), "")

    monkeypatch.setattr(vast.subprocess, "run", run)
    return api


def test_a_429_on_stderr_with_exit_0_is_a_rate_limit(monkeypatch):
    clock, api = _clock(monkeypatch), _api(monkeypatch)
    api["limited"] = True
    for check in (True, False):
        with pytest.raises(vast.RateLimited):
            vast.vast("show", "instances", check=check, patient=False)
    assert len(api["calls"]) == 2 and api["calls"][0][-2:] == ["--retry", "1"] and clock["t"] == 100_000.0
    with pytest.raises(vast.RateLimited):
        vast.vast("show", "instances")
    assert len(api["calls"]) == 7 and clock["t"] == 100_000.0 + 5 + 15 + 45 + 90 and "--retry" not in api["calls"][-1]


@pytest.mark.parametrize("out, err", [
    ('[{"id": 4290, "status_msg": "429 Too Many Requests"}]', ""), ("ssh://root@ssh4.vast.ai:14290\n", ""),
    ("error: no instance found with id 14290", ""), ("", "Traceback\n  line 429, in send\nConnectionError")])
def test_429_elsewhere_in_a_reply_is_not_a_rate_limit(out, err):
    assert not vast.rate_limited(subprocess.CompletedProcess([], 0, out, err))


@pytest.mark.parametrize("err, down", [
    ('{"error": true, "status_code": 502, "msg": "(no detail message supplied)"}', True),
    ("Traceback\n  line 9\nrequests.exceptions.ConnectionError: refused", True), ("hang", True),
    ('{"error": true, "status_code": 401, "msg": "bad key, tried 502 times"}', False),
    ("Traceback\n  line 502\nKeyError: 'id'", False)])
def test_an_outage_backs_off_but_a_real_refusal_is_a_failure(monkeypatch, err, down):
    clock, calls = _clock(monkeypatch), []

    def run(cmd, **_):
        calls.append(cmd)
        if err == "hang":
            _hangs()
        return subprocess.CompletedProcess(cmd, int(err.startswith("Trace")), "", err)

    monkeypatch.setattr(vast.subprocess, "run", run)
    for _ in range(2):
        with pytest.raises(RuntimeError) as e:
            vast.instance(42)
        assert isinstance(e.value, vast.NoAnswer) == down
    if down and err != "hang":
        with pytest.raises(vast.NoAnswer):
            vast.vast("ssh-url", "42", check=False)
        calls.pop()
    assert len(calls) == (1 if down else 2) and clock["t"] == 100_000.0  # shared backoff, no waiting in the check


def test_checks_within_30_seconds_share_one_listing(monkeypatch):
    clock, api = _clock(monkeypatch), _api(monkeypatch, {**BOX, "ssh_host": "secret"})
    assert vast.listing() == [BOX]
    clock["t"] += 29
    assert vast.instance(42) == BOX and len(api["calls"]) == 1
    assert vast.CACHE.stat().st_mode & 0o777 == 0o600 and "secret" not in vast.CACHE.read_text()
    clock["t"] -= 3600  # the clock jumped back: a listing from the "future" is not fresh
    assert vast.listing() == [BOX] and len(api["calls"]) == 2
    vast.CACHE.write_text("{half")
    assert vast.listing() == [BOX] and len(api["calls"]) == 3


def test_backoff_is_shared_and_doubles_to_a_ceiling(monkeypatch):
    clock, api = _clock(monkeypatch), _api(monkeypatch)
    api["limited"] = True
    ranges, picks = [], iter([30, 60, 31, 45])
    monkeypatch.setattr(vast.random, "uniform", lambda lo, hi: ranges.append((lo, hi)) or next(picks))
    for n, wait in enumerate((30, 60, 31, 45), 1):
        with pytest.raises(vast.RateLimited):
            vast.listing()
        clock["t"] += wait - 1
        with pytest.raises(vast.RateLimited):
            vast.listing()  # still backing off: no call
        assert len(api["calls"]) == n
        clock["t"] += 1
    assert ranges == [(30, 30), (30, 60), (30, 60), (30, 60)]
    api["limited"] = False
    assert vast.listing() == [] and json.loads(vast.CACHE.read_text())["backoff"] == 0


def test_an_older_launchers_five_minute_wait_is_not_honoured(monkeypatch):
    clock = _clock(monkeypatch)
    _api(monkeypatch, BOX)
    vast._write_cache({"limited_until": clock["t"] + 300, "backoff": 300})
    assert vast.listing() == [BOX]


def test_a_rejected_ssh_address_check_holds_the_listing_back_too(monkeypatch):
    _clock(monkeypatch)
    api = _api(monkeypatch, BOX)
    api["limited"] = True
    for _ in range(3):
        with pytest.raises(vast.RateLimited):
            vast.ssh_target(42)
        with pytest.raises(vast.RateLimited):
            vast.listing()
    assert len(api["calls"]) == 1


def test_a_box_missing_from_the_cache_is_asked_for_again_before_it_is_gone(monkeypatch):
    clock, api = _clock(monkeypatch), _api(monkeypatch)
    vast.listing()  # from before the box was rented
    clock["t"] += 5
    api["rows"] = [BOX]
    assert vast.instance(42) == BOX and len(api["calls"]) == 2
    clock["t"] += 5
    api["limited"] = True
    with pytest.raises(vast.RateLimited):  # can't confirm: not "gone"
        vast.instance(7)


def test_destroy_asks_directly_even_during_the_backoff(monkeypatch):
    clock, api = _clock(monkeypatch), _api(monkeypatch)
    vast._write_cache({"at": clock["t"], "rows": [], "limited_until": clock["t"] + vast.BACKOFF_MAX})
    api["rows"] = [BOX]  # the fresh cache says gone, Vast says not yet
    assert vast.destroy(42) is False
    api["rows"], ok, hung = [], vast.subprocess.run, iter([_hangs])
    monkeypatch.setattr(vast.subprocess, "run", lambda *a, **k: next(hung, ok)(*a, **k))  # one hang is retried
    assert vast.destroy(42) is True and api["calls"][-1][1:3] == ["show", "instances"]


def test_while_another_process_asks_only_a_recent_enough_listing_is_used(monkeypatch):
    clock, api = _clock(monkeypatch), _api(monkeypatch)
    vast._write_cache({"at": clock["t"], "rows": [BOX]})
    with vast.CACHE.with_suffix(".lock").open("w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        assert vast.listing() == [BOX]
        clock["t"] += 40
        with pytest.raises(vast.RateLimited, match="still asking"):
            vast.listing()
    assert api["calls"] == []


def _boot(monkeypatch, tmp_path, instance, ssh_target=lambda iid: None, cap=5.0, boot=600, create=None, entry="run", plan=None, ladder=None, hours=2.0):
    """The real run() up to its boot loops, on a fake account; returns (exit code, the run's vast.json)."""
    _clock(monkeypatch)
    for name, fake in (("gate", lambda a: (plan or {"id": "p1"}, "")), ("credit", lambda patient=True: 200.0),
                       ("ensure_key", lambda: None), ("show_offers", lambda *a: None), ("instance", instance),
                       ("offers", lambda *a, **k: [{"id": 9, "_price": 0.5, "gpu_name": "4090", "geolocation": "X",
                                                    "inet_down_cost": 0, "machine_id": 777}]),
                       ("vast", create or (lambda *a, **k: {"new_contract": 42})), ("listing", lambda since=None: []),
                       ("ssh_target", ssh_target), ("destroy", lambda iid: True), ("plan_report", lambda p: ""),
                       ("post_spend", lambda line: None), ("engine_missing", lambda *a, **k: ""),
                       ("RESULTS", tmp_path / "results"), ("LEDGER", tmp_path / "ledger.jsonl")):
        monkeypatch.setattr(vast, name, fake)
    if entry == "run":
        monkeypatch.setattr(vast.signal, "signal", lambda *a: None)
        monkeypatch.setattr(vast.signal, "pthread_sigmask", lambda *a: None)
    monkeypatch.setattr(vast.subprocess, "Popen", lambda *a, **k: argparse.Namespace(terminate=lambda: None))
    if plan:  # the real bookkeeping
        monkeypatch.setattr(plans, "PLANS", tmp_path)
    else:
        monkeypatch.setattr(plans, "reserve", lambda *a, **k: "")
        monkeypatch.setattr(plans, "update", lambda *a, **k: None)
    a = argparse.Namespace(run="x", tier="high", cap=cap, hours=hours, commit="a" * 40, allow_cn=False, bench=[],
                           interruptible=False, boot_timeout=boot, model="gemma4:12b", only="", sync_every=300, ladder=ladder)
    rc = getattr(vast, entry)(a)
    return rc, json.loads((tmp_path / "results" / "x-vast-high" / "vast.json").read_text())


@pytest.mark.parametrize("stop_at, rents", [("boot", 1), ("cleanup", 1), (None, 3)])
def test_a_stopped_launcher_rents_no_other_box(monkeypatch, tmp_path, stop_at, rents):
    """#825, with real signals: only a box that never came up on its own gets other tries."""
    rented, gone, survived = [], [], []
    before = {s: signal.getsignal(s) for s in vast.STOPS}

    def instance(iid):
        if stop_at == "boot":
            os.kill(os.getpid(), signal.SIGTERM)
        return None  # the box is gone: it never came up

    def destroy(iid):
        if stop_at == "cleanup" and not gone:
            os.kill(os.getpid(), signal.SIGTERM)
            survived.append(os.system("kill -TERM $$; exit 3") >> 8 == 3)  # nor does it end a command run here
        gone.append(iid)
        return True

    def create(*a, **k):
        rented.append(1)
        monkeypatch.setattr(vast, "destroy", destroy)  # _boot sets its own first
        return {"new_contract": 42}

    try:
        rc, _ = _boot(monkeypatch, tmp_path, instance, create=create, entry="run_with_retry")
        assert signal.pthread_sigmask(signal.SIG_BLOCK, []) & set(vast.STOPS) == set()
    finally:
        for s, h in before.items():
            signal.signal(s, h)
    assert rc == 1 and len(rented) == len(gone) == rents and all(survived)


@pytest.mark.parametrize("why", [vast.NO_SUDO, "setup failed (exit 1); see setup.log"])
def test_a_machine_that_breaks_in_setup_is_swapped_twice(monkeypatch, tmp_path, why):
    """Dec 24 2026: the first install test from GitHub met a host with "no new privileges", where no new user can install.
    Later that day a decision test's box failed its setup before anything ran."""
    rented = []
    def setup(*a):
        vast.time.sleep(60)
        raise vast.Stop(why)
    monkeypatch.setattr(vast, "setup", setup)
    monkeypatch.setattr(vast, "ssh", lambda *a, **k: (0, ""))
    monkeypatch.setattr(vast, "attach_key", lambda iid: True)
    monkeypatch.setattr(vast, "pull", lambda *a: None)
    rc, meta = _boot(monkeypatch, tmp_path, lambda iid: {**BOX, "actual_status": "running"}, lambda iid: ("h", 1), cap=2.0,
                     plan={"id": "p1", "boxes": 1, "ceiling": 2.0},  # GitHub's plan: the ceiling is one cap
                     create=lambda *a, **k: rented.append(1) or {"new_contract": 42}, entry="run_with_retry")
    assert rc == 1 and len(rented) == 3 and why in meta["end"]
    assert meta["first_try_cost"] > 0 and meta["cap"] == round(2.0 - meta["first_try_cost"], 4)
    rented.clear()
    monkeypatch.setattr(vast, "run", lambda a: setattr(a, "_start_failed", (1, None)) or setattr(a, "_first", (0.1, False)) or rented.append(1) or 1)
    assert vast.run_with_retry(argparse.Namespace(cap=1.0)) == 1 and len(rented) == 1  # the first box may still run


def _limited(*a, **k):
    raise vast.RateLimited("rate limited")


def _hangs(*a, **k):
    raise subprocess.TimeoutExpired("vastai", 120)


ERRORS = {"429": vast.RateLimited("slow down"), "err": RuntimeError("boom"), "down": vast.NoAnswer("502"), "stop": vast.Stop("signal 15")}


@pytest.mark.parametrize("checks, end, warnings", [
    (["stop"], "signal 15", 0),  # SIGTERM during a check ends the run, it is not a failed check
    (["down"] * 12, "disappeared", 1),  # an outage never counts either
    (["429"] * 12, "disappeared", 1),  # never counts, and the streak is logged once
    (["429", "429", "ok", "429"], "disappeared", 2),
    (["err"] * 10, "unreachable for 10", 0),
    (["err", "429"] * 10, "unreachable for 10", 9),  # a 429 doesn't clear the count either
])
def test_only_real_failures_give_up_the_box(monkeypatch, tmp_path, checks, end, warnings):
    feed, logs = iter(checks), []

    def instance(iid):
        got = next(feed, "gone")
        if got in ERRORS:
            raise ERRORS[got]
        return {**BOX, "actual_status": "loading"} if got == "ok" else None

    monkeypatch.setattr(vast, "log", logs.append)
    rc, meta = _boot(monkeypatch, tmp_path, instance)
    assert rc == 1 and end in meta["end"] and sum("going on with" in m for m in logs) == warnings


@pytest.mark.parametrize("check, address, cap, boot, end", [
    (lambda i: {}, None, 5.0, 600, "not running after"),
    (lambda i: BOX, lambda i: None, 5.0, 600, "no ssh address"),
    (lambda i: BOX, _limited, 5.0, 600, "no ssh address after 1800s"),
    (lambda i: BOX, _hangs, 5.0, 600, "no ssh address after 1800s"),
    (_limited, None, 5.0, 600, "not running after 1800s"),  # three times as long
    (_limited, None, 5.0, 9000, "wall-clock"),
    (_limited, None, 1.0, 9000, "dollar cap"),  # reached at 6984 s, before the clock limit at 7020 s
])
def test_limits_during_boot(monkeypatch, tmp_path, check, address, cap, boot, end):
    rc, meta = _boot(monkeypatch, tmp_path, check, address or (lambda i: None), cap=cap, boot=boot)
    assert rc == 1 and end in meta["end"], meta["end"]


@pytest.mark.parametrize("fail", [_hangs, lambda *a, **k: (_ for _ in ()).throw(vast.NoAnswer("502"))])
def test_an_unanswered_rent_is_not_repeated_and_its_box_is_destroyed(monkeypatch, tmp_path, fail):
    asked, gone, listings = [], [], iter([_hangs, lambda: [{"id": 7, "label": asked[0]}, {"id": 8, "label": "other"}]])

    def create(*a, **k):
        asked.append(a[a.index("--label") + 1])
        fail()

    monkeypatch.setattr(vast, "instances", lambda: next(listings)())
    real = vast.drop_unanswered

    def drop(label):  # _boot fakes destroy(); record it here
        monkeypatch.setattr(vast, "destroy", lambda iid: not gone.append(iid))
        return real(label)

    monkeypatch.setattr(vast, "drop_unanswered", drop)
    rc, meta = _boot(monkeypatch, tmp_path, None, create=create)
    assert rc == 1 and len(asked) == 1 and gone == [7] and "no box is left" in meta["end"]


@pytest.mark.parametrize("cap, deadline, due, why", [(1.0, 36_000, 7200, "cap"), (99.0, 600, 600, "past deadline")])
def test_the_reaper_destroys_while_rate_limited(monkeypatch, cap, deadline, due, why):
    clock, api = _clock(monkeypatch), _api(monkeypatch, BOX)
    api["limited"] = True  # never answers until the destroy: $0.50/h reaches $1 at 7200 s
    start, gone, logs = clock["t"], [], []

    def destroy(iid):
        gone.append(clock["t"] - start)
        api["limited"], api["rows"] = False, []
        clock["t"] += 300  # past the backoff

    monkeypatch.setattr(vast, "destroy", destroy)
    monkeypatch.setattr(vast, "log", logs.append)
    monkeypatch.setattr(vast.signal, "signal", lambda *a: None)
    assert vast.reap(42, start + deadline, cap, 10.0, start, 0.5, 0.0) == 0
    assert len(gone) == 1 and due <= gone[0] <= due + 60 and any(why in m for m in logs)


def test_a_box_uses_mentats_engine_and_never_ollama():
    """mentat's pinned llama.cpp build and model store, `get` before `start`. Ollama boxes are gone (Dec 24)."""
    import argparse
    a = argparse.Namespace(model="gemma4:12b", pull="qwen3.5:4b")
    s = vast.setup_script(a, "c" * 40)
    assert "ollama" not in s.lower()
    assert "for m in gemma4:12b qwen3.5:4b;" in s
    order = [s.index(x) for x in ("uv sync", "mentat engine install", "mentat engine get $m",
                                  "mentat engine models --json", "mentat engine start",
                                  "engine_probe.py gemma4:12b", "PHASE ready")]
    assert order == sorted(order)
    assert "|| pulled" in s and "model is not on the GPU" in s and "probe-toks.txt 2>&1 || true" not in s
    assert list(vast.ENGINE_SETUP) == ["llamacpp"]


def test_install_test_box_gets_the_wheel_and_nothing_else():
    """--install-test: no engine and no model before the test itself, or it would not be a first install."""
    import argparse
    s = vast.setup_script(argparse.Namespace(model="gemma4:12b", install_test=True), "c" * 40)
    assert "ollama" not in s.lower() and "mentat engine" not in s and "gemma4" not in s
    assert s.index("git fetch -q origin " + "c" * 40 + "\ngit checkout -q FETCH_HEAD\n") < s.index("uv build") < s.index("PHASE ready")
    test = (Path(vast.__file__).parent / "install_test.sh").read_text()
    steps = [test.index(f"step {n} ") for n in ("no-uv", "setup", "version", "doctor", "no-ollama", "demo")]
    assert steps == sorted(steps)


@pytest.mark.parametrize("text, ok", [("- pass: setup\n- pass: demo (9 s)\n", True), ("- FAIL: uv\n- pass: demo\n", False),
                                      ("- pass: setup\n", False), (None, False)])
def test_install_test_with_a_failed_or_missing_step_is_not_done(tmp_path, text, ok):
    if text:
        (tmp_path / "summary.md").write_text(text)
    assert vast.install_passed(tmp_path) is ok


def test_llamacpp_box_is_refused_before_renting_when_the_commit_lacks_the_engine_commands():
    import subprocess
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    cli = subprocess.run(["git", "show", "HEAD:src/mentat/cli.py"], capture_output=True, text=True).stdout
    why = vast.engine_missing(head)
    assert ("install" in why) == ('"install"' not in cli.split('add_parser("engine"')[1].split("set_defaults")[0])
    assert "can't read" in vast.engine_missing("0" * 40)


def test_probe_counts_the_llamacpp_model_store():
    """`mentat engine get` writes GGUFs to engine.MODELS; the pull-speed guard must see them arrive."""
    assert "/root/.local/share/mentat/models" in guards.PROBE


def test_llamacpp_engine_install_is_not_judged_as_a_slow_download():
    """apt and the ~850 MB engine install add nothing PROBE counts: they get their own phase, before the pull."""
    pull = vast.ENGINE_SETUP["llamacpp"]["pull"]
    assert pull.index("PHASE engine") < pull.index("engine install") < pull.index("PHASE pull") < pull.index("engine get")
    flat = [(t, {"phase": "engine", "bytes": 0}) for t in range(0, 120, 15)]
    assert guards.early_abort(flat, 120, 0) == ""


def _start_box(tmp_path, monkeypatch, deadline, stale="1"):
    """The box's start-up script, run here with /root in tmp_path, fast clocks and a curl that only notes its call."""
    monkeypatch.setenv("MENTAT_WATCHDOG_STALE", stale)
    box, bin_ = tmp_path / "root", tmp_path / "bin"
    box.mkdir(), bin_.mkdir()
    (bin_ / "curl").write_text(f"#!/bin/sh\necho \"$@\" >> {box}/curl.txt\nkill $PPID\n")
    (bin_ / "curl").chmod(0o755)
    script = vast.watchdog_start(deadline).replace("/root/", f"{box}/").replace("sleep 30", "sleep 0.2")
    env = {"PATH": f"{bin_}:/usr/bin:/bin", "CONTAINER_ID": "77", "CONTAINER_API_KEY": "k"}
    return box, lambda: subprocess.run(["bash", "-c", script], env=env, check=True, timeout=10)


def _wait_for(path, seconds=10):
    end = time.time() + seconds
    while not path.exists() and time.time() < end:
        time.sleep(0.05)
    return path.exists()


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the box is Linux")
def test_a_box_nobody_ever_reached_destroys_itself(tmp_path, monkeypatch):
    box, start = _start_box(tmp_path, monkeypatch, time.time() + 3600)
    start(), start()  # onstart, then setup(): the second one leaves the first alone
    assert _wait_for(box / "curl.txt")
    assert "-X DELETE" in (box / "curl.txt").read_text() and "/instances/77/" in (box / "curl.txt").read_text()
    log = (box / "watchdog.log").read_text()
    assert "id=77 key=yes" in log and log.count("watchdog: id=") == (1 if shutil.which("flock") else 2)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the box is Linux")
def test_a_restarted_box_still_has_its_old_deadline(tmp_path, monkeypatch):
    box, start = _start_box(tmp_path, monkeypatch, time.time() - 2 * 3600, stale="9999")
    start()
    assert _wait_for(box / "curl.txt")


def test_the_startup_script_is_small_and_part_of_the_rent_request():
    assert len(vast.watchdog_start(time.time())) < 4000
    src = (REMOTE / "vast.py").read_text()
    assert '"--onstart-cmd", watchdog_start(deadline)' in src


def test_a_run_moves_into_its_own_scope_once(monkeypatch):
    went = []
    monkeypatch.setattr(vast.os, "execvp", lambda f, argv: went.append(argv))
    monkeypatch.setattr(vast.shutil, "which", lambda c: "/usr/bin/" + c)
    monkeypatch.setattr(vast.sys, "argv", ["vast.py", "run", "--run", "x"])
    monkeypatch.setenv("MENTAT_OWN_SCOPE", "")
    rc = {"rc": 1}
    monkeypatch.setattr(vast.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, rc["rc"]))
    vast.own_scope()
    assert not went  # no user systemd: goes on where it is
    monkeypatch.setenv("MENTAT_OWN_SCOPE", "")
    rc["rc"] = 0
    vast.own_scope(), vast.own_scope()
    assert len(went) == 1 and "--scope" in went[0] and went[0][-3:] == ["run", "--run", "x"]


def test_a_log_line_survives_a_dead_reader(tmp_path):
    code = (f"import sys, pathlib; sys.path.insert(0, {str(REMOTE)!r}); import vast; "
            f"vast.LOST_LOG = pathlib.Path({str(tmp_path / 'l' / 'lost.log')!r}); sys.stdin.read(); "
            "vast.log('one'); vast.log('two')")
    p = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    p.stdout.close(), p.stdin.close()
    assert p.wait(20) == 0, p.stderr.read()
    p.stderr.close()
    text = (tmp_path / "l" / "lost.log").read_text()
    assert "one" in text and "two" in text


@pytest.mark.parametrize("first, rents", [("check", 2), ("ran", 1), ("decided", 1), ("silent", 2), ("ours", 1), ("same", 2)])
def test_a_decision_test_whose_check_fails_gets_another_machine(monkeypatch, tmp_path, first, rents):
    """Dec 24 2026: a box lost its name lookup before the test's first run, and an hour went by."""
    rented = []

    def pull(_target, _path, dest):
        done = first == "decided" or (len(rented) == 2 and first != "same")
        if first == "ran":  # finished, then the runner broke off before it wrote a row
            (dest / "001-a-t-1").mkdir(exist_ok=True)
        if first == "silent" and len(rented) == 2:
            return  # the second box is lost before it has a verdict
        (dest / "verdict.json").write_text(json.dumps({"verdict": "Go on" if done else f"No verdict: the plan failed: {'AttributeError' if first == 'ours' else 'ValueError'}: {len(rented)} of 5", "decided": done, "runs": 0}))

    monkeypatch.setattr(vast, "setup", lambda *a: "")
    monkeypatch.setattr(vast, "ssh", lambda _t, cmd, **k: (1, "0") if "ps -o stat=" in cmd else (0, "7"))
    monkeypatch.setattr(vast, "attach_key", lambda iid: True)
    monkeypatch.setattr(vast, "pull", pull)
    (test := tmp_path / "plan.py").write_text('MODEL = "gemma4:12b"\nHOURS = 1\n')
    rc, meta = _boot(monkeypatch, tmp_path, lambda iid: {**BOX, "actual_status": "running"}, lambda iid: ("h", 1), ladder=str(test),
                     create=lambda *a, **k: rented.append(1) or {"new_contract": 42}, entry="run_with_retry")
    if first in ("ours", "same"):  # a mistake in the plan would fail on the next box too
        assert rc == 1 and len(rented) == rents and "the plan failed" in meta["end"]
        return
    assert (rc, len(rented), meta["end"]) == (0, rents, "done")
    folder = tmp_path / "results/x-vast-high"
    assert (folder / "first-try/verdict.json").exists() == (rents == 2)
    assert (folder / "verdict.json").exists() == (first != "silent")  # the first box's never stands for the second one's
    assert (meta["hours"] < 2) == (rents == 2)


def test_no_second_machine_when_the_test_no_longer_fits(monkeypatch, tmp_path):
    clock, rented = _clock(monkeypatch), []
    (test := tmp_path / "plan.py").write_text('MODEL = "gemma4:12b"\nHOURS = 1.4\n')

    def setup(*a):
        vast.time.sleep(1500)
        raise vast.Stop("setup failed (exit 1); see setup.log")
    monkeypatch.setattr(vast, "setup", setup)
    monkeypatch.setattr(vast, "ssh", lambda *a, **k: (0, ""))
    monkeypatch.setattr(vast, "attach_key", lambda iid: True)
    monkeypatch.setattr(vast, "pull", lambda *a: None)
    rc, meta = _boot(monkeypatch, tmp_path, lambda iid: {**BOX, "actual_status": "running"}, lambda iid: ("h", 1), ladder=str(test),
                     create=lambda *a, **k: rented.append(1) or {"new_contract": 42}, entry="run_with_retry")
    assert rc == 2 and len(rented) == 1 and "setup failed" in meta["end"] and clock


@pytest.mark.parametrize("rows, verdict, boxes", [(None, False, 3), ("", False, 3), ('{"n": 1}\n{"voids": [1]}\n{"n": 2, "ar', False, 3), ('{"n": 1}\n', True, 1)])
def test_a_box_that_goes_offline_is_replaced_and_the_test_goes_on(monkeypatch, tmp_path, rows, verdict, boxes):
    """The finished runs move along, the one it was in the middle of doesn't."""
    rented, polls, pushed, dest = [], [], [], tmp_path / "results/x-vast-high"
    (test := tmp_path / "plan.py").write_text('MODEL = "gemma4:12b"\nHOURS = 1\n')

    def instance(iid):
        polls.append(iid)
        return {**BOX, "actual_status": "running" if len(polls) % 5 else "offline"}

    def pull(*a):
        if rows is not None and len(polls) % 5 == 0:
            (dest / "rows.jsonl").write_text(rows)
            [(dest / d).mkdir(exist_ok=True) for d in ("001-a-t-1", "002-b-t-1")]
            if verdict:  # it came with the last copy: the test is over
                (dest / "verdict.json").write_text("{}")
    _clock(monkeypatch)
    monkeypatch.setattr(vast, "setup", lambda *a: "")
    monkeypatch.setattr(vast, "ssh", lambda _t, cmd, **k: (0, "7"))
    monkeypatch.setattr(vast, "attach_key", lambda iid: True)
    monkeypatch.setattr(vast, "pull", pull)
    monkeypatch.setattr(vast, "push", lambda _t, src, remote: pushed.append((sorted(x.name for x in src.iterdir() if x.name[0] == "0"), remote)))
    rc, meta = _boot(monkeypatch, tmp_path, instance, lambda iid: ("h", 1), ladder=str(test),
                     create=lambda *a, **k: rented.append(1) or {"new_contract": 42}, entry="run_with_retry")
    assert rc == 1 and len(rented) == boxes and "instance is offline" in meta["end"]
    assert pushed == ([(["001-a-t-1"], "/root/results/x/")] * 2 if rows and boxes == 3 else [])
    assert (dest / "first-try/002-b-t-1").exists() == (rows is not None and boxes == 3)


@pytest.mark.parametrize("lost_after, boxes", [(1.0, 2), (1.5, 1)])
def test_a_box_lost_late_is_replaced_while_runs_may_still_start(monkeypatch, tmp_path, lost_after, boxes):
    clock, rented, dest = _clock(monkeypatch), [], tmp_path / "results/x-vast-high"
    (test := tmp_path / "plan.py").write_text('MODEL = "gemma4:12b"\nHOURS = 1.4\n')
    begun = []

    def instance(iid):
        begun or begun.append(vast.time.time())
        return {**BOX, "actual_status": "running" if vast.time.time() - begun[0] < lost_after * 3600 else "offline"}
    monkeypatch.setattr(vast, "setup", lambda *a: "")
    monkeypatch.setattr(vast, "ssh", lambda _t, cmd, **k: (0, "7"))
    monkeypatch.setattr(vast, "attach_key", lambda iid: True)
    monkeypatch.setattr(vast, "pull", lambda *a: (dest / "rows.jsonl").write_text('{"n": 1}\n'))
    monkeypatch.setattr(vast, "push", lambda *a: (_ for _ in ()).throw(vast.Stop("far enough")))
    rc, _ = _boot(monkeypatch, tmp_path, instance, lambda iid: ("h", 1), ladder=str(test), hours=2.65,
                  create=lambda *a, **k: rented.append(1) or begun.clear() or {"new_contract": 42}, entry="run_with_retry")
    assert rc and len(rented) == boxes and clock


def test_only_the_finished_runs_are_copied_to_the_next_box(monkeypatch, tmp_path):
    import subprocess
    src, there = tmp_path / "src", tmp_path / "there"
    for f in ("rows.jsonl", "start.json", "plan.py", "vast.json", "001-a-t-1/in/log", "002-b-t-1/log", "first-try/rows.jsonl"):
        (src / f).parent.mkdir(parents=True, exist_ok=True)
        (src / f).write_text('{"n": 1}\n')
    real = subprocess.run
    monkeypatch.setattr(vast.subprocess, "run", lambda cmd, **k: real([*cmd[:cmd.index("-e")], cmd[-2], str(there) + "/"], **k))
    vast.push(("h", 1), src, "/root/results/x/")
    assert sorted(str(f.relative_to(there)) for f in there.rglob("*") if f.is_file()) == ["001-a-t-1/in/log", "plan.py", "rows.jsonl", "start.json"]
    monkeypatch.setattr(vast.subprocess, "run", lambda cmd, **k: real(["false"], **k))
    with pytest.raises(vast.Stop, match="could not copy"):
        vast.push(("h", 1), src, "/root/results/x/")


def test_a_box_that_refuses_our_login_goes_back(monkeypatch, tmp_path):
    _clock(monkeypatch)
    monkeypatch.setattr(vast, "ssh", lambda *a, **k: (255, "Permission denied (publickey)."))
    monkeypatch.setattr(vast, "attach_key", lambda iid: True)
    rc, meta = _boot(monkeypatch, tmp_path, lambda iid: {**BOX, "actual_status": "running"}, lambda iid: ("h", 1), cap=2.0)
    assert rc == 1 and "no ssh login" in meta["end"]


def test_a_box_whose_card_cannot_start_goes_back_after_a_minute(monkeypatch, tmp_path):
    clock, seen = _clock(monkeypatch), []

    def instance(iid):
        seen.append(1)
        if len(seen) == 5:
            raise vast.RateLimited("slow down")  # the last known state, once more: not another error
        return {**BOX, "actual_status": "created", "status_msg": "Error: GPU error, unable to start instance." if len(seen) != 2 else "pulling"}
    rc, meta = _boot(monkeypatch, tmp_path, instance, boot=600)
    assert rc == 1 and "GPU error" in meta["end"] and len(seen) == 9 and clock  # one other word starts the count again


def test_the_first_check_names_what_is_broken_before_any_download(monkeypatch, tmp_path):
    import subprocess
    for install in (False, True):
        s = vast.setup_script(argparse.Namespace(model="gemma4:12b", install_test=install), "c" * 40)
        assert s.index("PHASE check") < s.index("again get_tools") and "\n(apt-get" not in s
        check = "set -eu; sleep() { :; }; timeout() { shift; \"$@\"; }\n" + s[s.index("echo PHASE check"):s.index("echo PHASE install" if not install else "touch")]
        for fake, code, says in (("", 0, ""), ("nvidia-smi() { return 1; }", 76, "the graphics card does not answer"),
                                 # the fourth round's lookup fails: it comes and goes
                                 ('n=0; getent() { n=$((n+1)); [ $n != 24 ]; }', 76, "huggingface.co can not be looked up")):
            fakes = "nvidia-smi() { :; }; getent() { :; }; df() { :; }; " + fake + "\n"
            r = subprocess.run(["bash", "-c", fakes + check], capture_output=True, text=True, check=False)
            assert r.returncode == code and (f"CHECK FAILED: {says}" in r.stdout.splitlines() if says else "FAILED" not in r.stdout)
    monkeypatch.setattr(vast, "watchdog_start", lambda d: "")
    monkeypatch.setattr(vast.time, "sleep", lambda s: None)
    monkeypatch.setattr(vast.guards, "parse_probe", lambda out: {"rc": 76, "phase": "check", "bytes": 0})
    monkeypatch.setattr(vast, "ssh", lambda t, cmd, **k: (0, "+ bad\nCHECK FAILED: pypi.org can not be looked up\n" if "setup.log" in cmd and "launched" not in cmd
                                                          else "launched key=yes id=7"))
    with pytest.raises(vast.Stop, match=r"^first check: pypi.org can not be looked up$"):
        vast.setup(("h", 1), _args(), "a" * 40, 0.0, {}, lambda where: None, tmp_path)


def test_the_setup_scripts_try_the_network_again(tmp_path):
    import subprocess
    for install in (False, True):
        s = vast.setup_script(argparse.Namespace(model="gemma4:12b", install_test=install), "c" * 40)
        assert "| sh" not in s and subprocess.run(["bash", "-n"], input=s, text=True, check=False).returncode == 0
    lines = s.split("set -eux")[0] + "set -eu; sleep() { :; }\n"
    count = 'n=0; flaky() { n=$((n+1)); [ $n -ge %d ]; }; again flaky; echo "went on after $n"'
    out = [subprocess.run(["bash", "-c", lines + count % need], capture_output=True, text=True, check=False) for need in (3, 4)]
    assert out[0].stdout == "went on after 3\n" and out[1].returncode == 1 and not out[1].stdout
    fetch = s[s.index("again git fetch"):s.index("git checkout")]
    out = subprocess.run(["bash", "-c", lines + "git() { return 1; }; " + fetch + "echo went on"], capture_output=True, text=True, check=False)
    assert out.returncode == 1 and not out.stdout


def test_a_second_try_that_rents_nothing_keeps_the_first_outcome(monkeypatch, tmp_path):
    answers = iter([{"new_contract": 42}, {"error": "gone"}])
    monkeypatch.setattr(vast, "setup", lambda *a: (_ for _ in ()).throw(vast.Stop("setup failed (exit 1); see setup.log")))
    monkeypatch.setattr(vast, "ssh", lambda *a, **k: (0, ""))
    monkeypatch.setattr(vast, "attach_key", lambda iid: True)
    monkeypatch.setattr(vast, "pull", lambda *a: None)
    rc, meta = _boot(monkeypatch, tmp_path, lambda iid: {**BOX, "actual_status": "running"}, lambda iid: ("h", 1),
                     create=lambda *a, **k: next(answers), entry="run_with_retry")
    assert rc == 3 and "setup failed" in meta["end"] and "cost" in meta


@pytest.mark.parametrize("why", ["dollar cap: $0.97 >= 97% of $1.0 (setup)", "wall-clock limit of 2.0 h (setup)"])
def test_no_second_machine_once_money_or_time_is_up(monkeypatch, tmp_path, why):
    rented = []
    monkeypatch.setattr(vast, "setup", lambda *a: (_ for _ in ()).throw(vast.Stop(why)))
    monkeypatch.setattr(vast, "ssh", lambda *a, **k: (0, ""))
    monkeypatch.setattr(vast, "attach_key", lambda iid: True)
    monkeypatch.setattr(vast, "pull", lambda *a: None)
    rc, _ = _boot(monkeypatch, tmp_path, lambda iid: {**BOX, "actual_status": "running"}, lambda iid: ("h", 1),
                  create=lambda *a, **k: rented.append(1) or {"new_contract": 42}, entry="run_with_retry")
    assert rc == 1 and len(rented) == 1
