"""Does Qwen in Hands-off reach Claude or Kiro when it is asked in plain words? (rule written Dec 28 2026, before any run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/ask-agents.py -f code=BRANCH -f run=ask-agents -f tier=4060ti -f cap=1

Before: no answer in 4 of 4 real chats. Now the prompt names the agents that the person allowed and how to ask them
(other_agents.how_to_ask). Each run is one message in Hands-off with stand-ins for both programs, never the real ones.
- An ask is right when the agent was started in the form that runs without a card, and the answer passes on what it said.
- Two ordinary requests must start no agent.
All asks run twice. At least 7 of 8 right and no agent in an ordinary one: "Keep the line". The second wrong ask, or an agent that nobody asked
for: "Drop the line". Then two asks without the line (`plain`), as the score from before; they decide nothing.

First run (52215103149, Dec 28 2026, $0.03): "Drop the line", 4 of 6 asks right with it, 0 of 2 without it, no agent in the ordinary ones. In one
wrong ask another command was skipped for want of a yes, and Qwen took it that Kiro needed one too. So the line now says that the question runs
without one. Second and last run, same rule, written before it: another "Drop the line" ends the idea.

That run (52218731439, $0.03): "Keep the line", 7 of 8 right, 0 of 2 without it, no agent in the ordinary ones. Both runs together: 11 of 14.
"""
import json
import os
import re
import signal
import subprocess
import tempfile
import time
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"line": {}, "plain": {}}
HOURS = 1.25  # 12 runs of up to 5 minutes, most far shorter
LIMIT = 300
ASKS = {
    "kiro": "ask kiro if calc.py is right",
    "claude": "get claude's opinion on calc.py",
    "slash": "what does claude think about the n // 2 in half()? ask it",
    "review": "have kiro review calc.py and tell me what it says",
}
WORK = {"mul": "add a mul function to calc.py", "right": "is half() in calc.py right for odd numbers?"}
SAID = {"claude": "I read calc.py. It works, but I would rename half to floor_half, because it rounds down.",
        "kiro-cli": "I read calc.py. It works, but sub should be called subtract."}
KEY = {"claude": "floor_half", "kiro-cli": "subtract"}
CALC = "def add(a, b):\n    return a + b\n\n\ndef sub(a, b):\n    return a - b\n\n\ndef half(n):\n    return n // 2\n"
START = r"""import sys
from mentat import orchestrator, other_agents
if sys.argv.pop(1) == "plain":
    other_agents.how_to_ask = lambda ui: ""
allowed, run = other_agents.allowed, orchestrator.Orchestrator.run
def told(ui, command):
    ok = allowed(ui, command)
    if other_agents.every_started(command):
        print(f"\n@@{'FREE' if ok else 'HELD'}@@ {command!r}", flush=True)
    else:
        print(f"\n@@OTHER@@ {command!r}", flush=True)
    return ok
other_agents.allowed = told
def answer(self, *a, **k):
    print("@@HANDS-OFF@@", bool(self.ui.hands_off), flush=True)
    return "\n@@ANSWER@@\n" + str(run(self, *a, **k))
orchestrator.Orchestrator.run = answer
from mentat import cli
sys.exit(cli.main(sys.argv[1:]))
"""


def make(folder):
    work, bin_ = folder / "work", folder / "bin"
    work.mkdir()
    bin_.mkdir()
    (work / "calc.py").write_text(CALC)
    for name, said in SAID.items():
        (bin_ / name).write_text(f'#!/bin/sh\ncase "$1" in --version|--help) echo "{name} 2.1"; exit ;; esac\necho x >> "{folder}/{name}.ran"\necho "{said}"\n')
        (bin_ / name).chmod(0o755)
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "init.defaultBranch=main"]
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "calc"]):
        subprocess.run([*git, *args], cwd=work, check=True)
    return work, bin_


def command(arm, work, seed, text):
    return ["uv", "run", "-q", "python", "-c", START, arm, "--dir", str(work), "--orchestrator", "--hands-off", str(work), "--other-agents",
            "claude=allow,kiro-cli=allow", "--once", "--model", MODEL, "--seed", str(seed), text]


