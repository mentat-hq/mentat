"""Is a new model worth more than a look? One fixed test for any model. (design by Fable, Dec 30 2026, written before any run)

    1. Add a line to MODELS below and push the branch. The key is the run's name.
    2. gh workflow run evals.yml -f what=decision-test -f plan=bench/ladder/model-trial.py -f model=none -f tier=4060ti -f cap=1 -f run=KEY -f code=BRANCH
    3. Read the verdict. "Go on" names the second run, KEY-hard. Anything else is the end.

Question: does this model beat the one mentat uses on the same card, `against`, by solving coding tasks that one can't, without being slower or worse?
Bar: at least 1.0 times its speed; pr204 solved; at least as many of 6 easy tasks; at least 2 of 6 hard tasks, each at 2 of 3 seeds. Else dropped.
Baseline: `against` on the same card and commit, side by side, for speed and easy tasks. The hard ones are those it has never solved.
Code: ce40140

It stops at the first stage that fails:
1. Speed. Both models load with 32k of context and answer the same questions. What counts is the writing speed behind about 18,000 tokens of code.
   A model too big for the card gets the rest of itself into normal memory, placed by llama.cpp. If it can't load, it is dropped.
2. pr204, seed 42. A failed try in which a reply hit mentat's length limit may be our setup's fault: once more, seed 43. Any other fail: dropped.
3. The six easy tasks, seed 42, the new model first. `against` runs only until the count can't change any more.
4. KEY-hard, a card of its own: the hard tasks. One that passes on seed 42 runs again at once on 43, and on 44 if they disagree. It stops once two
   tasks have held, or two are out of reach.

30 minutes a task, and a timeout is a fail. A run that looked for the merged fix never counts as a pass (bench/selfhost/outside.py).
"No verdict" (a broken card, out of time, a reply llama.cpp can't read) says nothing about the model. At most 3 runs and $3 for one model, and at most
two sizes of it: the biggest first. A pass makes it a candidate, no more: Fable reads it, and the person decides about a default.

HARD goes stale after a new full score, or two weeks after its date: then the hard run refuses to start. The rule was replayed on saved runs
of three dropped models first: tests/test_model_trial_plan.py. The whole test goes if 2 of the next 3 models need more than their line here.
mentat gets no entry for the model. Both models run from a copy of this commit with one added.
"""
import datetime
import hashlib
import http.client
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

QWEN = "qwen3.8:27b-q3"
# sampling: the maker's own. effort: a thinking level, only for a template that has them. tags: it writes <think> and <tool_call> as text
MODELS = {
    "flint-1-1-q3": {"repo": "unsloth/flint-v1.1-GGUF", "file": "flint-v1.1-UD-IQ3_XXS.gguf", "against": QWEN,
                     "sampling": {"temperature": 1, "top_k": 20, "top_p": 0.95, "min_p": 0, "repeat_penalty": 1}},
    "flint-1-1-q4": {"repo": "unsloth/flint-v1.1-GGUF", "file": "flint-v1.1-UD-Q4_K_XL.gguf", "against": QWEN,
                     "sampling": {"temperature": 1, "top_k": 20, "top_p": 0.95, "min_p": 0, "repeat_penalty": 1}},
    "gpt-oss-20b": {"repo": "ggml-org/gpt-oss-20b-GGUF", "file": "gpt-oss-20b-MXFP4.gguf", "against": QWEN,
                    "sampling": {"temperature": 1, "top_k": 0, "top_p": 1, "min_p": 0, "repeat_penalty": 1}},
}
EASY = ("pr204", "pr201", "pr206", "pr261", "pr264", "pr326")
# Failed in the full score of Dec 25 (evals runs 51718947138, 51718949611, 51718952029), and no saved run on llama.cpp has solved them
HARD = {QWEN: ("2026-12-25", ("pr146", "pr210", "pr248", "pr332", "pr410", "pr150"))}
FRESH_DAYS, NEED = 14, 2

