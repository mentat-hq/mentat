"""Does Qwen4 35B-A3B solve coding tasks in mentat that qwen3.8:27b-q3 never solved, without losing the easy ones? (rule by Fable, Dec 24 2026,
before any run; at most $3.50 for the model, see below, and it ends on Dec 26)

    python3 bench/remote/vast.py run --tier 4060ti --run NAME-PART ... --ladder bench/ladder/qwen4-screen.py

It passed its speed and memory check (qwen4-speed.py, evals run 51630984845): 70 tokens per second against 32. Only new solves count for it.
The same solves in less time earn nothing: they don't make up for a download of 37 GB instead of 14.
Round 1, this plan: Qwen4 alone, seed 42, three PARTS on a card each, named by the end of the run's name.
- solid: six tasks that qwen3.8 solves. A fail gets seeds 43 and 44, and two fails on a task are "broken". It stops at two broken tasks.
- new-a and new-b: the seven tasks that no saved qwen3.8 run has passed. A pass is "new".
- Two broken: dropped, and what still runs is cancelled. New minus broken under 2: dropped.
Otherwise round 2: each new task again on seeds 43 to 45, beside qwen3.8 as shipped on 42 to 44. Kept at won minus broken of 2 or more,
where won means at least 2 of 3 passes and at least two more than qwen3.8.
- again-qwen4 and again-qwen38, a card for each model, both on the same commit. Neither can say "kept": that takes both. A new task that
  passes later gets cards of its own, if it can still change the verdict. A card without a verdict (a broken box) runs once more.
A timeout (30 minutes) is a fail, and so is a run that ends on the runner's status question; the verdict
names both, the second as "status".

Restarted once, on Dec 24, after parts lost their boxes (docs/testing.md#a-broken-machine-says-nothing-about-the-idea). By then pr204 and
pr250 had passed (evals runs 51642276016 and 51642282889), and the old text here called a part without a score "dropped". Tasks, bar, seed,
and Dec 26 are unchanged. Every task runs again on the latest main, and those two passes count for nothing. When money or time run out, the
model is dropped as not affordable. No second restart. solid and new-b went first, and new-a was to wait for them. While they ran, with
pr204 and pr201 passed and pr206 failed once, reshdesu raised the limit from $2.50 to $3.50 (Dec 24, 21:16 UTC), so that new-a starts at once.
Round 2 begins with pr250 and pr342 (Dec 24, 22:20 UTC), while three tasks of new-a still run: solid had ended with none broken, pr332 and
pr143 had failed. Those three can only add wins, and nothing in round 2 changes their results.
All of new-a failed, so both tasks have to be won. The qwen3.8 card, started after that, stops at the first one that is lost.

mentat gets no entry for the model. The run uses a copy of this commit with one added beside it, so nothing has to be taken out again. Qwen4
gets its maker's sampling, no drafter and no vision file. The worker thinks at high, one step below its top, and the conductor sends nothing.
"""
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

MODEL = "qwen3.8:27b-q3"  # what the box's setup installs
ARMS = {"qwen4": {}, "qwen3.8": {}}
HOURS = 3.5
FLOOR = {"qwen4": 55, "qwen3.8": 25}  # tokens per second, against 70 and 32 in the speed check
PARTS = {"solid": ("pr204", "pr201", "pr206", "pr264", "pr326", "pr261"), "new-a": ("pr143", "pr146", "pr210", "pr248"),
         "new-b": ("pr250", "pr332", "pr342")}
NEW = ("pr250", "pr342")  # round 2: what passed in new-a and new-b
BROKEN = 0  # in solid
LATER = 0  # new-a tasks still without a result: all four have failed
PARTS |= {"again-qwen4": NEW, "again-qwen38": NEW}
OUT = Path(sys.argv[sys.argv.index("--out") + 1]).name if "--out" in sys.argv else ""
PART = next((p for p in PARTS if OUT.endswith(f"-{p}")), "")  # the folder has the run's name
NAME = "qwen4:35b-q3"
ENTRY = {"uses": "trial", "modelfile": "qwen3.8", "worker_effort": "high"}  # its sampling is the same as qwen3.8's
SAMPLING = {"temperature": 1, "top_k": 20, "top_p": 0.95, "min_p": 0, "repeat_penalty": 1}
ROOT, TRIAL, TABLE = Path.cwd(), Path.home() / "qwen4-mentat", Path.home() / "qwen4-table.gguf"
AFTER = '        if "mmproj" in f:\n'  # in the copy's preset; the table can't lie beside the weights, which are the folder's first file


