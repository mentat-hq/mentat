"""Does Qwen plan or edit sooner when it still sees its own conclusions? (bench/selfhost/moment.py; written before any run, Dec 28 2026)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/keep-thinking.py -f run=keep-thinking-CARD -f tier=4060ti -f cap=0.45

CARD, the end of the run's name, is a, b, c or d; all four start together on one commit.

**Question:** when the window is full, mentat's trim (ctxguard.swa_block_mask) takes Qwen's thinking before old tool outputs, and with several
long reads in it nearly every request is trimmed again. In six failed tries on three bugs, 72 of 182 requests before the first plan or edit
showed under 1,000 characters of its thinking. If the newest 8,000 characters stay, and old tool outputs go instead, does it plan or edit sooner?
**Baseline:** the same requests as they were sent (`today`), on the same cards and commit. The saved tries: 0 of 66 such requests were followed
by a plan or an edit without the push to a first edit (src/mentat/editpush.py).
**Bar:** at least 8 more hits than today when today has at most 6, else 12; the rest is under "The verdict".
**Code:** e8cce9fa, the last commit that touches src/mentat for this; evals.yml writes down the commit it ran.

**Moments** (bench/moments/keep-thinking.jsonl, two rows each: today, idea): picked by a rule, none by hand (bench/moments/keep-thinking-pick.py).
Tries of today's mentat in the evals runs 52227470116, 52227512403, 52253047793; requests before the first plan, edit or push, with under 1,000
characters of thinking left and 1,500 or more taken out; four a try, evenly spread, or all if fewer.
**idea:** the newest 8,000 characters of thinking back at their places, then the oldest whole tool outputs hidden until the request is
no longer than today's. So it pays for them, up to one output too much.
**A reply** is up to three in a row: reads, searches and commands run for real in a copy of the project at the commit before the fix, and
each side trims its own way in between. Three seeds.
**A hit:** within them a plan or an edit with the right place and idea (`right`). For way-back and uv-path the brief names both, so a hit there
says "plans now"; for saved-file the place had to be found. Each hit is read by hand before the verdict, without its side; that can only take hits away.

**The verdict** (`judge`): kept only if idea has 8 more hits than today when today has at most 6, else 12; and is ahead in at least 2 tries;
and is still 4 ahead without its best try. Else dropped: the code goes, a line in docs/switch-graveyard.md stays. Fewer moments than 20 leave
the bar as it is. A card that breaks starts again and is no verdict.
Passing means a sooner plan, not a solved task: the six solid tasks and a few whole tasks come before it goes on.

    python3 bench/ladder/keep-thinking.py ROWS_A ROWS_B ROWS_C ROWS_D
"""
import json
import re
import shutil
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path.cwd() / "bench" / "selfhost"), str(Path.cwd() / "src")]
import moment
import run as bench_run

from mentat import churn, ctxguard, plan, workspace

MODEL = "qwen3.8:27b-q3"
HOURS = 1.5
ARMS = {"today": {}, "idea": {}}
SEEDS = moment.SEEDS
REPLIES, WINDOW, KEEP = 3, 26624, 8000
CAL = ctxguard.Calibration(3.3)  # characters per token in the saved runs, less mentat's own 5%
OUT = Path(sys.argv[sys.argv.index("--out") + 1]).name if "--out" in sys.argv else ""
CARD = next((c for c in "abcd" if OUT.endswith(f"-{c}")), "")
SAVED = Path.cwd() / "bench" / "moments" / "keep-thinking.jsonl"
FIX = {"saved-file": "5544b6f6f46444b3294602bf5c1daa6483e8bfd9", "uv-path": "f76e31ef5fceca05a1b9c8c49c1cc2b7ab17e108",
       "way-back": "d83e12088e981981fbf4cf04b1ac5270cb1d08df"}

_ROWS = moment.load(SAVED) if SAVED.exists() else []
PAIRS = list(zip(_ROWS[::2], _ROWS[1::2]))


def ours(messages):
    """The engine's form of the messages -> mentat's own, which the trim reads."""
    return [{("thinking" if k == "reasoning_content" else k): v for k, v in m.items()} for m in messages]


def sent(messages):
    return [{("reasoning_content" if k == "thinking" else k): v for k, v in m.items()} for m in messages]


def root_of(body):
    return Path(re.search(r"working in the project folder (\S+/self-[a-z-]+)", body["messages"][0]["content"])[1])


