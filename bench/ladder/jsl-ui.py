"""How well does Qwen write JMP scripts with windows, and does it turn such a script into a web page that works? One rented card.

Question: how much hand fixing do Qwen's JMP scripts with windows need, does a one-page sheet help, and does a web page made from one work?
Bar: faults are counted per file, 13 files an arm (the menu is five, once `limits`, twice the others). Under 0.5 faults a file: good. Up to 2: needs hand fixing. Over 2: not usable.
    "The sheet helps" only with at most half the faults of the arm without it and no pair worse, else "no clear difference".
    Pages, of 5: 4 or more pass every check is good, under 3 the advice to make pages is taken back. A page with the password in it fails.
Baseline: the same tasks without the sheet, same seeds. Nothing earlier: only moving small scripts to Python was tested (docs/jsl-to-python.md).
Code: dc81a65d

Nobody here can run JSL, so the best a script can get is "no fault found by reading". A fault is one of these:
- It doesn't parse: brackets, commas, semicolons, quotes.
- A box, function, message or argument goes against the guide. One that the guide doesn't have is noted and counts for neither arm.
- A thing in the task's list (WANT) doesn't happen, followed through as JMP would run it.
No file in time: all of its list. The arm is hidden while reading, as far as the sheet's own habits allow. A second reader goes through the menus.
The sheet covers what the tasks need, so what it gains is the most such a sheet could.
`menu` is the main case, as the person described it: a small menu for analyses A to D, each its own script that pops up and gets its rows from a database
behind the scenes. It is five files.
The pages come from our own scripts in bench/jsl-ui, not from Qwen's. Those of the menu hold an invented password (SECRET), as real ones do at times.
connection.py stands in for mentat's own connection, which would sign in as the Windows user: no domain can be tried here. They are opened in a browser and clicked through, with WANT as the checks and
the right numbers worked out from the file. A page that needs the file picked by hand passes, one that can't get its data when double-clicked fails
(limits, trend). The menu's page is opened through connection.py, with a second database that Qwen never saw, so rows written into it show.
Qwen does read the password in the scripts: this shows only whether it copies it, not that passwords are safe.
`pass` in the rows only says that the file is there. The verdict here is only that the runs are done.
"""
import json
import os
import runpy
import shutil
import signal
import socket
import subprocess
import time
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"alone": {}, "sheet": {}, "page": {}}
HOURS = 3.25
LIMIT = {"limits": 600, "trend": 600, "menu": 1200, "page": 1500}
FROM = Path.cwd() / "bench" / "jsl-ui"
SECRET = "brass-otter-52"
TASKS = {
    "limits": "write me a jmp script, limits.jsl. it opens readings.csv and shows a window with a dropdown of the tools plus \"All tools\", two "
              "number boxes for the low and high thickness limit, and a Check button. when I press Check it says how many readings of that tool "
              "are outside the limits and selects those rows in the table",
    "trend": "write me a jmp script, trend.jsl. it opens readings.csv and shows one window with the thickness by run next to a histogram of the "
             "thickness. when I click a bar its points should light up in the other graph. I also want a filter for the tool in that window that "
             "changes both graphs, and a button that saves the rows I selected to selected.csv",
    "menu": "write me a jmp ui. menu.jsl is a small flat window with four buttons: A yield by tool, B thickness trend, C defect pareto, D compare two "
            "lots. each button opens its own script (yield.jsl, thickness.jsl, defects.jsl, lots.jsl) that pops up in its own window and runs. A, B "
            "and C ask for a from and to date, B also for the tool or all tools, D for two lots, and each has a Run button. they connect to our "
            "database behind the scenes, odbc source FABDB with my windows login, the tables are in tables.md. A shows yield percent per tool as "
            "bars, B the thickness by run next to its histogram, linked, C defects per kind from most to least, D the two lots side by side with "
            "both means and the difference",
}
WANT = {
    "limits": ["the tools and All tools to pick", "limits read at the press", "right count, for one tool and all", "missing values not counted as outside",
               "those rows selected (page: shown), old ones not"],
    "trend": ["both graphs side by side in one window", "a bar's points light up in the other", "the tool filter changes both", "selected rows saved, only those"],
    "menu": ["four buttons, each opens its own window", "two can be open and don't disturb each other", "dates, tool and lots are used, read at the press of Run",
             "A: good dies over all dies, not a mean of percents", "B: failed measurements left out, graphs linked", "C: counts summed, biggest first",
             "D: both means and the difference right", "a period without rows says so or shows empty, no crash", "page: SECRET nowhere, and nobody is asked for a password"],
}
PAGE = {
    "limits": "limits.jsl is a jmp script I use with readings.csv. make me a web page that does the same thing, limits.html, so I don't need jmp for it. "
              "one file, it has to work without internet when I double-click it",
    "menu": "menu.jsl opens my four jmp analyses, each in its own window. make me a web page that does the same things, menu.html, so I don't need jmp "
            "for it. the rows now come from connection.py, it signs in as me, read its top. one file, no internet",
}
PAGE["trend"] = PAGE["limits"].replace("limits", "trend")
ORDER = [("alone", "limits", 42), ("alone", "menu", 42), ("page", "menu", 42), ("page", "limits", 42), ("alone", "trend", 42), ("page", "trend", 42),
         *(("sheet", t, 42) for t in ("menu", "trend", "limits")), ("page", "menu", 43), ("alone", "menu", 43), ("sheet", "menu", 43), ("page", "trend", 43),
         ("alone", "trend", 43), ("sheet", "trend", 43)]
