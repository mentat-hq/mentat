"""How good is today's mentat at web pages and slides? (rule written Dec 28 2026, before any run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/pages-slides.py -f code=BRANCH -f run=pages-slides -f tier=4060ti -f cap=1

Six requests that a person would type (ASKS), seeds 42 and 43, nothing about mentat changed. bench/page_look.py opens each page in Chromium at 1366 and 390
wide: does it load without errors, does everything fit, does a real click or slider do its job. `clean` means it found nothing.
Then Fable looks at every picture: send as is, five-minute fix, or no.
- simple (idea, year), 4 runs: works when 4 are clean and Fable would send 3 as they are.
- live (parts, loan), 4 runs: works when 2 are clean.
- deck (slides as a web page), 2 runs: works when both are clean.
- pptx, 2 runs: information only. This file counts its slides and boxes outside a slide; the pictures are made later with LibreOffice.
What follows: all three work: one line in the docs. Only simple works: tell Qwen how to build a page, let code look at the result, and run the failed ones
again; under 2 more clean ones, drop it. Simple doesn't work: not a use on a 16 GB card. mentat changes only after the person's word.
It stops early once 3 of the first 4 (simple) aren't clean. A run ends after 20 minutes, which is a fail.
pandas and python-pptx are there, which mentat doesn't bring itself. A page is served from this machine; one that breaks when opened with a double click gets a note, and the reader counts it as a
five-minute fix at best. Whoever reads the verdict checks each "not clean" against its picture first.
"""
import contextlib
import csv
import json
import os
import queue
import random
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"today": {}}
HOURS = 3.5
LIMIT = 1200
VENV, EYES = Path.home() / "page-venv", Path.home() / "eyes-venv"  # Qwen's, and the grader's, which Qwen isn't told about
NOTES = """# Paper checklists

- 14 machines, 3 shifts, one paper checklist per machine and shift
- typing them up takes 6 hours a week
- in October 9% of the sheets had a missing or unreadable entry
- two late finds this year: a worn seal (4 days late) and a loose guard (2 days late)
- trial on 2 machines in November: missing entries fell to 1%, and a shift lead saw a problem within minutes
- 8 rugged tablets cost 5,200 dollars, the software 90 dollars a month
- people worry about gloves, dirt and dead batteries
- ask: approve a 3 month rollout to all 14 machines, starting in February
"""
TALK = " for monday, about 8 slides: why we should move from paper checklists to tablets on the shop floor. my notes are in notes.md"
ASKS = {
    "idea": "i need a web page that shows this idea: a tool library for our neighborhood, people borrow drills and ladders instead of everybody buying their own."
            " how it works, why its worth it, and how to join",
    "year": "make a web page from sales.csv that shows my boss how the year went, with a chart",
    "parts": "make a web page from parts.csv where i can search for a part and filter by supplier",
    "loan": "i need a web page that explains what a loan really costs, with sliders for the amount, the interest and the years, and the monthly payment changes when i move them",
    "deck": "make me slides as a web page" + TALK,
    "pptx": "make me a powerpoint" + TALK,
}
ORDER = [(t, s) for t in ("idea", "year") for s in (42, 43)] + [(t, s) for s in (42, 43) for t in ("parts", "loan", "deck", "pptx")]
KIND = {"idea": "page", "year": "page", "parts": "table", "loan": "loan", "deck": "deck"}
PPTX = """import json, sys
from pptx import Presentation
p = Presentation(sys.argv[1])
off = [i + 1 for i, s in enumerate(p.slides) for b in s.shapes if b.left is not None and (b.left < -9999 or b.top < -9999 or b.left + b.width > p.slide_width + 9999 or b.top + b.height > p.slide_height + 9999)]
print(json.dumps({"slides": len(p.slides), "off": sorted(set(off))}))
"""


