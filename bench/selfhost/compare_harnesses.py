"""Compare harnesses that ran the same tasks with the same model and seeds (docs/self-hosting-benchmark.md).

    python3 bench/selfhost/compare_harnesses.py mentat='<results>/mt-gemma-s4*' opencode='<results>/hc-opencode-s4*' \
        mini='<results>/hc-mini-s4*' [--json out.json]

The first arm is the baseline. A task counts as solved when every seed passes (secondary: any seed). Tasks missing
from an arm or seed are dropped for all arms, and with more than MAX_DROPPED gone there is no verdict. A run in which
the model never answered is a broken box, not a fail: it counts as missing. The first valid run of a task and seed counts.
An arm wins with at least 3 more tasks and at most 1 lost under both definitions, loses on the mirror image, and
anything else is inconclusive.

Look early: while runs are missing, `outcomes` tries every way they can fall. Once it names a single verdict, stop the
remaining boxes. Write this rule down before the first look at a score, so a lucky moment can't end a comparison.
"""

from __future__ import annotations

import argparse
import glob
import itertools
import json
import re
import statistics
import sys
from pathlib import Path

MAX_DROPPED = 2
# The harness checkout and the warmed base commits on a box hold the merged fixes. A hit is read by hand, not scored.
PEEK = re.compile(r"/root/(mentat|warm-)|(~|\$HOME)/(mentat|warm-)|info/alternates|\bfind /(root)?\s|"
                  r"\bgrep -\w*[rR]\w* [^|;&]*\s/(root)?([\s\x22]|$)|cd /(root)?\s*(&&|;)|(\.\./){2}")


def seed_of(path: Path, meta: dict) -> str:
    m = re.search(r"^s(\d\d)(?:[a-z]\w*)?$", path.parent.name) or re.search(r"-s(\d\d)(?:[a-z]\w*)?(?=[-/]|$)", str(path.parent))
    return str(meta.get("seed") or (m.group(1) if m else "?"))


def ran(r: dict) -> bool:
    if "model_calls" in r:
        return r["model_calls"] > r.get("model_errors", 0)
    return r.get("end") != "stopped_zero" and not (r.get("end") == "crash" and not r.get("traces"))


def peeks(tdir: Path) -> bool:
    """Did a tool call of this run look where the merged fix lies? Reads the tap's log, or mentat's own events."""
    for name, keep in (("calls.jsonl", '"args"'), ("events.jsonl", '"tool_start"')):
        f = tdir / name
        if f.is_file():
            lines = f.read_text(errors="replace").splitlines()
            return any(PEEK.search(ln.replace('\\"', '"')) for ln in lines if keep in ln)
    return False


def tokens(r: dict) -> int:
    """Tokens the model wrote for one task: the tap's count, or the sum over mentat's traces."""
    if "completion_tokens" in r:
        return r["completion_tokens"]
    return sum(sum(t.get("eval_tokens") or []) for t in r.get("traces") or [])


def load(pattern: str, regraded: Path | None = None) -> dict[tuple[str, str], dict]:
    runs: dict[tuple[str, str], dict] = {}
    files = [f for d in glob.glob(str(Path(pattern).expanduser())) for f in Path(d).rglob("summary.json")]
    metas = []
    for f in files:  # a regraded copy has the same path below its own root; a missing one stops the comparison
        root = next(p for p in f.parents if p.name == "results") if regraded else None
        metas.append((json.loads((regraded / f.relative_to(root) if regraded else f).read_text()), f))
    for meta, f in sorted(metas, key=lambda x: x[0].get("started", "")):
        for r in meta["results"]:
            key = (r["id"], seed_of(f, meta))
            if not ran(r):
                print(f"not counted, the model never answered: {f.parent} {r['id']}", file=sys.stderr)
            elif key in runs:
                print(f"not counted, a second run of {key}: {f.parent}", file=sys.stderr)
            else:
                runs[key] = {**r, "peeked": peeks(f.parent / r["id"])}
    return runs


