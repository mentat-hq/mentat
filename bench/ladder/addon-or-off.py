"""Is the worker better with thinking off, and is the add-on worth its download on top? (issue 297; after Fable's check, Dec 26 2026)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/addon-or-off.py -f run=NAME-sSEED-CARD -f tier=4060ti -f cap=0.50

bench/ladder/addon.py had the add-on right on 8 of ten tasks, plain thinking off on 6 and today's mentat on 4, one run each: the first two
can easily differ that much by luck, and the other sides had the add-on's file in memory. Every seed below is the same ten tasks on five
cards at once (CARD is one of addon.py's), the sides next to each other and taking turns at going first.
1. bench/ladder/addon-fit.py on three cards. A miss there, or on a card of step 3, ends the add-on. Step 3's cards only report memory and speed.
2. Off against today, the add-on's file never on the card (NAME has -today): seed 43. Off is built in with at least 1 more right and
   better in 70% of the tasks that either solves (right alone, or both right and sooner). Deleted with 2 fewer right. Otherwise seed 44,
   then built in with no fewer right and better in 60% (`judge_off`). Simulated on guessed odds: 2 of ten more is built in 95% of the time,
   2 of ten fewer 14%.
3. Add-on against off, only if step 1 passed and off is built in: seeds 43, 44, 45. The add-on wins once it has 5 more right. It is out when
   it isn't ahead after one seed, is less than 2 ahead after two, or less than 5 after three (`judge`). A useless one wins 5% of the time,
   one that solves 3 more of ten 66%.
   Added Dec 27, 9:20 AM ET, with six of step 2's ten pairs read (today 3 right, off 1) and no add-on run on seed 43: if step 2 deletes off,
   step 3 is the add-on against today, with the same margins, since round 1 never compared it with a mentat without the file. Seed 43 runs
   the add-on alone (NAME has -alone), paired with step 2's rows of today. They lean lucky for today, which is why this branch opens, so
   seed 43 ends the add-on only when it has fewer right. A task whose two cards differ by over 25% in their median probe speed counts for
   nobody (single probes differ that much on one card; a probe over 100 tokens/s, which no 4060 Ti reaches, is left out). Seeds 44 and 45 run both sides on one card (NAME has -versus); today then has
   the file loaded, switched off, which cost it 5% of its speed in step 1. `judge(rows, "today")`.
   Step 2's result, Dec 27, 12:30 PM ET, read by Fable: thinking off is deleted (today 5 of 9 right, off 3). pr342 ran on neither side and
   counts for nobody: three of its four outcomes delete too, and the fourth asks for a seed that the $3 can't pay. So the lines above apply.
   Seed 43, Dec 27, 6 PM ET, read by Fable: open. pr230 and pr150 fall to the speed rule (both ties), which leaves 7 pairs, so that seed is
   exempt from `pairs`' minimum of 8, which only guards against judging a seed that still runs. Seeds 44 and 45 run on c0e84ffa.
Out means deleted, with a line in docs/switch-graveyard.md. Fable reads every verdict before it is told as one. Real spend for all steps:
$3 at most, since Dec 27, 12:24 PM ET $6 together with addon.py's round (raised before any add-on run on seed 43 had ended), checked before
each seed; when the next one doesn't fit, the add-on is out.
A task without a result on one side is made up once, or counts for nobody. A try at mentat's own bugs that looked outside its copy counts
as wrong. On the other tasks that check is new, so it only marks the run (`looked`), which is read before the seed is judged. Steps 2 and 3
are judged from their own rows only, never together.
"""
import json
import re
import runpy
import sys
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
HOURS = 2.5  # seed 43's add-on alone ran with 1.25, two runs a card
DOWNLOAD_GB = 0.4
BASE = runpy.run_path("bench/ladder/addon.py")
CARDS = BASE["CARDS"]
OUT = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else Path()
SIDES = next((sides for name, sides in (("-today-", ("today", "off")), ("-alone-", ("addon",)), ("-versus-", ("today", "addon")))
              if name in OUT.name), ("off", "addon"))