def files(work, seed):
    r = random.Random(f"pages {seed}")
    (work / "notes.md").write_text(NOTES)
    with (work / "sales.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(("month", "region", "revenue_usd", "orders"))
        for i in range(12):
            for region, base in (("North", 42000), ("South", 31000), ("West", 24000)):
                money = round(base * (1 + 0.025 * i) * (0.7 if region == "South" and i in (6, 7) else 1) * r.uniform(0.95, 1.05))
                w.writerow((f"2026-{i + 1:02}", region, money, money // r.randint(85, 115)))
    with (work / "parts.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(("part_no", "name", "supplier", "stock", "price_usd"))
        kinds = ("Bearing", "Seal", "Valve", "Filter", "Belt", "Sensor", "Gasket", "Coupling")
        for i in range(120):
            w.writerow((f"P-{1000 + i * 7}", f"{kinds[i % 8]} {r.choice(('small', 'medium', 'large'))}", ("Hartmann", "Kestrel", "Norvik", "Oyama")[i * 5 % 7 % 4], r.randint(0, 400), f"{r.uniform(2, 180):.2f}"))


def talk(work, env, seed, task, log):
    """One request through the panel's protocol, everything allowed, "you decide" to a question. Returns (how it ended, the report, the questions)."""
    cmd = [sys.executable, "-m", "mentat", "--json", "--dir", str(work), "--model", MODEL, "--auto-edit", "--incognito", "--orchestrator", "--seed", str(seed)]
    p = subprocess.Popen(cmd, cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, bufsize=1, env=env, start_new_session=True)
    lines = queue.Queue()
    threading.Thread(target=lambda: [lines.put(x) for x in p.stdout] + [lines.put(None)], daemon=True).start()
    asked, end, final, until = [], "crash", "", time.monotonic() + LIMIT

    def send(**msg):
        p.stdin.write(json.dumps(msg) + "\n")
        p.stdin.flush()
    try:
        while True:
            try:
                x = lines.get(timeout=max(0.0, until - time.monotonic()))
            except queue.Empty:
                x = ""
            if x is None:
                break
            if time.monotonic() > until:  # also when words keep coming, which never leave the queue empty
                if end == "timeout":
                    break
                end, until = "timeout", time.monotonic() + 10
                send(type="cancel")  # and wait for it, so that no command it started is left running
            log.write(x)
            try:
                e = json.loads(x) if x.startswith("{") else {}
            except ValueError:
                continue
            kind = e.get("type")
            if kind == "ready" and end == "crash":
                send(type="task", text=ASKS[task])
                end = "waiting"
            elif kind in ("approve_command", "approve_edit"):
                send(type="approval", id=e["id"], approved=True)
            elif kind == "approve_access":
                send(type="approval", id=e["id"], choice="once")
            elif kind == "check_diagnostics":
                send(type="diagnostics", id=e["id"], errors=[])
            elif kind == "ask":
                asked.append(str(e.get("question"))[:300])
                send(type="answer", id=e["id"], text="you decide")
            elif kind in ("done", "cancelled", "error") and end == "waiting" and not e.get("idle"):
                final = str(e.get("text") or "")
                if kind == "done" and not asked and "?" in final and not [*work.rglob("*.htm*"), *work.rglob("*.pptx")]:  # asked in its reply instead
                    asked.append(final[-300:])
                    send(type="task", text="you decide")
                    continue
                end = "gave up" if e.get("by") == "mentat" else "error" if kind == "error" or final.startswith("error:") else kind
                break
    except (BrokenPipeError, OSError):
        end = "crash"
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(p.pid, signal.SIGKILL)
        p.wait()
    return "crash" if end == "waiting" else end, final, asked


def seen(task, work, out):
    """What is wrong with the result, and what only a reader can judge."""
    if task == "pptx":
        made = sorted(work.rglob("*.pptx"), key=lambda p: -p.stat().st_mtime)
        if not made:
            return {"file": "", "bad": ["no PowerPoint file"], "notes": []}
        try:
            got = json.loads(subprocess.run([str(VENV / "bin/python"), "-c", PPTX, str(made[0])], capture_output=True, text=True, timeout=60, check=True).stdout)
        except (subprocess.SubprocessError, ValueError):
            got = {"slides": 0, "off": ["it doesn't open"]}
        return {"file": made[0].name, "bad": [f"outside the slide: {got['off']}"] if got["off"] else [], "notes": [f"{got['slides']} slides"]}
    try:
        r = subprocess.run([str(EYES / "bin/python"), "bench/page_look.py", str(work), KIND[task], str(out)], capture_output=True, text=True, timeout=240, check=False)
        return json.loads(r.stdout.splitlines()[-1])
    except (subprocess.TimeoutExpired, ValueError, IndexError) as e:
        return {"file": "?", "bad": [], "notes": [f"THE GRADER BROKE, look by hand: {type(e).__name__}"]}


def run(arm, task, seed, env, folder):
    work, began = folder / "work", time.monotonic()
    work.mkdir()
    files(work, seed)
    subprocess.run("git init -qb main && git add -A && git -c user.name=t -c user.email=t@example.com commit -qm start", shell=True, cwd=work, check=True)
    env = {**env, "PATH": f"{VENV}/bin:{env['PATH']}", "PYTHONPATH": str(Path.cwd() / "src"), "MENTAT_ALLOW_MAIN": "1"}
    with (folder / "run.log").open("w") as log:
        end, final, asked = talk(work, env, seed, task, log)
    took = round(time.monotonic() - began)
    got = seen(task, work, folder / "pictures")
    ok = end == "done" and not got["bad"] and not any("GRADER" in x for x in got["notes"])
    row = {"end": "done" if end == "gave up" else end, "pass": ok, "why": "; ".join([*([end] if end != "done" else []), *got["bad"]])[:400],
           "notes": got["notes"], "file": got["file"], "asked": asked, "wall_s": took}
    (folder / "summary.json").write_text(json.dumps(row))  # the card's watchdog reads it as progress
    (folder / "answer.md").write_text(f"# {ASKS[task]}\n\n{final}\n")
    return row


def step(rows):
    ran = {(r["task"], r["seed"]): r for r in rows}
    left = [k for k in ORDER if k not in ran]

    def clean(*tasks):
        return sum(r["pass"] for (t, _), r in ran.items() if t in tasks)
    stop = len([k for k in ORDER[:4] if k in ran and ran[k]["why"]]) >= 3
    late = sum(r["wall_s"] for r in rows) > (HOURS - 0.4) * 3600
    if left and not stop and not late:
        return "today", *left[0]
    told = "".join(f"\n- {t} {s}: {r['why'] or 'clean'} ({', '.join(r['notes'])}; {r['wall_s']} s)" for (t, s), r in ran.items())
    return (f"{'Stopped early. ' if left else ''}Clean before anyone looked: simple {clean('idea', 'year')} of 4, live {clean('parts', 'loan')} of 4, "
            f"deck {clean('deck')} of 2, pptx {clean('pptx')} of 2. Now read the pictures.{told}")


def browser():
    """Chromium for the grader. On Dec 28 Playwright's own download failed on a rented card, so there are two tries and then Google's package."""
    env, said = {**os.environ, "DEBIAN_FRONTEND": "noninteractive"}, []
    for cmd in (*[f"{EYES}/bin/playwright install --with-deps chromium"] * 2,
                "curl -fsSLo /tmp/chrome.deb https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb && apt-get update -qq && apt-get install -y -qq /tmp/chrome.deb"):
        r = subprocess.run(cmd, shell=True, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False)
        if not r.returncode:
            if "chrome.deb" in cmd:
                os.environ["CHROMIUM"] = "/usr/bin/google-chrome"
            return
        errors = [x.strip() for x in r.stdout.splitlines() if re.search("error|fail|unable|^E:", x, re.IGNORECASE)]
        said.append((errors or r.stdout.splitlines() or ["?"])[-1][:60])
        time.sleep(20)
    raise ValueError(f"no browser: {said}")


def check():
    """Qwen's Python packages and the grader's browser are there, and the grader tells a good page from a broken one."""
    for venv, *packages in ((VENV, "pandas", "python-pptx"), (EYES, "playwright")):
        subprocess.run(["uv", "venv", "-q", "--seed", "--clear", str(venv)], check=True)
        subprocess.run(["uv", "pip", "install", "-q", "--python", str(venv / "bin/python"), *packages], check=True)
    if not os.environ.get("CHROMIUM"):
        browser()
    for name, body, fine in (("good", "<h1>Hello there</h1>", True), ("wide", "<p style='width:2000px'>Hello there</p>", False), ("broken", "<h1>Hi there</h1><script>nope()</script>", False)):
        folder = EYES / "try" / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "index.html").write_text(f"<!doctype html><meta name=viewport content='width=device-width'><body>{body}")
        got = seen("idea", folder, folder / "pictures")
        if (not got["bad"]) != fine or any("GRADER" in x for x in got["notes"]):
            raise ValueError(f"the grader misreads the {name} page: {got}")
