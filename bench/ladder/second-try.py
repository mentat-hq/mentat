"""Is the add-on worth keeping as mentat's second try? Its last test, on three fresh bugs. (rule by Fable, Dec 27 2026, before any run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/second-try.py -f run=NAME-BUG -f tier=4060ti -f cap=0.42

BUG, the end of the run's name, is way-back, uv-path or saved-file: one card each, all on the same commit. One starts first, the other two
once it has passed `check`, which also shows that mentat's commands run on such a card.
- Today's mentat makes try 1. When that fixes the bug, the card is done.
- Otherwise try 2 runs both ways from a fresh copy, with the same note on how try 1 ended: once with the add-on (worker thinking off, as in
  addon.py), once as today's mentat again. The add-on goes first, so a card that runs out of time never leaves it without its run.
- Time, note and grading are those of self-fix-check.py: 30 minutes a try, mentat ends by itself, the hidden test and mentat's own tests
  pass, nobody helps, and a try that looks outside its copy fails.
- `judge`, over the three cards: the add-on is kept as second try only when its second tries fix at least 2 more bugs than today's own
  second tries do. A bug that try 1 fixed counts for neither. Otherwise it is deleted for good, with a line in docs/switch-graveyard.md.
- Today's second try that ends in a hang, a crash or an error of the engine is no result: that bug counts for neither. The add-on's own is its loss.
- A try that asked for commands and got none of them run is no result either, since then the card and not mentat was tested. Each try's line says how many ran and
  how many were not run.
- A card that breaks before a bug is through is made up once, that bug from its start. A bug that breaks twice counts for neither. A gate
  that the add-on misses (addon-fit.py) is its loss there. There is no further seed and no further test.
- Money: $1.30 are left of the $6 for all add-on tests ($1.36 before two cards that failed `check` before any try), and three caps of
  $0.42 stay under that. A card is only made up when its cap still fits.
  At full length all three cost about $0.95, so hardly one make-up fits.
- Today's tries run with the add-on's file loaded and off, as in seed 44.
What today's mentat does on the three is told too, whatever becomes of the add-on: these are the first fresh bugs since the trial of Dec 24.
Three bugs say little about its rate.

How the bugs were picked, on Dec 27, 10 PM ET, before any run: the restart rule asks for "the three newest small bugs that a merged pull
request fixed together with a test, none used for tuning". Down from main 36d088d8, a pull request counts when it repairs wrong behaviour, changes
at most 60 lines of Python in src/mentat and nothing of the page, and its test fails before it and passes after it on a rented card. Sietch
can't run there, so what it repairs is left out. That gives 1480, 1453 (two faults; the one its title names first) and 1424. Passed over:
too big or with page code 1481, 1479, 1477, 1474, 1471, 1470, 1467, 1465, 1463, 1460, 1458, 1457, 1455, 1452, 1451, 1450, 1449, 1447, 1446,
1445, 1442, 1439, 1438, 1437, 1434, 1433, 1432, 1428; Sietch 1478, 1476, 1456, 1426; something new, not a fault 1472, 1431; words only 1440;
Windows only, with no test that fails before it 1444. Thirteen more changed no Python in src/mentat.
"""
import hashlib
import io
import json
import runpy
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from collections import Counter
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
HOURS = 1.75  # 15 minutes of checks, then up to 40 for each of the two tries before the last
DOWNLOAD_GB = 0.4
BUGS = ("way-back", "uv-path", "saved-file")
OUT = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else Path()
BUG = next((b for b in BUGS if OUT.name.endswith(f"-{b}")), "")
ADDON = runpy.run_path("bench/ladder/addon.py")
RULE = runpy.run_path("bench/ladder/self-fix-check.py")
ARMS = {a: ADDON["ARMS"][a] for a in ("today", "addon")}
NODE = "https://nodejs.org/dist/v22.24.0/node-v22.24.0-linux-x64.tar.xz"
NODE_SHA = "d97f6cf3dcda8aac8401ffc168b0e6b6debb387a10816752e40e4bc88de33fa2"
FOUND = {}
_note = RULE["note"]
# Both second tries hear of the one first try, and the checks before them are made for this bug.
RULE["run"].__globals__.update(BUG=BUG, note=lambda folder, arm, task, seed: _note(folder, "today", task, seed))


