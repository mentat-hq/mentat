"""Can Qwen carry the demo's tour? (#741; the bar was set Dec 23 2026, before any run)

    python3 bench/remote/vast.py run --tier 4060ti ... --ladder bench/ladder/demo-tour.py

Each run is `mentat demo --test`: a fresh copy of the shop, three reported bugs, one retry about what is still wrong.
Up to 20 runs, seeds 1 to 20, one arm, on an RTX 4060 Ti 16 GB. A run passes with 3 of 3 fixed after at most one retry.
- Stop, the tour isn't built on this model: under 10 of 20 pass, or the first message takes over 5 minutes (median), or
  any run breaks the shop's own tests, also if the retry repairs them, or a run has to be killed because it never ends.
- Build it: 16 or more pass and that median is under 3 minutes. Only this verdict needs all 20 runs.
- Anything between: fix the commonest failure first.
A first message that failed, was stopped or ran into its 10 minute limit counts as 10 minutes. "Stop" comes as soon as the runs
left can't change it. The FREESHIP step isn't measured. Without a reviewer, because mentat is losing it
(decided Dec 24, before any run counted). No second try for a better score.
"""
import json
import os
import re
import signal
import statistics
import subprocess
import time
from collections import Counter
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"demo": {}}
RUNS = 20
LIMIT = 600  # seconds a message, demo.py's own
HOURS = 3.75  # a job ends after 5 hours: 30 minutes of setup, and a last run of 25
ENGINE_LOG = Path.home() / ".local/share/mentat/engine/server.log"
FIRST = re.compile(r"^first try: (?:(\d) of 3 fixed(, broke the shop's tests)?|(.*?)), (\d+\.\d) minutes", re.M | re.S)
LAST = re.compile(r"^(\d) of 3 fixed, \d", re.M)


def read(text, code):
    """A row from what the test printed. Exit 2: mentat never got to work, so the run is void."""
    first, last = FIRST.search(text), LAST.search(text)
    if code == 2 or not first or not last or "for up to 10 minutes a message" not in text:
        return {"end": f"no score, exit {code}: {text[-200:].strip()}"}
    broke = bool(first[2]) or "\n  broken " in text
    return {"end": "done", "pass": code == 0, "first_fixed": int(first[1] or 0), "fixed": int(last[1]), "broke": broke,
            "first_s": LIMIT if first[1] is None else round(float(first[4]) * 60), "missed": re.findall(r"^  not fixed  (.+)", text, re.M)}


def run(arm, task, seed, env, folder):
    row = measure(env, folder, Path.cwd())
    if row["end"] != "done" and ENGINE_LOG.is_file():  # the reason, when the model server fell over
        (folder / "server.log").write_text(ENGINE_LOG.read_text(errors="replace")[-100_000:])
    (folder / "summary.json").write_text(json.dumps(row))  # the box's watchdog reads it as progress
    return row


def measure(env, folder, here):
    probe = ["uv", "run", "-q", "python", "bench/remote/engine_probe.py", MODEL]  # also loads the model, so no run pays for that
    try:
        said = subprocess.run(probe, cwd=here, env=env, capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        return {"end": "no speed: the probe timed out"}
    (folder / "probe.txt").write_text(said.stdout + said.stderr)
    speed = re.search(r", eval rate ([\d.]+)", said.stdout)
    if not speed:
        return {"end": f"no speed: {(said.stdout + said.stderr)[-200:].strip()}"}
    began = time.monotonic()
    with (folder / "run.log").open("w") as log:
        p = subprocess.Popen(["uv", "run", "-q", "mentat", "demo", "--test", "--model", MODEL], cwd=here, env=env,
                             stdout=log, stderr=log, start_new_session=True)
        try:
            code = p.wait(timeout=2 * LIMIT + 300)
        except subprocess.TimeoutExpired:
            code = None
        finally:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
    text = (folder / "run.log").read_text(errors="replace")
    row = {"end": "timeout", "pass": False, "first_s": LIMIT, "broke": False, "missed": []} if code is None else read(text, code)
    return {**row, "tok_s": float(speed[1]), "wall_s": round(time.monotonic() - began)}


def middle(rows, rest):
    return statistics.median([r["first_s"] for r in rows] + [rest] * (RUNS - len(rows)))


def step(rows):
    n, passed = len(rows), sum(r["pass"] for r in rows)
    left = RUNS - n
    says = f"{passed} of {n} runs fixed all three"
    if n:
        says += (f", first message {statistics.median([r['first_s'] for r in rows]) / 60:.1f} minutes (median), "
                 f"{statistics.median([r['tok_s'] for r in rows]):.0f} tokens/s, {sum(r['pass'] and r['first_fixed'] < 3 for r in rows)} by the "
                 f"retry, {sum(r['first_s'] == LIMIT for r in rows)} first messages failed")
        for what, times in Counter(m for r in rows for m in r["missed"]).most_common():
            says += f", {times} missed {what[:30]}"
    if any(r["broke"] for r in rows):
        return f"Stop: seed {next(r['seed'] for r in rows if r['broke'])} broke the shop's own tests. {says}"
    if any(r["end"] == "timeout" for r in rows):
        return f"Stop: a run never ended. {says}"
    if passed + left < 10:
        return f"Stop: too few can pass. {says}"
    if middle(rows, 0) > 300:
        return f"Stop: too slow. {says}"
    if n < RUNS:
        return "demo", "shop", n + 1
    return f"{'Build it' if passed >= 16 and middle(rows, 0) < 180 else 'Fix the commonest failure first'}. {says}"


def check():
    from_repo = Path("src/mentat/demo.py")
    if not from_repo.is_file() or "One retry." not in from_repo.read_text():
        raise ValueError("start it in a checkout whose demo --test sends one retry")
