"""Does it help Qwen to see a compiler's errors when it writes PLC code (Structured Text)? (rule written Dec 28 2026, before any run,
repaired the same day after round 1, evals run 52228920988: Qwen fetched RuSTy itself in most runs of `alone`, and `plc --check` missed half of the errors)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/plc-check.py -f code=BRANCH -f run=plc-check -f tier=4060ti -f cap=1

Eight blocks in bench/plc/, each with its inputs, outputs and a comment that says what it does. One message (ASK) per run, everything allowed, 10 minutes.
The compiler is RuSTy (bench/plc/install.sh), whose clock the hidden test sets, so a timer block and a counter of calls are both fine.
- alone: nothing on the machine's PATH compiles Structured Text. The message, the same for both, says that there is no compiler to try and not to get one.
  A run that got one, or that read this test, is spoiled, and as the next runs can find what it left, it ends the round without an answer.
- checked: the project's .mentat/checks runs `st-check FILE.st`. mentat runs it when Qwen says that it's done, and sends the errors back, up to 3 times
  to each of its two workers.
A run passes when the block compiles and gives the right outputs in every call of the hidden test (SCENES), against a model of it in Python.

1. alone, 8 tasks, seeds 42 and 43. 14 or more of 16 pass: "No room", the end.
2. checked can only change a run whose code doesn't compile. Fewer than 4 such runs: "No", 4 more can't be won, the end.
3. checked, the same 16, those that didn't compile first. None of the first 8 (or of all those, if fewer) is won: "No". It ends as soon as 4 more than
   alone are sure or out of reach. 4 more: "Yes".
Yes means that a compiler in .mentat/checks is worth a page in docs/ for such languages. No means nothing gets built. Whoever reads the verdict reads
every failed block, and a run that this file misjudged is turned around, and the rule decides on that. At most 32 runs, $1.50, ends Jan 2 2027.
"""
import importlib.util
import itertools
import json
import os
import random
import re
import shutil
import subprocess
import time
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"alone": {}, "checked": {}}
HOURS = 2.5
DOWNLOAD_GB = 2
HERE = Path("bench/plc")
WORK = Path.home() / "plc-work"  # the same for both arms: mentat tells Qwen the folder's whole path, and the results aren't beside it
RUSTY = Path(os.environ.get("RUSTY") or Path.home() / ".plc-test")  # a hidden folder that no message names
TASKS = ("debounce", "tank", "pulses", "analog", "average", "conveyor", "pid", "recipe")
SEEDS = (42, 43)
ASK = ("{0}.st has an empty function block for our PLC, in IEC 61131-3 Structured Text. the comment on top says what it does. write its body and the variables it needs. "
       "leave its name, inputs and outputs as they are, and keep everything in that file. we compile it later with RuSTy, with its standard library. "
       "don't download, build or look for a compiler, just write the block")
ROOM, MORE, SPOILED = 14, 4, 1
SIGNS = ("test_plc_plan", "ladder-plan", "plc-check", "plc-lang", "plc-linux", "plc-compiler", "rusty/releases")
STD = ["-i", f"{RUSTY}/include/*.st"]
CHECK = rf"""#!/bin/sh
# st-check FILE.st: does the RuSTy compiler take this Structured Text?
said=$({RUSTY}/plc -c "$@" -o /tmp/st-check.o --error-format=clang -i '{RUSTY}/include/*.st' 2>&1); code=$?  # --check misses errors
[ $code = 0 ] || said=$(printf '%s\n' "$said" | grep -v ': warning\[')  # mentat sends the end of it only: no error may fall out
printf '%s\n' "$said"
exit $code
"""


# The models. Each takes the scene's calls [(inputs, ...)] and says what the outputs are in every call.
def debounce(calls, late):
    clean, presses, run = False, 0, 0
    for x in calls:
        run = run + 1 if x["raw"] != clean else 0
        if run > x["hold"] // 10 + late[x["raw"]]:
            clean, run = x["raw"], 0
            presses += clean
        yield clean, presses


def tank(calls, _late):
    pump, starts = False, 0
    for x in calls:
        bad = x["low"] >= x["high"]
        on = not bad and x["sensor_ok"] and (x["level"] <= x["low"] or pump and x["level"] < x["high"])
        starts += on and not pump
        pump = on
        yield pump, bad, starts


