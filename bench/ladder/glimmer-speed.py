"""Is a 3-bit copy of Muse Glimmer 1.5 30B fast enough on a 16 GB card to be worth a coding test? (rule by Fable, Dec 24 2026, before any run)

    python3 bench/remote/vast.py run --tier 4060ti ... --ladder bench/ladder/glimmer-speed.py

Step 0 of the model's test: no coding task, and nothing about its quality. Each copy gets mentat's own server, build and preset
(32k context, q8_0 cache, every layer on the card), only without a drafter and a vision file, which mentat can't load for it yet.
Speed is tokens per second over two replies together: code from an empty chat, and an answer behind about 26,000 tokens of code.

1. Qwen, as mentat ships it, goes first on the same card. Under 25 from an empty chat: the card is slow or busy, no verdict.
2. The copies follow in this order, and the first that loads and reaches 18 is taken: Unsloth UD-Q3_K_XL, Unsloth UD-IQ3_XXS,
   ISTA GSQ-RCO IQ3_XXS. 18 is the floor of 15 plus the 15% that two cards may differ by (ladder.py).
3. None reaches 18: the fastest one that reaches 15 is taken. None does: the model is dropped.
A copy that doesn't load, runs out of memory, or gets the word at the top of the long prompt wrong is out. Whether a tool call
comes back whole is written down and decides nothing: that is for the next step.
"""
import hashlib
import http.client
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
COPIES = {"ud-q3-k-xl": ("unsloth/Muse-Glimmer-1.5-30B-GGUF", "Muse-Glimmer-1.5-30B-UD-Q3_K_XL.gguf"),
          "ud-iq3-xxs": ("unsloth/Muse-Glimmer-1.5-30B-GGUF", "Muse-Glimmer-1.5-30B-UD-IQ3_XXS.gguf"),
          "gsq-iq3-xxs": ("ISTA-DASLab/Muse-Glimmer-1.5-30B-GSQ-RCO-GGUF", "Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS.gguf")}
ARMS = {"qwen": {}, **{name: {} for name in COPIES}}
HOURS = 2
DOWNLOAD_S = 30 * 60  # a copy; the box is destroyed after 45 minutes without a finished run
FAST, FLOOR, CARD = 18, 15, 25
HUB = "https://huggingface.co"
SAMPLING = {"qwen": {"temperature": 1, "top_k": 20, "top_p": 0.95, "min_p": 0}}  # each maker's own
GLIMMER = {"temperature": 1, "top_k": 64, "top_p": 0.95, "min_p": 0}
CODE = ("Write intervals.py: merge(xs), subtract(xs, ys), length(xs) and gaps(xs) for half-open integer intervals, each with type hints, "
        "a docstring with one example, and a unittest class that covers empty lists, touching pairs and nested pairs.")
