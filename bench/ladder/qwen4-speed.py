"""Is a 3-bit copy of Qwen4 35B-A3B fast and small enough on a 16 GB card to be worth a coding test? (rule by Fable, Dec 24 2026, before any run)

    python3 bench/remote/vast.py run --tier 4060ti ... --ladder bench/ladder/qwen4-speed.py

No coding task, and nothing about its quality. The copy is ISTA's GSQ-RCO IQ3_XXS: 15.5 GB of weights, and a table of 21.8 GB that stays
on the disk and is read as needed. It gets mentat's own server, build and preset as they are (32k context, q8_0 cache, every layer on the
card), without a drafter and a vision file. Speed is tokens per second over two replies together: code from an empty chat, and an answer
behind about 26,000 tokens of code. RAM is the server's own memory plus what the system keeps of the two files after those replies;
what loading left behind is dropped first.

1. qwen3.8:27b-q3, as mentat ships it, goes first on the same card. Under 25 from an empty chat: the card is slow or busy, no verdict.
2. Qwen4 is dropped if it doesn't load with that preset, isn't whole on the card, gets the word at the top of the long prompt wrong,
   stays under 45 tokens per second, or needs more than 8 GB of RAM. Otherwise it may get a coding test, with a rule of its own.
How fast it reads the prompt, and whether a tool call comes back whole, is written down and decides nothing.
"""
import ctypes
import hashlib
import http.client
import json
import mmap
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
REPO = "ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF"
FILES = {"model": "Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf", "ple": "ngram/Qwen4-35B-A3B-ngram-Q8_0.gguf"}
DISK_GB = 37.5  # both files are 37.3
ARMS = {"qwen": {}, "qwen4": {}}
HOURS = 1
DOWNLOAD_S = 38 * 60  # both files; the box is destroyed after 45 minutes without a finished run
FAST, RAM_GB, CARD = 45, 8, 25
HUB = "https://huggingface.co"
SAMPLING = {"temperature": 1, "top_k": 20, "top_p": 0.95, "min_p": 0}  # the makers' own, the same for both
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
    for name in FILES.values():
        listed(name)  # a wrong name shows now, not after a download
    spare = sum(f.stat().st_size for f in engine.files(MODEL).values()) if rented() else 0
    if (free := (shutil.disk_usage(Path.home()).free + spare) / 1e9) < DISK_GB:
        raise ValueError(f"only {free:.1f} GB of disk are free")
    if (got := line_speed()) < (need := 37_300 / DOWNLOAD_S):
        raise ValueError(f"the line gives {got:.0f} MB/s, the download needs {need:.0f}")  # vast.py then tries another machine


def line_speed():
    """Megabytes per second of the first 15 seconds or 400 MB of the weights."""
    began, done = time.monotonic(), 0
    with urllib.request.urlopen(f"{HUB}/{REPO}/resolve/main/{FILES['model']}", timeout=60) as r:
        while done < 400e6 and time.monotonic() - began < 15 and (chunk := r.read(4 << 20)):
            done += len(chunk)
    return done / 1e6 / (time.monotonic() - began)


def rented():
    """A rented box is thrown away afterwards, so its copy of Qwen may go to make room. Never on anyone's own machine."""
    return os.path.exists("/root/watchdog.sh")  # Path.exists() raises for a user who may not look there


def listed(name):
    """The repo's revision and the checksum the site lists for a file."""
    for wait in (10, 60, 120, None):  # a rented box can lose its name lookup for a moment
        try:
            with urllib.request.urlopen(f"{HUB}/api/models/{REPO}/revision/main?blobs=true", timeout=60) as r:
                info = json.load(r)
            break
        except OSError:
            if wait is None:
                raise
            time.sleep(wait)
    return info["sha"], next(f["lfs"]["sha256"] for f in info["siblings"] if f["rfilename"] == name)


def fetch(name, dest, end):
    """Download one file and check it, going on where a dropped line left off. Returns the repo's revision."""
    (revision, want), got = listed(name), hashlib.sha256()
    done, size = 0, None
    with dest.open("wb") as f:
        while size is None or done < size:
            if time.monotonic() > end:
                raise OSError(f"{name}: {done / 1e9:.1f} GB when the {DOWNLOAD_S // 60} minutes for both files were over")
            req = urllib.request.Request(f"{HUB}/{REPO}/resolve/{revision}/{name}", headers={"Range": f"bytes={done}-"})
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
        f.flush()
        os.fsync(f.fileno())  # only what is on the disk can leave the RAM again
    if got.hexdigest() != want:
        raise ValueError(f"{name} arrived damaged")
    return revision