ARMS = {a: BASE["ARMS"][a] for a in SIDES}
NAMED = re.search(rf"-s(4[345])-({'|'.join(CARDS)})$", OUT.name)
SEED, CARD = (int(NAMED[1]), NAMED[2]) if NAMED else (0, "")
WIN, STAY = 5, {1: 1, 2: 2, 3: 5}  # right answers ahead: to win at once, and to stay in after so many seeds
FOUND = {}


def order(card, seed):
    first = list(CARDS).index(card) + seed
    return [(SIDES[(first + i + j) % len(SIDES)], t, seed) for i, t in enumerate(CARDS[card]) for j in range(len(SIDES))]


def pairs(rows, old, new):
    """(old's row, new's row) of every task that both have, and how many seeds. Refuses a seed that is still running."""
    by = {(r["arm"], r["task"], r["seed"]): r for r in rows}
    got = [(by[old, t, s], by[new, t, s]) for a, t, s in by if a == old and (new, t, s) in by]
    seeds = {s for _, _, s in by}
    if short := [s for s in seeds if sum(p[0]["seed"] == s for p in got) < (7 if s == 43 and new == "addon" else 8)]:
        raise ValueError(f"seed {short[0]} has fewer than 8 of its ten pairs")
    return got, len(seeds)


def judge(rows, old="off"):
    """Step 3, from all cards' valid rows of the seeds run so far."""
    got, seeds = pairs(rows, old, "addon")
    was, now = (sum(p[i]["pass"] for p in got) for i in (0, 1))
    count = f"of {len(got)}: {old} {was}, addon {now}"
    stay = 0 if (old, seeds) == ("today", 1) else STAY[seeds]
    if now - was >= WIN:
        return f"build in the add-on, {count}"
    return f"the add-on is out, {count}" if now - was < stay else f"open, run another seed, {count}"


def judge_off(rows):
    """Step 2."""
    got, seeds = pairs(rows, "today", "off")
    was, now = (sum(p[i]["pass"] for p in got) for i in (0, 1))
    solved = [p for p in got if p[0]["pass"] or p[1]["pass"]]
    better = sum(new["pass"] and (not old["pass"] or new["wall_s"] < old["wall_s"]) for old, new in solved)
    count = f"of {len(got)}: today {was}, off {now}, better in {better} of {len(solved)} solved"
    if now >= was + (seeds == 1) and solved and better >= (0.7 if seeds == 1 else 0.6) * len(solved):
        return f"build in thinking off, {count}"
    return f"open, run seed 44, {count}" if seeds == 1 and now > was - 2 else f"delete thinking off, {count}"


def check():
    if not CARD:
        raise ValueError(f"the run's name must end in -s43-, -s44- or -s45- and one of {', '.join(CARDS)}")
    BASE["check"].__globals__.update(CARD=CARD, sides=lambda: ())  # only what mentat's own tests need, not the old gate
    BASE["check"]()
    if "addon" in SIDES:
        FOUND.update(runpy.run_path("bench/ladder/addon-fit.py")["fit"](SEED + list(CARDS).index(CARD)))
        (OUT / "gate.json").write_text(json.dumps(FOUND))


def step(rows):
    if FOUND.get("missed"):
        return f"the add-on is out, it missed on this card: {FOUND['missed']} ({FOUND['said']})"
    done = {(r["arm"], r["task"]) for r in rows}
    if left := [x for x in order(CARD, SEED) if x[:2] not in done]:
        return left[0]
    return "; ".join([*(f"{r['task']} {r['arm']} {'right' if r['pass'] else 'no'} {r['wall_s']:.0f}s{' LOOKED OUTSIDE' if r.get('looked') else ''}"
                        for r in rows), FOUND.get("said", "")])


def run(arm, task, seed, env, folder):
    row = BASE["run"](arm, task, seed, env, folder)
    if "pass" in row and runpy.run_path("bench/ladder/self-fix-check.py")["looked_outside"](folder / task / "events.jsonl"):
        row["looked"] = True
    return row
