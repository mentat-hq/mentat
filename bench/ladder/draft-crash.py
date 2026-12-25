"""Did drafting 6 tokens ahead kill Qwen's model process? (rule written Dec 24 2026, before the first run)

    python3 bench/remote/vast.py run ... --ladder bench/ladder/draft-crash.py

With 6, pr201, pr326 and pr261 passed on one box. On another the model process died twice, 14 s and 31 s into pr204, and nobody
knows why: the engine's log was not saved, and 3 never ran there. This is the last run on the idea. One box, both settings:
- pr204, then pr206, then pr264 with 6, seed 42. A task that fails without a crash runs again on seeds 43 and 44, until it passes.
- The process dies with 6: the same task and seed with 3, on the same box. 3 gets through: "Drop 6". 3 dies too: no verdict, so it is
  the engine or the box, the saved server.log should say which, and 3 stays.
- A task fails all three seeds without a crash: "Not yet", and 3 stays.
- All three tasks pass: "Keep 6". The first box's crash stays unexplained then, and the pull request has to say so.
The engine is started again before every run, so that it has the setting of that run.
"""
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

MODEL = "qwen3.8:27b-q3"
ARGS = ["--prs", "--limit", "1800", "--hang", "600"]
ARMS = {"six": {"MENTAT_DRAFT_TEST": "6"}, "three": {"MENTAT_DRAFT_TEST": "3"}}
HOURS = 0.7  # with 1.25 more for setup and the last run, $0.30 pays for a card of up to $0.15 an hour
TASKS = ("pr204", "pr206", "pr264")
SEEDS = (42, 43, 44)
DIED = ("closed the stream before the reply finished", "error talking to")


def step(rows):
    got = {(r["arm"], r["task"], r["seed"]): r for r in rows}
    for task in TASKS:
        for seed in SEEDS:
            six, three = (got.get((arm, task, seed)) for arm in ARMS)
            if not six:
                return "six", task, seed
            if six["crashed"]:
                if not three:
                    return "three", task, seed
                if three["crashed"]:
                    return f"No verdict: the model process died on {task} with 6 and with 3, so it is not the 6. 3 stays"
                return f"Drop 6: the model process died on {task} with 6, not with 3 on the same box"
            if six["pass"]:
                break
        else:
            return f"Not yet: {task} failed on all three seeds with 6, without a crash. 3 stays"
    return f"Keep 6: {len(TASKS)} of {len(TASKS)} tasks pass, no crash, {len(rows)} runs"


def scored(row, final):
    """A crash is the answer here, not a run to repeat."""
    crashed = any(d in final for d in DIED)
    row = {("speed" if k == "tok_s" else k): v for k, v in row.items()} | {"crashed": crashed}  # tok_s would void a pair: 6 is faster on purpose
    return {**row, "end": "done", "pass": False, "died": row["end"]} if crashed else row


def run(arm, task, seed, env, folder):
    from ladder import bench_run  # started as a script, so its folder is on the path
    src = Path.cwd() / "src"
    for what in ("stop", "start"):
        subprocess.run([sys.executable, "-m", "mentat", "engine", what], check=True, env={**env, "PYTHONPATH": str(src)})
    ini = (Path.home() / ".local/share/mentat/engine/models.ini").read_text()
    assert f"spec-draft-n-max = {ARMS[arm]['MENTAT_DRAFT_TEST']}\n" in ini, "the engine has another setting"
    row = bench_run(SimpleNamespace(MODEL=MODEL, ARGS=ARGS), arm, task, seed, env, folder)
    try:
        final = str(json.loads((folder / "summary.json").read_text())["results"][0].get("final"))
    except (OSError, ValueError, LookupError):
        final = ""
    return scored(row, final)


def check():
    sys.path.insert(0, str(Path.cwd() / "src"))
    from mentat import engine, hardware
    for env in ARMS.values():
        os.environ.update(env)
        assert f"spec-draft-n-max = {env['MENTAT_DRAFT_TEST']}\n" in engine.preset([MODEL], hardware.detect()), "the setting does nothing"
    del os.environ["MENTAT_DRAFT_TEST"]
