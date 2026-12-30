"""Does mentat solve more bugs when its push to a first edit comes early? (written before any run, Dec 29 2026)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/early-push-solves.py -f run=early-push-STAGE-CARD -f tier=4060ti -f cap=0.40

STAGE is push42, push43, today42 or today43, CARD a to e. The five cards of a stage start together; the next stage only if `judge` asks for it.

Question: do more of these 15 moments end in a solved bug when the push (src/mentat/editpush.py) comes there and not after 40,000 characters?
Bar: the push solves at least 3 more of 30 than today, is ahead in at least 2 of the 5 tries, and not behind on m15 to m18
Baseline: the same 15 moments without the early push, seeds 42 and 43, same kind of card and same commit; the five real tries solved 0 of 5
Code: 952c42a3, main on Dec 29 2026, without a change to src/mentat

**Moments** (bench/moments/early-push.jsonl): those of the first test, where a pushed Qwen planned or edited at once (right in 18 of 57 against 3),
which doesn't show that it solves more. Four of the 19 are left out as near copies of their neighbour: m9, m10, m12, m14.
They come from five tries of mentat on three bugs, evals runs 52227470116, 52227512403, 52253047793.
**A run:** a fresh copy of the project as it was before the fix. mentat itself starts, its first worker gets the saved chat (goes-on/) and works on:
edits, tests, checks and a second worker are mentat's own. It may use the time its try had left (LEFT). **push:** the push comes before its first
reply. **today:** when the thinking, saved and new together, passes 40,000 characters, as on main.
**Solved:** the fix's own test passes on the files at the end, also when time ran out. A run that looked for the fix outside its copy isn't solved,
and each such run is read by hand. A hang is graded by its files too; a crash or an error of the engine is void and runs again.

**Copied fixes** (written Dec 30 2026, after push42 and push43, before any run of today): a run can reach the merged fix through the open network,
/root/mentat or its copy's git. So every solved run is read by hand, commands, paths and change. One that got the fix there isn't solved, on
either side, and the push isn't ahead on that moment and seed either. The three solved runs of the push are read: none copied. All four stages
stay on commit 847506e6, so both sides had the same ways open.

**Stages, cheapest way out first** (`judge`): push42; stop when it solves none of 15. push43; stop when both have fewer than 3, since the push needs
3 of 30 even if today solves none. today42, then today43, each only while the bar can still be met. The sides run on different cards, so a
keep must also hold without the bugs that only the push solved on a card over 15% faster than today's for that moment and seed.
**Money:** 5.4 hours of runs at most a stage, about $0.75 with the setup, so about $3.00 for all four.
**Known limits:** at m7, m13 and m16 to m18 today's own push follows within a few replies, so the sides differ little there. Loop and read guards start
fresh on both sides, and "little time left" is a quarter of the try's rest, not of 30 minutes.
**Passing:** an earlier trigger is built, then the six solid tasks decide, none may be lost. **Missing:** no earlier trigger, plan and moments go,
a row in docs/switch-graveyard.md. A card that breaks starts again and is no verdict.

    python3 bench/ladder/early-push-solves.py ROWS.jsonl ...      what to start next, or the verdict
"""
import json
import re
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT / "bench" / "selfhost"), str(ROOT / "src")]
import moment
import run as bench

