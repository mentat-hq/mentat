#!/usr/bin/env python3
"""Run a decision test by itself: pick the next run, stop once the rule is settled, save a verdict. Claude reads it once, at the end.

    python3 bench/selfhost/ladder.py PLAN.py --out DIR              # start, or go on where it stopped
    python3 bench/selfhost/ladder.py PLAN.py --out DIR --pair TASK-SEED      # only that task and seed, every arm: one card's share
    python3 bench/selfhost/ladder.py PLAN.py --out DIR --replay ROWS.jsonl ...   # the same rule on saved rows, runs nothing: the verdict
                                                                             # over several cards, or which run is still missing
    python3 bench/selfhost/ladder.py PLAN.py --lines               # are the four lines there? Reads the plan, doesn't run it

PLAN.py holds the rule, written before the first run (when Fable reviews it: docs/self-hosting-benchmark.md). Its docstring has four
lines, or the test doesn't start:
    Question: what this test decides
    Bar: what passes and what fails, in numbers
    Baseline: what it is compared with
    Code: the commit of main it was written on
    ARMS = {"today": {}, "medium": {"MENTAT_EFFORT": "medium"}}     # arm -> its MENTAT_ settings; every other one is unset.
                                                                    # A harness switch also needs --switch NAME in that arm's ARGS
    HOURS = 4                                                       # past this no run starts: "no verdict"
    DOWNLOAD_GB = 37.3                                              # optional: what the test downloads itself, for vast.py
    MODEL = "qwen3.8:27b-q3"   # "none": the box downloads no model; only for a plan with its own `run` that fetches one or needs none.
                             # bench_run needs a real one
    ARGS = ["--prs", "--limit", "1800", "--hang", "600"]    # for run.py; or {arm: [...]}
    def step(rows): ...    # rows: the valid runs so far. Returns the next run as (arm, task, seed), or the verdict as text.
                           # Let the arms take turns at going first: the second one can gain from a warm cache
    def check(): ...       # before the first run, and again after a restart: raise unless the setting changes what the model gets (its prompt, say)
    def run(arm, task, seed, env, folder): ...   # optional, for tests that aren't run.py tasks. Returns a row (a dict)
A row has at least end ("done" or "timeout" count, the rest is void). Put DIR in ~/.cache/mentat-bench/results: the second copy covers it.

DIR/rows.jsonl   one line per run, void ones too with the reason: the table to query. The raw files: DIR/001-ARM-TASK-SEED/
DIR/verdict.md   the verdict and a table; also written while it runs, so any time is a good time to look
What it checks itself: the setting really reached the run, two arms of a pair ran at the same speed (15%, else both run again, once: a
second try for the slower one alone would favour the arm that is losing), errors and hangs are repeated and never count as fails (more
than 1 in 10: broken), and neither the plan nor the commit changed underway.
"""
from __future__ import annotations

import argparse
import ast
import contextlib
import fcntl
import hashlib
import json
import os
import re
import runpy
import shlex
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
PROBE = HERE.parent / "remote" / "engine_probe.py"  # a fixed prompt, right before each run: how fast is the machine now?
PAIR = 0.15  # two arms of a pair further apart than this in the probe's tokens per second: not a fair pair


LINES = {"Question": r"\S", "Bar": r"\d", "Baseline": r"\S", "Code": r"\b[0-9a-f]{7,40}\b"}  # what each one must hold


def lacks(plan: Path) -> str:
    """What the plan's docstring still needs before its first run, or "". Read, not run."""
    try:
        doc = ast.get_docstring(ast.parse(plan.read_text())) or ""
    except SyntaxError as e:
        return f"{plan.name} isn't Python: {e}"
    said = dict(re.findall(r"^[ *]*(\w+):[ *]*(.*)", doc, re.MULTILINE))
    gone = [name for name, needs in LINES.items() if not re.search(needs, said.get(name, ""))]
    return f"{plan.name} lacks in its docstring: {', '.join(gone)} (Bar with numbers, Code with a commit; see bench/selfhost/ladder.py)" if gone else ""


class Broken(Exception):
    """The test can't give a verdict."""