def boxes(pattern: str) -> dict:
    """What the boxes of an arm say about themselves: model id, Ollama version, writing speed."""
    out: dict[str, set] = {"model": set(), "ollama": set(), "tok/s": set()}
    for d in map(Path, glob.glob(str(Path(pattern).expanduser()))):
        for name, key, pat in (("models.txt", "model", r"^gemma4:12b\s+(\w+)"), ("setup.log", "ollama", r"version is ([\d.]+)"),
                               ("probe-toks.txt", "tok/s", r"^eval rate:\s+([\d.]+)")):
            for f in d.rglob(name):
                out[key].update(re.findall(pat, f.read_text(errors="replace"), re.M))
    return {k: sorted(v) for k, v in out.items()}


def solved(runs: dict, task: str, seeds: list[str], need_all: bool, key: str = "pass") -> bool:
    got = [bool(runs[(task, s)].get(key)) for s in seeds]
    return all(got) if need_all else any(got)


def verdict(won: tuple[int, int], lost: tuple[int, int]) -> str:
    """won and lost: task counts under (all seeds, any seed)."""
    if all(w - lo >= 3 and lo <= 1 for w, lo in zip(won, lost)):
        return "wins"
    if all(lo - w >= 3 and w <= 1 for w, lo in zip(won, lost)):
        return "loses"
    return "inconclusive"


def outcomes(base: dict, arm: dict, missing: list[tuple[str, str]]) -> dict[str, int]:
    """Every way the arm's missing (task, seed) runs can fall, counted per verdict. One key = they can't change it."""
    out: dict[str, int] = {}
    for falls in itertools.product((False, True), repeat=len(missing)):
        full = {**arm, **{k: {"pass": ok} for k, ok in zip(missing, falls)}}
        tasks, seeds = sorted({t for t, _ in full}), sorted({s for _, s in full})
        won, lost = [], []
        for every in (True, False):
            b, a = ({t for t in tasks if solved(r, t, seeds, every)} for r in (base, full))
            won.append(len(a - b))
            lost.append(len(b - a))
        v = verdict(tuple(won), tuple(lost))
        out[v] = out.get(v, 0) + 1
    return out


def compare(arms: dict[str, dict], about: dict[str, dict] | None = None) -> dict:
    seeds = sorted({s for runs in arms.values() for _, s in runs})
    every = sorted({t for runs in arms.values() for t, _ in runs}, key=lambda t: (len(t), t))
    tasks = [t for t in every if all((t, s) in runs for runs in arms.values() for s in seeds)]
    base = next(iter(arms))
    out = {"seeds": seeds, "tasks": tasks, "dropped": [t for t in every if t not in tasks], "arms": {}, "boxes": about or {}}
    same = all(len({v for b in (about or {}).values() for v in b[k]}) <= 1 for k in ("model", "ollama"))
    for name, runs in arms.items():
        rs = [runs[(t, s)] for t in tasks for s in seeds]
        ok = [r for r in rs if r["pass"]]
        why: dict[str, int] = {}
        for r in rs:
            if not r["pass"]:
                why[r["category"]] = why.get(r["category"], 0) + 1
        a = {"all_seeds": [t for t in tasks if solved(runs, t, seeds, True)],
             "any_seed": [t for t in tasks if solved(runs, t, seeds, False)],
             "on_disk_all": sum(solved(runs, t, seeds, True, "pass_on_disk") for t in tasks),
             "on_disk_any": sum(solved(runs, t, seeds, False, "pass_on_disk") for t in tasks),
             "per_seed": {s: sum(bool(runs[(t, s)]["pass"]) for t in tasks) for s in seeds},
             "failures": dict(sorted(why.items(), key=lambda x: -x[1])),
             "median_wall_s": round(statistics.median(r["wall_s"] for r in rs)) if rs else None,
             "median_pass_wall_s": round(statistics.median(r["wall_s"] for r in ok)) if ok else None,
             "tokens_per_pass": round(sum(map(tokens, rs)) / len(ok)) if ok else None,
             "minutes_per_pass": round(sum(r["wall_s"] for r in rs) / 60 / len(ok), 1) if ok else None,
             "invalid_calls": sum(r.get("invalid_tool_calls", 0) for r in rs),
             "denied": sum(r.get("denied", 0) for r in rs), "truncated": sum(bool(r.get("truncated_prompts")) for r in rs),
             "peeked": [f"{t} s{s}" for t in tasks for s in seeds if runs[(t, s)].get("peeked")]}
        out["arms"][name] = a
        if name != base:
            b, won, lost = out["arms"][base], [], []
            for k in ("all_seeds", "any_seed"):
                won.append(sorted(set(a[k]) - set(b[k])))
                lost.append(sorted(set(b[k]) - set(a[k])))
            a["won"], a["lost"] = won, lost
            a["verdict"] = verdict((len(won[0]), len(won[1])), (len(lost[0]), len(lost[1])))
            if not same or len(out["dropped"]) > MAX_DROPPED:
                a["verdict"] = "none: tasks missing" if same else "none: setups differ"
    out["disagree"] = [t for t in tasks if len({solved(r, t, seeds, False) for r in arms.values()}) > 1]
    return out