def task_of(body):
    return root_of(body).name.removeprefix("self-")


def tries():
    """Moment -> its try: every try had its own project folder."""
    roots = [root_of(t) for t, _ in PAIRS]
    return [list(dict.fromkeys(roots)).index(r) for r in roots]


def args_of(call):
    a = call["function"].get("arguments") or {}
    return a if isinstance(a, dict) else json.loads(a)


def right(task, call):
    """The right place and the right idea in a plan or an edit; None for any other call."""
    name, args = call["function"]["name"], args_of(call)
    if name not in plan.EDIT_TOOLS and name != "submit_plan":
        return None
    text = json.dumps(args, ensure_ascii=False)

    def has(*patterns):
        return all(re.search(p, text, re.DOTALL) for p in patterns)
    if task == "saved-file":
        return has(r"workspace\.py", r"unread", r"adopt_worktree|ensure_worktree|wt\.|self\.root")
    if task == "way-back":
        return has(r"cli\.py", r"0\.2\.1184", r"wheel|\.whl|folder\(\)")
    beside = r"_tool_bin_dir|_installed_mentat|sys\.argv|bin.?dir|same (folder|dir)|beside|next to"
    return has(r"cli\.py", r"\buv\b", beside) and (name != "submit_plan" or has(r"_install_release", r"cmd_update"))


def fact(m):
    return churn.skeleton(str(m.get("content") or "")) if m.get("name") == "read_file" else ""


def trim(messages, tools, arm):
    """As agent.py does before each request."""
    if ctxguard.is_over_high(messages, WINDOW, tools, CAL):
        ctxguard.swa_block_mask(messages, WINDOW, tools, CAL, keep_thinking=KEEP if arm == "idea" else 0, fact_fn=fact)


def answer(root, call):
    """What the tool says, from the project as it was before the fix."""
    name = call["function"]["name"]
    try:
        args = args_of(call)
        if name == "run_command":
            code, out = bench_run.sh(str(args.get("command")), root, timeout=60)
            text = f"exit code 0\n{out}" if code == 0 else f"FAILED (exit code {code})\n{out}"
        elif name in ("read_file", "outline", "search"):
            text = str(getattr(workspace.Workspace(root, None), name)(**args))
        elif name == "checklist":
            text = "ok"
        else:
            text = f"error: {name} isn't available now"
    except Exception as e:  # a wrong argument or a missing file: the model gets it as text, as from mentat
        text = f"error: {e}"
    return workspace.fit_result(name, text)


def copy_of(body):
    """A fresh copy of the project, at the path the request names."""
    root = root_of(body)
    shutil.rmtree(root, ignore_errors=True)
    root.parent.mkdir(parents=True, exist_ok=True)
    bench_run.prepare({"id": root.name, "base": FIX[task_of(body)] + "^"}, Path.cwd(), root.parent)
    return root


def check():
    if not CARD or not 15 <= len(PAIRS) <= 20:
        raise ValueError("the run's name must end in -a, -b, -c or -d, and there must be 15 to 20 moments")
    moment.llm.running()
    for i, (today, idea) in enumerate(PAIRS):
        a, b = ours(today["messages"]), ours(idea["messages"])
        more = sum(len(m.get("thinking") or "") for m in b) - sum(len(m.get("thinking") or "") for m in a)
        if more < 1000 or ctxguard.estimate(b, idea["tools"], CAL) > ctxguard.estimate(a, today["tools"], CAL):
            raise ValueError(f"moment {i}: the idea shows {more} characters of thinking more, or is longer than today's")
    # the engine really reads the thinking that is put back
    body = PAIRS[0][1]
    bare = {**body, "messages": [{k: v for k, v in m.items() if k != "reasoning_content"} for m in body["messages"]]}
    lost = sum(len(m.get("reasoning_content") or "") for m in body["messages"])
    if prompt_tokens(body) - prompt_tokens(bare) < lost / 6:
        raise ValueError(f"the engine leaves the thinking out: {lost} characters make no difference to the prompt")
    for i in {task_of(t): t for t, _ in PAIRS}.values():
        root = copy_of(i)
        if not answer(root, {"function": {"name": "outline", "arguments": {"path": "src/mentat/cli.py"}}}).startswith("outline of"):
            raise ValueError(f"no project at {root}")