def read_rows(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text().splitlines() if path.exists() else []:
        with contextlib.suppress(ValueError):  # a line cut off by a crash: that run is simply run again
            rows.append(json.loads(line))
    return rows


def key(r: dict) -> tuple:
    return str(r["arm"]), str(r["task"]), int(r["seed"])


def valid(rows: list[dict]) -> list[dict]:
    voided = {n for r in rows for n in r.get("voids", ())}
    return [r for r in rows if "n" in r and not r.get("void") and r["n"] not in voided]


def bench_run(plan, arm: str, task: str, seed: int, env: dict, folder: Path) -> dict:
    """One task through run.py, on this PC behind the GPU queue, with the speed probe in the same turn."""
    args = plan.ARGS[arm] if isinstance(plan.ARGS, dict) else plan.ARGS
    run = [sys.executable, str(HERE / "run.py"), "--model", plan.MODEL, "--only", task, *args, "--out", str(folder)]
    probe = f"PYTHONPATH={shlex.quote(str(HERE.parent.parent / 'src'))} {shlex.join([sys.executable, str(PROBE), plan.MODEL])}"
    cmd = ["sh", "-c", f"{probe} >{shlex.quote(str(folder / 'probe.txt'))} && exec {shlex.join(run)}"]
    queue = Path.home() / ".cache" / "mentat" / "gpu-run.sh"
    if queue.exists():
        cmd = [str(queue), f"ladder-{arm}-{task}-{seed}", *cmd]
    with (folder / "run.log").open("w") as log:
        p = subprocess.Popen(cmd, env=env, stdout=log, stderr=log, start_new_session=True)
        try:
            code = p.wait()
        finally:  # stopped: take the run along, or the next start would run beside it
            with contextlib.suppress(ProcessLookupError):
                os.killpg(p.pid, signal.SIGTERM)
    try:
        meta = json.loads((folder / "summary.json").read_text())
        r = meta["results"][0]
    except (OSError, ValueError, LookupError):
        return {"end": f"no summary, exit {code}: {(folder / 'run.log').read_text()[-200:].strip()}"}
    if "env" not in meta:
        raise Broken("run.py doesn't save its settings, so nothing shows that an arm got its own")
    replies = [(n, ms) for t in r.get("traces") or () if isinstance(t, dict)
               for n, ms in zip(t.get("eval_tokens") or (), t.get("eval_ms") or (), strict=False) if n and ms]
    # Never the run's own speed: it falls as replies and chats get longer, so a long, failing run always looks slow.
    speed = float(re.search(r", eval rate ([\d.]+)", (folder / "probe.txt").read_text())[1])
    pace = re.search(r", pace ([\d.]+)", (folder / "probe.txt").read_text())
    # The traces leave out a reply that the time limit cut off, so a timed-out run has no token count.
    return {"end": r["end"] if replies else f"{r['end']} without a single timed reply", "pass": r["pass"],
            "category": r["category"], "wall_s": r["wall_s"], "tokens": sum(n for n, _ in replies) if r["end"] == "done" else None,
            "tok_s": speed, "pace": float(pace[1]) if pace else None, "env": meta["env"], "commit": meta.get("harness"), "model": meta.get("model"), "engine": meta.get("engine")}


def why_void(plan, row: dict) -> str:
    if row["end"] not in ("done", "timeout"):
        return f"ended as {row['end']}"
    if row.get("env") is not None:
        for name in {k for env in plan.ARMS.values() for k in env}:
            want, got = plan.ARMS[row["arm"]].get(name), row["env"].get(name)
            # run.py writes "0" for a switch that nobody turned on
            unset = want is None and got == "0" and all(env.get(name) != "0" for env in plan.ARMS.values())
            if got != want and not unset:
                raise Broken(f"{name} was {got!r} in a run of {row['arm']}, not {want!r}: the setting isn't applied")
    return ""


def unfair(rows: list[dict], row: dict) -> dict | None:
    """The other run of the pair (same task and seed, another arm) when their speeds are too far apart."""
    # By the probe's rounds a second. Its tokens a second jump over 15% between a third of the runs on one card.
    def far(a, b):
        return a and b and min(a, b) < max(a, b) * (1 - PAIR)
    return next((r for r in valid(rows) if r["arm"] != row["arm"] and key(r)[1:] == key(row)[1:] and (far(r["pace"], row["pace"]) if r.get("pace") and row.get("pace") else far(r.get("tok_s"), row.get("tok_s")))), None)


def report(out: Path, rows: list[dict], state: str) -> None:
    lines = [f"# {state}", "", f"{len(valid(rows))} runs count, {sum('n' in r for r in rows) - len(valid(rows))} void.", "",
             "| Run | Arm | Task | Seed | End | Pass | Seconds | Tokens | Tokens/s |", "|---|---|---|---|---|---|---|---|---|"]
    lines += [f"| {r['n']} | {r['arm']} | {r['task']} | {r['seed']} | {r['end']} | {r.get('pass', '')} | {r.get('wall_s', '')} | "
              f"{r.get('tokens', '')} | {r.get('tok_s', '')} |" for r in valid(rows)]
    lines += [""] + [f"- void, run {r['n']}, {r['arm']} {r['task']} seed {r['seed']}: {r['void']}" for r in rows if r.get("void")]
    lines += [f"- void, runs {' and '.join(map(str, r['voids']))}: {r['why']}" for r in rows if r.get("voids")]
    (out / "verdict.new").write_text("\n".join(lines) + "\n")
    (out / "verdict.new").replace(out / "verdict.md")


def climb(plan, out: Path, runner, rows: list[dict], end: float, commit: str) -> str:
    path = out / "rows.jsonl"
    if path.exists() and not path.read_bytes().endswith(b"\n"):  # a crash cut the last line off: don't write onto it
        path.write_text(path.read_text() + "\n")
    log = path.open("a")
    checked = not commit  # a replay has no commit, and nothing to check

    def add(*new: dict) -> None:
        rows.extend(new)
        log.write("".join(json.dumps(r) + "\n" for r in new))  # in one go: a run is never there without its void mark
        log.flush()
        report(out, rows, "Running")

    with log:
        while True:
            try:
                if not checked:  # also when it goes on: this can be another machine
                    plan.check()
                    checked = True
                step = plan.step(valid(rows))
                if isinstance(step, str):
                    return step
                arm, task, seed = key(dict(zip(("arm", "task", "seed"), step, strict=True)))
                settings = plan.ARMS[arm]
            except Exception as e:
                raise Broken(f"the plan failed: {type(e).__name__}: {e}") from e
            if (arm, task, seed) in map(key, valid(rows)):
                raise Broken(f"the plan asks again for a run that is done: {arm} {task} seed {seed}")
            if time.time() > end:
                raise Broken("out of time")
            n = 1 + max((r.get("n", 0) for r in rows), default=0)
            folder = out / f"{n:03}-{arm}-{task}-{seed}"
            shutil.rmtree(folder, ignore_errors=True)  # left by a stop in the middle of this run
            folder.mkdir(parents=True)
            env = {k: v for k, v in os.environ.items() if not k.startswith("MENTAT_")} | settings | {"MENTAT_SEED": str(seed)}
            row = {**runner(arm, task, seed, env, folder), "n": n, "arm": arm, "task": task, "seed": seed,
                   "at": time.strftime("%Y-%m-%d %H:%M:%S")}
            if commit and (commit_now() != commit or not commit.startswith(row.get("commit") or "")):
                raise Broken(f"the code changed during run {n}, the test began on {commit[:12]}: give it a worktree of its own")
            if why := why_void(plan, row):
                add({**row, "void": why})
                bad = sum(bool(r.get("void")) for r in rows)
                if bad > max(1, n // 10):
                    raise Broken(f"{bad} of {n} runs failed to run, last: {why}")
                continue
            other = unfair(rows, row)
            if not other:
                add(row)
                continue
            again = any(r.get("pair") == [task, seed] for r in rows)
            add(row, {"voids": [other["n"], n], "pair": [task, seed],
                      "why": f"{other['tok_s']} and {row['tok_s']} tokens/s, {other.get('pace')} and {row.get('pace')} rounds/s, over {PAIR:.0%} apart"})
            if again:
                raise Broken(f"{task} seed {seed}: speeds over {PAIR:.0%} apart, twice")


def one_pair(plan, name: str):
    """The plan's `step` for one card of several: each arm once on this task and seed. The rule itself is read later, with --replay."""
    task, _, seed = name.rpartition("-")
    arms = list(plan.ARMS)
    if hashlib.sha256(name.encode()).digest()[0] % 2:  # the arms take turns at going first, over the cards
        arms.reverse()

    def step(rows):
        done = {str(r["arm"]): r for r in rows}
        left = [arm for arm in arms if arm not in done]
        return (left[0], task, int(seed)) if left else "Pair done: " + ", ".join(
            f"{arm} {'pass' if done[arm].get('pass', done[arm].get('solved')) is True else 'fail'}" for arm in plan.ARMS)
    return step


def from_saved(paths: list[Path]):
    if len(paths) > 1:  # the cards of one test: the same rule, commit (a row has it short) and model on each
        starts = [json.loads(f.read_text()) if (f := path.with_name("start.json")).exists() else {} for path in paths]
        for name in ("plan_sha256", "commit", "model"):
            if len(seen := {str(r[name])[:7 if name == "commit" else None] for r in [*starts, *(r for path in paths for r in read_rows(path))] if r.get(name)}) > 1:
                sys.exit(f"these cards don't belong to one test, their {name} differs: {', '.join(sorted(seen))}")
    saved = [r for path in paths for r in read_rows(path) if "voids" not in r]

    def runner(arm, task, seed, _env, _folder):
        for i, r in enumerate(saved):
            if key(r) == (arm, task, seed):
                return saved.pop(i)
        raise Broken(f"no saved run left for {arm} {task} seed {seed}")
    return runner


def commit_now() -> str:
    """The commit under test, or "" with uncommitted changes (or no git)."""
    git = ["git", "-C", str(HERE)]
    clean = not subprocess.run([*git, "diff", "--quiet", "HEAD"], check=False).returncode
    return subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip() if clean else ""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--replay", type=Path, metavar="ROWS", nargs="+")
    ap.add_argument("--pair", metavar="TASK-SEED")
    ap.add_argument("--lines", action="store_true", help="only check that the plan has its four lines")
    a = ap.parse_args(argv)
    if not a.replay and (why := lacks(a.plan)):
        sys.exit(why)
    if a.lines:
        return 0
    if not a.out:
        ap.error("--out is missing")
    if a.pair and (a.replay or not re.fullmatch(r".+-\d+", a.pair)):
        ap.error("--pair wants TASK-SEED, such as pr204-42, and no --replay")
    a.out.mkdir(parents=True, exist_ok=True)
    try:
        fcntl.flock(lock := (a.out / "lock").open("w"), fcntl.LOCK_EX | fcntl.LOCK_NB)  # noqa: F841 - held until the end
    except OSError:
        sys.exit(f"{a.out} is already running")
    if (done := a.out / "verdict.json").exists():
        print((a.out / "verdict.md").read_text())
        return 0 if json.loads(done.read_text())["decided"] else 1
    begun = a.out / "start.json"
    now = {"plan_sha256": hashlib.sha256(a.plan.read_bytes()).hexdigest(), "commit": "" if a.replay else commit_now(),
           **({"pair": a.pair} if a.pair else {})}
    if not a.replay and not now["commit"]:
        sys.exit("uncommitted changes in this checkout: a test runs on one known commit")
    if not begun.exists():
        (a.out / "plan.py").write_bytes(a.plan.read_bytes())
        begun.write_text(json.dumps({**now, "at": time.time()}))
    first = json.loads(begun.read_text())
    if changed := [k for k in {**first, **now} if k != "at" and first.get(k) != now.get(k)]:
        sys.exit(f"{' and '.join(changed)} changed since the first run: a new rule or commit is a new test, in a new folder")
    plan = SimpleNamespace(**runpy.run_path(str(a.plan)))
    if a.pair:
        plan.step = one_pair(plan, a.pair)
    rows = read_rows(a.out / "rows.jsonl")
    runner = from_saved(a.replay) if a.replay else getattr(plan, "run", None) or (lambda *x: bench_run(plan, *x))
    for sig in (signal.SIGTERM, signal.SIGHUP):  # SIGHUP: its terminal was closed
        signal.signal(sig, lambda *_: sys.exit(143))
    try:
        verdict, ok = climb(plan, a.out, runner, rows, first["at"] + plan.HOURS * 3600, now["commit"]), True
    except Broken as e:
        verdict, ok = f"No verdict: {e}", False
    report(a.out, rows, verdict)
    done.write_text(json.dumps({"verdict": verdict, "decided": ok, "runs": len(valid(rows)), **first}, indent=1))
    print((a.out / "verdict.md").read_text())
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