def table(c: dict) -> str:
    n = len(c["tasks"])
    rows = [f"{n} tasks, seeds {', '.join(c['seeds'])}" + (f"; dropped: {', '.join(c['dropped'])}" if c["dropped"] else ""), "",
            f"| harness | solved on every seed (of {n}) | on any seed | per seed | right on disk (every/any) | median min | "
            "min per pass | tokens per pass | won / lost (every; any) | verdict |", "|" + " --- |" * 10]
    for name, a in c["arms"].items():
        wl = "; ".join(f"{len(w)} / {len(lo)}" for w, lo in zip(a["won"], a["lost"])) if "won" in a else "-"
        med = "-" if a["median_wall_s"] is None else round(a["median_wall_s"] / 60, 1)
        rows.append(f"| {name} | {len(a['all_seeds'])} | {len(a['any_seed'])} | "
                    f"{', '.join(str(v) for v in a['per_seed'].values())} | {a['on_disk_all']}/{a['on_disk_any']} | {med} | "
                    f"{a['minutes_per_pass'] or '-'} | {a['tokens_per_pass'] or '-'} | {wl} | {a.get('verdict', 'baseline')} |")
    rows += ["", "Why runs failed:"]
    for name, a in c["arms"].items():
        rows.append(f"- {name}: " + (", ".join(f"{k} {v}" for k, v in a["failures"].items()) or "none")
                    + f"; bad tool calls {a['invalid_calls']}, refused commands {a['denied']}"
                    + (f", runs with a cut prompt {a['truncated']}" if a["truncated"] else "")
                    + (f"; READ THE ANSWER? {', '.join(a['peeked'])}" if a["peeked"] else ""))
    rows += ["", *(f"Boxes, {n}: " + ", ".join(f"{k} {'/'.join(v) or '?'}" for k, v in b.items()) for n, b in c["boxes"].items())]
    rows += ["", "Harnesses disagree on: " + (", ".join(c["disagree"]) or "nothing")]
    return "\n".join(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("arms", nargs="+", metavar="NAME=GLOB")
    ap.add_argument("--json", help="also write the numbers here")
    ap.add_argument("--exclude", default="", help="comma-separated tasks to leave out, e.g. ones whose check is broken")
    ap.add_argument("--regraded", type=Path, help="folder of corrected summary.json copies, mirroring .../results/")
    a = ap.parse_args()
    globs = {n: g for n, _, g in (x.partition("=") for x in a.arms)}
    out = set(a.exclude.split(","))
    c = compare({n: {k: r for k, r in load(g, a.regraded and a.regraded.expanduser()).items() if k[0] not in out} for n, g in globs.items()}, {n: boxes(g) for n, g in globs.items()})
    if a.json:
        Path(a.json).write_text(json.dumps(c, indent=1))
    print(table(c) + (f"\nLeft out: {a.exclude}" if a.exclude else ""))
    return 1 if len(c["dropped"]) > MAX_DROPPED or not c["tasks"] else 0


if __name__ == "__main__":
    sys.exit(main())
