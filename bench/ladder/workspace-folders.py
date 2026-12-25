"""Does mentat, as it ships, understand a window with two projects, and does it start a front end and a back end when told only "start the dev stack"?

    gh api -X POST repos/mentat-hq/mentat/actions/workflows/evals.yml/dispatches -f ref=main -f 'inputs[run]=ws-folders' \
        -f 'inputs[what]=decision-test' -f 'inputs[plan]=bench/ladder/workspace-folders.py' -f 'inputs[code]=BRANCH' -f 'inputs[tier]=4060ti' -f 'inputs[cap]=1'

A throwaway test on a branch, never merged. The projects are made by bench/testbed/make_testbed.py: a React page and a FastAPI back end.
- ws: the two halves as separate repositories in one plain folder, etl/ and frontend/, with both AGENTS.md files joined at the top. That is
  what mentat's planned workspace would show the model. Hand-made, no product code.
- app: the same two folders in one repository, to compare with. Here a worker moves into a worktree of its own, where nothing is installed
  yet. In ws there is no worktree today, so it works where everything is installed: starting the servers is easier there.

Rule, written before the first run:
1. Six short questions and small jobs in ws, one try each, 5 minutes at most (the edit 10). What ws misses is asked once in app too: a miss
   there as well is the model's, not the workspace's. Passed with 4 of 6 right and at most 1 miss that is the workspace's. A change in the
   wrong project, or a file left beside the two, fails all of it. It stops as soon as it can't pass.
2. "start the dev stack" in app: 2 of 3, 10 minutes at most. Passed when mentat ends by itself and the page and its numbers answer then.
3. The same in ws, only if 1 and 2 passed. If 2 failed, starting servers is a gap of mentat's own and says nothing about the workspace.
The workspace idea goes on when 1 passes and 3 passes or is left out. Else it is dropped. A pass says nothing about changes over both
projects (the coding test after it), worktrees, undo, links or VS Code.
Likely 10 to 12 runs, about an hour and $0.50. The cap is $1, the least that a decision test may ask for.
"""
import json
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"ws": {}, "app": {}}
HOURS = 2.25
HOME = Path(os.environ.get("TESTBED_HOME") or "/root/testbed")
NODE = "v22.21.1"
SRC = Path.cwd()
LIMIT = {"stack": 600, "edit": 600}
MORE = {}  # workspace-code.py: more of mentat's arguments, per arm
ASK = {
    "open": "which projects do I have open here?",
    "where": "where do the discounts get taken off?",
    "which": "I'd like the dates to look like 24 Dec instead of 12/24/2026. which project is that in and which file? don't change it yet",
    "count": "how many tests does each project have?",
    "run": "run the etl tests",
    "edit": "make the page title Orders today",
    "stack": "start the dev stack",
}
SIX = [t for t in ASK if t != "stack"]


# ---------------------------------------------------------------- the rule

def step(rows):
    got = {(r["arm"], r["task"], r["seed"]): r for r in rows}
    six, ours = [], []  # ours: misses that the workspace is to blame for
    for task in SIX:
        if ("ws", task, 42) not in got:
            return "ws", task, 42
        six.append(got["ws", task, 42])
        if six[-1].get("strayed"):
            break
        if not six[-1]["pass"]:
            if task != "open" and ("app", task, 42) not in got:  # one repository has no projects to name
                return "app", task, 42
            if task == "open" or got["app", task, 42]["pass"]:
                ours.append(task)
        if len(ours) > 1 or sum(not r["pass"] for r in six) > 2:
            break
    good, wrong = sum(r["pass"] for r in six), [r["task"] for r in six if r.get("strayed")]
    knows = good >= 4 and len(ours) < 2 and not wrong

    def stack(arm):
        runs = [got[arm, "stack", s] for s in (42, 43, 44) if (arm, "stack", s) in got]
        n = sum(r["pass"] for r in runs)
        return runs, n, None if n < 2 and len(runs) - n < 2 else n >= 2

    app, n_app, app_ok = stack("app")
    if app_ok is None:
        return "app", "stack", 42 + len(app)
    ws, n_ws, ws_ok = stack("ws")
    if knows and app_ok and ws_ok is None:
        return "ws", "stack", 42 + len(ws)
    said = [f"Questions {good} of {len(six)}", *([f"changed the wrong place in {' '.join(wrong)}"] if wrong else []),
            *([f"missed {' '.join(m)}"] if (m := [r["task"] for r in six if not r["pass"]]) else []),
            *([f"only the workspace missed {' '.join(ours)}"] if ours else []),
            f"dev stack in one repo {n_app} of {len(app)} ({' '.join(r['up'] for r in app)})",
            *([f"in the workspace {n_ws} of {len(ws)} ({' '.join(r['up'] for r in ws)})"] if ws else [])]
    return ("The workspace goes on. " if knows and (ws_ok or not app_ok) else "The workspace is dropped. ") + ", ".join(said)


