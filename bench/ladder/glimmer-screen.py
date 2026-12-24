"""Does Muse Glimmer 1.5 solve coding tasks that Qwen never solved? (written Dec 24 2026, before any run)

    python3 bench/remote/vast.py run --tier 4060ti ... --ladder bench/ladder/glimmer-screen.py

Step 1 after glimmer-speed.py, which took Unsloth's UD-Q3_K_XL. Only Glimmer runs here, seed 42, 30 minutes a task as always.
- pr204 first, an easy task: Qwen passed it on all three seeds. Glimmer gets seeds 42 and 43 for it, and is dropped if it fails both.
- Then the seven tasks below, in number order. Qwen has three finished runs of each on llama.cpp and has never passed one, there or
  on the older engine. Two passes: it goes on to a repeat against Qwen, on more seeds. Two passes out of reach: dropped.
A timeout is a fail, and there is no second try at another thinking level. Passing here proves nothing yet: one seed, and Qwen's runs are
from before its worker moved to medium, so the repeat needs new ones of Qwen, on one commit. "No verdict" (a broken box, a model under 15
tokens a second, out of time) allows one new box. A second one ends the test: broken, no score.

mentat gets no entry for the model. The run uses a copy of this commit with one added beside it, so nothing has to be taken out again.
Glimmer gets its maker's sampling, and thinks as Qwen does in mentat: the worker at medium, the conductor at the model's own level.
"""
import json
import os
import re
import runpy
import statistics
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

MODEL = "qwen3.8:27b-q3"  # what the box's setup installs
ARMS = {"glimmer": {}}
HOURS = 3.75  # a job ends after 5 hours
FLOOR = 15  # tokens per second; the speed test measured 18.4
EASY, NEW, NEED = "pr204", ("pr143", "pr146", "pr210", "pr248", "pr250", "pr332", "pr342"), 2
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
    speed = runpy.run_path(str(ROOT / "bench/ladder/glimmer-speed.py"))
    if not TRIAL.exists():
        subprocess.run(["git", "worktree", "add", "-q", "--detach", str(TRIAL)], cwd=ROOT, check=True)
    catalog = TRIAL / "src/mentat/model_sources.json"
    listed = json.loads(catalog.read_text())
    listed["models"][NAME] = ENTRY
    catalog.write_text(json.dumps(listed))
    (TRIAL / "src/mentat/modelfiles/muse-glimmer.Modelfile").write_text(SETTINGS)
    grading = subprocess.Popen([sys.executable, "bench/selfhost/run.py", "--prs", "--selftest", "--only", ",".join((EASY, *NEW))], cwd=ROOT,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)  # beside the download: can this box grade them?
    weights = Path(mentat("-c", f"from mentat import engine; print(engine._folder({NAME!r}))").strip()) / "weights.gguf"
    if not weights.exists():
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
    asked = json.loads(mentat("-c", ASKS))
    want = {"temperature": 1, "top_k": 64, "top_p": 0.95, "min_p": 0, "repeat_penalty": 1}
    if asked["effort"] != "medium" or any(asked["sent"].get(k) != v for k, v in want.items()):
        raise ValueError(f"the model would not get its settings: {asked}")
    if len(set(asked["prompts"])) != 2:
        raise ValueError("the model's template ignores the thinking level")
    rate = float(re.search(r", eval rate ([\d.]+)", mentat(str(ROOT / "bench/remote/engine_probe.py"), NAME))[1])
    if rate < FLOOR:
        raise ValueError(f"only {rate} tokens per second on this box")
    if (seen := Path("/root/setup.log")).exists():
        os.utime(seen)  # the box's watchdog: the first task gets its own 45 minutes


ASKS = f"""
import json, urllib.request
from mentat import llamacpp, llm, sources
def ask(**more):
    return llamacpp.request(llm.body({NAME!r}, [dict(role="user", content="hi")], 32768, **more))
def prompt(body):
    req = urllib.request.Request(llamacpp.api() + "/apply-template", json.dumps(body).encode(), llamacpp.headers())
    with llamacpp._open(req, timeout=600) as r:
        return json.load(r)["prompt"]
effort = sources.worker_effort({NAME!r})
print(json.dumps(dict(effort=effort, sent=ask(), prompts=[prompt(ask(effort=e)) for e in ("low", effort)])))
"""


def run(arm, task, seed, env, folder):
    from ladder import bench_run  # the script that runs this plan
    args = ["--prs", "--limit", "1800", "--hang", "600", "--harness", str(TRIAL)]
    return bench_run(SimpleNamespace(MODEL=NAME, ARGS=args), arm, task, seed, env, folder)


def step(rows):
    got = {(r["task"], r["seed"]): r for r in rows}
    told = ", ".join(f"{t} {'pass' if r['pass'] else r['category']} {r['wall_s'] / 60:.0f} min" for (t, _), r in got.items())
    if rows:
        told += f". {statistics.median(r['tok_s'] for r in rows):.0f} tokens/s"
    for seed in (42, 43):
        if (EASY, seed) not in got:
            return "glimmer", EASY, seed
        if got[EASY, seed]["pass"]:
            break
    else:
        return f"Drop Muse Glimmer 1.5: it failed an easy task twice. {told}"
    left = [t for t in NEW if (t, 42) not in got]
    won = sum(got[t, 42]["pass"] for t in NEW if t not in left)
    if won >= NEED:
        return f"Go on with Muse Glimmer 1.5: repeat its {won} wins against Qwen. {told}"
    if won + len(left) < NEED:
        return f"Drop Muse Glimmer 1.5: {won} of {len(NEW) - len(left)} new tasks solved, {NEED} are out of reach. {told}"
    return "glimmer", left[0], 42
