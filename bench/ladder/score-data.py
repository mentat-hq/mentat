"""The data score's first half: 20 questions about data files, asked in the chat. Twice a month, never for trying out an idea. (rule by Fable, Jan 1 2027, before any run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/score-data.py -f code=COMMIT -f run=data-SEED -f tier=4060ti -f cap=1

COMMIT is the latest release's. The other half, 20 jobs on JMP scripts, needs no model and no rented card: bench/script_jobs.py SEED. The score is the sum.
Question: is mentat good at a JMP engineer's data work yet?
Bar: 36 of 40 in two runs in a row, seeds 42 and 43 first. Then the README's line changes for data. Until Jan 15 2027: the same release on two seeds
differs by no more than 2, and gemma4:12b (MODEL below, on a branch) and a mentat without its chart tool each score at least 3 lower, or the score is dropped.
The script half has no model, so it is the same each time: these two ends test the chat half. Tell both halves.
Baseline: none, never measured. The script half was 17 of 20 on seed 1 at ffa0cdf4.
Code: ffa0cdf4
bench/data_jobs.py makes the files and works the answers out with SciPy, outside mentat's folder. In 5 of the 20 nothing is wrong, and naming a cause is a miss.
One message a job, 10 minutes, everything allowed, no pandas or SciPy for mentat: it has what it brings itself. Right: the last line, ANSWER: ..., holds each
name and number, in what mentat reports or in the last text that Qwen wrote. In the public log each job says "fail", whatever came out: the arm is called
result-hidden for that. Nobody opens the encrypted results of seeds 42 and up. To try an idea, take a seed below 42 and read all you want.
"""
import json
import random
import re
import runpy
import subprocess
import sys
import time
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"result-hidden": {}}
HOURS = 3.75  # all 20 jobs fit, even if each runs out of time
OUT = Path(sys.argv[sys.argv.index("--out") + 1]).name if "--out" in sys.argv else ""
SEED = int((re.search(r"-(\d+)$", OUT) or [0, 0])[1])
MADE = Path.home() / f"data-jobs-{SEED}"
TRUTH = ["uv", "run", "--no-project", "-q", "--with", "scipy==1.16.3", "--with", "statsmodels==0.14.6", "--with", "pandas==2.3.3", "python"]
COUNT = 20
JOBS = {}
SHOW = 0 < SEED < 42  # a working seed: the log names the jobs


def order():
    names = [f"t{i:02}" for i in range(1, COUNT + 1)]
    random.Random(f"order {SEED}").shuffle(names)
    return names


def check():
    if not SEED:
        raise ValueError("the run's name has to end in a seed, such as data-42")
    subprocess.run([*TRUTH, "bench/data_jobs.py", str(SEED), str(MADE)], check=True)
    JOBS.update(json.loads((MADE / "jobs.json").read_text()))
    (MADE / "jobs.json").unlink()  # the card's commands can read every folder
    if len(JOBS) != COUNT:
        raise ValueError("not the right number of jobs")


def run(arm, task, seed, env, folder):
    name = sorted(JOBS)[int(task[1:]) - 1]
    work, began, talk = folder / "work", time.monotonic(), runpy.run_path("bench/ladder/data-demo.py")["talk"]
    subprocess.run(["cp", "-r", str(MADE / name), str(work)], check=True)
    subprocess.run("git init -qb main && git add -A && git -c user.name=t -c user.email=t@example.com commit -qm data", shell=True, cwd=work, check=True)
    talk.__globals__["ASKS"] = (JOBS[name]["ask"],)
    with (folder / "run.log").open("w") as log:
        end, said, wrote, asked = talk(work, {**env, "PYTHONPATH": str(Path.cwd() / "src"), "MENTAT_ALLOW_MAIN": "1"}, seed, log)
    right = runpy.run_path("bench/data_jobs.py")["right"]
    texts = [x[-1] for x in (said, wrote) if x]
    solved = end == "done" and any(right(t, JOBS[name]["want"]) for t in texts)
    (folder / "summary.json").write_text(json.dumps({"job": name, "want": JOBS[name]["want"], "texts": texts, "asked": asked, "end": end, "wall_s": round(time.monotonic() - began), "solved": solved}))
    return {"end": "done" if end in ("gave up", "timeout") else end, "solved": solved, **({"job": name, "wall_s": round(time.monotonic() - began)} if SHOW else {})}


def step(rows):
    left = [t for t in order() if t not in {r["task"] for r in rows}]
    if left:
        return "result-hidden", left[0], SEED
    missed = f". Missed: {' '.join(r['job'] for r in rows if not r['solved'])}" if SHOW else ""
    return f"data, files, seed {SEED}: {sum(r['solved'] for r in rows)} of {len(rows)}{missed}"
