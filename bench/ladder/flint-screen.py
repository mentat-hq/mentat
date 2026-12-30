"""Does Flint 1.1 solve coding tasks in mentat that qwen3.8:27b-q3 never solved? (rule by Fable, Dec 29 2026, written before any run; ends Jan 6 2027)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/flint-screen.py -f model=none -f tier=4060ti -f cap=1 -f run=flint-a
    and run=flint-b once a has passed its box check. At most $2.50 for the whole trial of Flint, this plan and what follows it.

Question: is Flint 1.1 (Unsloth's UD-IQ3_XXS, 14.6 GB, Apache 2.0) worth a comparison with qwen3.8:27b-q3 on a 16 GB card?
Bar: 45 tokens per second and fewer than 2 template errors, then at least 2 of 6 tasks passed over both cards. Fewer: dropped.
Baseline: qwen3.8:27b-q3 has no passed standard run of these 6 on llama.cpp, in 1 to 5 saved runs each. No Qwen run here.
Code: 43b0355

1. The box, before any task. Dropped if mentat's own preset (32k context, q8_0 cache, every layer on the card) can't load it or leaves a layer
   off the card. The speed is taken over two replies together: code from an empty chat, and an answer behind about 20,000 tokens of code.
   Under 45 tokens per second: no verdict, one more card; under 45 on two cards: dropped. Others measured 64.7 on this kind of card.
   "On the card" means that the card holds at least as many bytes as the model's file: the first card (evals run 52678482304, no verdict, $0.02)
   showed that the server's log has no line on the layers. It had loaded, 14.2 GiB on the card, about 80 tokens per second.
   A tool call that doesn't come back as one is a matter between llama.cpp and the template: no verdict, and it is looked at.
2. Card a, pr204, which Qwen nearly always passes. Two template errors in the box check and pr204 together: dropped. A template error is a chat
   that the server can't render. A failed pr204 gets seed 43, a second fail: dropped.
3. The 6 tasks, seed 42, 30 minutes each, three on each card. A timeout is a fail. Fewer than 2 passes over both cards: dropped. Once 5 have
   failed, what still runs is stopped by hand. Card b starts once pr204 has passed on card a.
4. With 2 or more passes, Flint alone runs seeds 43 and 44 on each task it passed. A task holds at 2 of 3 passes. Fewer than 2 hold: dropped.
   One pass on one seed proves little: Glimmer's wins and one of Qwen4's fell on repeat.
5. Only then Flint and Qwen go side by side on all 21 tasks, on one commit, and Flint stays only with at least 3 more tasks. Two held tasks
   are at most +2, so the third has to come from there. That costs more than is left of the $2.50: a new plan, and the person's yes.

The 6 are all reviewed tasks without a passed standard run of Qwen (issue 345's run list, read Dec 30). pr143, pr250 and pr342 stood on the older
list, but Qwen passed them on Dec 25. pr150 passed only with thinking off or with a trial add-on on llama.cpp. Most rest on few Qwen runs.
Replies that hit mentat's limit of 9,600 tokens, and replies the server couldn't parse (mentat asks again), are counted in the verdict and
decide nothing. The limit stays: the question is Flint in mentat as it is.

mentat gets no entry for the model. The run uses a copy of this commit with one added beside it. Flint gets its maker's sampling. Its
template seems to have no thinking levels and no off switch; the box check saves what it renders.
"""
import hashlib
import http.client
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