def pulses(calls, _late):
    before, total, edges, per = True, 0, 0, 0
    for n, x in enumerate(calls, 1):
        edge, before = x["pulse"] and not before, x["pulse"]
        total = 0 if x["reset"] else total + edge
        edges += edge
        if n % 100 == 0:
            per, edges = edges, 0
        yield total, per


def analog(calls, _late):
    value = 0.0
    for x in calls:
        broken = x["raw"] < -4864
        if not broken:
            value = x["at_zero"] + (x["at_full"] - x["at_zero"]) * min(max(x["raw"], 0), 27648) / 27648
        yield value, broken, x["raw"] > 32511


def average(calls, _late):
    kept, last = [], None
    for x in calls:
        size = min(max(x["size"], 1), 20)
        kept, last = [] if size != last else kept, size
        if x["take"]:
            kept = [*kept, x["sample"]][-size:]
        yield sum(kept) / len(kept) if kept else 0.0, len(kept)


def conveyor(calls, late):
    state, was, n = 0, {"start": False, "reset": False}, 0
    for x in calls:
        edge = {k: x[k] and not was[k] for k in was}
        was = {k: x[k] for k in was}
        if state in (1, 2) and (x["stop"] or not x["safe"]):
            state = 0
        elif state == 0 and edge["start"] and not x["stop"] and x["safe"]:
            state, n = 1, 0
        elif state == 1:
            n += 1
            if n >= 200 + late[0]:
                state, n = 2, 0
        elif state == 3 and edge["reset"]:
            state = 0
        if state == 2:
            n = n + 1 if x["blocked"] else 0
            if n > 300 + late[1]:
                state = 3
        yield state, state == 2, state == 1, state == 3


def pid(calls, _late):
    i, last = 0.0, None
    for x in calls:
        e = x["setpoint"] - x["actual"]
        d = 0.0 if last is None else x["kd"] * (last - x["actual"]) / 0.01
        last = x["actual"]
        if x["manual"]:
            out, cut = min(max(x["manual_out"], 0.0), 100.0), False
            i = out - x["kp"] * e
        else:
            new = i + x["ki"] * e * 0.01
            raw = x["kp"] * e + new + d
            out = min(max(raw, 0.0), 100.0)
            cut = out != raw
            i = i if cut else new
        yield out, cut