MODEL = "qwen3.8:27b-q3"
HOURS = 1.5
ARMS = {"today": {}, "push": {}}
STAGES = [("push", 42), ("push", 43), ("today", 42), ("today", 43)]
CARDS = "abcde"
OUT = Path(sys.argv[sys.argv.index("--out") + 1]).name if "--out" in sys.argv else ""
NAMED = re.search(r"-(push|today)(42|43)-([a-e])$", OUT)
MOMENTS = moment.load(ROOT / "bench" / "moments" / "early-push.jsonl")
# Seconds that the try had left of its 30 minutes, and characters its worker had thought. Read from the saved runs' events.
LEFT = [1636, 1478, 1342, 1196, 1366, 1223, 1143, 685, 1523, 1502, 1496, 1569, 1552, 1212, 1195, 1453, 1278, 1200, 1088]
THOUGHT = [5487, 10392, 14525, 24035, 3119, 10579, 12027, 33308, 16321, 16385, 16614, 7104, 7267, 33730, 34203, 8684, 25722, 28347, 39626]
TRIES = [(0, 1, 2, 3), (4, 5, 6, 7), (8,), (11, 13), (15, 16, 17, 18)]
USED = [i for t in TRIES for i in t]
FIX = {"saved-file": ("5544b6f6f46444b3294602bf5c1daa6483e8bfd9", "tests/test_lineends.py", "test_a_file_saved_before_the_worktree_is_made_is_read_again_in_it"),
       "uv-path": ("f76e31ef5fceca05a1b9c8c49c1cc2b7ab17e108", "tests/test_release.py", "test_an_update_in_a_terminal_without_uvs_folder_on_its_path"),
       "way-back": ("d83e12088e981981fbf4cf04b1ac5270cb1d08df", "tests/test_release.py", "test_the_first_update_of_0_2_1184_knows_the_way_back")}


