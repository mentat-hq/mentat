"""Can mentat finish work on a server without a graphics card? (rule by Fable, Dec 25 2026, before any run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/cpu-tasks.py -f run=cpu-tasks -f tier=cores -f model=qwen3.5:4b -f cap=0.29

The model of mentat's CPU tier, on the rented machine's processors only: its card is hidden from the engine. Same six small tasks as on
Dec 18 2026, when none ended before a time limit (docs/self-hosting-benchmark.md, "Hardware tiers"). On a small card the model passed 3 of them.
A task gets 30 minutes and fails after 15 silent ones. An error or a hang is a fail here, since slowness is what is tested.
- Two passes: "Works".
- Two of the first three out of time, an hour of tasks without two passes, or two passes out of reach: "Doesn't work".
- Not with fewer than 12 real cores free for us: the machine is given back. A failure on time with fewer than 16 decides nothing.
Before that, a fresh prompt of about 7,500 tokens (a worker's first one) and a reply of 300 are timed three ways: "today" with llama.cpp's own
thread count, "cores" with one thread per real core we may use, "split" reading with those and writing with at most 10 on one socket. A
container's CPU limit makes the first two differ. New flags are worth building if they save 15% of the time. The tasks run with "cores",
which is what llama.cpp picks by itself on a server of our own.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

MODEL = "qwen3.5:4b"
ARMS = {"cpu": {}}
HOURS = 1.5  # no task starts later: an hour of tasks, and the checks before them
TASKS = ["dots-amber", "env-local", "retry-tooltip", "reviewer-star-bullets", "test-env-file", "plan-checkbox"]
LIMIT, HANG, TOTAL, NEED, LEAST, ENOUGH = 1800, 900, 3600, 2, 12, 16
SAID = Path(sys.argv[sys.argv.index("--out") + 1]) / "machine.json" if "--out" in sys.argv else Path("machine.json")
START = """
import sys
from mentat import engine
flags, made = "".join(x + "\\n" for x in sys.argv[1:]), engine.preset
engine.preset = lambda *a: made(*a).replace("[*]\\n", "[*]\\n" + flags, 1)
engine.stop()
print(engine.start(60))
"""
TIME = """
import json, sys, urllib.request
from pathlib import Path
from mentat import llamacpp
text = "Say what this file does.\\n" + Path("src/mentat/approvals.py").read_text()[:26400]
body = {"model": sys.argv[1], "max_tokens": 300, "messages": [{"role": "user", "content": text}]}
ask = urllib.request.Request(llamacpp.api() + "/v1/chat/completions", json.dumps(body).encode(), llamacpp.headers())
with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(ask, timeout=480) as r:
    t = json.load(r)["timings"]
print(json.dumps([round((t["prompt_ms"] + t["predicted_ms"]) / 1000), round(t["prompt_per_second"]), round(t["predicted_per_second"], 1), t["prompt_n"]]))
"""


def cores(cpu=Path("/sys/devices/system/cpu"), limit=Path("/sys/fs/cgroup/cpu.max"), allowed=None):
    """(real cores of the machine, real cores we may use): the container's limit counts hyperthreads."""
    siblings = {n: (cpu / f"cpu{n}/topology/thread_siblings_list").read_text().strip()
                for n in range(4096) if (cpu / f"cpu{n}/topology/thread_siblings_list").exists()}
    real = len(set(siblings.values()))
    ours = [n for n in (allowed or os.sched_getaffinity(0)) if n in siblings]
    may = len({siblings[n] for n in ours})
    quota, _, period = limit.read_text().partition(" ") if limit.exists() else ("max", "", "")
    if quota != "max":
        may = min(may, int(int(quota) / int(period) * real / len(siblings)))
    return real, may


def check():
    env = {k: v for k, v in os.environ.items() if not k.startswith("MENTAT_")} | {
        "MENTAT_HW": "cpu", "CUDA_VISIBLE_DEVICES": "", "PYTHONPATH": "src"}  # a card runs this with its own python, which has no mentat
    real, may = cores()
    if may < LEAST:
        raise ValueError(f"only {may} real cores for us, the test needs {LEAST}")
    name = re.search(r"model name\s*: (.*)", Path("/proc/cpuinfo").read_text())[1]
    sockets = {p.read_text() for p in Path("/sys/devices/system/cpu").glob("cpu[0-9]*/topology/physical_package_id")}
    said = {"real": real, "ours": may, "sockets": len(sockets), "name": re.sub(r"\(R\)|\(TM\)|CPU|Processor", "", name)[:30]}
    write = min(10, may, real // max(1, len(sockets)))
    ways = {"today": [], "split": [f"threads = {write}", f"threads-batch = {may}"], "cores": [f"threads = {may}"]}  # the last one stays on
    for way, flags in ways.items():
        up = subprocess.run([sys.executable, "-c", START, *flags], env=env, capture_output=True, text=True)
        if up.returncode:
            raise ValueError(f"the engine did not start: {up.stderr[-200:]}")
        got = subprocess.run([sys.executable, "-c", TIME, MODEL], env=env, capture_output=True, text=True)
        said[way] = json.loads(got.stdout) if not got.returncode else None  # over 8 minutes: too slow to time
    if said["cores"] is None:
        raise ValueError(f"no answer from the processor in 8 minutes: {got.stderr[-200:]}")
    if shutil.which("nvidia-smi"):
        used = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout
        if any(x.isdigit() and int(x) > 1000 for x in used.split()):
            raise ValueError("the model is on the graphics card")
    SAID.write_text(json.dumps(said))


def step(rows, ours=None):
    passed, late = sum(bool(r["pass"]) for r in rows), sum(r["how"] != "done" for r in rows)
    m = json.loads(SAID.read_text()) if SAID.exists() else {}
    ours = ours or m.get("ours", 0)
    speeds = " ".join(f"{w} {'{} s (read {}, write {})'.format(*m[w][:3]) if m[w] else 'over 480 s'}" for w in ("today", "cores", "split") if w in m)
    facts = f"{passed} of {len(rows)} passed, {late} out of time; {ours} of {m.get('real')} cores, {m.get('sockets')} sockets, {m.get('name')}; {speeds}"
    if passed >= NEED:
        return f"Works: {facts}"
    slow = (len(rows) == 3 and late >= 2) or sum(r["wall_s"] for r in rows) >= TOTAL
    if slow and ours < ENOUGH:
        return f"Undecided, too few cores: {facts}"
    if slow or passed + len(TASKS) - len(rows) < NEED:
        return f"Doesn't work: {facts}"
    return "cpu", TASKS[len(rows)], 42


def run(arm, task, seed, env, folder):
    from ladder import bench_run  # the script that runs this plan
    args = ["--hardware", "cpu", "--limit", str(LIMIT), "--hang", str(HANG), "--no-steer"]
    (folder / "summary.json").write_text("{}")  # the card's watchdog reads it as progress; run.py replaces it
    row = bench_run(SimpleNamespace(MODEL=MODEL, ARGS=args), arm, task, seed, env, folder)
    how = row["end"].split()[0]  # "timeout without a single timed reply" is a timeout too
    return {**row, "end": "done", "how": how} if how in ("done", "timeout", "hang", "error") else row
