"""Does the worker solve more with thinking off, and with a finished add-on that others trained on this model? (issue 297; Fable's idea, Dec 26 2026)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/addon.py -f run=NAME-CARD -f tier=4060ti -f cap=0.50

CARD, the end of the run's name, is one of CARDS below: two tasks, all sides one after another on the same card. Runs on the test branch,
which is never merged as it is: src/ there can load an add-on. The conductor is the same on every side.
- today: mentat as it is. off: the worker doesn't think. addon: off, plus the add-on (LoRA) made for the OpenCode agent, Apache-2.0,
  huggingface.co/harness-hub/Qwen3.8-27B-opencode-adapted-GGUF, one pinned file. Its makers never measured it on Q3 or with mentat.
- Gate on every card, a few minutes: beside the weights at today's window it answers a full prompt, 6 of 8 clean tool calls, at least 80% of
  the speed without it, no thinking, other words than without it. A miss on an easy card ends the add-on.
- The easy cards first. A side with fewer than 3 of the 4 easy tasks right ends: the other cards then get -no-off or -no-addon before CARD.
- What counts is the right fix on disk at the end or at 30 minutes, finished or not (`pass` in the rows). Seed 42, one run each.
- After all ten (`judge`): a side is kept with at least 3 more right than today, or no fewer and one of these: better in at least 7 of 10 pairs
  (right where today isn't, or both right and sooner; with tasks missing, 70% of the pairs), or right on at least 2 of the three tasks today
  keeps failing (HARDEST) where today is wrong. The last one is Fable's, added before any run: today solves about 7 of the ten. Off is chosen over the add-on unless the add-on has 2 more right. Kept: one confirming run of the
  goal's own check comes next. Otherwise the idea is deleted, with a line in docs/switch-graveyard.md. A task without a result on some
  side is made up on a new card once, or counts for nobody.
- hard-c can take 3.5 hours: it runs as bench/ladder/addon-long.py, cap 0.65. $2 at most for all five cards.
"""
import hashlib
import json
import math
import re
import runpy
import statistics
import subprocess
import sys
import urllib.request
from pathlib import Path
from types import SimpleNamespace

MODEL = "qwen3.8:27b-q3"
HOURS = 2.5
DOWNLOAD_GB = 0.4
OFF = {"MENTAT_WORKER_THINK": "false"}
ARMS = {"today": {}, "off": OFF, "addon": {**OFF, "MENTAT_WORKER_ADAPTER": "1"}}
CARDS = {"easy-a": ["pr257", "pr261"], "easy-b": ["pr264", "pr326"],
         "hard-a": ["pr109", "pr342"], "hard-b": ["pr230", "pr150"], "hard-c": ["self-deselect", "self-marker"]}
ALL = {**CARDS, "marker": ["self-marker"]}  # marker: makes up what hard-c lost when its card was taken away, Dec 26
EASY = CARDS["easy-a"] + CARDS["easy-b"]
HARDEST = ["pr150", "self-deselect", "self-marker"]
URL = ("https://huggingface.co/harness-hub/Qwen3.8-27B-opencode-adapted-GGUF/resolve/176534667fd2a16112da0c247d34f315ce2c6b8d/"
       "Qwen3.8-27B-opencode-lora-F16.gguf")
