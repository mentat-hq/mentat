"""Reviewer eval (#123): how well each candidate reviewer model judges known-good and known-bad diffs.

    python3 bench/selfhost/review_eval.py --build DIR             # make the cases (no model needed)
    python3 bench/selfhost/review_eval.py --run DIR qwen3:4b ...  # review every case with each model
    python3 bench/selfhost/review_eval.py --run DIR --repeat 3 qwen3:4b ...  # ... three times each
    python3 bench/selfhost/review_eval.py --fixup DIR qwen3:4b ...  # stage two: the worker acts on the notes
On a rented box (odin's GPU stays free): bench/remote/vast.py run ... --review-eval qwen3:4b,qwen3:1.7b

Cases come from the benchmark tasks: the reference fix is a good diff; mutations of it (two characters swapped,
the last character dropped) are bad diffs, kept only when the task's own check fails on them. Every model gets
the same prompt mentat uses (src/mentat/reviewer.py), with gemma4:12b loaded at 32k beside it, as in a real run.
Reported per model: bad diffs caught, good diffs wrongly flagged, seconds per review, and whether gemma stayed
loaded (no swap). Results: DIR/<model>.json and a table on stdout.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "src"))
from run import check, prepare, replace, run_mentat  # noqa: E402
from tasks import TASKS  # noqa: E402

from mentat import reviewer  # noqa: E402

os.environ.setdefault("MENTAT_ENGINE", "ollama")  # loads its models in Ollama itself
API = "http://127.0.0.1:11434"
WORKER = os.environ.get("REVIEW_EVAL_WORKER") or "gemma4:12b"


def _mutations(old: str, new: str) -> list[tuple[str, str]]:
    """(name, mutated new) for the changed region of one reference edit."""
    i = 0
    while i < min(len(old), len(new)) and old[i] == new[i]:
        i += 1
    j = 0
    while j < min(len(old), len(new)) - i and old[-1 - j] == new[-1 - j]:
        j += 1
    region = (i, len(new) - j)
    out = []
    a, b = region
    if b - a >= 2:
        k = a + (b - a) // 2
        k = min(k, len(new) - 2)
        if new[k] != new[k + 1]:
            out.append(("swap", new[:k] + new[k + 1] + new[k] + new[k + 2:]))
    s = new.rstrip()
    if s:
        out.append(("drop-last", s[:-1] + new[len(s):]))
    return out


def _case(task: dict, clone: Path, rev: str, edits, label: str, kind: str) -> dict | None:
    subprocess.run(["git", "checkout", "-q", "."], cwd=clone)
    subprocess.run(["git", "clean", "-qfd"], cwd=clone)
    before = {p: (clone / p).read_text() for p in task["scope"] if (clone / p).exists()}
    try:
        replace(clone, edits)
    except RuntimeError:
        return None
    ok, _reg, _ = check({**task, "check": task["check"]}, clone, rev) if kind != "skip" else (True, True, "")
    if label == "bad" and ok:
        return None  # the mutation didn't break the task: not a known-bad diff
    if label == "good" and not ok:
        if os.environ.get("REVIEW_EVAL_KEEP_GOOD"):  # reference fix whose check can't run here (env)
            return {"unverified": True, **_case_body(task, clone, before, edits, label, kind)}
        return None
    return _case_body(task, clone, before, edits, label, kind)


def _case_body(task, clone, before, edits, label, kind):
    undo = [(clone / p, t) for p, t in before.items()]
    return {"id": f"{task['id']}:{kind}", "task": task["id"], "label": label, "request": task["prompt"],
            "edits": [list(e) for e in edits],
            "diff": reviewer.diff_from_undo(clone, undo), "code": reviewer.touched_code(clone, undo)}


def build(out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    cases = []
    with tempfile.TemporaryDirectory(prefix="mentat-reveval-") as tmp:
        for t in TASKS:
            if "reference" not in t:
                continue
            clone, rev = prepare(t, REPO, Path(tmp))
            c = _case(t, clone, rev, t["reference"], "good", "reference")
            if c:
                cases.append(c)
            path, old, new = t["reference"][0]
            for name, mut in _mutations(old, new):
                c = _case(t, clone, rev, [(path, old, mut)] + list(t["reference"][1:]), "bad", name)
                if c:
                    cases.append(c)
            print(t["id"], sum(1 for c in cases if c["task"] == t["id"]), "case(s)", flush=True)
    (out / "cases.json").write_text(json.dumps(cases, indent=1))
    print(f"{len(cases)} cases: {sum(c['label'] == 'good' for c in cases)} good, "
          f"{sum(c['label'] == 'bad' for c in cases)} bad -> {out / 'cases.json'}")
    return 0


def _post(path: str, body: dict, timeout: int = 900) -> dict:
    req = urllib.request.Request(API + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as f:
        return json.loads(f.read())


def _loaded() -> list[str]:
    with urllib.request.urlopen(API + "/api/ps") as f:
        return [m["name"] for m in json.loads(f.read())["models"]]


def run(out: Path, models: list[str], repeat: int = 1) -> int:
    cases = json.loads((out / "cases.json").read_text())
    rows = []
    for m, rep in [(m, r) for m in models for r in range(1, repeat + 1)]:
        _post("/api/generate", {"model": WORKER, "prompt": "OK", "stream": False, "keep_alive": "30m",
                                "think": False, "options": {"num_ctx": int(os.environ.get("REVIEW_EVAL_CTX") or 32768), "num_predict": 1}})
        res, swaps = [], 0
        for c in cases:
            t = time.time()
            try:
                text = reviewer.ask(API, m, c["request"], "", c["diff"], code=c["code"])
                err = ""
            except Exception as e:  # noqa: BLE001
                text, err = "", str(e)
            s = round(time.time() - t, 1)
            passed, problems = reviewer.parse(text)
            if WORKER not in _loaded():
                swaps += 1
            res.append({"id": c["id"], "label": c["label"], "passed": passed, "problems": problems, "s": s,
                        "raw": text[:600], "err": err})
        (out / f"{m.replace(':', '_').replace('/', '_')}{f'.r{rep}' if repeat > 1 else ''}.json").write_text(
            json.dumps(res, indent=1))
        bad = [r for r in res if r["label"] == "bad"]
        good = [r for r in res if r["label"] == "good"]
        times = sorted(r["s"] for r in res[1:]) or [0]
        rows.append((m, sum(not r["passed"] for r in bad), len(bad), sum(not r["passed"] for r in good), len(good),
                     res[0]["s"], times[len(times) // 2], swaps, sum(bool(r["err"]) for r in res)))
        print(f"{m}: caught {rows[-1][1]}/{len(bad)} bad, flagged {rows[-1][3]}/{len(good)} good", flush=True)
    print("\n| reviewer | bad caught | good flagged | first (load) s | median s | gemma evicted | errors |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for m, cb, nb, fg, ng, first, med, sw, er in rows:
        print(f"| {m} | {cb}/{nb} | {fg}/{ng} | {first} | {med} | {sw} | {er} |")
    if repeat > 1:  # the same cases again: how far one model's numbers move between runs
        print("\n| reviewer | bad caught (each run) | good flagged (each run) |\n| --- | --- | --- |")
        for m in models:
            mine = [r for r in rows if r[0] == m]
            print(f"| {m} | {', '.join(str(r[1]) for r in mine)} of {mine[0][2]} | "
                  f"{', '.join(str(r[3]) for r in mine)} of {mine[0][4]} |")
    (out / "summary.md").write_text("\n".join(
        f"{m}: caught {cb}/{nb} bad, flagged {fg}/{ng} good, median {med} s, errors {er}"
        for m, cb, nb, fg, ng, _f, med, _sw, er in rows) + "\n")
    return 0


def fixup(out: Path, models: list[str], limit: int = 600) -> int:
    """Stage two: what the worker does with each reviewer's notes. The reviewer only advises: mentat hands its
    points to the worker (reviewer.note) for one fix-up run. So for every case a reviewer flagged in --run, apply
    that diff, give the worker the real note, then run the task's own check. A false alarm on a good diff is
    harmless if the check still passes; a caught bad diff only counts if the worker repairs it."""
    by_id = {c["id"]: c for c in json.loads((out / "cases.json").read_text())}
    tasks = {t["id"]: t for t in TASKS}
    rows = []
    for m in models:
        stem = m.replace(":", "_").replace("/", "_")
        src = next((f for f in (out / f"{stem}.json", out / f"{stem}.r1.json") if f.exists()), None)
        if src is None:
            print(f"{m}: no --run results in {out}", flush=True)
            continue
        flagged = [r for r in json.loads(src.read_text())
                   if not r["passed"] and r["problems"] and "edits" in by_id[r["id"]]
                   and not by_id[r["id"]].get("unverified")]
        res = []
        for r in flagged:
            c, t = by_id[r["id"]], tasks[by_id[r["id"]]["task"]]
            with tempfile.TemporaryDirectory(prefix="mentat-revfix-") as tmp:
                clone, rev = prepare(t, REPO, Path(tmp))
                replace(clone, [tuple(e) for e in c["edits"]])
                brief = f"Original request:\n{c['request']}\n\n{reviewer.note(m, r['problems'])}"
                run_m = run_mentat({**t, "prompt": brief}, clone, WORKER, limit, Path(tmp) / "events.jsonl",
                                   orchestrator=False, steer=False, reviewer="off")
                ok, _reg, _ = check(t, clone, rev)
            res.append({"id": r["id"], "label": c["label"], "problems": r["problems"], "ok_after": ok,
                        "s": run_m["wall_s"], "end": run_m["end"], "tools": run_m["tool_calls"],
                        "final": run_m["final"][:600]})
            print(f"{m} {r['id']} ({c['label']}): check {'passes' if ok else 'FAILS'} after the fix-up, "
                  f"{run_m['wall_s']} s", flush=True)
            (out / f"{stem}.fixup.json").write_text(json.dumps(res, indent=1))
        good = [x for x in res if x["label"] == "good"]
        bad = [x for x in res if x["label"] == "bad"]
        rows.append((m, sum(not x["ok_after"] for x in good), len(good), sum(x["ok_after"] for x in bad), len(bad),
                     round(sum(x["s"] for x in res) / 60, 1)))
    lines = ["| reviewer | good diffs broken by the fix-up | bad diffs repaired | net tasks | minutes added |",
             "| --- | --- | --- | --- | --- |"]
    lines += [f"| {m} | {hb}/{ng} flagged | {rp}/{nb} caught | {rp - hb:+d} | {mins} |" for m, hb, ng, rp, nb, mins in rows]
    (out / "fixup.md").write_text("\n".join(lines) + "\n")
    print("\n" + "\n".join(lines))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", metavar="DIR")
    ap.add_argument("--run", metavar="DIR")
    ap.add_argument("--fixup", metavar="DIR", help="stage two, after --run: the worker's fix-up run on each "
                    "reviewer's notes, then the task's check")
    ap.add_argument("--repeat", type=int, default=1, help="review every case this many times per model")
    ap.add_argument("models", nargs="*")
    a = ap.parse_args()
    if a.build:
        return build(Path(a.build))
    if a.fixup:
        return fixup(Path(a.fixup), a.models)
    if a.run:
        return run(Path(a.run), a.models, a.repeat)
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