def mentat(*args, cwd=None):
    """The copy's own mentat. Raises when it fails."""
    cwd = cwd or TRIAL
    env = {k: v for k, v in os.environ.items() if not k.startswith("MENTAT_")} | {"PYTHONPATH": str(cwd / "src")}
    r = subprocess.run([sys.executable, *args], cwd=cwd, env=env, capture_output=True, text=True, timeout=900, check=False)
    if r.returncode:
        raise ValueError(f"{args[-1][:40]}: {(r.stdout + r.stderr)[-200:].strip()}")
    return r.stdout


def check():
    """Builds the copy, fetches the model, and checks that the model gets what the text above says."""
    tasks = PARTS[PART]  # a run name without a part ends here
    ours = PART == "again-qwen38"  # as shipped, which the box's setup installs
    speed = runpy.run_path(str(ROOT / "bench/ladder/qwen4-speed.py"))
    if not (ours or TRIAL.exists()):
        subprocess.run(["git", "worktree", "add", "-q", "--detach", str(TRIAL)], cwd=ROOT, check=True)
        add_model()
    grading = subprocess.Popen([sys.executable, "bench/selfhost/run.py", "--prs", "--selftest", "--only", ",".join(tasks)], cwd=ROOT,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)  # beside the download: can this box grade them?
    try:
        if not ours:
            weights = Path(mentat("-c", f"from mentat import engine; print(engine._folder({NAME!r}))").strip()) / "weights.gguf"
            if not (weights.exists() and TABLE.exists()):
                fetch(speed, weights)
        said = grading.communicate(timeout=1200)[0]
    finally:
        grading.kill()
    if grading.returncode:
        bad = re.findall(r"^BAD +(\w+)", said, re.MULTILINE)
        raise ValueError(f"this box can't grade {' '.join(bad) or said[-200:]}")
    if not ours:
        settings()
    model, where = (MODEL, ROOT) if ours else (NAME, TRIAL)
    rate = float(re.search(r", eval rate ([\d.]+)", mentat(str(ROOT / "bench/remote/engine_probe.py"), model, cwd=where))[1])
    if rate < FLOOR["qwen3.8" if ours else "qwen4"]:
        raise ValueError(f"only {rate} tokens per second on this box")
    progress()


def settings():
    """Raises unless the server knows the table, and the model gets its own sampling and level."""
    mentat("-m", "mentat", "engine", "stop")  # the setup's server doesn't list it
    mentat("-m", "mentat", "engine", "start")
    if f"ple = {TABLE}" not in mentat("-c", "from mentat import engine; print((engine.DIR / 'models.ini').read_text())"):
        raise ValueError("the server doesn't know the model's table")
    asked = json.loads(mentat("-c", ASKS.replace("MODEL", repr(NAME)).replace("OTHER", repr("xhigh"))))
    if asked["effort"] != ENTRY["worker_effort"] or any(asked["sent"].get(k) != v for k, v in SAMPLING.items()):
        raise ValueError(f"the model would not get its settings: {asked}")
    if len(set(asked["prompts"])) != 2:
        raise ValueError("the model's template ignores the thinking level")


def add_model():
    """The trial entry, and the line for its table in the copy's preset."""
    catalog, engine = TRIAL / "src/mentat/model_sources.json", TRIAL / "src/mentat/engine.py"
    listed, code = json.loads(catalog.read_text()), engine.read_text()
    listed["models"][NAME] = ENTRY
    catalog.write_text(json.dumps(listed))
    if code.count(AFTER) != 1:
        raise ValueError("mentat's preset code has changed: the table's line has no place")
    engine.write_text(code.replace(AFTER, f"        if name == {NAME!r}:\n            out.append('ple = {TABLE}')\n{AFTER}"))


