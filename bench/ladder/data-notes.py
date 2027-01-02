"""Do answers about data keep to what was asked, and does their chart show what they say? (rule written Jan 1 2027, before any run; ends January 5 2027)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/data-notes.py -f code=FULL_COMMIT_ID -f run=data-notes -f tier=4060ti -f cap=1

Question: without the conductor's notes on a chat's first message about data, do fewer answers carry values that nobody asked for, and does nothing else get worse?
Bar: of 24 pairs, mentat as it is now is right in at least 5 more than before (pairs won minus pairs lost), and then at least 29 of the other 32 questions of seeds 7 and 8 are right.
     For the chart a verdict of its own: under at least 90% of 8 or more right answers that name a machine, the first chart compares the tools of that machine's step.
Baseline: mentat before the change, made on the card by taking the lines in UNDO out of a copy of src. On the 32 it had 31 (evals runs 53182990073 and 53195807606).
Code: 14eb345
Where the idea comes from: 60 saved practice answers (seeds 1, 7, 8) hold 7 misses. In 4 of them Qwen's thoughts quote the conductor's notes, which asked for more than the person did
("Report Ppk to 4 significant figures, plus mean, n, and sigma used"), so the ANSWER line had more values than wanted.

Part 1: the four questions where that happened or can, on practice seeds 9 to 14, both arms of a pair one after the other, taking turns at going first. A fail is the score's own (data_jobs.right).
Part 2: the 16 other questions of seeds 7 and 8, only as it is now.
"No" as soon as 5 can't be reached any more, or with the 4th miss in part 2: the lines go out again, and nothing switched off stays behind.
"Yes": they stay. Seeds 42 and up are never touched.
The chart's verdict (erg/why.py) is told beside it and counts alone: "chart no" takes that change out, whatever the notes did. With fewer than 8 answers it is open.
Result (Jan 2 2027, evals run 53219494226, commit 7a7c946f, $0.17): yes. 18 of 24 pairs right now, 10 before (+8); 31 of the 32 others; the first chart shows the named machine in 8 of 8, 2 of 3 before. Both stay.
What it can't say: the four questions were picked because they failed, so their gain isn't the score's gain. By Fable's simulation a useless change passes in 3 to 8%,
one that lifts them from 67% to 92% right in 72%, a smaller gain in under half: a "No" can end a change that helps a little.
"""
import json
import runpy
import shutil
import subprocess
import time
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"before": {}, "now": {}}
HOURS = 2.5
SEEDS, AGAIN = range(9, 15), (7, 8)
JOBS = ("ppk", "no-gap", "cause-1", "cause-2")
NEED, LEAST, CHARTS = 5, 29, 8
STEPS = {"G": "granulator", "D": "dryer", "P": "press", "C": "coater"}
UNDO = (("orchestrator.py", "        if not self.recent_history() and about_data(self.messages, self.root):\n            return \"\"\n", ""),
        ("erg/why.py", "    said.shows = _shows(d, clear, moved, about, table, ask)\n", ""))
MADE, BEFORE = Path.home() / "data-notes", Path.home() / "src-before"
TRUTH = ["uv", "run", "--no-project", "-q", "--with", "scipy==1.16.3", "--with", "statsmodels==0.14.6", "--with", "pandas==2.3.3", "python"]
WANT = {}


def names():
    """Part 2's questions, in the order of their files."""
    return sorted(set(WANT[AGAIN[0]]) - set(JOBS))


def check():
    for seed in (*SEEDS, *AGAIN):
        subprocess.run([*TRUTH, "bench/data_jobs.py", str(seed), str(MADE / str(seed))], check=True)
        f = MADE / str(seed) / "jobs.json"
        WANT[seed] = json.loads(f.read_text())
        f.unlink()  # the commands that mentat runs can read every folder
    shutil.rmtree(BEFORE, ignore_errors=True)
    shutil.copytree("src", BEFORE)
    for name, now, was in UNDO:
        f = BEFORE / "mentat" / name
        text = f.read_text()
        if text.count(now) != 1:
            raise ValueError(f"{name} doesn't hold what the change added")
        f.write_text(text.replace(now, was))


def first_chart(log):
    """What the first chart under the last answer shows."""
    said = [json.loads(x) for x in log.splitlines() if x.startswith('{"type": "done"')]
    charts = said[-1].get("charts") if said else None
    return charts[0]["what"] if charts else None


def run(arm, task, seed, env, folder):
    job, work, began = WANT[seed][task], Path.home() / "data-work" / f"{task}-{seed}", time.monotonic()  # Qwen is told this path, so it doesn't name the arm
    shutil.rmtree(work, ignore_errors=True)
    shutil.copytree(MADE / str(seed) / task, work)
    subprocess.run("git init -qb main && git add -A && git -c user.name=t -c user.email=t@example.com commit -qm data", shell=True, cwd=work, check=True)
    talk = runpy.run_path("bench/ladder/data-demo.py")["talk"]
    talk.__globals__["ASKS"] = (job["ask"],)
    with (folder / "run.log").open("w") as log:
        end, said, wrote, asked = talk(work, {**env, "PYTHONPATH": str(BEFORE if arm == "before" else Path.cwd() / "src"), "MENTAT_ALLOW_MAIN": "1"}, seed, log)
    shutil.move(work, folder / "work")
    right, texts = runpy.run_path("bench/data_jobs.py")["right"], [x[-1] for x in (said, wrote) if x]
    row = {"end": "done" if end in ("gave up", "timeout") else end, "pass": end == "done" and any(right(t, job["want"]) for t in texts), "chart": first_chart((folder / "run.log").read_text()),
           "want": job["want"], "said": [t.split("ANSWER")[-1][:80] for t in texts], "wall_s": round(time.monotonic() - began)}
    (folder / "summary.json").write_text(json.dumps(row | {"texts": texts, "asked": asked}))  # the card's watchdog reads it as progress
    return row


def shows(row):
    """Whether the chart compares the tools of the step that holds the named machine."""
    d = row["chart"] or {}
    return d.get("chart") == "compare" and d.get("group") == STEPS[row["want"][0][0]]


def step(rows):
    did = {(r["arm"], r["task"], r["seed"]): r for r in rows}
    pairs = [(t, s) for s in SEEDS for t in JOBS]
    both = [p for p in pairs if all((a, *p) in did for a in ARMS)]
    ahead = sum(did["now", *p]["pass"] - did["before", *p]["pass"] for p in both)
    part2 = [r for r in rows if r["seed"] in AGAIN]
    missed = sum(not r["pass"] for r in part2)
    named = {a: [shows(did[a, t, s]) for t, s in both if t.startswith("cause") and did[a, t, s]["pass"]] for a in ARMS}
    shown = named["now"]
    chart = "chart open" if len(shown) < CHARTS else "chart yes" if sum(shown) >= 0.9 * len(shown) else "chart no"
    charts = f"{chart}, charts that show the named machine: " + ", ".join(f"{a} {sum(x)} of {len(x)}" for a, x in named.items())
    of = len(AGAIN) * len(names())
    told = f"{ahead:+} over {len(both)} pairs; {charts}; seeds 7 and 8: {len(part2) - missed} of {len(part2)}"
    if ahead + len(pairs) - len(both) < NEED:
        return f"No: {told}"
    for i, p in enumerate(pairs):
        for a in sorted(ARMS, reverse=bool(i % 2)):
            if (a, *p) not in did:
                return a, *p
    if missed > of - LEAST:
        return f"No: {told}"
    for s in AGAIN:
        for t in names():
            if ("now", t, s) not in did:
                return "now", t, s
    return f"Yes: {told}"
