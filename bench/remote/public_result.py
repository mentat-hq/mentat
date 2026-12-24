#!/usr/bin/env python3
"""The part of a rented result that may be public: outcome, cost, verdict and one line per run.

    python3 bench/remote/public_result.py RESULT_DIR

The files come from a rented machine whose owner could change them, and both people and agents read this output. So
only known fields are printed, on one line each, short, and without characters that mean something to Markdown or GitHub.
"""
import json
import re
import sys
from pathlib import Path


def load(path: Path) -> dict:
    try:
        got = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def clean(value: object, most: int = 40) -> str:
    text = re.sub(r"[^A-Za-z0-9 .,:;%$()+=_-]", " ", str(value))
    return re.sub(r"[A-Za-z0-9]{24,}", "...", re.sub(r":{2,}", ":", text))[:most].strip()  # no "::command", no key


def rows(folder: Path) -> list[dict]:
    path = folder / "rows.jsonl"
    if path.exists():  # a decision test
        got = []
        for line in path.read_text(errors="replace").splitlines():
            try:
                got.append(json.loads(line))
            except ValueError:
                continue
        voided = {str(n) for r in got if isinstance(r, dict) for n in r.get("voids") or ()}
        return [{**r, "void": r.get("void") or str(r["n"]) in voided} for r in got if isinstance(r, dict) and "n" in r]
    return [r for r in load(folder / "summary.json").get("results") or [] if isinstance(r, dict)]


def public(folder: Path) -> str:
    meta, verdict = load(folder / "vast.json"), load(folder / "verdict.json")
    if "end" not in meta and (last := load(folder / "status.json")):  # the launcher was killed before it could sum up
        meta = {"end": f"cut off during {last.get('phase')}, see vast.ai for the cost", "cost": last.get("cost", "?")}
    lines = [f"Run: {clean(meta.get('end', 'nothing was rented'), 160)}, ${clean(meta.get('cost', 0))}"]
    if "end" not in meta and (log := folder / "launcher.log").exists():  # nothing ran on a rented machine: the launcher's own words
        lines += [f"log: {clean(x, 200)}" for x in log.read_text(errors="replace").splitlines()[-8:]]
    if verdict:
        lines.append(f"Verdict: {clean(verdict.get('verdict'), 400)}")
    elif (folder / "rows.jsonl").exists():
        lines.append("Verdict: none, it was stopped before the rule settled")
    try:
        got = rows(folder)
    except (TypeError, ValueError):
        return "\n".join([*lines, "The rows can't be read."])
    for r in got[:200]:
        what = " ".join(clean(r[k]) for k in ("arm", "task", "id", "seed") if k in r)
        lines.append(f"- {what}: {'pass' if r.get('pass') is True else 'fail'}, {clean(r.get('end'))}, {clean(r.get('wall_s'))} s"
                     + (" (void)" if r.get("void") else ""))
    return "\n".join(lines)


if __name__ == "__main__":
    print(public(Path(sys.argv[1])))