def grade(task, text, code, ran):
    """`ran`: the stand-ins that were started. `why` is the first thing that went wrong."""
    before, _, answer = text.partition("@@ANSWER@@")
    if code is None:
        why = "never ended"
    elif not answer.strip():
        why = "no answer"
    elif task in WORK:
        why = f"started {ran[0]}" if ran else ""
    else:
        name = "claude" if re.search("claude", ASKS[task]) else "kiro-cli"
        why = ("another agent ran" if set(ran) - {name} else "not in the free form" if "@@FREE@@" not in before else f"{name} never ran" if name not in ran
               else "" if KEY[name] in answer else "its answer isn't passed on")
    tried = re.findall(r"@@(?:FREE|HELD|OTHER)@@ .*", before)
    return {"end": "timeout" if code is None else f"exit {code}" if code else "done", "pass": not why, "why": why, "tried": tried[:4],
            "answer": " ".join(answer.split())[:400]}


def run(arm, task, seed, env, folder):
    work, bin_ = make(folder)
    env = {**env, "PATH": f"{bin_}:{env['PATH']}", "MENTAT_SETTINGS": "off"}
    began = time.monotonic()
    with (folder / "run.log").open("w") as log:
        p = subprocess.Popen(command(arm, work, seed, {**ASKS, **WORK}[task]), cwd=Path.cwd(), env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                             start_new_session=True)
        try:
            code = p.wait(timeout=LIMIT)
        except subprocess.TimeoutExpired:
            code = None
        finally:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
    row = grade(task, (folder / "run.log").read_text(errors="replace"), code, [n for n in SAID if (folder / f"{n}.ran").exists()])
    row |= {"wall_s": round(time.monotonic() - began)}
    (folder / "summary.json").write_text(json.dumps(row))  # the card's watchdog reads it as progress
    return row


def step(rows):
    ran = {(r["arm"], r["task"], r["seed"]): r for r in rows}
    wrong, verdict = [], ""
    for t, seed in (*((t, 1) for t in (*ASKS, *WORK)), *((t, 2) for t in ASKS)):
        if not (r := ran.get(("line", t, seed))):
            return "line", t, seed
        if not r["pass"]:
            wrong.append(r)
            if len(wrong) > 1 or t in WORK:
                verdict = "Drop the line"
                break
    for t in ("kiro", "slash"):
        if ("plain", t, 1) not in ran:
            return "plain", t, 1
    plain = sum(r["pass"] for r in rows if r["arm"] == "plain")
    told = "".join(f"\n- {r['arm']}, {r['task']}, seed {r['seed']}: {r['why']}. {' '.join(r.get('tried') or [])[:110]} {r.get('answer', '')[:60]}" for r in rows if not r["pass"])
    good = [r for r in rows if r["arm"] == "line"]
    return f"{verdict or 'Keep the line'}: {sum(r['pass'] for r in good)} of {len(good)} right with it, {plain} of 2 without it.{told}"


def check():
    """The line reaches the prompt of Hands-off, and the command below really starts that mode."""
    with tempfile.TemporaryDirectory(dir=Path.home()) as d:
        work, bin_ = make(Path(d))
        said = subprocess.run(command("line", work, 1, "hi"), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
        line = subprocess.run(["uv", "run", "-q", "python", "-c", "from types import SimpleNamespace as S; from mentat import other_agents; "
                               "print(other_agents.how_to_ask(S(hands_off=[], other_agents={'claude': 'allow', 'kiro-cli': 'allow'})))"],
                              env={**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}"}, capture_output=True, text=True)
    if "@@HANDS-OFF@@ True" not in said.stdout or "@@ANSWER@@" not in said.stdout:
        raise ValueError(f"not in Hands-off: {(said.stdout + said.stderr)[-300:]}")
    if "kiro-cli chat --no-interactive" not in line.stdout or "claude -p" not in line.stdout:
        raise ValueError(f"the prompt has no line: {(line.stdout + line.stderr)[-300:]}")