def fetch(speed, weights):
    speed["check"]()  # disk space, mentat's preset, the files' names and the line
    if speed["rented"]():  # there is no room for both
        engine = speed["mentat"]()[0]
        engine.stop()  # a file that is still loaded keeps its room
        for f in engine.files(MODEL).values():
            f.unlink()
    if (free := shutil.disk_usage(Path.home()).free / 1e9) < 37.8:  # the files are 37.3
        raise ValueError(f"only {free:.1f} GB of disk are free for the model and its runs")
    progress()
    weights.parent.mkdir(parents=True, exist_ok=True)
    end = speed["time"].monotonic() + speed["DOWNLOAD_S"]
    for name, dest in ((speed["FILES"]["model"], weights), (speed["FILES"]["ple"], TABLE)):
        part = dest.with_suffix(".part")
        speed["fetch"](name, part, end)
        part.replace(dest)
    progress()


def progress():
    """The box's watchdog takes a fresh setup.log as progress; without any for 45 minutes it destroys the box."""
    if os.path.exists("/root/setup.log"):
        os.utime("/root/setup.log")


ASKS = """
import json, urllib.request
from mentat import llamacpp, llm, sources
def ask(**more):
    return llamacpp.request(llm.body(MODEL, [dict(role="user", content="hi")], 32768, **more))
def prompt(body):
    req = urllib.request.Request(llamacpp.api() + "/apply-template", json.dumps(body).encode(), llamacpp.headers())
    with llamacpp._open(req, timeout=600) as r:
        return json.load(r)["prompt"]
effort = sources.worker_effort(MODEL)
print(json.dumps(dict(effort=effort, sent=ask(), prompts=[prompt(ask(effort=e)) for e in (OTHER, effort)])))
"""


def run(arm, task, seed, env, folder):
    from ladder import bench_run  # the script that runs this plan
    progress()
    args = ["--prs", "--limit", "1800", "--hang", "600", "--harness", str(TRIAL if arm == "qwen4" else ROOT)]
    return bench_run(SimpleNamespace(MODEL=NAME if arm == "qwen4" else MODEL, ARGS=args), arm, task, seed, env, folder)


def step(rows, part=PART):
    ends = {"steer_ends_run": "status"}
    told = "Seed, end, minutes: " + ", ".join(
        f"{r['task']} {r['seed']} {'pass' if r['pass'] else ends.get(r['category'], r['category'])} {r['wall_s'] / 60:.0f}" for r in rows)
    got = {task: [r["pass"] for r in rows if r["task"] == task] for task in PARTS[part]}
    if part.startswith("again"):
        return again(got, told, part)
    if part != "solid":
        if left := [task for task in got if not got[task]]:
            return "qwen4", left[0], 42
        new = [task for task in got if got[task][0]]
        return f"{len(new)} new in {part}{': ' if new else ''}{' '.join(new)}. {told}"
    broken = []
    for task, passed in got.items():
        if passed.count(False) == 2:
            broken.append(task)
            if len(broken) == 2:
                return f"Drop Qwen4 35B, two broken: {' '.join(broken)}. {told}"
        elif passed != [True] and passed.count(True) < 2:
            return "qwen4", task, 42 + len(passed)
    return f"{len(broken)} broken in solid{': ' if broken else ''}{' '.join(broken)}. {told}"


def again(got, told, part):
    """Round 2. Qwen4's card gives a task up at two fails, qwen3.8's at two passes: then it can't be won any more."""
    arm, seed, over = ("qwen4", 43, False) if part == "again-qwen4" else ("qwen3.8", 42, True)
    lost = [task for task in got if got[task].count(over) >= 2]
    if len(got) - len(lost) + LATER < 2 + BROKEN:
        return f"Drop Qwen4 35B, too few wins left after {part}: lost {' '.join(lost)}. {told}"
    for n in range(3):  # every task once, then again
        for task in got:
            if task not in lost and len(got[task]) == n:
                return arm, task, seed + n
    return f"{arm} passed {', '.join(f'{task} {got[task].count(True)} of {len(got[task])}' for task in got)}. {told}"
