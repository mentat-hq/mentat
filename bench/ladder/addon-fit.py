"""Does the add-on fit beside today's model on a 16 GB card? Step 1 of bench/ladder/addon-or-off.py; no task is run, a few minutes a card.

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/addon-fit.py -f run=NAME-1 -f tier=4060ti -f cap=0.25

Three cards at once, NAME-1 to NAME-3. The card first answers without the file, then with it, and on a miss without it again.
- A miss that the card without the file doesn't share ends the add-on: one is enough, since mentat gives every 16 GB card the same setup.
  An engine that breaks with the file gets a second try on the same card: only twice is a miss.
- A card that fails without the file too says nothing about the add-on: the test stops there and is made up once on another card. If two
  cards of the round are fine first and fail after the file was on them, that is the add-on's miss.
- A miss: the engine breaks twice, under 6 of 8 clean tool calls, it thinks, or it changes no answer.
- Memory and speed end nothing on one card. Each card does the same calls without and with the file, and the sides swap prompts from card
  to card. Over the three cards (`over_all`) the add-on must leave 512 MB of the card free on average at its fullest, and write at least
  80% as fast.
"""
import contextlib
import hashlib
import json
import re
import runpy
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
HOURS = 0.5
DOWNLOAD_GB = 0.4
ARMS = {"addon": {"MENTAT_WORKER_THINK": "false", "MENTAT_WORKER_ADAPTER": "1"}}
BASE = runpy.run_path("bench/ladder/addon.py")
OUT = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else Path()
KEEP_FREE = 512  # MB
LOG = "Here is a log.\n" + "\n".join(f"line {i}: ok" for i in range(2600)) + "\nReply with the last line's number."
WRITE = [f"Write a Python module that {x}. Only code." for x in (
    "parses an INI file by hand: sections, comments, quoted values, errors with line numbers",
    "keeps a priority queue with changeable priorities and tests it with unittest",
    "reads a CSV file by hand: quotes, escapes, empty cells, errors with line numbers",
    "keeps a least recently used cache with an age limit and tests it with unittest")]
FOUND = {}


class Free:
    """The least free memory of the card, in MB, while the block runs."""
    def __enter__(self):
        self.least, self.end = None, threading.Event()
        self.thread = threading.Thread(target=self.watch, daemon=True)
        self.thread.start()
        return self

    def watch(self):
        while not self.end.wait(0.5):
            said = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True,
                                  check=False).stdout.split()
            if said and said[0].isdigit():
                self.least = min(self.least or 10 ** 6, int(said[0]))

    def __exit__(self, *_):
        self.end.set()
        self.thread.join()
        if self.least is None:
            raise ValueError("nvidia-smi gave no free memory")


def misses(clean, thought, same):
    return ", ".join(why for bad, why in ((clean < 6, "tool calls"), (thought, "it thinks"), (same, "it changes nothing")) if bad)


def over_all(cards):
    """cards: each fit card's {"free": [without, with], "speed": [without, with]}. What misses over all of them, or ""."""
    free = sum(c["free"][1] for c in cards) / len(cards)
    was, now = (sum(c["speed"][i] for c in cards) for i in (0, 1))
    return ", ".join(why for bad, why in ((free < KEEP_FREE, f"only {free:.0f} MB free"), (now < 0.8 * was, "speed")) if bad)


def measure(adapter, turn):
    """The same calls on both sides: a full prompt, eight tool calls, two long answers."""
    ask = BASE["ask"]
    with Free() as memory:
        full = ask(LOG, adapter)
        if full["prompt_eval_count"] < 20000:
            raise ValueError(f"the full prompt has only {full['prompt_eval_count']} tokens")
        calls = [ask(f"Use the read_file tool to read {f}.", adapter, BASE["TOOL"]) for f in BASE["FILES"]]
        long = [ask(x, adapter, most=600) for x in WRITE[(turn + adapter) % 2::2]]
        same = ask(WRITE[0], adapter, most=200)["message"]["content"]
    return {"free": memory.least, "speed": sum(o["eval_count"] for o in long) / sum(o["eval_duration"] for o in long) * 1e9, "same": same,
            "clean": sum(BASE["clean_call"](o, f) for o, f in zip(calls, BASE["FILES"], strict=True)),
            "thought": any(o["message"].get("thinking") or "think>" in o["message"]["content"] for o in [*calls, full])}


def fetch(file):
    with urllib.request.urlopen(BASE["URL"], timeout=120) as r:
        file.write_bytes(r.read())
    if hashlib.sha256(file.read_bytes()).hexdigest() != BASE["SHA"]:
        file.unlink()
        raise ValueError("the add-on isn't the pinned file")


def fit(turn=0):
    """Leaves the file loaded, or on a miss the card as it was. {"missed": "" or why, "said": its numbers, "free", "speed"}"""
    sys.path.insert(0, str(Path.cwd() / "src"))
    from mentat import engine, llamacpp
    file = engine._folder(MODEL) / llamacpp.ADAPTER

    def again():
        engine.stop()
        engine.start()
    file.unlink(missing_ok=True)
    again()
    was = measure(False, turn)
    fetch(file)
    broke = []
    while len(broke) < 2:
        try:
            again()
            now = measure(True, turn)
        except (OSError, RuntimeError, subprocess.SubprocessError) as e:
            broke.append(re.sub(r"\s+", " ", str(e))[:100])
            continue
        missed = misses(now["clean"], now["thought"], was["same"] == now["same"])
        found = {"missed": missed, "free": [was["free"], now["free"]], "speed": [round(was["speed"], 1), round(now["speed"], 1)],
                 "said": f"free {was['free']} MB without, {now['free']} with; {now['clean']} of 8 calls; tokens/s {was['speed']:.0f} without, "
                         f"{now['speed']:.0f} with" + "".join(f"; broke once: {x}" for x in broke)}
        break
    else:
        found = {"missed": "it broke the engine twice", "said": f"free {was['free']} MB without; " + "; ".join(broke)}
    if found["missed"]:
        file.unlink()
        with contextlib.suppress(OSError, RuntimeError):
            engine.stop()
        try:
            engine.start()
            measure(False, turn)
        except (OSError, RuntimeError, subprocess.SubprocessError) as e:
            raise ValueError(f"the card fails without the add-on too, after {found['missed']}: {e}") from e
    return found


def check():
    turn = re.search(r"-([123])$", OUT.name)
    if not turn:
        raise ValueError("the run's name must end in -1, -2 or -3")
    FOUND.update(fit(int(turn[1])))
    (OUT / "gate.json").write_text(json.dumps(FOUND))


def step(_rows):
    return f"{'the add-on misses: ' + FOUND['missed'] if FOUND['missed'] else 'no miss on this card'} ({FOUND['said']})"
