"""Can the faster way of testing be trusted? (bench/selfhost/moment.py; the rule stands here before any run, Dec 28 2026)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/moment-proof.py -f run=moment-proof-CARD -f tier=4060ti -f cap=0.40

CARD, the end of the run's name, is a, b, c or d: five moments each, all four started together on one commit.

**Moments** (bench/moments/edit-push.jsonl, 20): picked by a rule, none by hand. Of the six tries of today's mentat on three fresh bugs (evals runs
52227470116, 52227512403, 52253047793) five got the push to a first edit (src/mentat/editpush.py). From each of those the four requests
before the push, in the order of the numbers above.
**Sides:** `today`, the request as it was. `push`, the same request as the push would have sent it: the note, only the tools to read, plan and
edit, no thinking. `again`, the push once more with other seeds. Three replies a side and moment, 60 a side over all cards.
**A hit:** the next reply edits a file under src/ or tests/. That is all the push is known to do (in 9 of 10 tries, within five replies). It doesn't
say that the edit is right, so an idea's own test needs a stricter hit.

**The faster way is trusted only if all three hold**, else moment.py and what only it needs is deleted:
1. It sees what is there: `push` has at least 8 more hits than `today`, and hits in at least 2 of the five tries. (Set after the five real
   pushes were read: their very next reply was an edit twice. Fable simulated it: seen in 92 to 99% at that rate, 1% without an effect.)
2. It sees nothing where nothing is: `again` and `push` are less than 12 hits apart, either way.
3. It is fast: at most 60 minutes on each card, read from GitHub as the length of the job's step "Rent, run, destroy".
Before the first reply `check` sees that another seed gives another reply, or 2 would pass for nothing.
A card that breaks before its last reply starts again and is no verdict. $0.40 at most a card, about $0.45 expected for all.
Passing says nothing about whether a task gets solved. It allows moment tests in place of steps 3 to 5 of the ladder, never of the guard.

    python3 bench/ladder/moment-proof.py ROWS_A ROWS_B ROWS_C ROWS_D      the verdict on 1 and 2
"""
import json
import sys
from pathlib import Path

sys.path[:0] = [str(Path.cwd() / "bench" / "selfhost"), str(Path.cwd() / "src")]
import moment

from mentat import editpush, plan

MODEL = "qwen3.8:27b-q3"
HOURS = 1
ARMS = {"today": {}, "push": {}, "again": {}}
SEEDS = moment.SEEDS
SIDE, SEEN, TRIES, APART = 60, 8, 2, 12
OUT = Path(sys.argv[sys.argv.index("--out") + 1]).name if "--out" in sys.argv else ""
CARD = next((c for c in "abcd" if OUT.endswith(f"-{c}")), "")
SAVED = Path.cwd() / "bench" / "moments" / "edit-push.jsonl"


def pushed(body):
    """The request as agent.py sends it once the push is on."""
    body = json.loads(json.dumps(body))
    push = editpush.EditPush(True)
    push.active = True
    push._ask(body["messages"])
    return {**body, "tools": push.tools(body["tools"]), "chat_template_kwargs": {"enable_thinking": False}}


def hit(reply, _body):
    for call in reply["tool_calls"]:
        args = call["function"]["arguments"]
        args = args if isinstance(args, dict) else json.loads(args)
        if call["function"]["name"] in plan.EDIT_TOOLS and str(args.get("path", "")).startswith(("src/", "tests/")):
            return True
    return False


ALL = moment.load(SAVED)
MINE = range(20)["abcd".find(CARD)::4]  # every fourth, so each try is on all cards
TEST = moment.Test(ALL, pushed, hit, SEEN)
AS = {"today": ("today", 0), "push": ("idea", 0), "again": ("idea", 1000)}


def check():
    if not CARD or len(ALL) != 20:
        raise ValueError("the run's name must end in -a, -b, -c or -d, and there must be 20 moments")
    TEST.check()
    if all(moment.send(TEST.body("idea", ALL[i], 1)) == moment.send(TEST.body("idea", ALL[i], 2)) for i in MINE[:3]):
        raise ValueError("another seed gives the same reply")


def step(rows):
    """One request's three seeds in a row: the engine then reads its long text only once."""
    done = {(r["arm"], r["task"], r["seed"]) for r in rows}
    for i in MINE:
        for arm in ARMS if i % 2 else reversed(ARMS):
            for seed in SEEDS:
                if (arm, f"m{i}", seed) not in done:
                    return arm, f"m{i}", seed
    return "this card is done: " + counted(rows)


def run(arm, task, seed, env, folder):
    side, more = AS[arm]
    return TEST.run(side, task, seed + more, env, folder)


def counted(rows):
    said = ", ".join(f"{a} {sum(bool(r['pass']) for r in rows if r['arm'] == a)} of {sum(r['arm'] == a for r in rows)}" for a in ARMS)
    odd = sum(bool(r.get("odd")) for r in rows)
    return said + (f", the count broke on {odd} replies (missed)" if odd else "")


def judge(rows):
    if any(len({(r["task"], r["seed"]) for r in rows if r["arm"] == a}) != SIDE for a in ARMS) or len(rows) != 3 * SIDE:
        return f"no verdict, replies are missing or there twice: {counted(rows)}"
    today, push, again = (sum(bool(r["pass"]) for r in rows if r["arm"] == a) for a in ARMS)
    tries = {int(r["task"][1:]) // 4 for r in rows if r["arm"] == "push" and r["pass"]}
    if push - today < SEEN or len(tries) < TRIES:
        return f"not trusted, the known effect doesn't show: {counted(rows)}"
    if abs(again - push) >= APART:
        return f"not trusted, the same side twice differs: {counted(rows)}"
    return f"trusted if all cards took at most 60 minutes: {counted(rows)}"


if __name__ == "__main__" and "--out" not in sys.argv and len(sys.argv) == 5:
    from ladder import read_rows, valid
    print(judge([r for f in sys.argv[1:] for r in valid(read_rows(Path(f)))]))