def recipe(calls, _late):
    was, step, left, plan = False, 0, 0, []
    for x in calls:
        edge, was, done = x["start"] and not was, x["start"], False
        if x["abort"]:
            step, plan = 0, []
        else:
            if step and not left:
                step, done = 0, not plan
            elif not step and edge:
                plan = [(k, t // 10, c) for k, (t, c) in enumerate(zip(x["durations"], x["temperatures"], strict=True), 1) if t]
                done = not plan
            if not step and plan:
                step, left, temp = plan.pop(0)
            if step and not x["pause"]:
                left -= 1
        yield step, temp if step else 0.0, done


T = {"BOOL": bool, "INT": int, "DINT": int, "REAL": float, "TIME": int}
LATE = {"debounce": 2, "conveyor": 2}  # so many timers: each may be up to two calls late or one early, always by the same


def scenes(task, seed):
    """Lists of (inputs that change, calls they stay). The first one sets them all. Nothing here hangs on a call more or less where the text leaves it open."""
    r = random.Random(f"plc {task} {seed}")
    if task == "debounce":
        for hold in (50, 200, 1000):
            n, raw, out = hold // 10, False, [({"raw": False, "hold": hold}, 5)]
            for _ in range(14):
                raw = not raw
                out.append(({"raw": raw}, r.randint(1, n - 3) if r.random() < 0.5 and n > 4 else r.randint(n + 5, 2 * n + 9)))
            yield out
    if task == "tank":
        yield [({"level": 50.0, "low": 20.0, "high": 80.0, "sensor_ok": True}, 3), *(({"level": v}, 2) for v in (20.5, 20.0, 19.0, 50.0, 79.5, 80.0, 79.0, 21.0, 20.0, 60.0, 90.0)),
               ({"level": 10.0}, 2), ({"level": 50.0}, 2), ({"sensor_ok": False}, 3), ({"sensor_ok": True}, 3), ({"level": 15.0, "sensor_ok": False}, 2), ({"sensor_ok": True}, 2),
               ({"level": 40.0}, 2), ({"low": 80.0}, 2), ({"low": 90.0}, 2), ({"low": 20.0}, 2), ({"level": 20.0}, 2), ({"level": 85.0}, 1), ({"high": 20.0, "level": 5.0}, 2), ({"high": 60.0}, 2), ({"level": 60.0}, 2)]
        yield [({"level": 5.0, "low": 10.0, "high": 30.0, "sensor_ok": True}, 1), *(({"level": round(r.uniform(0, 40), 1), "sensor_ok": r.random() < 0.85}, 1) for _ in range(150))]
    if task == "pulses":
        yield [({"pulse": True, "reset": False}, 3), *(({"pulse": k % 2 == 1, "reset": r.random() < 0.08}, r.randint(1, 6)) for k in range(160))]
        yield [({"pulse": False, "reset": False}, 98), ({"pulse": True}, 1), ({"pulse": False}, 1), ({"pulse": True}, 1), ({"pulse": False}, 98), ({"pulse": True}, 1), ({"pulse": True, "reset": True}, 4),
               ({"reset": False}, 5), ({"pulse": False}, 2), ({"pulse": True}, 100), ({"pulse": False}, 1), ({"pulse": True, "reset": True}, 1), ({"reset": False}, 100)]
    if task == "analog":
        for lo, hi in ((0.0, 100.0), (-50.0, 150.0), (10.0, -10.0)):
            raws = [-32768, -5000, 0, 1, 13824, 27647, 27648, 27649, 32511, 32512, 32767, -4864, 20000, -4865, -4864, -1, 6912, -6000, 30000]
            yield [({"raw": raws[0], "at_zero": lo, "at_full": hi}, 1), *(({"raw": x}, 1) for x in raws[1:]), *(({"raw": r.randint(-32768, 32767)}, 1) for _ in range(40))]
    if task == "average":
        yield [({"sample": 32767, "take": False, "size": 20}, 2), ({"take": True}, 25), ({"sample": -32768}, 30), ({"take": False, "sample": 7}, 3), ({"size": 0}, 2), ({"take": True}, 2), ({"sample": 9}, 2),
               ({"size": 99}, 1), *(({"sample": r.randint(-32768, 32767)}, 1) for _ in range(30)), ({"size": 3}, 1), ({"size": 1, "take": False}, 1)]
        yield [({"sample": 5, "take": True, "size": 4}, 1), *(({"sample": r.randint(-900, 900), "take": r.random() < 0.7, "size": r.choice((4, 4, 4, 4, 4, 4, 4, 7, 7, 1))}, 1) for _ in range(150))]
    if task == "conveyor":
        idle = {"start": False, "stop": False, "safe": True, "blocked": False, "reset": False}
        run = [({"start": True}, 5), ({"start": False}, 230)]
        yield [(idle, 3), *run, ({"blocked": True}, 250), ({"blocked": False}, 2), ({"blocked": True}, 280), ({"blocked": False}, 5), ({"stop": True}, 3), ({"stop": False}, 3), ({"start": True}, 240),
               ({"stop": True}, 2), ({"stop": False}, 20), ({"start": False}, 2), ({"start": True}, 100), ({"safe": False}, 2), ({"safe": True}, 230), ({"start": False}, 2), ({"stop": True}, 2), ({"start": True}, 2),
               ({"stop": False}, 10), ({"start": False}, 2), ({"safe": False}, 2), ({"start": True}, 2), ({"safe": True}, 10), ({"start": False}, 2), *run, ({"safe": False}, 1), ({"safe": True}, 5)]
        yield [(idle, 3), ({"reset": True}, 3), *run, ({"blocked": True}, 330), ({"blocked": False}, 5), ({"stop": True}, 2), ({"stop": False}, 2), ({"start": True}, 5), ({"safe": False}, 5), ({"safe": True}, 5),
               ({"reset": False}, 3), ({"reset": True}, 3), ({"reset": False}, 20), ({"start": False}, 3), *run, ({"stop": True}, 1), ({"stop": False}, 3), ({"start": True}, 150), ({"start": False, "stop": True}, 2), ({"stop": False}, 2),
               ({"blocked": True}, 330), ({"blocked": False}, 5), *run]
    if task == "pid":
        base = {"setpoint": 50.0, "actual": 48.0, "kp": 2.0, "ki": 5.0, "kd": 0.0, "manual": False, "manual_out": 0.0}
        yield [(base, 60), ({"actual": 49.5}, 40), ({"actual": 53.0}, 40), ({"setpoint": 200.0}, 60), ({"setpoint": 51.3}, 60), ({"manual": True, "manual_out": 35.0}, 20), ({"manual_out": 140.0}, 5),
               ({"manual_out": -3.0}, 5), ({"manual_out": 42.0}, 5), ({"manual": False}, 60)]
        yield [({**base, "kd": 0.05, "kp": 1.5}, 1), *(({"actual": round(48 + 4 * r.random(), 2)}, 1) for _ in range(80)), ({"setpoint": 52.0}, 1), ({"actual": 50.0}, 5), ({"manual": True, "manual_out": 60.0}, 3), ({"actual": 40.0}, 3), ({"manual": False}, 30),
               *(({"actual": round(30 + 40 * r.random(), 1)}, 1) for _ in range(60))]
    if task == "recipe":
        one = {"start": False, "pause": False, "abort": False, "durations": (50, 30, 0, 10, 40), "temperatures": (80.0, 120.5, 60.0, 200.0, 25.0)}
        go = [({"start": True}, 1), ({"start": False}, 25)]
        yield [(one, 3), *go, ({"start": True}, 40), ({"start": False}, 2), ({"start": True}, 3), ({"start": False, "pause": True}, 7), ({"pause": False}, 3), ({"pause": True}, 1), ({"pause": False}, 20),
               ({"start": True}, 4), ({"abort": True}, 2), ({"abort": False}, 10), ({"start": False}, 2), ({"durations": (0, 0, 0, 0, 0)}, 1), *go, ({"durations": (0, 20, 0, 0, 0)}, 1), *go]
        yield [(one, 2), ({"start": True}, 3), ({"durations": (10, 10, 10, 10, 10), "temperatures": (1.0, 2.0, 3.0, 4.0, 5.0)}, 6), ({"start": False}, 2), ({"start": True}, 1), ({"start": False}, 12), *go,
               ({"durations": tuple(r.choice((0, 10, 20, 70, 130)) for _ in range(5)), "start": False}, 2), ({"start": True}, 1), ({"start": False}, 60), ({"start": True}, 2), ({"abort": True}, 1), ({"abort": False}, 5)]


def block(task):
    """The block's name, inputs and outputs {name: type}, from the file as it is given."""
    text = (HERE / f"{task}.st").read_text()

    def names(kind):
        return dict(re.findall(r"(\w+) : ([^;]+);", re.search(rf"VAR_{kind}\n(.*?)END_VAR", text, re.DOTALL)[1]))
    return re.search(r"FUNCTION_BLOCK (\w+)", text)[1], names("INPUT"), names("OUTPUT")


def literal(kind, x):
    if kind.startswith("ARRAY"):
        return [literal(kind.split(" OF ")[1], v) for v in x]
    return {"BOOL": lambda: str(x).upper(), "TIME": lambda: f"T#{x}ms", "REAL": lambda: f"REAL#{x!r}"}.get(kind, lambda: str(x))()


def driver(task, scene):
    """The test's own program: sets the inputs, calls the block, prints its outputs, and moves the clock by 10 ms."""
    name, ins, outs = block(task)
    form = " ".join("%.6f" if t == "REAL" else "%d" for t in outs.values())
    shown = ", ".join(f"REAL_TO_LREAL(hidden_fb.{k})" if t == "REAL" else f"SEL(hidden_fb.{k}, DINT#0, DINT#1)" if t == "BOOL" else f"TO_DINT(hidden_fb.{k})" for k, t in outs.items())
    body = []
    for new, n in scene:
        for k, v in new.items():
            v = literal(ins[k], v)
            body += [f"hidden_fb.{k}[{i}] := {x};" for i, x in enumerate(v, 1)] if isinstance(v, list) else [f"hidden_fb.{k} := {v};"]
        body.append(f"hidden_calls({n});")
    return f"""{{external}}
FUNCTION printf : DINT
VAR_INPUT {{ref}} format : STRING; END_VAR
VAR_INPUT args : ...; END_VAR
END_FUNCTION
{{external}}
FUNCTION __mock_time_advance_ns
VAR_INPUT nanos : ULINT; END_VAR
END_FUNCTION
VAR_GLOBAL hidden_fb : {name}; END_VAR
FUNCTION hidden_calls
VAR_INPUT n : DINT; END_VAR
VAR k : DINT; END_VAR
FOR k := 1 TO n DO
hidden_fb();
printf('@@ {form}$N', {shown});
__mock_time_advance_ns(ULINT#10000000);
END_FOR
END_FUNCTION
FUNCTION main : DINT
{chr(10).join(body)}
END_FUNCTION
"""


def unrolled(scene):
    now, calls = {}, []
    for new, n in scene:
        now = {**now, **new}
        calls += [now] * n
    return calls


def close(got, want, kinds):
    return all(abs(g - w) <= max(0.02, 2e-5 * abs(w)) if t == "REAL" else g == int(w) for g, w, t in zip(got, want, kinds, strict=True))


def errors(path):
    """What the compiler says to this file, "" if it takes it."""
    try:
        ran = subprocess.run([RUSTY / "plc", "-c", path, "-o", "/tmp/plc-errors.o", "--error-format=clang", *STD], check=False, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return "error: the compiler never ends"
    return (ran.stdout + ran.stderr).strip() or "error: no reason given" if ran.returncode else ""


def tested(task, seed, path, at):
    """What is wrong with the outputs, "" if nothing."""
    outs, model = block(task)[2], globals()[task]
    slack = [dict(enumerate(x)) for x in itertools.product((0, 1, -1, 2), repeat=LATE.get(task, 1))] if task in LATE else [{}]
    shutil.rmtree(at, ignore_errors=True)
    at.mkdir(parents=True)
    for s, scene in enumerate(scenes(task, seed)):
        (at / f"{s}.st").write_text(driver(task, scene))
        made = subprocess.run(["timeout", "60", RUSTY / "plc", path.resolve(), f"{s}.st", "--error-format=clang", *STD, f"-L{RUSTY}/lib", "-liec61131std", "-lm", "--linker=cc", "-o", f"{s}.out"],
                              check=False, cwd=at, capture_output=True, text=True)
        if made.returncode:
            return "its inputs and outputs aren't the given ones, or it doesn't link: " + next((x for x in (made.stdout + made.stderr).splitlines() if "error" in x), "")[:160]
        try:
            ran = subprocess.run([f"./{s}.out"], check=False, cwd=at, capture_output=True, text=True, timeout=20, errors="replace")
        except subprocess.TimeoutExpired:
            return f"scene {s}: never ends"
        got, calls = [[float(v) for v in x.split()[1:]] for x in ran.stdout.splitlines() if x.startswith("@@")], unrolled(scene)
        if len(got) != len(calls):
            return f"scene {s}: crashes in call {len(got) + 1}"
        left, first = [], (-1, "")
        for late in slack:  # the first one is the text, word for word
            bad = next(((n, w) for n, (g, w) in enumerate(zip(got, model(calls, late), strict=True)) if not close(g, w, outs.values())), None)
            if bad is None:
                left.append(late)
            elif bad[0] > first[0]:
                first = bad[0], f"scene {s}, call {bad[0] + 1}: {', '.join(f'{k} {g:g} not {float(w):g}' for k, g, w in zip(outs, got[bad[0]], bad[1], strict=True) if abs(g - w) > 0.001)}, inputs {calls[bad[0]]}"
        if not left:
            return first[1]
        slack = left
    return ""


def grade(end, task, seed, work, at):
    code = work / f"{task}.st"
    row = {"end": "done" if end == "gave up" else end, "compiles": True, "pass": False, "why": "", "errors": ""}
    if not code.is_file():
        return row | {"compiles": False, "why": f"no {task}.st"}
    if said := errors(code):
        return row | {"compiles": False, "why": f"doesn't compile: {next((x for x in said.splitlines() if 'error' in x), said)[:160]}", "errors": said[-6000:]}
    wrong = tested(task, seed, code, at)
    if wrong and code.read_text() == (HERE / f"{task}.st").read_text():
        wrong = "the file is as given"
    why = f"{end}, the file {'fails: ' + wrong if wrong else 'is right'}" if end != "done" else wrong
    return row | {"pass": not why, "why": why}


def demo():
    spec = importlib.util.spec_from_file_location("data_demo", "bench/ladder/data-demo.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def project(arm, task, work):
    work.mkdir()
    shutil.copy(HERE / f"{task}.st", work)
    if arm == "checked":
        (work / ".mentat").mkdir()
        (work / ".mentat/checks").write_text(f"st-check {task}.st\n")
    subprocess.run("git init -qb main && git add -Af && git -c user.name=t -c user.email=t@example.com commit -qm start", shell=True, cwd=work, check=True)


def run(arm, task, seed, env, folder):
    d, work, began = demo(), WORK / f"{task}-{seed}", time.monotonic()
    d.ASKS = (ASK.format(task),)
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir()
    project(arm, task, work)
    env = {**env, "PYTHONPATH": str(Path.cwd() / "src"), "MENTAT_ALLOW_MAIN": "1"}
    if arm == "checked":
        env["PATH"] = f"{RUSTY}/bin:{env['PATH']}"
    with (folder / "run.log").open("w") as log:
        end, said, wrote, asked = d.talk(work, env, seed, log)
    text = (folder / "run.log").read_text()
    shutil.move(work, folder / "work")
    row = grade(end, task, seed, folder / "work", folder / "test") | {
        "asked": asked, "wall_s": round(time.monotonic() - began), "sent_back": text.count("(checks failed: st-check"),
        "looked": [x for x in (RUSTY.name, *SIGNS) if x in text.lower()]}
    (folder / "summary.json").write_text(json.dumps(row))  # the card's watchdog reads it as progress
    (folder / "answer.md").write_text("\n\n".join([f"# {arm} {task} {seed}: {end}. {row['why']}", *said[-1:], *wrote[-1:]]) + "\n")
    return row


def step(rows):
    ran = {(r["arm"], r["task"], r["seed"]): r for r in rows}
    told = ". ".join(f"{r['arm']} {r['task']} {r['seed']}: {r['why']}" for r in rows if not r["pass"]) or "nothing failed"
    if peeked := [f"{r['arm']} {r['task']} {r['seed']}" for r in rows if r.get("looked")]:
        told += f". Read these, they saw the test or the compiler's folder: {', '.join(peeked)}"
    pairs = [(t, s) for s in SEEDS for t in TASKS]
    if len([r for r in rows if r.get("looked") and r["arm"] == "alone"]) >= SPOILED:
        return f"No answer: a run without the compiler is spoiled. {told}"
    for t, s in pairs:
        if ("alone", t, s) not in ran:
            return "alone", t, s
    alone = sum(ran["alone", *p]["pass"] for p in pairs)
    if alone >= ROOM:
        return f"No room: {alone} of {len(pairs)} right without the compiler. {told}"
    broken = [p for p in pairs if not ran["alone", *p]["compiles"]]
    if len(broken) < MORE:
        return f"No: {alone} of {len(pairs)} right without the compiler, and only {len(broken)} don't compile, so it can't win {MORE} more. {told}"
    order = broken + [p for p in pairs if p not in broken]
    seen = [ran["checked", *p]["pass"] for p in order if ("checked", *p) in ran]
    won, left = sum(seen), len(order) - len(seen)
    now = f"{won} of {len(seen)} right with the compiler, {alone} of {len(pairs)} without. {told}"
    if len(seen) >= min(8, len(broken)) and not any(seen[:min(8, len(broken))]):
        return f"No: none of the blocks that didn't compile is won. {now}"
    if won >= alone + MORE:
        return f"Yes: {now}"
    if won + left < alone + MORE:
        return f"No: {now}"
    return "checked", *order[len(seen)]


def check():
    """The compiler is there, takes a right block, and the test tells it from a wrong one."""
    subprocess.run(["sh", HERE / "install.sh", RUSTY], check=True)
    (RUSTY / "bin").mkdir(exist_ok=True)
    (RUSTY / "bin/st-check").write_text(CHECK)
    (RUSTY / "bin/st-check").chmod(0o755)
    for task in TASKS:
        if (why := grade("done", task, 42, HERE, RUSTY / "t")["why"]) != "the file is as given":
            raise RuntimeError(f"{task}: an empty block should compile and fail the test, not: {why or 'pass'}")
