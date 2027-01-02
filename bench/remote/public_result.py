#!/usr/bin/env python3
"""The part of a rented result that may be public: outcome, cost, verdict, one line per run, and the steps of an install test.

    python3 bench/remote/public_result.py RESULT_DIR
    python3 bench/remote/public_result.py RESULT_DIR --live   # each card's and each finished run's line, as soon as it is there, until the process that started this ends
    python3 bench/remote/public_result.py --cost CONCLUSION < JOB_LOG   # the dollars a finished run cost, or nothing when that isn't certain

The files come from a rented machine whose owner could change them, and both people and agents read this output. So
only known fields are printed, on one line each, short, and without characters that mean something to Markdown or GitHub.
"""
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "selfhost"))
from full_score import share


def read(path: Path) -> str:
    if not path.is_file():  # nor a pipe, which would never end
        return ""
    with path.open(errors="replace") as f:
        return f.read(4_000_000)  # a real one is far smaller, and this runs beside a rented card


def load(path: Path) -> dict:
    try:
        got = json.loads(read(path))
    except (OSError, ValueError, RecursionError):
        return {}
    return got if isinstance(got, dict) else {}


def clean(value: object, most: int = 40) -> str:
    text = re.sub(r"\d{1,3}([.-]\d{1,3}){3}|(?i:[0-9a-f]{0,4}:){3,}[0-9a-f:]*", "...", str(value))  # someone's machine: no address
    text = re.sub(r"[^A-Za-z0-9 .,:;%$()+=_-]", " ", text)
    return re.sub(r"[A-Za-z0-9]{24,}", "...", re.sub(r":{2,}", ":", text))[:most].strip()  # no "::command", no key


def rows(folder: Path) -> list[dict]:
    path = folder / "rows.jsonl"
    if path.exists():  # a decision test
        got = []
        for line in read(path).splitlines():
            try:
                got.append(json.loads(line))
            except (ValueError, RecursionError):
                continue
        voided = {str(n) for r in got if isinstance(r, dict) for n in r.get("voids") or ()}
        return [{**r, "void": r.get("void") or str(r["n"]) in voided} for r in got if isinstance(r, dict) and "n" in r]
    return [r for r in load(folder / "summary.json").get("results") or [] if isinstance(r, dict)]


def told(r: dict) -> str:
    what = " ".join(clean(r[k]) for k in ("arm", "task", "id", "seed") if k in r)
    speed = r.get("speed", r.get("tok_s"))
    return (f"- {what}: {'pass' if r.get('pass') is True else 'fail'}, {clean(r.get('end'))}, {clean(r.get('wall_s'))} s"
            + (f", {clean(speed, 6)} tokens/s" if type(speed) in (int, float) else "") + (" (void)" if r.get("void") else ""))


def cards(folder: Path) -> list[str]:
    """What the rented cards are doing: how the last one that ended did, and where the present one is."""
    last, now = load(folder / "vast.json"), load(folder / "status.json")
    lines = [f"- card {clean(last.get('instance'))}: {clean(last['end'], 160)}, ${clean(last.get('cost', 0))}"] if "end" in last else []
    phase = {"boot": "starting", "setup": "setting up", "bench": "running"}.get(str(now.get("phase")))
    return lines + ([f"- card {clean(now.get('instance'))}: {phase}"] if phase else [])


def follow(folder: Path) -> None:
    said, starter, alive = set(), os.getppid(), True
    while alive:
        alive = os.getppid() == starter  # once it has ended: one last look
        try:
            new = [x for x in [*cards(folder), *map(told, rows(folder)[:200])] if x not in said]
        except (OSError, TypeError, ValueError):
            new = []  # the last step says so
        for line in new[:400 - len(said)]:  # a run that turns void gets a second line, a machine that makes lines up gets no more
            print(line, flush=True)
            said.add(line)
        if alive:
            time.sleep(5)