def run(arm, task, seed, env, folder):
    row = RULE["run"](arm, task, seed, env, folder)
    if "tok_s" in row:  # not in ladder.py's rule for pairs: the probe runs without the add-on, and here a second pair can't be paid
        row["speed"] = row.pop("tok_s")
    ended = Counter(e.get("status") == "declined" for e in RULE["events"](folder / task / "events.jsonl")
                    if e.get("type") == "tool_end" and e.get("name") == "run_command")
    return {**row, "commands": [ended[False], ended[True]]}


def command_says():
    """What mentat gets back from a command that was approved, as the benchmark approves one."""
    sys.path.insert(0, "src")
    from mentat import agent

    class Yes(agent.TerminalUI):
        def approve_command(self, *_, **__):
            return True

    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["git", "init", "-q", tmp], check=True)
        return agent.Workspace(Path(tmp).resolve(), Yes(allow=[], auto_edit=True, color=False)).run_command("python3 -c 'print(6*7)'")


def get_node():
    """Ubuntu's Node 18 lacks zlib.crc32, which mentat's own picture tests use since Dec 26. This one comes first in the PATH."""
    if subprocess.run(["node", "-e", "process.exit(require('zlib').crc32 ? 0 : 1)"], check=False, capture_output=True).returncode == 0:
        return
    with urllib.request.urlopen(NODE, timeout=300) as r:
        data = r.read()
    if hashlib.sha256(data).hexdigest() != NODE_SHA:
        raise ValueError("Node isn't the pinned file")
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall("/opt", filter="data")
    Path("/usr/local/bin/node").symlink_to(f"/opt/{Path(NODE).name.removesuffix('.tar.xz')}/bin/node")


def check():
    if not BUG:
        raise ValueError(f"the run's name must end in one of {', '.join(BUGS)}")
    if (said := command_says()).strip() != "exit code 0\n42":
        raise ValueError(f"mentat's commands don't run on this card: {said[:200]}")
    get_node()
    RULE["check"]()
    FOUND.update(runpy.run_path("bench/ladder/addon-fit.py")["fit"](BUGS.index(BUG)))
    (OUT / "gate.json").write_text(json.dumps(FOUND))


def step(rows):
    by = {(r["arm"], r["seed"]): r for r in rows}
    if ("today", 1) not in by:
        return "today", f"self-{BUG}", 1
    if not by["today", 1]["pass"]:
        for arm in ("today",) if FOUND.get("missed") else ("addon", "today"):
            if (arm, 2) not in by:
                return arm, f"self-{BUG}", 2
    said = [f"try {seed} {arm} {'right' if r['pass'] else 'no'} {r['wall_s']:.0f}s {r.get('how') or r.get('category')}, commands "
            f"{'{} ran, {} not'.format(*r['commands'])}" for (arm, seed), r in by.items()]
    return "; ".join([BUG, *said, *([f"the add-on missed its gate: {FOUND['missed']}"] if FOUND.get("missed") else []), FOUND.get("said", "")])


def judge(tries):
    """The verdict, from {bug: {(arm, try): fixed}} of the bugs that have a result. A gate that the add-on missed is False for it."""
    second = [t for t in tries.values() if not t["today", 1]]
    addon, today = (sum(t[a, 2] for t in second) for a in ("addon", "today"))
    word = "keep the add-on as second try" if addon >= today + 2 else "delete the add-on"
    return f"{word}: of {len(tries)} bugs try 1 fixed {len(tries) - len(second)}, a second try with the add-on {addon}, as today {today}"