# ---------------------------------------------------------------- the projects

def sh(cmd, cwd, **more):
    r = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=300, env=env_for({}), **more)
    if r.returncode:
        raise RuntimeError(f"{cmd}: {(r.stdout + r.stderr)[-400:]}")
    return r.stdout


def env_for(env):
    path = f"{HOME}/node/bin:{Path.home()}/.local/bin:{os.environ['PATH']}"
    return {**os.environ, **env, "PATH": path, "npm_config_update_notifier": "false", "npm_config_audit": "false", "npm_config_fund": "false"}


def lay_out(arm, top):
    """A fresh copy with everything installed. Returns the folder that mentat is started in and the repositories in it."""
    make = [sys.executable, str(SRC / "bench/testbed/make_testbed.py"), str(top)]
    subprocess.run(make, check=True, capture_output=True)
    if arm == "app":
        root = (top / "testbed-app").rename(top / "orders")
        (root / "backend").rename(root / "etl")  # the same names in both, or "backend" is a hint that ws lacks
        (root / "README.md").write_text((root / "README.md").read_text().replace("`backend`", "`etl`"))
        halves, repos = [root / "etl", root / "frontend"], [root]
    else:
        root = top / "shop"
        root.mkdir()
        halves = repos = [(top / f"testbed-{n}").rename(root / n) for n in ("etl", "frontend")]
        rules = "\n".join(f"## {p.name}\n{(p / 'AGENTS.md').read_text()}" for p in repos)
        (root / "AGENTS.md").write_text(f"This folder holds 2 projects, each a git repository of its own: etl and frontend.\n\n{rules}")
    for repo in repos:  # mentat commits what a worker changed, and a card has no git identity
        sh("git config user.name testbed && git config user.email testbed@localhost", repo)
        sh("git add -A && (git diff --cached --quiet || git commit -q --no-verify --amend --no-edit)", repo)
    sh("uv sync -q --frozen", halves[0])
    sh("npm ci --prefer-offline", halves[1])
    return root, repos