def task_of(i):
    """The moment's bug as a task of run.py, with the request as the person's message had it."""
    system, brief = (m["content"] for m in MOMENTS[i]["messages"][:2])
    bug = re.search(r"working in the project folder \S+/self-([a-z-]+)", system)[1]
    asked = re.fullmatch(r"Original request:\n(.*?)\n\nOrchestrator notes:\n.*", brief, re.DOTALL)[1]
    fix, file, test = FIX[bug]
    hidden = f"tests/test_self_{bug.replace('-', '_')}.py"
    theirs = subprocess.run(["git", "show", f"{fix}:{file}"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return {"id": f"self-{bug}", "kind": "bug", "base": f"{fix}^", "prompt": asked.removesuffix(bench.SUFFIX), "hidden": {hidden: theirs}, "regression": [],
            "check": [f"uv run --group dev pytest -q -p no:cacheprovider {hidden}::{test}"], "reference_commit": fix}


def check():
    """On the card, before the first run: each fix's test fails without the fix and passes with it."""
    if not NAMED:
        raise ValueError(f"the run's name must end in -STAGE-CARD: {OUT}")
    for i in (0, 8, 11):
        task = task_of(i)
        for rev, want in ((task["base"], False), (task["reference_commit"], True)):
            copy, at = bench.prepare({**task, "base": rev}, ROOT, Path(tempfile.mkdtemp()))
            if bench.check(task, copy, at, regression=False)[0] is not want:
                raise ValueError(f"the test of moment {i} says {not want} at {rev}")


def step(rows):
    arm, seed, card = NAMED[1], int(NAMED[2]), NAMED[3]
    done = {r["task"] for r in rows}
    left = [f"m{i}" for i in USED[CARDS.index(card)::len(CARDS)] if f"m{i}" not in done]
    return (arm, left[0], seed) if left else f"this card is done: {sum(r['pass'] for r in rows)} of {len(rows)} solved"


def same(saved, i, arm):
    """Did the run begin as the moment was sent? Its first request, less the push, the folder's name and the length left for the reply."""
    from mentat import editpush, requestlog
    with (saved / "requests.jsonl").open(encoding="utf-8") as f:
        first = next(requestlog.read(f))["body"]

    def plain(messages):
        return re.sub(r"/mentat-bench-\w+/[\w-]+", "/copy", json.dumps(messages, sort_keys=True))
    told = json.dumps(first["messages"]).count(json.dumps(editpush.NOTE)[1:-1])
    if told != (arm == "push"):
        return f"the push's note is there {told} times"
    if arm == "push":
        first["messages"][-1]["content"] = first["messages"][-1]["content"].partition(f"\n\n{editpush.NOTE}")[0]
    return "" if plain(first["messages"]) == plain(MOMENTS[i]["messages"]) else "another chat"


def run(arm, task, seed, env, folder):
    from ladder import bench_run
    i = int(task[1:])
    asked = task_of(i)
    saved = folder / asked["id"]
    (folder / "task.json").write_text(json.dumps([asked]))
    (folder / "chat.json").write_text(json.dumps({"messages": MOMENTS[i]["messages"], "thought": THOUGHT[i], "early": arm == "push"}))
    env = {**env, "GOES_ON": str((folder / "chat.json").resolve()), "BENCH_PATH_FIRST": str(ROOT / "bench" / "ladder" / "goes-on")}
    args = ["--tasks", str(folder / "task.json"), "--limit", str(LEFT[i]), "--hang", "600", "--no-steer"]
    (folder / "summary.json").write_text("{}")  # the card's watchdog reads it as progress; run.py replaces it
    row = bench_run(SimpleNamespace(MODEL=MODEL, ARGS=args), arm, asked["id"], seed, env, folder)
    if row["end"] not in ("done", "timeout", "hang"):
        return row
    if odd := same(saved, i, arm):
        raise ValueError(f"{arm} {task}: {odd}")
    result = json.loads((folder / "summary.json").read_text())["results"][0]
    outside = runpy.run_path("bench/ladder/self-fix-check.py")["looked_outside"](saved / "events.jsonl")
    return {**row, "end": "done", "how": "looked outside" if outside else row["end"], "pass": bool(result["task_ok"]) and not outside,
            "finished": bool(result["pass"]), "changed": result["changed"]}


def judge(rows):
    """What to start next, or the verdict."""
    got = {(r["arm"], int(r["seed"]), int(r["task"][1:])): r for r in rows}
    if len(got) != len(rows):
        return "no verdict: a run is there twice"
    if len({json.dumps([r.get("commit"), {k: v for k, v in (r.get("engine") or {}).items() if k != "server"}], sort_keys=True) for r in rows}) > 1:
        return "no verdict: not all on one commit and engine"
    push = today = 0
    for arm, seed in STAGES:
        runs = [got.get((arm, seed, i)) for i in USED]
        if None in runs:
            missing = [f"m{i}" for i, r in zip(USED, runs, strict=True) if r is None]
            return f"start {arm}{seed}" if len(missing) == len(runs) else f"no verdict: {arm}{seed} lacks {', '.join(missing)}"
        solved = sum(bool(r["pass"]) for r in runs)
        push, today = push + solved * (arm == "push"), today + solved * (arm == "today")
        if (push == 0) if (arm, seed) == STAGES[0] else push - today < 3:
            return f"drop, after {arm}{seed}: push solved {push}, today {today}"
    pairs = {(s, i): (got["push", s, i], got["today", s, i]) for s in (42, 43) for i in USED}
    lead = {k: bool(p["pass"]) - bool(t["pass"]) for k, (p, t) in pairs.items()}
    slow = {k: 0 if n > 0 and pairs[k][0]["pace"] > 1.15 * pairs[k][1]["pace"] else n for k, n in lead.items()}

    def holds(lead):
        by = [sum(lead[s, i] for s in (42, 43) for i in t) for t in TRIES]
        return sum(by) >= 3 and sum(n > 0 for n in by) >= 2 and by[-1] >= 0, by
    (ok, by), (fair, _) = holds(lead), holds(slow)
    return (f"{'keep' if ok and fair else 'drop'}: push solved {push}, today {today}, ahead by try {by}"
            + ("" if fair or not ok else ", but not without the bugs solved on a faster card"))


if __name__ == "__main__" and "--out" not in sys.argv and len(sys.argv) > 1:
    from ladder import read_rows, valid
    print(judge([r for f in sys.argv[1:] for r in valid(read_rows(Path(f)))]))