WRITE = [{"type": "function", "function": {"name": "write_file", "description": "Write a complete file",
          "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                         "required": ["path", "content"]}}}]


def mentat():
    src = str(Path.cwd() / "src")
    if src not in sys.path:
        sys.path.insert(0, src)
    from mentat import engine, hardware, llamacpp
    return engine, hardware, llamacpp


def check():
    engine, hardware, _ = mentat()
    if not engine.binary() or not engine.files(MODEL):
        raise ValueError("llama.cpp or Qwen is not installed here")
    text = engine.preset([], hardware.detect())
    for line in ("ctx-size = 32768", "n-gpu-layers = 999", "cache-type-k = q8_0", "fit = off"):
        if line not in text:
            raise ValueError(f"mentat's preset has no {line!r}")
    for repo, name in COPIES.values():
        listed(repo, name)  # a wrong name shows now, not after two downloads
    if (free := shutil.disk_usage(Path.home()).free / 1e9) < 16:
        raise ValueError(f"only {free:.0f} GB of disk are free")


def listed(repo, name):
    """The repo's revision and the checksum the site lists for a file."""
    for wait in (10, 60, 120, None):  # a rented box can lose its name lookup for a moment
        try:
            with urllib.request.urlopen(f"{HUB}/api/models/{repo}/revision/main?blobs=true", timeout=60) as r:
                info = json.load(r)
            break
        except OSError:
            if wait is None:
                raise
            time.sleep(wait)
    return info["sha"], next(f["lfs"]["sha256"] for f in info["siblings"] if f["rfilename"] == name)


def fetch(repo, name, dest):
    """Download one file and check it, going on where a dropped line left off. Returns the repo's revision."""
    (revision, want), got, end = listed(repo, name), hashlib.sha256(), time.monotonic() + DOWNLOAD_S
    done, size = 0, None
    with dest.open("wb") as f:
        while size is None or done < size:
            if time.monotonic() > end:
                raise OSError(f"{name}: {done / 1e9:.1f} GB after {DOWNLOAD_S // 60} minutes")
            req = urllib.request.Request(f"{HUB}/{repo}/resolve/{revision}/{name}", headers={"Range": f"bytes={done}-"})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    if r.status != 206:
                        raise ValueError(f"{name}: the site can't go on in the middle of a file")
                    size = int(r.headers["Content-Range"].rsplit("/", 1)[1])
                    while time.monotonic() < end and (chunk := r.read(4 << 20)):
                        f.write(chunk)
                        got.update(chunk)
                        done += len(chunk)
            except (OSError, http.client.HTTPException):
                time.sleep(5)
    if got.hexdigest() != want:
        raise ValueError(f"{name} arrived damaged")
    return revision


def used_mb():
    r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True, check=False)
    return int(r.stdout.split()[0]) if r.stdout.split() else 0


class Server:
    """mentat's server command on a port and in a folder of its own."""

    def __init__(self, preset, folder):
        self.engine, _, self.llamacpp = mentat()
        self.home, self.log = folder / "server", (folder / "server.log").open("w")
        self.home.mkdir()
        (self.home / "models.ini").write_text(preset)
        key = self.home / "key"
        key.touch(0o600)
        key.write_text(secrets.token_urlsafe(32) + "\n")
        os.environ["MENTAT_LLAMACPP_API"] = "http://127.0.0.1:11499"
        os.environ["MENTAT_LLAMACPP_KEY_FILE"] = str(key)

    def __enter__(self):
        binary, real = self.engine.binary(), self.engine.DIR
        try:  # the binary is in mentat's own folder, the preset and the key in ours
            self.engine.DIR = self.home
            cmd = self.engine.command(binary)
        finally:
            self.engine.DIR = real
        env = {k: v for k, v in os.environ.items() if not k.startswith(("LLAMA_", "AIP_", "MENTAT_"))}
        self.p = subprocess.Popen(cmd, stdout=self.log, stderr=self.log, stdin=subprocess.DEVNULL, env=env, start_new_session=True)
        end = time.monotonic() + 60
        while not self.llamacpp.running():
            if self.p.poll() is not None or time.monotonic() > end:
                self.__exit__()
                raise OSError("the server did not start")
            time.sleep(0.3)
        return self

    def __exit__(self, *_):
        self.p.terminate()
        try:
            self.p.wait(20)
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(self.p.pid, signal.SIGKILL)  # its model process, if it is still there
        except ProcessLookupError:
            pass
        self.log.close()
        time.sleep(3)

    def ask(self, name, sampling, text, most, **more):
        body = {"model": name, "stream": False, "max_tokens": most, "seed": 42, **sampling, **more,
                "messages": [{"role": "user", "content": text}]}
        req = urllib.request.Request(self.llamacpp.api() + "/v1/chat/completions", json.dumps(body).encode(), self.llamacpp.headers())
        with self.llamacpp._open(req, timeout=900) as r:
            return json.load(r)


def knows(message):
    return "PLUMTREE" in ((message.get("content") or "") + (message.get("reasoning_content") or "")).upper()


def long_prompt():
    src = "".join(p.read_text() for p in sorted(Path("src/mentat").glob("a*.py")))[:92_000]
    return "The secret word is PLUMTREE.\n\n" + src + "\n\nFirst write the secret word from the top. Then explain what this code does, file by file."


def measure(server, name, sampling, folder):
    """The two timed replies, then one tool call. A model that can't be loaded or answers with an error is out, not void."""
    peak, over = [0], threading.Event()

    def watch():
        while not over.wait(1):
            peak[0] = max(peak[0], used_mb())
    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    row, answers = {}, []
    try:
        for text, most in ((CODE, 800), (long_prompt(), 1200)):
            answers.append(server.ask(name, sampling, text, most))
        times = [a["timings"] for a in answers]
        tokens = sum(t["predicted_n"] for t in times)
        said = answers[1]["choices"][0]["message"]
        row = {"speed": round(1000 * tokens / sum(t["predicted_ms"] for t in times), 1),
               "each": [round(t["predicted_per_second"], 1) for t in times], "tokens": tokens,
               "reads": round(times[1]["prompt_per_second"]), "prompt": times[1]["prompt_n"],
               "word": knows(said)}
        if not row["word"]:  # it may still have been thinking: once more, not timed
            answers.append(server.ask(name, sampling, long_prompt() + " Reply with only the secret word.", 3000))
            row["word"] = knows(answers[-1]["choices"][0]["message"])
        try:
            call = server.ask(name, sampling, "Use write_file to create hello.py, a script that prints hello.", 1500, tools=WRITE)
            got = call["choices"][0]["message"].get("tool_calls") or [{}]
            answers.append(call)
            row["tool"] = "print" in json.loads(got[0]["function"]["arguments"])["content"]
        except (OSError, ValueError, KeyError, TypeError):
            row["tool"] = False
    except (OSError, http.client.HTTPException) as e:  # refused, or the server died: the model doesn't fit, since Qwen has just shown that the rest works
        why = e.read().decode(errors="replace")[:300] if isinstance(e, urllib.error.HTTPError) else f"{type(e).__name__}: {e}"
        if "exceed_context_size" in why:
            raise ValueError("the long prompt is too long for this model's window") from e
        row = {"why": why}
    finally:
        over.set()
        watcher.join()
        (folder / "answers.json").write_text(json.dumps(answers, indent=1))
    return {**row, "gb": round(peak[0] / 1024, 1)}


def run(arm, task, seed, env, folder):
    began, weights = time.monotonic(), Path.home() / "glimmer-weights.gguf"  # not in the results: that folder is copied and stored
    engine, hardware, _ = mentat()
    row = {}
    engine.stop()  # the box's setup left Qwen on the card
    try:
        if (busy := used_mb()) > 1500:
            raise OSError(f"{busy} MB of the card are in use before the start")
        if arm == "qwen":
            name, preset = MODEL, engine.preset([MODEL], hardware.detect())
        else:
            row["revision"] = fetch(*COPIES[arm], weights)[:7]
            name = "glimmer"
            preset = engine.preset([], hardware.detect()) + f"\n[glimmer]\nalias = glimmer\nmodel = {weights.resolve()}\nctx-size = 32768\n"
        with Server(preset, folder) as server:
            row |= measure(server, name, SAMPLING.get(arm, GLIMMER), folder)
        log = (folder / "server.log").read_text(errors="replace")
        if layers := re.findall(r"offloaded (\d+)/(\d+) layers to GPU", log):
            row["layers"] = "/".join(layers[-1])
            row["all"] = layers[-1][0] == layers[-1][1]
        row |= {"end": "done", "pass": bool(row.get("speed")) and row["word"] and row.get("all", True)}
    except (OSError, ValueError, KeyError, StopIteration) as e:  # the download or our own server, not the model
        row = {"end": f"{type(e).__name__}: {e}"}
    finally:
        weights.unlink(missing_ok=True)  # the box holds one copy at a time
    row["wall_s"] = round(time.monotonic() - began)
    (folder / "summary.json").write_text(json.dumps(row))  # the box's watchdog reads it as progress
    return row


def says(r):
    if not r.get("speed"):
        return f"{r['arm']} did not load, {r.get('why', 'no reason given')[:60]}"
    return (f"{r['arm']} {r['speed']} ({r['each'][0]} empty, {r['each'][1]} full), {r['gb']} GB, layers {r.get('layers', 'unknown').replace('/', ' of ')}"
            + ("" if r["word"] else ", misread the long prompt") + ("" if r["tool"] else ", broken tool call"))


def step(rows):
    got = {r["arm"]: r for r in rows}
    told = "; ".join(says(r) for r in rows)
    if "qwen" not in got:
        return "qwen", "speed", 42
    if not got["qwen"].get("speed") or got["qwen"]["each"][0] < CARD:
        return f"No verdict: this card is slow or busy. {told}"
    for arm in COPIES:
        if arm not in got:
            return arm, "speed", 42
        if got[arm]["pass"] and got[arm]["speed"] >= FAST:
            return f"Take {arm}. {told}"
    best = max((r for r in rows if r["arm"] in COPIES and r["pass"]), key=lambda r: r["speed"], default=None)
    if best and best["speed"] >= FLOOR:
        return f"Take {best['arm']}. {told}"
    return f"Drop Muse Glimmer 1.5. {told}"
