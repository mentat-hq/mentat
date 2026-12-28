"""Does Qwen make a right first plan or edit sooner when mentat's push comes early? (bench/selfhost/moment.py; written before any run, Dec 28 2026)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/early-push.py -f run=early-push-CARD -f tier=4060ti -f cap=0.45

CARD, the end of the run's name, is a, b, c or d; all four start together on one commit.

**Question:** the push to a first edit (src/mentat/editpush.py) comes after 40,000 characters of thinking. If it comes where Qwen has lost its own
conclusions to the trim and reads on, does a right plan or edit follow within three replies more often than without it?
**Baseline:** the same requests as they were sent (`today`), again on the same cards and commit. In keep-thinking's test they gave 3 of 57.
**Bar:** at least 8 more hits than today when today has at most 6, else 12; the rest is under "The verdict".
**Code:** a695a620, main without a change to src/mentat; evals.yml writes down the commit it ran.

**Moments** (bench/moments/early-push.jsonl, 19): today's side of keep-thinking's moments, unchanged, so none is picked for this idea
(c5811835:bench/moments/keep-thinking-pick.py). Five tries of mentat on three bugs, evals runs 52227470116, 52227512403, 52253047793:
requests before the first plan, edit or push, with under 1,000 characters of Qwen's thinking left and 1,500 or more taken out.
**push:** the request as agent.py would send it with the push on, by EditPush itself: its note at the end of the last tool output, only its
tools, no thinking. The note comes back when the trim takes it, and stays on for all three replies.
**A reply** is up to three in a row: reads, searches and commands run for real in a copy of the project at the commit before the fix.
**A hit:** within them a plan or an edit with the right place and idea (`right`, as in keep-thinking; it now also knows a uv path by the name
`_uv_full`). The first plan or edit counts, a wrong one ends the row. For way-back and uv-path the brief names the place, so a hit there
says "plans now". Each hit is read by hand before the verdict, without its side; that can only take hits away. An edit to tests only is no hit.
`judge` then runs again on the hits that stand. If right and wrong together would meet the bar, the wrong ones are read too, for the report only.

**The verdict** (`judge`): kept only if push has 8 more hits than today when today has at most 6, else 12; and is ahead in at least 2 tries;
and is still 4 ahead without its best try. Else dropped: src/mentat stays as it is, a line goes to docs/switch-graveyard.md, and no further
idea for a sooner first edit is tried. A card that breaks starts again and is no verdict. Wrong plans and edits are counted for both sides and
reported beside the verdict; they don't decide it.
Passing means a sooner plan, not a solved task: then an earlier trigger is built, and the six solid tasks and a few whole tasks decide.

    python3 bench/ladder/early-push.py ROWS_A ROWS_B ROWS_C ROWS_D
"""
import json
import re
import shutil
import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path[:0] = [str(Path.cwd() / "bench" / "selfhost"), str(Path.cwd() / "src")]
import moment
import run as bench_run

from mentat import churn, ctxguard, editpush, plan, workspace

MODEL = "qwen3.8:27b-q3"
HOURS = 1.5
ARMS = {"today": {}, "push": {}}
SEEDS = moment.SEEDS
REPLIES, WINDOW = 3, 26624
CAL = ctxguard.Calibration(3.3)  # characters per token in the saved runs, less mentat's own 5%
OUT = Path(sys.argv[sys.argv.index("--out") + 1]).name if "--out" in sys.argv else ""
CARD = next((c for c in "abcd" if OUT.endswith(f"-{c}")), "")
SAVED = Path.cwd() / "bench" / "moments" / "early-push.jsonl"
FIX = {"saved-file": "5544b6f6f46444b3294602bf5c1daa6483e8bfd9", "uv-path": "f76e31ef5fceca05a1b9c8c49c1cc2b7ab17e108",
       "way-back": "d83e12088e981981fbf4cf04b1ac5270cb1d08df"}

MOMENTS = moment.load(SAVED)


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
    roots = [root_of(m) for m in MOMENTS]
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
    return has(r"cli\.py", r"\buv\b|\b_uv_full\b", beside) and (name != "submit_plan" or has(r"_install_release", r"cmd_update"))


def fact(m):
    return churn.skeleton(str(m.get("content") or "")) if m.get("name") == "read_file" else ""


def trim(messages, tools):
    """As agent.py does before each request."""
    if ctxguard.is_over_high(messages, WINDOW, tools, CAL):
        ctxguard.swa_block_mask(messages, WINDOW, tools, CAL, fact_fn=fact)


def pusher():
    """mentat's push, already begun; `asks` puts its note into a chat that doesn't show it."""
    push = editpush.EditPush(True, SimpleNamespace(undo=[], root=Path.cwd()))
    push.active = True
    return push


def asks(push, messages):
    push.before_reply(messages, SimpleNamespace(info=lambda _: None), lambda _: None)


def request(body, messages, push, seed):
    """The next request, as agent.py would send it: without a push that is today's."""
    tools = body["tools"]
    if push:
        asks(push, messages)
        tools = push.tools(tools)
    room = ctxguard.worker_options({}, {}, WINDOW, ctxguard.estimate(messages, tools, CAL))["num_predict"]
    return {**body, "seed": seed, "messages": sent(messages), "tools": tools, "max_tokens": room,
            **({"chat_template_kwargs": {"enable_thinking": False}} if push else {})}