SHA = "46bfab85a002fdc4366895c88e50d6f692b176fecabe1a3cced37b44a89815b3"
OUT = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else Path()
CARD = next((c for c in ALL if OUT.name.endswith(f"-{c}")), "")
GATE = {}  # what the gate said, for this card
FILES = ["src/main.py", "README.md", "pyproject.toml", "setup.cfg", "docs/index.md", "tests/test_app.py", "Makefile", "LICENSE"]
TOOL = [{"type": "function", "function": {
    "name": "read_file", "description": "Read a file in the repo",
    "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}}]


def sides(name=None):
    name = OUT.name if name is None else name
    return [a for a in ARMS if f"-no-{a}" not in name and not (a == "addon" and GATE.get("missed"))]


def order(tasks, arms):
    """Each task's runs together, and the sides take turns at going first, over the cards too."""
    first = list(ALL).index(CARD) if CARD else 0
    return [(arms[(first + i + j) % len(arms)], t, 42) for i, t in enumerate(tasks) for j in range(len(arms))]


def step(rows):
    done = {(r["arm"], r["task"]) for r in rows}
    left = [x for x in order(ALL[CARD], sides()) if x[:2] not in done]
    if left:
        return left[0]
    got = " ".join(f"{t} " + " ".join(f"{r['arm']} {'right' if r['pass'] else 'no'} {r['wall_s']:.0f}s," for r in rows if r["task"] == t)
                   for t in ALL[CARD])
    return f"{got} gate {GATE.get('missed') or 'passed'}: {GATE.get('said', '')}"


def judge(rows, missed=()):
    """The verdict over all cards, from their valid rows. missed: "addon" if a gate on an easy card said no."""
    by = {(r["arm"], r["task"]): r for r in rows}
    if lack := [f"{a} {t}" for a in ARMS if a not in missed for t in EASY if (a, t) not in by]:
        return f"incomplete, no result for {', '.join(lack)}"
    ended = {*missed, *(a for a in ("off", "addon") if a not in missed and sum(by[a, t]["pass"] for t in EASY) < 3)}
    left = [a for a in ARMS if a not in ended]
    tasks = [t for ts in CARDS.values() for t in ts if all((a, t) in by for a in left)]
    right = {a: sum(by[a, t]["pass"] for t in tasks) for a in left}

    def better(a):
        pairs = [(by["today", t], by[a, t]) for t in tasks]
        return sum(new["pass"] and (not old["pass"] or new["wall_s"] < old["wall_s"]) for old, new in pairs)

    def new(a):
        return sum(by[a, t]["pass"] and not by["today", t]["pass"] for t in tasks if t in HARDEST)

    kept = [a for a in left[1:] if right[a] >= right["today"] + 3
            or (right[a] >= right["today"] and (better(a) >= math.ceil(0.7 * len(tasks)) or new(a) >= 2))]
    if "off" in kept:
        kept = ["addon" if right.get("addon", 0) >= right["off"] + 2 else "off"]
    count = ", ".join(f"{a} {n}" + (f" (better in {better(a)})" if a != "today" else "") for a, n in right.items())
    return f"{'keep ' + kept[0] if kept else 'delete both'}: right on disk of {len(tasks)}: {count}" + (
        f"; ended early: {', '.join(sorted(ended))}" if ended else "")


def ask(text, adapter, tools=None, most=160):
    """One reply without thinking, the way a worker's call is sent."""
    from mentat import hardware, llm
    body = llm.body(MODEL, [{"role": "user", "content": text}], hardware.detect().context, tools=tools, think=False, adapter=adapter,
                    options={"temperature": 0, "seed": 1, "num_predict": most})
    return llm.chat(body, 600)


def clean_call(out, path):
    msg = out["message"]
    calls = [c["function"] for c in msg.get("tool_calls") or []]
    return len(calls) == 1 and calls[0]["name"] == "read_file" and calls[0]["arguments"].get("path") == path and "<" not in msg["content"]


def gate():
    """(what it missed or "", its numbers)"""
    prompt = "Write a Python module that parses an INI file by hand: sections, comments, quoted values, errors with line numbers. Only code."
    log = "Here is a log.\n" + "\n".join(f"line {i}: ok" for i in range(2600)) + "\nReply with the last line's number."
    size = ask(log, False)["prompt_eval_count"]  # without the add-on: if this fails, the card or the prompt is at fault, and the test stops
    if size < 20000:
        raise ValueError(f"the full prompt has only {size} tokens")
    try:
        calls = [ask(f"Use the read_file tool to read {f}.", True, TOOL) for f in FILES]
        clean = sum(clean_call(o, f) for o, f in zip(calls, FILES, strict=True))
        speeds, texts = {False: [], True: []}, {}
        for adapter in (False, True, True, False):
            out = ask(prompt, adapter, most=600)
            speeds[adapter].append(out["eval_count"] / out["eval_duration"] * 1e9)
            texts[adapter] = out["message"]["content"]
        full = ask(log, True)
        thought = any(o["message"].get("thinking") or "think>" in o["message"]["content"] for o in [*calls, full])
    except (OSError, RuntimeError) as e:
        return "it broke the engine", re.sub(r"\s+", " ", str(e))[:100]
    was, now = (statistics.mean(speeds[x]) for x in (False, True))
    missed = [why for bad, why in ((clean < 6, "tool calls"), (now < 0.8 * was, "speed"), (thought, "it thinks"),
                                   (texts[False] == texts[True], "it changes nothing")) if bad]
    return ", ".join(missed), f"{clean} of 8 calls, {now:.0f} against {was:.0f} tokens/s, {size} token prompt"


def check():
    if not CARD:
        raise ValueError(f"the run's name must end in one of {', '.join(ALL)}")
    subprocess.run("command -v jq || (apt-get update -qq && apt-get install -y -qq jq)", shell=True, check=True, capture_output=True)  # one of mentat's own tests needs it
    if "addon" not in sides():
        return
    sys.path.insert(0, str(Path.cwd() / "src"))
    from mentat import engine, llamacpp
    file = engine._folder(MODEL) / llamacpp.ADAPTER
    with urllib.request.urlopen(URL, timeout=120) as r:
        file.write_bytes(r.read())
    if hashlib.sha256(file.read_bytes()).hexdigest() != SHA:
        file.unlink()
        raise ValueError("the add-on isn't the pinned file")
    engine.stop()
    engine.start()
    GATE["missed"], GATE["said"] = gate()
    (OUT / "gate.json").write_text(json.dumps(GATE))
    if GATE["missed"]:  # the other sides run without it in memory
        file.unlink()
        engine.stop()
        engine.start()


def run(arm, task, seed, env, folder):
    from ladder import bench_run  # the script that runs this plan
    ours = task.startswith("self-")
    args = [*([] if ours else ["--prs"]), "--limit", "1800", "--hang", "600", *(["--no-steer"] if ours else [])]
    (folder / "summary.json").write_text("{}")  # the card's watchdog reads it as progress; run.py replaces it
    row = bench_run(SimpleNamespace(MODEL=MODEL, ARGS=args), arm, task, seed, env, folder)
    if "pass" not in row:
        return row
    if arm == "addon" and row["end"] in ("hang", "crash", "error"):  # its own failure: it loses the task, and the card goes on
        row |= {"how": row["end"], "end": "done"}
    row["pass"] = json.loads((folder / "summary.json").read_text())["results"][0]["pass_on_disk"]
    if ours and runpy.run_path("bench/ladder/self-fix-check.py")["looked_outside"](folder / task / "events.jsonl"):
        row |= {"pass": False, "category": "looked_outside"}
    row["speed"] = row.pop("tok_s")  # the probe runs without the add-on; one card, so no pair is void for its speed
    return row
