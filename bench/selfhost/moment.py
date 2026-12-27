"""Moment tests: send a bench run's saved requests again, with and without an idea, and count one thing in the replies.

    python3 bench/selfhost/moment.py requests.jsonl [N]           list a run's requests, or print request N as it was sent
    python3 bench/selfhost/moment.py requests.jsonl 14 30 --save bench/moments/NAME.jsonl     add these to a file of picked ones

A moment test takes the replies that an idea should change and asks for them many times. It runs as a decision test (ladder.py). The
plan writes down before the first run what a hit is, and a hit must include being right:

    import moment                                                    # ladder.py, which runs the plan, stands beside it
    MODEL, HOURS, ARMS = "qwen3.8:27b-q3", 1.5, {"today": {}, "idea": {}}
    MOMENTS = moment.load("bench/moments/NAME.jsonl")                # about 20, for 60 replies a side
    TEST = moment.Test(MOMENTS, lambda body: {**body, "messages": body["messages"] + [NOTE]}, hit=lambda reply, body: ..., keep=12)
    check, step, run = TEST.check, TEST.step, TEST.run

`moment.TWIN` instead of the change asks the same thing with other seeds: how far does today differ from itself?
Picked moments are public, in the repo. Never pick from runs of the human requests (human.py): their texts stay out of it.
"""
from __future__ import annotations

import argparse
import http.client
import json
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from mentat import llm, requestlog, toolfmt

ARMS = ("today", "idea")
SEEDS = (42, 43, 44)
LONGEST = 900  # seconds for one reply
PRIVATE = re.compile(r"/home/(?!user\b)\w+|/Users/\w+|\b(?!noreply@|git@)[\w.+-]+@(?!example\.)[\w-]+\.[a-z]{2,}\b"
                     r"|\b(?:sk-|gh[pousr]_|github_pat_|hf_|AKIA)\w{12,}|BEGIN [A-Z ]*PRIVATE KEY")


def TWIN(body: dict) -> dict:
    return {**body, "seed": body["seed"] + 1000}