def used_mb():
    r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True, check=False)
    return int(r.stdout.split()[0]) if r.stdout.split() else 0


def forget(files):
    """Drop what the system keeps of these files in RAM. Parts that a program still has mapped stay."""
    for path in files:
        with path.open("rb") as f:
            os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)


def kept(path):
    """Bytes of a file that are in RAM now. 0x4000 is MAP_NORESERVE (not in every Python)."""
    libc = ctypes.CDLL(None, use_errno=True)
    libc.mincore.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p]
    with path.open("rb") as f, mmap.mmap(f.fileno(), 0, flags=mmap.MAP_PRIVATE | 0x4000, prot=mmap.PROT_READ | mmap.PROT_WRITE) as m:
        pages = (ctypes.c_ubyte * -(-len(m) // mmap.PAGESIZE))()
        start = ctypes.c_char.from_buffer(m)
        failed = libc.mincore(ctypes.addressof(start), len(m), pages)
        del start  # or the map can't be closed
    if failed:
        raise OSError(ctypes.get_errno(), "mincore failed")
    return sum(p & 1 for p in pages) * mmap.PAGESIZE


def alive(folder):
    """The box's watchdog takes a new summary.json as progress; without one for 45 minutes it destroys the box."""
    (folder / "summary.json").write_text("{}")


def memory(server, files):
    """RAM in GB: the server's own, and what the system keeps of its files. A failure here is ours, so it voids the run."""
    try:
        return [own(server.p.pid) / 1e9, sum(kept(f) for f in files) / 1e9]
    except OSError as e:
        raise ValueError(f"the RAM could not be read: {e}") from e


def own(group):
    """Bytes of RAM that the processes of a group hold besides files."""
    total = 0
    for status in Path("/proc").glob("[0-9]*/status"):
        try:
            if os.getpgid(int(status.parent.name)) == group:
                total += sum(int(n) for n in re.findall(r"^Rss(?:Anon|Shmem):\s+(\d+)", status.read_text(), re.MULTILINE))
        except OSError:  # it has just ended
            continue
    return total * 1024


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

    def ask(self, name, text, most, **more):
        body = {"model": name, "stream": False, "max_tokens": most, "seed": 42, **SAMPLING, **more,
                "messages": [{"role": "user", "content": text}]}
        req = urllib.request.Request(self.llamacpp.api() + "/v1/chat/completions", json.dumps(body).encode(), self.llamacpp.headers())
        with self.llamacpp._open(req, timeout=900) as r:
            return json.load(r)


def knows(message):
    return "PLUMTREE" in ((message.get("content") or "") + (message.get("reasoning_content") or "")).upper()


def long_prompt():
    src = "".join(p.read_text() for p in sorted(Path("src/mentat").glob("a*.py")))[:92_000]
    return "The secret word is PLUMTREE.\n\n" + src + "\n\nFirst write the secret word from the top. Then explain what this code does, file by file."


def measure(server, name, files, folder):
    """The two timed replies, then one tool call. A model that can't be loaded or answers with an error is out, not void."""
    peak, over = [0], threading.Event()

    def watch():
        while not over.wait(1):
            peak[0] = max(peak[0], used_mb())
    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    row, answers = {}, []
    try:
        server.ask(name, "Say hi.", 1)  # loads it
        forget(files)
        left = memory(server, files)[1]  # what loading left behind for good
        for text, most in ((CODE, 800), (long_prompt(), 1200)):
            answers.append(server.ask(name, text, most))
        ram = memory(server, files)
        alive(folder)
        times = [a["timings"] for a in answers]
        tokens = sum(t["predicted_n"] for t in times)
        said = answers[1]["choices"][0]["message"]
        row = {"speed": round(1000 * tokens / sum(t["predicted_ms"] for t in times), 1),
               "each": [round(t["predicted_per_second"], 1) for t in times], "tokens": tokens,
               "reads": round(times[1]["prompt_per_second"]), "prompt": times[1]["prompt_n"],
               "word": knows(said)}
        if not row["word"]:  # it may still have been thinking: once more, not timed
            answers.append(server.ask(name, long_prompt() + " Reply with only the secret word.", 3000))
            row["word"] = knows(answers[-1]["choices"][0]["message"])
        try:
            call = server.ask(name, "Use write_file to create hello.py, a script that prints hello.", 1500, tools=WRITE)
            got = call["choices"][0]["message"].get("tool_calls") or [{}]
            answers.append(call)
            row["tool"] = "print" in json.loads(got[0]["function"]["arguments"])["content"]
        except (OSError, ValueError, KeyError, TypeError):
            row["tool"] = False
        ram = max(ram, memory(server, files), key=sum)  # the long chat enters the server's prompt cache only when another one comes
        row |= {"ram": round(sum(ram), 1), "of_files": round(ram[1], 1), "left": round(left, 1)}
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
    began, own_files = time.monotonic(), {k: Path.home() / Path(f).name for k, f in FILES.items()}  # not in the results: that folder is copied and stored
    engine, hardware, _ = mentat()
    row = {}
    engine.stop()  # the box's setup left Qwen on the card
    try:
        if (busy := used_mb()) > 1500:
            raise OSError(f"{busy} MB of the card are in use before the start")
        if arm == "qwen":
            name, files, preset = MODEL, engine.files(MODEL), engine.preset([MODEL], hardware.detect())
        else:
            if rented():
                for f in engine.files(MODEL).values():
                    f.unlink()
            name, files, end = "qwen4", own_files, time.monotonic() + DOWNLOAD_S
            row["revision"] = [fetch(FILES[k], f, end)[:7] for k, f in files.items()][0]
            alive(folder)
            preset = engine.preset([], hardware.detect()) + "\n[qwen4]\nalias = qwen4\nctx-size = 32768\n"
            preset += "".join(f"{k} = {f.resolve()}\n" for k, f in files.items())
        with Server(preset, folder) as server:
            row |= measure(server, name, files.values(), folder)
        log = (folder / "server.log").read_text(errors="replace")
        if layers := re.findall(r"offloaded (\d+)/(\d+) layers to GPU", log):
            row["layers"] = "/".join(layers[-1])
            row["all"] = layers[-1][0] == layers[-1][1]
        if "why" in row and (said := re.findall(r"error loading model: (.+)", log)):
            row["why"] = said[-1]  # the server's own words, better than its "failed to load"
        row |= {"end": "done", "pass": bool(row.get("speed")) and row["word"] and row.get("all", True)}
    except (OSError, ValueError, KeyError, StopIteration) as e:  # the download or our own server, not the model
        row = {"end": f"{type(e).__name__}: {e}"}
    finally:
        for f in own_files.values():
            f.unlink(missing_ok=True)
    row["wall_s"] = round(time.monotonic() - began)
    (folder / "summary.json").write_text(json.dumps(row))  # the box's watchdog reads it as progress
    return row


def says(r):
    if not r.get("speed"):
        return f"{r['arm']} did not load, {r.get('why', 'no reason given')[:120]}"
    return (f"{r['arm']} {r['speed']} ({r['each'][0]} empty, {r['each'][1]} full), reads {r['reads']}, card {r['gb']} GB, "
            f"RAM {r['ram']} GB ({r['of_files']} of it files), layers {r.get('layers', 'unknown').replace('/', ' of ')}"
            + ("" if r["word"] else ", misread the long prompt") + ("" if r["tool"] else ", broken tool call"))


def step(rows):
    got = {r["arm"]: r for r in rows}
    told = "; ".join(says(r) for r in rows)
    if "qwen" not in got:
        return "qwen", "speed", 42
    if not got["qwen"].get("speed") or got["qwen"]["each"][0] < CARD:
        return f"No verdict: this card is slow or busy. {told}"
    if "qwen4" not in got:
        return "qwen4", "speed", 42
    new = got["qwen4"]
    if new["pass"] and new["speed"] >= FAST and new["ram"] <= RAM_GB:
        return f"Qwen4 35B may get a coding test. {told}"
    if new["pass"] and new["speed"] >= FAST and new["ram"] - new["left"] <= RAM_GB:
        return f"No verdict: {new['left']} GB of the RAM may only be left over from loading. {told}"
    return f"Drop Qwen4 35B. {told}"