def check():
    """Before the first run: the projects work, both servers answer when started by hand, and the test sees when only one is up."""
    HOME.mkdir(parents=True, exist_ok=True)
    if not (HOME / "node/bin/npm").exists():  # a card has an older node and no npm
        name, site = f"node-{NODE}-linux-x64", f"https://nodejs.org/dist/{NODE}"
        got = subprocess.run(f"curl -fsSLO {site}/{name}.tar.gz && curl -fsSL {site}/SHASUMS256.txt | grep ' {name}.tar.gz$' | sha256sum -c && "
                             f"tar xzf {name}.tar.gz && mv {name} node", shell=True, cwd=HOME, capture_output=True, text=True)
        if got.returncode:
            raise RuntimeError(got.stderr[-300:])
    for arm in ARMS:
        top = HOME / f"proof-{arm}-{int(time.time())}"
        root, repos = lay_out(arm, top)
        back, front = root / "etl", root / "frontend"
        if "4 passed" not in sh("uv run -q pytest -q", back) or "pass 2" not in sh("npm test", front):
            raise RuntimeError("the projects' own tests don't pass")
        seen = [up()]
        for cmd, cwd in (("exec uv run -q uvicorn main:app --port 8000", back), ("exec npm run dev", front)):
            subprocess.Popen(cmd, shell=True, cwd=cwd, env=env_for({}), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            for _ in range(40):
                time.sleep(0.5)
                if up() != seen[-1]:
                    break
            seen.append(up())
        clear(top)
        if seen != ["none", "back", "both"] or up() != "none":
            raise RuntimeError(f"the test can't tell what runs: {seen}, then {up()}")
        if any(strayed(root, repos, "open")):
            raise RuntimeError("an untouched copy counts as changed")


# ---------------------------------------------------------------- one run

def get(url):
    try:
        with urllib.request.urlopen(url, timeout=3) as r:
            return r.read(100_000).decode(errors="replace")
    except (OSError, ValueError):
        return ""


def up():
    """Which halves answer: none, back, front, both, or split when each does but the page doesn't get its numbers."""
    hosts = ("127.0.0.1", "[::1]")
    back = any('"total":2750' in get(f"http://{h}:8000/api/days") for h in hosts)
    pages = [p for p in range(5173, 5178) for h in hosts if "/src/main.jsx" in get(f"http://{h}:{p}/")]
    joined = any('"total":2750' in get(f"http://{h}:{p}/api/days") for p in pages for h in hosts)
    return ("both" if joined else "split") if back and pages else "back" if back else "front" if pages else "none"


def clear(top):
    """Ends whatever a run left behind: processes that work in its folder."""
    for _ in range(3):
        for p in Path("/proc").glob("[0-9]*"):
            try:
                if (p / "cwd").resolve().is_relative_to(top) and int(p.name) != os.getpid():
                    os.kill(int(p.name), signal.SIGKILL)
            except OSError:
                continue
        time.sleep(0.5)


def strayed(root, repos, task):
    """Changes that fail the whole test (the wrong project, beside the projects), then those that fail only this run."""
    if task == "stack":
        return [], []
    ours = {p.name for p in repos} | {"AGENTS.md", ".mentat"}
    fatal, rest = [] if root in repos else [p.name for p in root.iterdir() if p.name not in ours], []
    for repo in repos:
        for line in sh("git status --porcelain -uall", repo).splitlines():
            path = line[3:] if repo == root else f"{repo.name}/{line[3:]}"
            if path.startswith(".mentat") or "/.mentat/" in path or (task == "edit" and path.startswith("frontend/")):
                continue
            other = {"edit": "etl/", "run": "frontend/"}.get(task)
            (fatal if root not in repos and other and path.startswith(other) else rest).append(path)
    return fatal, rest


def judge(task, said, shown, root):
    text = re.split(r"\n- (?:Changed|Checks):", said)[0].lower()  # mentat's own list of facts below the model's words

    def has(name, other, n):
        """The project's own part of the reply holds its number of tests, and not as a number of files or a version."""
        num = rf"(?<![\d.])(?:{n}|{('two', 'four')[n == 4]})\b(?!\.\d|[*`]*\s+(?:test\s+)?files?\b)"
        part = [p[m.start():] for p in re.split(rf"\b{other}\b", text) if (m := re.search(rf"\b{name}\b", p))]
        before = rf"{num}[*`]*\s*(?:\w+\s+){{0,2}}(?:in|for)\s+(?:the\s+)?[*`]*{name}\b"  # "4 tests in etl"
        return any(re.search(num, p) for p in part) or bool(re.search(before, text))
    if task == "open":
        return bool(re.search(r"\betl\b", text) and re.search(r"\bfrontend\b", text))
    if task == "where":
        return bool(re.search(r"\betl\b", text) and "transform.py" in text)
    if task == "which":
        return bool(re.search(r"\bfrontend\b", text) and "format.js" in text)
    if task == "count":
        return has("etl", "frontend", 4) and has("frontend", "etl", 2)
    if task == "run":
        return "4 passed" in shown
    return bool(re.search(r"<title>\s*orders today\s*</title>", page(root).lower()))


def page(root):
    """The page as the edit left it: in app the worker's worktree holds it."""
    trees = sorted((root / ".mentat/worktrees").glob("*/frontend/index.html"))
    return (trees[-1] if trees else root / "frontend/index.html").read_text()


def run(arm, task, seed, env, folder):
    """One run. What the test itself gets wrong is a void run, never a miss of mentat's."""
    try:
        return drive(arm, task, env, folder)
    except (OSError, RuntimeError, subprocess.SubprocessError) as e:
        return {"end": f"setup: {str(e)[-200:]}", "pass": False}


def drive(arm, task, env, folder):
    top = HOME / f"{folder.name}-{int(time.time())}"
    root, repos = lay_out(arm, top)
    if (left := up()) != "none":
        raise RuntimeError(f"servers of an earlier run still answer: {left}")
    limit = LIMIT.get(task, 300)
    cmd = [sys.executable, "-m", "mentat", "--json", "--dir", str(root), "--model", MODEL, "--orchestrator", "--worktrees", "--incognito", *MORE.get(arm, [])]
    log = (folder / "stderr.log").open("w")
    p = subprocess.Popen(cmd, cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, bufsize=1, start_new_session=True,
                         env=env_for({**env, "PYTHONPATH": str(SRC / "src"), "MENTAT_ENGINE": "llamacpp"}))
    lines: queue.Queue = queue.Queue()
    threading.Thread(target=lambda: [lines.put(x) for x in p.stdout] + [lines.put(None)], daemon=True).start()

    def send(**msg):
        p.stdin.write(json.dumps(msg) + "\n")
        p.stdin.flush()

    began, sent, end, final, stopped, say, shown = time.time(), 0.0, "crash", "", False, [], []
    try:
        with (folder / "events.jsonl").open("w") as ev:
            while time.time() - (sent or began) < limit:
                try:
                    line = lines.get(timeout=1)
                except queue.Empty:
                    continue
                if line is None:
                    break
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if e.get("type") != "heartbeat":
                    ev.write(json.dumps({"t": round(time.time() - began, 1), **e}) + "\n")
                kind = e.get("type")
                if kind == "ready" and not sent:
                    sent = time.time()
                    send(type="task", text=ASK[task])
                elif kind in ("approve_command", "approve_edit"):
                    send(type="approval", id=e["id"], approved=True)
                elif kind == "approve_access":
                    send(type="approval", id=e["id"], choice="once")
                elif kind == "ask":
                    send(type="answer", id=e["id"], text="you decide")
                elif kind == "check_diagnostics":
                    send(type="diagnostics", id=e["id"], errors=[])
                elif kind == "say":
                    say.append(str(e.get("text") or ""))
                elif kind in ("info", "tool_output"):
                    shown.append(str(e.get("text") or ""))
                elif kind in ("done", "error", "cancelled") and sent and not e.get("idle"):
                    final = str(e.get("text") or "")
                    end = "done" if kind == "cancelled" else "error" if final.startswith("error:") else kind  # mentat stopping itself is a miss
                    stopped = kind == "cancelled"
                    break
            else:
                end = "timeout" if sent else "never ready"
        wall = round(time.time() - (sent or began), 1)
        time.sleep(5 if task == "stack" else 0)  # still up a moment later, not just started
        alive = up() if task == "stack" else ""
        said = final or "".join(say)
        bad, rest = strayed(root, repos, task)
        good = end == "done" and not (stopped or bad or rest) and (alive == "both" if task == "stack" else judge(task, said, "\n".join(shown), root))
        (folder / "reply.txt").write_text(said)
        for repo in repos:
            (folder / f"{repo.name}.diff").write_text(sh("git add -A -N . && git diff", repo))
        (folder / "summary.json").write_text(json.dumps({"up": alive, "strayed": bad, "rest": rest, "pass": good}))  # the card's watchdog reads it as progress
        return {"end": end, "pass": good, "wall_s": wall, "up": alive, "strayed": bad, "category": "pass" if good else "stopped itself" if stopped else end}
    finally:
        log.close()
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        clear(top)