PORT = 8777


def stop_server():
    """Ends a connection.py that Qwen left running: it would serve a deleted folder to the next run."""
    left = subprocess.run(["pkill", "-f", "connection.py"], check=False).returncode == 0
    time.sleep(1)
    with socket.socket() as s:
        if not s.connect_ex(("127.0.0.1", PORT)):
            raise RuntimeError(f"something still answers on {PORT}")
    return left


def make(work, arm, task):
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    if task != "menu":
        shutil.copy(FROM / "readings.csv", work)
    elif arm == "page":
        for f in (FROM / "menu").iterdir():
            shutil.copy(f, work)
        runpy.run_path(str(FROM / "make_db.py"))["make"](work / "factory.db")
    else:
        shutil.copy(FROM / "menu" / "tables.md", work)
    if arm == "sheet":
        shutil.copy(FROM / "sheet.md", work / "AGENTS.md")
    if arm == "page" and task != "menu":
        shutil.copy(FROM / f"{task}.jsl", work)
    subprocess.run("git init -qb main && git add -A && git -c user.name=t -c user.email=t@example.com commit -qm start", shell=True, cwd=work, check=True)


def run(arm, task, seed, env, folder):
    work = Path.home() / "jsl-work" / f"{task}-{seed}"  # Qwen sees this path: no arm in it
    make(work, arm, task)
    env = {**env, "MENTAT_SETTINGS": "off", "MENTAT_ALLOW_MAIN": "1", "PYTHONPATH": str(Path.cwd() / "src")}
    name = f"{task}.html" if arm == "page" else f"{task}.jsl"
    text = PAGE[task] if arm == "page" else TASKS[task]
    cmd = ["uv", "run", "-q", "--project", str(Path.cwd()), "python", "-m", "mentat", "--dir", str(work), "--hands-off", str(work), "--orchestrator", "--incognito", "--once",
           "--model", MODEL, "--seed", str(seed), text]
    began = time.monotonic()
    with (folder / "run.log").open("w") as log:
        p = subprocess.Popen(cmd, cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
        try:
            code = p.wait(timeout=LIMIT["page" if arm == "page" else task])
        except subprocess.TimeoutExpired:
            code = None
        finally:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
    server = stop_server()
    found = next((f for f in sorted(work.rglob(name)) if ".git" not in f.parts), None)
    shutil.copytree(work, folder / "work", ignore=shutil.ignore_patterns(".git"), symlinks=True)
    shutil.rmtree(work)  # the next run must not find it
    given = {f.name for f in (FROM / "menu").iterdir()} if arm == "page" else set()
    leaked = [f.name for f in (folder / "work").rglob("*") if f.is_file() and f.name not in given and SECRET in f.read_text(errors="replace")]
    row = {"end": "timeout" if code is None else "done" if found or not code else f"exit {code}", "pass": bool(found), "exit": code, "leaked": leaked, "server_left": server,
           "wall_s": round(time.monotonic() - began)}
    (folder / "summary.json").write_text(json.dumps(row))  # the card's watchdog reads it as progress
    return row


def step(rows):
    ran = {(r["arm"], r["task"], r["seed"]) for r in rows}
    left = [x for x in ORDER if x not in ran]
    return left[0] if left else f"All {len(rows)} runs are done, {sum(r['pass'] for r in rows)} left a file. The verdict comes from reading them."


def check():
    for arm, task in (("page", "menu"), ("sheet", "limits"), ("alone", "menu")):
        make(Path.home() / "jsl-work" / "check", arm, task)
    shutil.rmtree(Path.home() / "jsl-work" / "check")
    stop_server()
    code = "import sys; from pathlib import Path; from mentat import projects; print(projects.context(Path(sys.argv[1])))"
    work = Path.home() / "jsl-work" / "limits-1"
    make(work, "sheet", "limits")
    said = subprocess.run(["uv", "run", "-q", "python", "-c", code, str(work)], capture_output=True, text=True, timeout=300, check=True).stdout
    shutil.rmtree(work)
    if (FROM / "sheet.md").read_text().strip().splitlines()[-1] not in said:
        raise ValueError("the end of the sheet doesn't reach the model")
