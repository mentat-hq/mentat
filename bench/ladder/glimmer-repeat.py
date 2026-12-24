"""Does Muse Glimmer 1.5 really beat Qwen on coding tasks? The repeat, on several cards at once (written Dec 24 2026, before any run)

    python3 bench/remote/vast.py run --tier 4060ti --run NAME-PART ... --ladder bench/ladder/glimmer-repeat.py

Step 2. In step 1 (glimmer-screen.py, evals run 51596168766, seed 42) Glimmer passed pr204, an easy task, and pr143 and pr210, which Qwen had
never passed. It failed pr146. The rule set before that: tasks won minus tasks broken must be at least 2. "Solved" is 2 of 3 seeds.
- A win: Glimmer solves pr143 or pr210 on seeds 43 to 45, and Qwen, as mentat runs it today, doesn't on 42 to 44. The pass on seed 42
  doesn't count: it is why the task was picked, and it ran on older code.
- Broken: Glimmer doesn't solve one of the five other tasks that Qwen solves. A pass on seed 42 is enough to keep one.
Each win that is lost and each broken task is a loss. The four PARTS run on a card each, named by the end of the run's name.
- No loss in any part: it earns a full round of all 21 tasks against Qwen.
- One loss in all: step 1 goes on once with pr248, pr250, pr332 and pr342, if the model's $2.50 still covers it.
- Two: dropped, and what still runs is cancelled. A part stops at two by itself.
A timeout (30 minutes) is a fail. "No verdict" (a broken box, a slow card, out of time) allows one new box, for one of the parts.
Changed the same day: glimmer-b and qwen-143 each got a box that broke before its first task, so both get one new box, and no part a third.

mentat gets no entry for the model. The run uses a copy of this commit with one added beside it, so nothing has to be taken out again.
Glimmer gets its maker's sampling, and thinks as Qwen does in mentat: the worker at medium, the conductor at the model's own level.
"""
import json
import os
import re
import runpy
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

MODEL = "qwen3.8:27b-q3"  # what the box's setup installs
ARMS = {"glimmer": {}, "qwen": {}}
HOURS = 2.5
FLOOR = {"glimmer": 16, "qwen": 25}  # tokens per second: 15% under step 1's 19, and the speed test's own floor for Qwen
WINS = ("pr143", "pr210")
PARTS = {"glimmer-a": ("pr143", "pr210", "pr326"), "glimmer-b": ("pr201", "pr206", "pr264", "pr261"), "qwen-143": ("pr143",), "qwen-210": ("pr210",)}
OUT = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else ""
PART = "-".join(Path(OUT).name.split("-")[-2:])  # the folder has the run's name
NAME = "muse-glimmer-1.5:30b-q3"
ENTRY = {"uses": "trial", "modelfile": "muse-glimmer", "worker_effort": "medium"}
SETTINGS = "PARAMETER min_p 0\nPARAMETER repeat_penalty 1\nPARAMETER temperature 1\nPARAMETER top_k 64\nPARAMETER top_p 0.95\n"
ROOT, TRIAL = Path.cwd(), Path.home() / "glimmer-mentat"


def mentat(*args):
    """The copy's own mentat. Raises when it fails."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("MENTAT_")} | {"PYTHONPATH": str(TRIAL / "src")}
    r = subprocess.run([sys.executable, *args], cwd=TRIAL, env=env, capture_output=True, text=True, timeout=900, check=False)
    if r.returncode:
        raise ValueError(f"{args[-1][:40]}: {(r.stdout + r.stderr)[-200:].strip()}")
    return r.stdout


def check():
    """Builds the copy, fetches the model, and checks that the model gets what the text above says."""
    arm, tasks = PART.split("-")[0], PARTS[PART]
    model, other = (NAME, "low") if arm == "glimmer" else (MODEL, "")  # Qwen's template says xhigh when nothing is sent
    speed = runpy.run_path(str(ROOT / "bench/ladder/glimmer-speed.py"))
    if not TRIAL.exists():
        subprocess.run(["git", "worktree", "add", "-q", "--detach", str(TRIAL)], cwd=ROOT, check=True)
    catalog = TRIAL / "src/mentat/model_sources.json"
    listed = json.loads(catalog.read_text())
    listed["models"][NAME] = ENTRY
    catalog.write_text(json.dumps(listed))
    (TRIAL / "src/mentat/modelfiles/muse-glimmer.Modelfile").write_text(SETTINGS)
    grading = subprocess.Popen([sys.executable, "bench/selfhost/run.py", "--prs", "--selftest", "--only", ",".join(tasks)], cwd=ROOT,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)  # beside the download: can this box grade them?
    weights = Path(mentat("-c", f"from mentat import engine; print(engine._folder({NAME!r}))").strip()) / "weights.gguf"
    if arm == "glimmer" and not weights.exists():
        speed["check"]()  # disk space, mentat's preset and the file's name
        weights.parent.mkdir(parents=True, exist_ok=True)
        part = weights.with_suffix(".part")
        speed["fetch"](*speed["COPIES"]["ud-q3-k-xl"], part)
        part.replace(weights)
    said = grading.communicate(timeout=1200)[0]
    if grading.returncode:
        bad = re.findall(r"^BAD +(\w+)", said, re.MULTILINE)
        raise ValueError(f"this box can't grade {' '.join(bad) or said[-200:]}")
    mentat("-m", "mentat", "engine", "stop")  # the setup's server doesn't list it
    mentat("-m", "mentat", "engine", "start")
    asked = json.loads(mentat("-c", ASKS.replace("MODEL", repr(model)).replace("OTHER", repr(other))))
    want = {"temperature": 1, "top_k": 64, "top_p": 0.95, "min_p": 0, "repeat_penalty": 1} if arm == "glimmer" else {}
    if asked["effort"] != "medium" or any(asked["sent"].get(k) != v for k, v in want.items()):
        raise ValueError(f"the model would not get its settings: {asked}")
    if len(set(asked["prompts"])) != 2:
        raise ValueError("the model's template ignores the thinking level")
    rate = float(re.search(r", eval rate ([\d.]+)", mentat(str(ROOT / "bench/remote/engine_probe.py"), model))[1])
    if rate < FLOOR[arm]:
        raise ValueError(f"only {rate} tokens per second on this box")
    if (seen := Path("/root/setup.log")).exists():
        os.utime(seen)  # the box's watchdog: the first task gets its own 45 minutes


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
    args = ["--prs", "--limit", "1800", "--hang", "600", "--harness", str(TRIAL)]
    return bench_run(SimpleNamespace(MODEL=NAME if arm == "glimmer" else MODEL, ARGS=args), arm, task, seed, env, folder)


def step(rows, part=PART):
    arm = part.split("-")[0]
    told = ", ".join(f"{r['task']} {r['seed']} {'pass' if r['pass'] else r['category']} {r['wall_s'] / 60:.0f} min" for r in rows)
    lost = []
    for task in PARTS[part]:
        win = arm == "glimmer" and task in WINS
        got = {r["seed"]: r["pass"] for r in rows if r["task"] == task}
        passed, failed = sum(got.values()), len(got) - sum(got.values())
        kept = arm == "glimmer" and not win and got.get(42)
        if passed < 2 and failed < 2 and not kept:
            return arm, task, (43 if win else 42) + len(got)
        if passed == 2 if arm == "qwen" else failed == 2:
            lost.append(task)
        if len(lost) == 2:
            break
    said = ["No loss", "One loss", "Drop Muse Glimmer 1.5, two losses"][len(lost)]
    return f"{said} in {part}{': ' if lost else ''}{' '.join(lost)}. {told}"