def prompt_tokens(body):
    conn, path = moment.llm.open_stream(600)
    for chunk in moment.llm.stream(conn, path, json.dumps({**body, "max_tokens": 1}).encode(), []):
        if chunk.get("done"):
            return chunk["prompt_eval_count"]  # the cached part is in it
    raise ConnectionResetError("no count from the engine")


def step(rows):
    done = {(r["arm"], r["task"], r["seed"]) for r in rows}
    for i in range(len(PAIRS))["abcd".find(CARD)::4]:
        for seed in SEEDS:
            for arm in ARMS if (i // 4 + seed) % 2 else reversed(ARMS):
                if (arm, f"m{i}", seed) not in done:
                    return arm, f"m{i}", seed
    return "this card is done: " + counted(rows)


def run(arm, task, seed, _env, folder):
    (folder / "summary.json").write_text("{}")  # a rented card's watchdog reads it as progress
    body = json.loads(json.dumps(PAIRS[int(task[1:])][arm == "idea"]))
    root, name, tools, begun = copy_of(body), task_of(body), body["tools"], time.monotonic()
    messages, row = ours(body["messages"]), {"end": "done", "pass": False, "how": "no plan or edit", "tokens": 0}
    log = []
    for n in range(1, REPLIES + 1):
        try:
            reply = moment.send({**body, "seed": seed * 10 + n, "messages": sent(messages)})
        except (OSError, RuntimeError, moment.http.client.HTTPException) as e:
            return {"end": f"no reply: {e}"[:200]}  # void: the ladder asks again
        log.append(reply)
        (folder / "replies.json").write_text(json.dumps(log))
        row["tokens"] += reply["tokens"]
        try:
            said = [r for c in reply["tool_calls"] if (r := right(name, c)) is not None]
        except (ValueError, TypeError, AttributeError, KeyError) as e:
            row["odd"], said = repr(e)[:200], [False]
        if said or not reply["tool_calls"]:
            row |= {"pass": any(said), "how": (f"right in reply {n}" if any(said) else f"wrong in reply {n}") if said else f"no call: {reply['end']}"}
            break
        calls = [{"id": f"call_{k}", "type": "function", "function": {"name": c["function"]["name"], "arguments": json.dumps(args_of(c), ensure_ascii=False)}}
                 for k, c in enumerate(reply["tool_calls"])]
        messages.append({"role": "assistant", "content": reply["content"], "thinking": reply["thinking"], "tool_calls": calls})
        messages += [{"role": "tool", "content": answer(root, c), "tool_call_id": c["id"], "name": c["function"]["name"]} for c in calls]
        trim(messages, tools, arm)
        body["max_tokens"] = ctxguard.worker_options({}, {}, WINDOW, ctxguard.estimate(messages, tools, CAL))["num_predict"]
    return row | {"wall_s": round(time.monotonic() - begun, 1)}


def counted(rows):
    said = ", ".join(f"{a} {sum(bool(r['pass']) for r in rows if r['arm'] == a)} of {sum(r['arm'] == a for r in rows)}" for a in ARMS)
    odd = sum(bool(r.get("odd")) for r in rows)
    return said + (f", the count broke on {odd} replies (missed)" if odd else "")


def judge(rows):
    want = {(a, f"m{i}", s) for a in ARMS for i in range(len(PAIRS)) for s in SEEDS}
    if {(r["arm"], r["task"], r["seed"]) for r in rows} != want or len(rows) != len(want):
        return f"no verdict, replies are missing or there twice: {counted(rows)}"
    of, lead = tries(), {}
    for r in rows:
        t = of[int(r["task"][1:])]
        lead[t] = lead.get(t, 0) + bool(r["pass"]) * (1 if r["arm"] == "idea" else -1)
    today = sum(bool(r["pass"]) for r in rows if r["arm"] == "today")
    ahead, leads = sum(lead.values()), f"{counted(rows)}; ahead by try {[lead[t] for t in sorted(lead)]}"
    ok = ahead >= (8 if today <= 6 else 12) and sum(v > 0 for v in lead.values()) >= 2 and ahead - max(lead.values()) >= 4
    return ("keep, once the hits are read: " if ok else "drop: ") + leads


if __name__ == "__main__" and "--out" not in sys.argv and len(sys.argv) == 5:
    from ladder import read_rows, valid
    print(judge([r for f in sys.argv[1:] for r in valid(read_rows(Path(f)))]))