def sealed(folder: Path, got: list[dict], decided: bool) -> list[str]:
    """A card of the code score: how many its finished tasks solved, where no verdict says it, and which slots a new card has to run."""
    mine, seed = share(re.sub(r"-vast-\w+$", "", folder.name))
    done = {str(r["task"]): r["solved"] for r in got if type(r.get("solved")) is bool and not r.get("void") and str(r.get("task")) in mine}
    if not decided and len(mine) - len(done) == 1:
        done.popitem()  # the last one runs again too: a single missing task's own count would be its result
    if len(done) < 2:
        done = {}  # so would this one's
    left = [slot for slot in mine if slot not in done]
    return ([f"Count: {sum(done.values())} of {len(done)} finished"] if done and not decided else []) + (
        [f"Missing: {' '.join(left)}" + (f", on a new card: run=code-{'-'.join(left)}-{seed}" if len(left) > 1 else "")] if left else [])


NO_ANSWER = "no answer to the rent request"


def cost(log: str, conclusion: str) -> float | None:
    """What a finished run cost, from its public log (evals.yml adds these up). None: not certain, so its cap has to count."""
    said = re.findall(r"^\S+Z Run: (.*?)\r?$", log, re.M)
    if len(said) != 1 or said[0].startswith("cut off") or conclusion == "cancelled":
        return None
    if said[0] == "nothing was rented, $0":  # also what a launcher that was killed leaves behind: its own words decide
        rented = re.search(r"^\S+Z - card ", log, re.M)  # what showed while it ran
        return 0.0 if not rented and re.search(r"^\S+Z log: .*(could not rent any offer|no matching offer|refusing)", log, re.M) else None
    got = re.fullmatch(r".*, \$(\d+(?:\.\d+)?)(?:, and \$(\d+(?:\.\d+)?) for machines that were no use)?", said[0])
    return round(float(got[1]) + float(got[2] or 0), 4) if got and float(got[1]) else None


def public(folder: Path) -> str:
    meta, verdict = load(folder / "vast.json"), load(folder / "verdict.json")
    if (last := load(folder / "status.json")) and last.get("phase") != "ended":  # the launcher was killed before it could sum up
        before = {"first_try_cost": round(meta["cost"] + meta.get("first_try_cost", 0), 4)} if "cost" in meta else {}  # an earlier card's
        meta = {"end": f"cut off during {last.get('phase')}, see vast.ai for the cost", "cost": last.get("cost", "?"), **before}
    lines = [f"Run: {clean(meta.get('end', 'nothing was rented'), 160)}, ${clean(meta.get('cost', 0))}"
             + (f", and ${clean(meta['first_try_cost'])} for machines that were no use" if "first_try_cost" in meta else "")]
    words = read(folder / "launcher.log")  # vast.py's own
    if NO_ANSWER in words or meta.get("destroyed") is False or ("end" not in meta and "rented instance" in words):
        lines[0] += ", and a machine whose cost nobody knows"
    if "end" not in meta and (log := folder / "launcher.log").exists():  # nothing ran on a rented machine: the launcher's own words
        lines += [f"log: {clean(x, 200)}" for x in log.read_text(errors="replace").splitlines()[-8:]]
    if (steps := folder / "summary.md").exists() and not any((folder / x).exists() for x in ("summary.json", "rows.jsonl")):  # an install test: its steps, and why one failed
        lines += [clean(x, 200) if x.startswith("- ") else f"log: {clean(x, 200)}" for x in
                  steps.read_text(errors="replace").splitlines()[:40] if x.startswith(("- pass:", "- FAIL:", "    "))]
    if verdict:
        lines.append(f"Verdict: {clean(verdict.get('verdict'), 400)}")
    elif (folder / "rows.jsonl").exists():
        lines.append("Verdict: none, it was stopped before the rule settled")
    try:
        got = rows(folder)
    except (TypeError, ValueError):
        return "\n".join([*lines, "The rows can't be read."])
    lines += sealed(folder, got, verdict.get("decided") is True)
    lines += map(told, got[:200])
    return "\n".join(lines)


if __name__ == "__main__":
    if sys.argv[2:3] == ["--live"]:
        follow(Path(sys.argv[1]))
    elif sys.argv[1] == "--cost":
        got = cost(sys.stdin.read(), sys.argv[2])
        print("" if got is None else got)
    else:
        print(public(Path(sys.argv[1])))