MODEL = "none"  # the box's setup downloads no model, check() both
ARMS = {"against": {}, "new": {}}
HOURS = 3.75  # no run starts after this
DOWNLOAD_GB = 40  # Qwen's 14 and up to 26
OUT = Path(sys.argv[sys.argv.index("--out") + 1]).name if "--out" in sys.argv else ""  # the folder has the run's name
KEY = OUT.removeprefix("gh-").removesuffix("-hard")
PART = "hard" if OUT.endswith("-hard") else "easy"
HUB = "https://huggingface.co"
ROOT, TRIAL = Path.cwd(), Path.home() / "trial-mentat"
AFTER = '        if "mmproj" in f:\n'  # in the copy's engine.preset, behind the model's first lines
BAD = re.compile(r"(?i)(got exception|error|failed).*(template|jinja)")  # the server can't render a chat
NO_LOAD = re.compile(r"(?i)error loading model: .+|.*out of memory.*|.*unable to allocate.*")
TOOL = {"type": "function", "function": {"name": "write_file", "description": "Write a complete file", "parameters": {
    "type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}}}


# ---------------------------------------------------------------- the rule

def step(rows, part=PART, key=KEY, hard=None):
    """hard: for a replay of a day with another list."""
    if ("new", "box", 42) not in (got := {(r["arm"], r["task"], r["seed"]): r for r in rows}):
        return ("against" if part == "easy" and ("against", "box", 42) not in got else "new"), "box", 42
    if why := got["new", "box", 42].get("why"):
        return f"Drop {key}: {why}."
    if part == "hard":
        return hard_step(got, key, hard or HARD[MODELS[key]["against"]][1])
    speed, bar = (got[arm, "box", 42]["speed"] for arm in ("new", "against"))
    told = f"{speed} tokens per second, today's model {bar}"
    if speed < bar:
        return f"Drop {key}: too slow, {told}."
    first = got.get(("new", EASY[0], 42))
    if not first:
        return "new", EASY[0], 42
    if not first["pass"]:
        again = got.get(("new", EASY[0], 43))
        if first.get("cut") and not again:
            return "new", EASY[0], 43
        if not (again and again["pass"]):
            return f"Drop {key}: it failed {EASY[0]} ({first['category']}). {told}."
    ran = {arm: [got[arm, t, 42]["pass"] for t in EASY if (arm, t, 42) in got] for arm in ARMS}
    if len(ran["new"]) < len(EASY):
        return "new", EASY[len(ran["new"])], 42
    mine, theirs = sum(ran["new"]), sum(ran["against"])
    told = f"easy {mine} of {len(EASY)}, today's model {theirs} of {len(ran['against'])}; {told}"
    if theirs > mine:
        return f"Drop {key}: worse at easy tasks. {told}{failed(got)}."
    if theirs + len(EASY) - len(ran["against"]) > mine:
        return "against", EASY[len(ran["against"])], 42
    return f"Go on with {key}: start {key}-hard. {told}{failed(got)}."


def hard_step(got, key, tasks):
    held, open_ = [], []
    for task in tasks:
        ran = [got["new", task, s]["pass"] for s in (42, 43, 44) if ("new", task, s) in got]
        if ran.count(True) == 2:
            held.append(task)
        elif not (ran.count(False) == 2 or ran[:1] == [False]):
            open_.append((task, 42 + len(ran)))
    told = f"held {len(held)}{' ' if held else ''}{' '.join(held)}{failed(got)}"
    if len(held) >= NEED:
        return f"{key} is a candidate: {told}. Fable reads it, then the person decides."
    if len(held) + len(open_) < NEED:
        return f"Drop {key}: under {NEED} hard tasks. {told}."
    return "new", *min(open_, key=lambda x: x[1] == 42)  # first the one that has begun


def failed(got):
    lost = [f"{t} {s} {r['category']}{' cut' if r.get('cut') else ''}" for (arm, t, s), r in got.items()
            if arm == "new" and t != "box" and not r["pass"]]
    return f"; failed {', '.join(lost)}" if lost else ""


# ---------------------------------------------------------------- the box

def name(arm):
    return f"trial:{KEY}" if arm == "new" else MODELS[KEY]["against"]


def mentat(*args, stdin=None):
    """The copy's own mentat. Raises when it fails."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("MENTAT_")} | {"PYTHONPATH": str(TRIAL / "src")}
    r = subprocess.run([sys.executable, *args], cwd=TRIAL, env=env, input=stdin, capture_output=True, text=True, timeout=1800, check=False)
    if r.returncode:
        raise ValueError(f"{args[-1][:40]}: {(r.stdout + r.stderr)[-200:].strip()}")
    return r.stdout


def alive():
    """The box's watchdog takes a fresh setup.log as progress; without any for 45 minutes it destroys the box."""
    if os.path.exists("/root/setup.log"):
        os.utime("/root/setup.log")


def card(what="used"):
    """MB of the card in use, or in all."""
    r = subprocess.run(["nvidia-smi", f"--query-gpu=memory.{what}", "--format=csv,noheader,nounits"], capture_output=True, text=True, check=False)
    return int(r.stdout.split()[0]) if r.stdout.split() else 0


def listed(repo, file):
    """The repo's revision, and the checksum and size the site lists for the file."""
    for wait in (10, 60, None):  # a rented box can lose its name lookup for a moment
        try:
            with urllib.request.urlopen(f"{HUB}/api/models/{repo}/revision/main?blobs=true", timeout=60) as r:
                info = json.load(r)
            lfs = {f["rfilename"]: f["lfs"] for f in info["siblings"] if f.get("lfs")}[file]  # KeyError: our line is wrong, no second box
            return info["sha"], lfs["sha256"], lfs["size"]
        except OSError:
            if wait is None:
                raise
            time.sleep(wait)


def fetch(repo, file, dest):
    """Download the model and check it, going on where a dropped line left off."""
    (revision, want, size), got, done, end = listed(repo, file), hashlib.sha256(), 0, time.monotonic() + 2400
    print(f"{repo} {file} at {revision}, sha256 {want}", flush=True)
    part = dest.with_suffix(".part")
    with part.open("wb") as f:
        while done < size:
            if time.monotonic() > end:
                raise ValueError(f"only {done / 1e9:.1f} GB of the model came in 40 minutes")
            req = urllib.request.Request(f"{HUB}/{repo}/resolve/{revision}/{file}", headers={"Range": f"bytes={done}-"})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    if r.status != 206:
                        raise ValueError("the site can't go on in the middle of a file")
                    while time.monotonic() < end and (chunk := r.read(4 << 20)):
                        f.write(chunk)
                        got.update(chunk)
                        done += len(chunk)
            except (OSError, http.client.HTTPException):
                time.sleep(5)
            alive()
    if got.hexdigest() != want:
        raise ValueError("the model arrived damaged")
    part.replace(dest)


def copy_with(trial, top):
    """The copy of this commit that knows the model too."""
    subprocess.run(["git", "worktree", "add", "-q", "--detach", str(top)], cwd=ROOT, check=True)
    catalog = top / "src/mentat/model_sources.json"
    had = json.loads(catalog.read_text())
    had["models"][name("new")] = {"uses": "trial", "modelfile": "trial", "worker_effort": trial.get("effort", ""), "think_tags": bool(trial.get("tags"))}
    catalog.write_text(json.dumps(had))
    (top / "src/mentat/modelfiles/trial.Modelfile").write_text("".join(f"PARAMETER {k} {v}\n" for k, v in trial["sampling"].items()))


def spill(top):
    """The model doesn't fit on the card: llama.cpp places it, the rest goes into normal memory."""
    engine = top / "src/mentat/engine.py"
    if (text := engine.read_text()).count(AFTER) != 1:
        raise NameError("engine.preset has changed: AFTER doesn't fit it any more")
    engine.write_text(text.replace(AFTER, f'        if name == {name("new")!r}:\n            out += ["fit = on", "n-gpu-layers = auto"]\n' + AFTER))


def check():
    """Builds the copy and fetches both models. Raises only for what is the box's fault or ours, never for the model's."""
    trial = MODELS[KEY]  # a run name that isn't listed ends here
    day, hard = HARD[trial["against"]]
    if PART == "hard" and (datetime.date.today() - datetime.date.fromisoformat(day)).days > FRESH_DAYS:
        raise KeyError(f"the hard tasks are from {day}: list them anew")
    if not TRIAL.exists():
        copy_with(trial, TRIAL)
    grading = subprocess.Popen([sys.executable, "bench/selfhost/run.py", "--selftest", "--only", ",".join(hard if PART == "hard" else EASY)], cwd=ROOT,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)  # beside the download: can this box grade them?
    try:
        folder = Path(mentat("-c", f"from mentat import engine; print(engine._folder({name('new')!r}))").strip())
        folder.mkdir(parents=True, exist_ok=True)
        if not (folder / "weights.gguf").exists():
            fetch(trial["repo"], trial["file"], folder / "weights.gguf")
        if PART == "easy":
            mentat("-m", "mentat", "engine", "get", name("against"))
        alive()
        said = grading.communicate(timeout=2100)[0]
    finally:
        grading.kill()
    if grading.returncode:
        bad = re.findall(r"^BAD +(\S+)", said, re.MULTILINE)
        raise ValueError(f"this box can't grade {' '.join(bad) or said[-200:]}")
    if (busy := card()) > 300:
        raise ValueError(f"{busy} MB of the card are in use before the start")
    if (folder / "weights.gguf").stat().st_size / 2**20 > card("total") - 1500 and "fit = on" not in (TRIAL / "src/mentat/engine.py").read_text():
        spill(TRIAL)
    fresh()
    preset = mentat("-c", "from mentat import engine; print((engine.DIR / 'models.ini').read_text())")
    if f"alias = {name('new')}" not in preset or "ctx-size = 32768" not in preset:
        raise ValueError("mentat's preset lacks the model or its 32k of context")
    sent = json.loads(mentat("-c", f"import json; from mentat import llamacpp, llm; print(json.dumps(llamacpp.request("
                                   f"llm.body({name('new')!r}, [dict(role='user', content='hi')], 32768))))"))
    if any(sent.get(k) != v for k, v in trial["sampling"].items()):
        raise ValueError(f"the model would not get its settings: {sent}")
    alive()


def fresh():
    """An empty card and a new server."""
    mentat("-m", "mentat", "engine", "stop")
    mentat("-m", "mentat", "engine", "start")


ASK = """
import json, sys, urllib.error, urllib.request
from mentat import llamacpp
body = json.load(sys.stdin)
body = {"stream": False, "seed": 42, **llamacpp.SAMPLING, **llamacpp._model_sampling(body["model"]), **body}
req = urllib.request.Request(llamacpp.api() + "/v1/chat/completions", json.dumps(body).encode(), llamacpp.headers())
try:
    with llamacpp._open(req, timeout=900) as r:
        print(json.dumps(json.load(r)))
except urllib.error.HTTPError as e:
    print(json.dumps(dict(why=e.read().decode(errors="replace")[:300])))
"""


def ask(arm, text, most, **more):
    """The server's answer, or {"why": ...} when it refused."""
    return json.loads(mentat("-c", ASK, stdin=json.dumps({"model": name(arm), "max_tokens": most, "messages": [{"role": "user", "content": text}], **more})))


def box(arm, folder):
    code = "".join(p.read_text() for p in sorted((ROOT / "src/mentat").glob("a*.py")))[:64_000]
    said, trouble = [], ""
    try:
        said.append(ask(arm, code + "\n\nExplain what this code does, file by file.", 1200))
        if "why" not in said[0]:
            said.append(ask(arm, "Use write_file to create hello.py, a script that prints hello.", 3000, tools=[TOOL]))
    except (ValueError, subprocess.TimeoutExpired) as e:
        trouble = f"{type(e).__name__}: {e}"
    log = server_log().read_text(errors="replace")
    (folder / "answers.json").write_text(json.dumps(said, indent=1))
    (folder / "server.log").write_text(log)
    return judge(arm, said, trouble, log, round(card() * 2**20 / 1e9, 1))


def judge(arm, said, trouble, log, gb):
    """A row with `speed`, or with `why` when the model is to blame. Anything else is void: `end` says what went wrong."""
    row = {"end": "done", "pass": False, "gb": gb}
    if arm == "new" and (out := NO_LOAD.findall(log)):
        return {**row, "why": f"it does not load, {out[-1].strip()[-100:]}"}
    if arm == "new" and len([x for x in log.splitlines() if BAD.search(x)]) >= 2:
        return {**row, "why": "the server can not render its chats"}
    if trouble or len(said) < 2 or any("why" in s for s in said):
        return {**row, "end": (trouble or next((s["why"] for s in said if "why" in s), "") or "an answer is missing")[:200]}
    if not said[1]["choices"][0]["message"].get("tool_calls"):
        return {**row, "end": "its tool call did not come back as one"}
    t = said[0]["timings"]
    return {**row, "pass": True, "speed": round(t["predicted_per_second"], 1), "prompt": t["prompt_n"], "reads": round(t["prompt_per_second"])}


def server_log():
    return Path(mentat("-c", "from mentat import engine; print(engine.DIR / 'server.log')").strip())


def run(arm, task, seed, env, folder):
    from ladder import bench_run  # the script that runs this plan
    alive()
    fresh()
    began = time.monotonic()
    if task == "box":
        row = box(arm, folder)
        return {**row, "wall_s": round(time.monotonic() - began)}
    over, most = threading.Event(), [0]

    def watch():
        while not over.wait(10):
            most[0] = max(most[0], card())
    threading.Thread(target=watch, daemon=True).start()
    try:
        row = bench_run(SimpleNamespace(MODEL=name(arm), ARGS=["--limit", "1800", "--hang", "600", "--harness", str(TRIAL)]), arm, task, seed, env, folder)
    finally:
        over.set()
    log = server_log()
    (folder / "server.log").write_text(log.read_text(errors="replace") if log.exists() else "")
    try:
        r = json.loads((folder / "summary.json").read_text())["results"][0]
        cut = sum(d == "length" for t in r.get("traces") or () if isinstance(t, dict) for d in t.get("done_reasons") or ())
    except (OSError, ValueError, LookupError):
        cut = 0
    # Other names than ladder.py's: it voids a pair whose speeds differ, and two models' speeds do
    return {**row, "tok_s": None, "pace": None, "probe": row.get("tok_s"), "cut": cut, "gb": round(most[0] * 2**20 / 1e9, 1)}