MODEL = "none"  # the box downloads only Flint
ARMS = {"flint": {}}
HOURS = 3.75  # no run starts after this
DOWNLOAD_GB = 14.7
FAST = 45
PARTS = {"a": ("pr210", "pr146", "pr410"), "b": ("pr248", "pr332", "pr150")}
OUT = Path(sys.argv[sys.argv.index("--out") + 1]).name if "--out" in sys.argv else ""
PART = OUT.rpartition("-")[2]  # the folder has the run's name
EASY = "pr204"
NAME = "flint-1.1:40b-q3"
ENTRY = {"uses": "trial", "modelfile": "qwen3.8"}  # the same sampling as its maker's: temperature 1, top-k 20, top-p 0.95
SAMPLING = {"temperature": 1, "top_k": 20, "top_p": 0.95, "min_p": 0, "repeat_penalty": 1}
REPO, FILE = "unsloth/flint-v1.1-GGUF", "flint-v1.1-UD-IQ3_XXS.gguf"
HUB = "https://huggingface.co"
ROOT, TRIAL = Path.cwd(), Path.home() / "flint-mentat"
BAD = re.compile(r"(?i)(got exception|error|failed).*(template|jinja)")  # the server can't render a chat
UNREAD = re.compile(r"(?i)failed to parse")  # a reply it can't read
TOOL = {"type": "function", "function": {"name": "write_file", "description": "Write a complete file", "parameters": {
    "type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}}}
CODE = ("Write intervals.py: merge(xs), subtract(xs, ys), length(xs) and gaps(xs) for half-open integer intervals, each with type hints, "
        "a docstring with one example, and a unittest class that covers empty lists, touching pairs and nested pairs.")


def mentat(*args):
    """The copy's own mentat. Raises when it fails."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("MENTAT_")} | {"PYTHONPATH": str(TRIAL / "src")}
    r = subprocess.run([sys.executable, *args], cwd=TRIAL, env=env, capture_output=True, text=True, timeout=900, check=False)
    if r.returncode:
        raise ValueError(f"{args[-1][:40]}: {(r.stdout + r.stderr)[-200:].strip()}")
    return r.stdout


def alive():
    """The box's watchdog takes a fresh setup.log as progress; without any for 45 minutes it destroys the box."""
    if os.path.exists("/root/setup.log"):
        os.utime("/root/setup.log")


def listed():
    """The repo's revision and the checksum the site lists for the file."""
    for wait in (10, 60, None):  # a rented box can lose its name lookup for a moment
        try:
            with urllib.request.urlopen(f"{HUB}/api/models/{REPO}/revision/main?blobs=true", timeout=60) as r:
                info = json.load(r)
            return info["sha"], {f["rfilename"]: f["lfs"]["sha256"] for f in info["siblings"] if f.get("lfs")}[FILE]
        except OSError:
            if wait is None:
                raise
            time.sleep(wait)


def fetch(dest):
    """Download the model and check it, going on where a dropped line left off."""
    (revision, want), got, done, size, end = listed(), hashlib.sha256(), 0, None, time.monotonic() + 1800
    print(f"{REPO} at {revision}, sha256 {want}", flush=True)
    part = dest.with_suffix(".part")
    with part.open("wb") as f:
        while size is None or done < size:
            if time.monotonic() > end:
                raise ValueError(f"only {done / 1e9:.1f} GB of the model came in 30 minutes")
            req = urllib.request.Request(f"{HUB}/{REPO}/resolve/{revision}/{FILE}", headers={"Range": f"bytes={done}-"})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    if r.status != 206:
                        raise ValueError("the site can't go on in the middle of a file")
                    size = int(r.headers["Content-Range"].rsplit("/", 1)[1])
                    while time.monotonic() < end and (chunk := r.read(4 << 20)):
                        f.write(chunk)
                        got.update(chunk)
                        done += len(chunk)
            except (OSError, http.client.HTTPException):
                time.sleep(5)
    if got.hexdigest() != want:
        raise ValueError("the model arrived damaged")
    part.replace(dest)


def check():
    """Builds the copy and fetches the model. Raises only for what is the box's fault or ours, never for the model's."""
    tasks = ",".join((EASY, *PARTS[PART]))  # a run name without a part ends here
    if not TRIAL.exists():
        subprocess.run(["git", "worktree", "add", "-q", "--detach", str(TRIAL)], cwd=ROOT, check=True)
        catalog = TRIAL / "src/mentat/model_sources.json"
        had = json.loads(catalog.read_text())
        had["models"][NAME] = ENTRY
        catalog.write_text(json.dumps(had))
    grading = subprocess.Popen([sys.executable, "bench/selfhost/run.py", "--selftest", "--only", tasks], cwd=ROOT,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)  # beside the download: can this box grade them?
    try:
        folder = Path(mentat("-c", f"from mentat import engine; print(engine._folder({NAME!r}))").strip())
        folder.mkdir(parents=True, exist_ok=True)
        if not (folder / "weights.gguf").exists():
            fetch(folder / "weights.gguf")
        alive()
        said = grading.communicate(timeout=2100)[0]
    finally:
        grading.kill()
    if grading.returncode:
        bad = re.findall(r"^BAD +(\S+)", said, re.MULTILINE)
        raise ValueError(f"this box can't grade {' '.join(bad) or said[-200:]}")
    if (busy := card()) > 300:
        raise ValueError(f"{busy} MB of the card are in use before the start")
    mentat("-m", "mentat", "engine", "stop")
    mentat("-m", "mentat", "engine", "start")
    preset = mentat("-c", "from mentat import engine; print((engine.DIR / 'models.ini').read_text())")
    for line in (f"alias = {NAME}", "ctx-size = 32768", "n-gpu-layers = 999", "cache-type-k = q8_0", "fit = off"):
        if line not in preset:
            raise ValueError(f"mentat's preset has no {line!r}")
    sent = json.loads(mentat("-c", f"import json; from mentat import llamacpp, llm; print(json.dumps(llamacpp.request("
                                   f"llm.body({NAME!r}, [dict(role='user', content='hi')], 32768))))"))
    if any(sent.get(k) != v for k, v in SAMPLING.items()):
        raise ValueError(f"the model would not get its settings: {sent}")
    alive()


def card():
    r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True, check=False)
    return int(r.stdout.split()[0]) if r.stdout.split() else 0


def server_log():
    return Path(mentat("-c", "from mentat import engine; print(engine.DIR / 'server.log')").strip())


ASK = """
import json, sys, urllib.error, urllib.request
from mentat import llamacpp
path, body = json.load(sys.stdin)
req = urllib.request.Request(llamacpp.api() + path, json.dumps(body).encode(), llamacpp.headers())
try:
    with llamacpp._open(req, timeout=900) as r:
        print(json.dumps(json.load(r)))
except urllib.error.HTTPError as e:
    print(json.dumps(dict(why=e.read().decode(errors="replace")[:300])))
"""


def ask(text, most, path="/v1/chat/completions", **more):
    """The server's answer. {"why": ...} when the server refused; raises OSError when the question itself went wrong."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("MENTAT_")} | {"PYTHONPATH": str(TRIAL / "src")}
    body = {"model": NAME, "stream": False, "max_tokens": most, "seed": 42, "messages": [{"role": "user", "content": text}], **SAMPLING, **more}
    r = subprocess.run([sys.executable, "-c", ASK], input=json.dumps([path, body]), cwd=TRIAL, env=env, capture_output=True, text=True,
                       timeout=1000, check=False)
    if r.returncode:
        raise OSError(r.stderr[-200:].strip())
    return json.loads(r.stdout)


def box(folder):
    """Step 1. Only a load that fails, or a layer off the card, goes against the model. Anything else unexpected is void, with its reason."""
    code = "".join(p.read_text() for p in sorted((ROOT / "src/mentat").glob("a*.py")))[:70_000]
    said, trouble = [], ""
    try:
        said.append(ask(CODE, 800))
        if "why" not in said[0]:
            said.append(ask(code + "\n\nExplain what this code does, file by file.", 1200))
            said.append(ask("Use write_file to create hello.py, a script that prints hello.", 3000, tools=[TOOL]))
            said.append([ask("hi", 1, "/apply-template", tools=[TOOL], chat_template_kwargs=k) for k in ({}, {"enable_thinking": False})])
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        trouble = f"{type(e).__name__}: {e}"
    used, log = card(), server_log().read_text(errors="replace")
    (folder / "answers.json").write_text(json.dumps(said, indent=1))
    (folder / "server.log").write_text(log)
    size = (Path(mentat("-c", f"from mentat import engine; print(engine._folder({NAME!r}))").strip()) / "weights.gguf").stat().st_size
    return judge(said, trouble, log, used * 2**20 / 1e9, size / 1e9)


def judge(said, trouble, log, used, size):
    """used, size: GB on the card, and of the model's file."""
    row = {"end": "done", "pass": False, "gb": round(used, 1), "file": round(size, 1), "template_errors": len(errors(log))}
    if row["template_errors"] >= 2:
        return row
    if failed := re.findall(r"error loading model: .+|.*out of memory.*|.*unable to allocate.*", log):
        return {**row, "why": failed[-1].strip()[-120:]}
    if trouble or len(said) < 4 or any("why" in s for s in said[:3]):
        return {**row, "end": (trouble or next((s["why"] for s in said[:3] if "why" in s), "") or "an answer is missing")[:200]}
    if used < size:
        return {**row, "why": "part of it is not on the card"}
    if not said[2]["choices"][0]["message"].get("tool_calls"):
        return {**row, "end": "its tool call did not come back as one"}
    times = [s["timings"] for s in said[:2]]
    speed = 1000 * sum(t["predicted_n"] for t in times) / sum(t["predicted_ms"] for t in times)
    return {**row, "speed": round(speed, 1), "each": [round(t["predicted_per_second"], 1) for t in times], "prompt": times[1]["prompt_n"],
            "reads": round(times[1]["prompt_per_second"]), "pass": speed >= FAST}


def errors(log):
    return [x for x in log.splitlines() if BAD.search(x)]


def run(arm, task, seed, env, folder):
    from ladder import bench_run  # the script that runs this plan
    alive()
    began = time.monotonic()
    if task == "box":
        row = box(folder)
        (folder / "summary.json").write_text(json.dumps(row))
        return {**row, "wall_s": round(time.monotonic() - began)}
    log = server_log()
    seen = log.stat().st_size if log.exists() else 0
    row = bench_run(SimpleNamespace(MODEL=NAME, ARGS=["--limit", "1800", "--hang", "600", "--harness", str(TRIAL)]), arm, task, seed, env, folder)
    text = log.read_bytes()
    text = (text[seen:] if len(text) >= seen else text).decode(errors="replace")  # shorter: the server was started anew
    (folder / "server.log").write_text(text)
    bad = errors(text)
    (folder / "template-errors.txt").write_text("\n".join(bad))
    if task == EASY and len(bad) >= 2 and row["end"] not in ("done", "timeout"):  # a chat that can't be rendered ends the run as an error
        row = {**row, "end": "done", "pass": False, "category": "template", "wall_s": round(time.monotonic() - began)}
    try:
        r = json.loads((folder / "summary.json").read_text())["results"][0]
        cut = sum(d == "length" for t in r.get("traces") or () if isinstance(t, dict) for d in t.get("done_reasons") or ())
    except (OSError, ValueError, LookupError):
        cut = 0
    return {**row, "template_errors": len(bad), "cut": cut, "unread": len(UNREAD.findall(text))}


def says(r):
    if r["task"] == "box":
        if "speed" not in r:
            return f"box: {r.get('why', 'template errors')}, card {r['gb']} GB for a file of {r['file']}"
        return f"box {r['speed']} tokens/s ({r['each'][0]} empty, {r['each'][1]} full), reads {r['reads']}, card {r['gb']} GB for a file of {r['file']}"
    more = "".join(f" {k}{r[n]}" for k, n in (("cut", "cut"), ("err", "template_errors"), ("unread", "unread")) if r.get(n))
    return f"{r['task']} {r['seed']} {'pass' if r['pass'] else r['category']} {r['wall_s'] / 60:.0f}{more}"


def step(rows, part=PART):
    got = {(r["task"], r["seed"]): r for r in rows}
    told = ", ".join(map(says, rows))
    if ("box", 42) not in got:
        return "flint", "box", 42
    first = got["box", 42]
    if not first["pass"]:
        slow = "speed" in first
        return f"{f'No verdict, under {FAST} tokens per second: one more card' if slow else 'Drop Flint 1.1 at the box check'}. {told}"
    if part == "a":
        for seed in (42, 43):
            if (EASY, seed) not in got:
                return "flint", EASY, seed
            if sum(r.get("template_errors", 0) for r in rows if r["task"] in ("box", EASY)) >= 2:
                return f"Drop Flint 1.1: template errors. {told}"
            if got[EASY, seed]["pass"]:
                break
        else:
            return f"Drop Flint 1.1: it failed an easy task twice. {told}"
    if left := [t for t in PARTS[part] if (t, 42) not in got]:
        return "flint", left[0], 42
    new = [t for t in PARTS[part] if got[t, 42]["pass"]]
    return f"{len(new)} new in {part}{': ' if new else ''}{' '.join(new)}. {told}"