def load(path: str | Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [r["body"] for r in requestlog.read(f)]


def save(path: Path, bodies: list[dict]) -> None:
    known: set[str] = set()
    text = "".join(requestlog.lines(b, known, 0) for b in bodies)
    if found := PRIVATE.search(text):
        raise ValueError(f"these requests hold something private, starting {found[0][:6]!r}; pick others")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def send(body: dict, timeout: float = LONGEST) -> dict:
    """The reply to a saved request: {"content", "thinking", "tool_calls", "end": why it stopped, "tokens"}. "end" is "late" after
    `timeout` seconds and "long thought" where mentat stops a reply too. An answer from the engine that isn't a reply raises."""
    conn, path = llm.open_stream(timeout)
    out: dict = {"content": "", "thinking": "", "tool_calls": [], "end": "", "tokens": 0}
    until, cap, socks = time.monotonic() + timeout, toolfmt.think_cap(), []
    try:
        for chunk in llm.stream(conn, path, json.dumps(body).encode(), socks):
            if chunk.get("error"):
                raise RuntimeError(chunk["error"])
            msg = chunk.get("message") or {}
            for k in ("content", "thinking", "tool_calls"):
                out[k] += msg.get(k) or out[k][:0]
            if chunk.get("done"):
                return out | {"end": chunk["done_reason"], "tokens": chunk["eval_count"]}
            if cap and len(out["thinking"]) > cap and msg.get("thinking") and not out["tool_calls"]:  # as agent.py does
                return out | {"end": "long thought"}
            if time.monotonic() > until:
                return out | {"end": "late"}
        raise ConnectionResetError("the engine closed the stream before the reply finished")
    except TimeoutError:
        return out | {"end": "late"}
    except RuntimeError as e:
        if "unfinished thought" not in str(e):  # llamacpp.OpenThoughtCall: a reply, and a bad one
            raise
        return out | {"end": "bad call"}
    finally:
        llm.abort(conn, socks)


class Test:
    """`check`, `step` and `run` for a plan. Two arms, the first is mentat as it is. Every moment is asked once per arm and seed."""

    def __init__(self, moments: list[dict], change: Callable[[dict], dict], hit: Callable[[dict, dict], bool], keep: int):
        self.moments, self.change, self.hit, self.keep = moments, change, hit, keep

    def body(self, arm: str, moment: dict, seed: int) -> dict:
        body = {**json.loads(json.dumps(moment)), "seed": seed}
        return self.change(body) if arm == "idea" else body

    def check(self) -> None:
        """Before the first run: the idea changes every moment, and this machine's engine takes the longest one."""
        for i, m in enumerate(self.moments):
            if self.body("idea", m, 1) == self.body("today", m, 1):
                raise ValueError(f"the idea leaves moment {i} as it is")
        if not llm.running():
            raise RuntimeError("the engine isn't running")
        for arm in ARMS:
            longest = max((self.body(arm, m, 1) for m in self.moments), key=lambda b: len(json.dumps(b)))
            send({**longest, "max_tokens": 1})

    def order(self) -> list[tuple[str, str, int]]:
        """All moments once before any twice, the sides next to each other and taking turns at going first."""
        return [(ARMS[(i + s + j) % 2], f"m{i}", seed)
                for s, seed in enumerate(SEEDS) for i in range(len(self.moments)) for j in range(2)]

    def step(self, rows: list[dict]):
        """The next reply to get, or the verdict once the rest can't change it."""
        done = {(r["arm"], r["task"], r["seed"]): bool(r["pass"]) for r in rows}
        left = [x for x in self.order() if x not in done]
        old, new = (sum(hit for (arm, *_), hit in done.items() if arm == a) for a in ARMS)
        open_old, open_new = (sum(x[0] == a for x in left) for a in ARMS)
        said = f"today {old}, idea {new}, {len(left)} of {len(self.order())} replies not needed"
        if odd := sum(bool(r.get("odd")) for r in rows):
            said += f", the count broke on {odd} replies (missed)"
        if new - old - open_old >= self.keep:
            return f"keep idea: {said}"
        if new + open_new - old < self.keep:
            return f"drop idea: {said}"
        return left[0]

    def run(self, arm: str, task: str, seed: int, _env: dict, folder: Path) -> dict:
        (folder / "summary.json").write_text("{}")  # a rented card's watchdog reads it as progress
        body = self.body(arm, self.moments[int(task[1:])], seed)
        begun = time.monotonic()
        try:
            reply = send(body)
        except (OSError, RuntimeError, http.client.HTTPException) as e:
            return {"end": f"no reply: {e}"[:200]}  # void: the ladder asks again, and stops when it happens often
        (folder / "reply.json").write_text(json.dumps(reply))
        row = {"end": "done", "how": reply["end"], "wall_s": round(time.monotonic() - begun, 1), "tokens": reply["tokens"]}
        try:
            return {**row, "pass": bool(self.hit(reply, body))}
        except (LookupError, TypeError, ValueError, AttributeError) as e:  # a reply of a shape the plan didn't expect, such as no call
            return {**row, "pass": False, "odd": repr(e)[:200]}


def line(n: int, row: dict, start: float) -> str:
    body = row["body"]
    last = body["messages"][-1]
    text = last["content"] if isinstance(last["content"], str) else "(picture)"
    return f"{n:4} {row['t'] - start:6.0f} s  {len(body['messages']):3} messages, {len(body.get('tools') or ()):2} tools  {last['role']}: " + " ".join(text.split())[:90]


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    ap.add_argument("file", type=Path)
    ap.add_argument("n", type=int, nargs="*")
    ap.add_argument("--save", type=Path, help="add the named requests to this file")
    a = ap.parse_args()
    with open(a.file, encoding="utf-8") as f:
        rows = list(requestlog.read(f))
    if a.save:
        save(a.save, [*(load(a.save) if a.save.exists() else []), *(rows[n]["body"] for n in a.n)])
    elif a.n:
        print(*(json.dumps(rows[n]["body"], indent=1, ensure_ascii=False) for n in a.n), sep="\n")
    else:
        print(*(line(n, r, rows[0]["t"]) for n, r in enumerate(rows)), sep="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