def answer(root, call, tools):
    """What the tool says, from the project as it was before the fix."""
    name = call["function"]["name"]
    try:
        args = args_of(call)
        if name not in {t["function"]["name"] for t in tools}:
            text = f"error: {name} isn't available now"
        elif name == "run_command":
            code, out = bench_run.sh(str(args.get("command")), root, timeout=60)
            text = f"exit code 0\n{out}" if code == 0 else f"FAILED (exit code {code})\n{out}"
        elif name in ("list_files", "read_file", "outline", "search"):
            text = str(getattr(workspace.Workspace(root, None), name)(**args))
        elif name == "checklist":
            text = "ok"
        else:
            text = f"error: {name} isn't available now"
    except Exception as e:  # noqa: BLE001 - a wrong argument or a missing file: the model gets it as text, as from mentat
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
    if not CARD or len(MOMENTS) != 19:
        raise ValueError("the run's name must end in -a, -b, -c or -d, and there must be 19 moments")
    moment.llm.running()
    for i, m in enumerate(MOMENTS):
        pushed = request(m, ours(m["messages"]), pusher(), 1)
        if editpush.NOTE not in pushed["messages"][-1]["content"] or {t["function"]["name"] for t in pushed["tools"]} - set(editpush.TOOLS):
            raise ValueError(f"moment {i}: the push isn't in the request")
    for m in {task_of(m): m for m in MOMENTS}.values():
        root = copy_of(m)
        if not answer(root, {"function": {"name": "outline", "arguments": {"path": "src/mentat/cli.py"}}}, m["tools"]).startswith("outline of"):
            raise ValueError(f"no project at {root}")
    reply = moment.send(request(MOMENTS[0], ours(MOMENTS[0]["messages"]), pusher(), 1))
    if reply["thinking"]:
        raise ValueError("the engine still thinks in a pushed reply")


def step(rows):
    done = {(r["arm"], r["task"], r["seed"]) for r in rows}
    for i in range(len(MOMENTS))["abcd".find(CARD)::4]:
        for seed in SEEDS:
            for arm in ARMS if (i // 4 + seed) % 2 else reversed(ARMS):
                if (arm, f"m{i}", seed) not in done:
                    return arm, f"m{i}", seed
    return "this card is done: " + counted(rows)


def run(arm, task, seed, _env, folder):
    (folder / "summary.json").write_text("{}")  # a rented card's watchdog reads it as progress
    body = json.loads(json.dumps(MOMENTS[int(task[1:])]))
    root, name, begun = copy_of(body), task_of(body), time.monotonic()
    messages, push = ours(body["messages"]), pusher() if arm == "push" else None
    row = {"end": "done", "pass": False, "how": "no plan or edit", "tokens": 0}
    log = []
    for n in range(1, REPLIES + 1):
        asked = {**body, "seed": seed * 10 + n} if n == 1 and not push else request(body, messages, push, seed * 10 + n)  # today's first: as saved
        try:
            reply = moment.send(asked)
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
        messages += [{"role": "tool", "content": answer(root, c, asked["tools"]), "tool_call_id": c["id"], "name": c["function"]["name"]} for c in calls]
        trim(messages, asked["tools"])
    return row | {"wall_s": round(time.monotonic() - begun, 1)}


def counted(rows):
    said = ", ".join(f"{a} {sum(bool(r['pass']) for r in rows if r['arm'] == a)} of {sum(r['arm'] == a for r in rows)}"
                     f" (wrong {sum(r['how'].startswith('wrong') for r in rows if r['arm'] == a)},"
                     f" no call {sum(r['how'].startswith('no call') for r in rows if r['arm'] == a)})" for a in ARMS)
    odd = sum(bool(r.get("odd")) for r in rows)
    return said + (f", the count broke on {odd} replies (missed)" if odd else "")


def judge(rows):
    want = {(a, f"m{i}", s) for a in ARMS for i in range(len(MOMENTS)) for s in SEEDS}
    if {(r["arm"], r["task"], r["seed"]) for r in rows} != want or len(rows) != len(want):
        return f"no verdict, replies are missing or there twice: {counted(rows)}"
    of, lead = tries(), {}
    for r in rows:
        t = of[int(r["task"][1:])]
        lead[t] = lead.get(t, 0) + bool(r["pass"]) * (1 if r["arm"] == "push" else -1)
    today = sum(bool(r["pass"]) for r in rows if r["arm"] == "today")
    ahead, leads = sum(lead.values()), f"{counted(rows)}; ahead by try {[lead[t] for t in sorted(lead)]}"
    ok = ahead >= (8 if today <= 6 else 12) and sum(v > 0 for v in lead.values()) >= 2 and ahead - max(lead.values()) >= 4
    return ("keep, once the hits are read: " if ok else "drop: ") + leads


if __name__ == "__main__" and "--out" not in sys.argv and len(sys.argv) == 5:
    from ladder import read_rows, valid
    print(judge([r for f in sys.argv[1:] for r in valid(read_rows(Path(f)))]))
