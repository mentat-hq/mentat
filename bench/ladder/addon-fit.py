"""Does the add-on fit beside today's model on a 16 GB card? Step 1 of bench/ladder/addon-or-off.py; no task is run, a few minutes a card.

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/addon-fit.py -f run=NAME-1 -f tier=4060ti -f cap=0.25

Three cards at once, NAME-1 to NAME-3. The card first answers without the file, then with it, and on a miss without it again.
- A miss that the card without the file doesn't share ends the add-on: one is enough, since mentat gives every 16 GB card the same setup.
- A card that fails without the file too says nothing about the add-on: the test stops there and is made up once on another card.
- A miss: the engine breaks with the file, under 6 of 8 clean tool calls, it thinks, it changes no answer, or less than 1 GB of the card's
  memory is free at its fullest with the file but not without it. 1 GB is what mentat's engine keeps free (MARGIN_MB in engine.py).
- If the card has less than 1 GB free without the file already, that is a finding about mentat: the file misses when it leaves under 512 MB.
- Speed ends nothing on one card. Two prompts a side, and the sides swap prompts from card to card: over the three cards the add-on
  must write at least 80% as fast (`slow`).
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
KEEP_FREE, AT_LEAST = 1024, 512  # MB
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
        self.least, self.end = 10 ** 6, threading.Event()
        self.thread = threading.Thread(target=self.watch, daemon=True)
        self.thread.start()
        return self

    def watch(self):
        while not self.end.wait(0.5):
            said = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True,
                                  check=False).stdout.split()
            if said and said[0].isdigit():
                self.least = min(self.least, int(said[0]))

    def __exit__(self, *_):
        self.end.set()
        self.thread.join()


def misses(clean, thought, same, plain, free):
    """What the card's numbers say, all taken with the engine alive. plain, free: least free MB without and with the file."""
    limit = KEEP_FREE if plain >= KEEP_FREE else AT_LEAST
    return ", ".join(why for bad, why in ((clean < 6, "tool calls"), (thought, "it thinks"), (same, "it changes nothing"),
                                          (free < limit, f"only {free} MB free")) if bad)


def slow(speeds):
    """Over all cards: each one's (without, with) tokens per second."""
    return sum(now for _, now in speeds) < 0.8 * sum(was for was, _ in speeds)


def plain():
    """The card without the file: a full prompt and a tool call. Raises when the card itself is at fault."""
    size = BASE["ask"](LOG, False)["prompt_eval_count"]
    if size < 20000:
        raise ValueError(f"the full prompt has only {size} tokens")
    BASE["ask"]("Use the read_file tool to read README.md.", False, BASE["TOOL"])


def fetch(file):
    with urllib.request.urlopen(BASE["URL"], timeout=120) as r:
        file.write_bytes(r.read())
    if hashlib.sha256(file.read_bytes()).hexdigest() != BASE["SHA"]:
        file.unlink()
        raise ValueError("the add-on isn't the pinned file")


def fit(turn=0):
    """Leaves the file loaded, or on a miss the card as it was. {"missed": "" or why, "said": its numbers}"""
    sys.path.insert(0, str(Path.cwd() / "src"))
    from mentat import engine, llamacpp
    ask, file = BASE["ask"], engine._folder(MODEL) / llamacpp.ADAPTER

    def again():
        engine.stop()
        engine.start()
    file.unlink(missing_ok=True)
    again()
    with Free() as before:
        plain()
    fetch(file)
    speeds, said = {False: [], True: []}, f"free {before.least} MB without"
    try:
        with Free() as after:
            again()
            full = ask(LOG, True)
            calls = [ask(f"Use the read_file tool to read {f}.", True, BASE["TOOL"]) for f in BASE["FILES"]]
            for i, text in enumerate(WRITE):
                with_it = (i + i // 2 + turn) % 2 == 1  # without, with, with, without; the next card the other way round
                out = ask(text, with_it, most=600)
                speeds[with_it].append(out["eval_count"] / out["eval_duration"] * 1e9)
            pair = [ask(WRITE[0], x, most=200)["message"]["content"] for x in (False, True)]
        clean = sum(BASE["clean_call"](o, f) for o, f in zip(calls, BASE["FILES"], strict=True))
        thought = any(o["message"].get("thinking") or "think>" in o["message"]["content"] for o in [*calls, full])
        missed = misses(clean, thought, pair[0] == pair[1], before.least, after.least)
        said += (f", {after.least} MB with; {clean} of 8 calls; tokens/s without {speeds[False][0]:.0f} {speeds[False][1]:.0f}, "
                 f"with {speeds[True][0]:.0f} {speeds[True][1]:.0f}")
    except (OSError, RuntimeError, subprocess.SubprocessError) as e:
        missed, said = "it broke the engine", f"{said}; " + re.sub(r"\s+", " ", str(e))[:100]
    if missed:
        file.unlink()
        with contextlib.suppress(OSError, RuntimeError):
            engine.stop()
        engine.start()
        plain()  # raises: the card is at fault, not the add-on
    return {"missed": missed, "said": said}


def check():
    turn = re.search(r"-([123])$", OUT.name)
    if not turn:
        raise ValueError("the run's name must end in -1, -2 or -3")
    FOUND.update(fit(int(turn[1])))
    (OUT / "gate.json").write_text(json.dumps(FOUND))


def step(_rows):
    return f"{'the add-on misses: ' + FOUND['missed'] if FOUND['missed'] else 'the add-on fits'} ({FOUND['said']})"
