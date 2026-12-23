"""Offline Turn-1 localisation bench: $0, no model, about 30 s for all PR tasks.

    python3 bench/selfhost/loc_eval.py                 # every reviewed task in pr_tasks.json
    python3 bench/selfhost/loc_eval.py --all           # all 51, reviewed or not
    python3 bench/selfhost/loc_eval.py --heldout       # only the held-out ones (aggregate scores only)
    python3 bench/selfhost/loc_eval.py --only pr410 --show
    python3 bench/selfhost/loc_eval.py --json out.json # per-task detail
    python3 bench/selfhost/loc_eval.py --replay ~/.cache/mentat-bench/results/*/s*/summary.json

For each PR task it checks out the task's base commit in one scratch `git clone --shared`, runs the pre-Turn-1
localisers of the harness under test (this repo's src/, like run.py) on the task prompt, and scores the files
they list against the task's `scope` (the files the real PR changed):

    named    files the prompt names that exist (what the model gets for free)
    locate   localise.locate() without RepoMap (named files, module.symbol refs, symbol definitions)
    repomap  localise.locate() with RepoMap (what MENTAT_REPOMAP=1 prepends to Turn 1)
    bm25     repomap.rank() top 6 alone

Targets are the non-test scope files (all scope files when a PR only touched tests). recall = share of targets
listed, hit@1 = first listed file is a target, full = every target listed, prec = share of listed files that are
targets. Use it to screen localise/RepoMap/prompt ideas before renting a GPU (docs/self-hosting-benchmark.md).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "src"))
from tasks import PR_TASKS  # noqa: E402

from mentat import localise, repomap  # noqa: E402

# Same suffix run.py appends to every bench prompt, so the localisers see what the agent sees.
SUFFIX = ("\n\n(Benchmark run: I'm away, so decide for yourself and finish. Don't bump versions, rebuild the "
          ".vsix, commit or push. Just make the change and check it.)")
MODES = ("named", "locate", "repomap", "bm25")
_LISTED_RX = re.compile(r"^- (\S+) \(\d+ lines\)")
_SYMBOL_HIT_RX = re.compile(r"^\s{4}(\S+?):L\d+:")


def is_test(rel: str) -> bool:
    name = rel.rsplit("/", 1)[-1]
    return rel.startswith("tests/") or name.startswith("test_") or ".test." in name


def targets(task: dict) -> list[str]:
    scope = list(task.get("scope") or [])
    src = [f for f in scope if not is_test(f)]
    return src or scope


def parse_listed(block: str) -> list[str]:
    """Files a locate() block lists, in order, without duplicates."""
    out: list[str] = []
    for ln in block.splitlines():
        m = _LISTED_RX.match(ln) or _SYMBOL_HIT_RX.match(ln)
        if m and m.group(1) not in out:
            out.append(m.group(1))
    return out


def named_files(root: Path, request: str) -> list[str]:
    paths = localise._extract_paths(request)
    bare = localise._extract_bare_files(request, paths)
    if bare:
        paths += [r for r in localise._resolve_bare_files(root, bare) if r not in paths]
    return [p for p in paths if (root / p).is_file()]


def run_mode(mode: str, root: Path, request: str) -> list[str]:
    if mode == "named":
        return named_files(root, request)
    if mode == "locate":
        return parse_listed(localise.locate(root, request, use_repomap=False))
    if mode == "repomap":
        return parse_listed(localise.locate(root, request, use_repomap=True))
    if mode == "bm25":
        return [rel for rel, _ in repomap.rank(root, request, top_k=6)]
    raise ValueError(mode)


def score(listed: list[str], want: list[str]) -> dict:
    hits = [f for f in want if f in listed]
    return {
        "listed": listed,
        "recall": round(len(hits) / len(want), 3) if want else 0.0,
        "hit1": bool(listed) and listed[0] in want,
        "full": bool(want) and len(hits) == len(want),
        "prec": round(sum(1 for f in listed if f in want) / len(listed), 3) if listed else 0.0,
        "mrr": next((round(1 / (i + 1), 3) for i, f in enumerate(listed) if f in want), 0.0),
    }


def evaluate(tasks: list[dict], repo: Path, modes=MODES, work: Path | None = None) -> list[dict]:
    """Score each mode on each task; one scratch clone, checked out per task base."""
    with tempfile.TemporaryDirectory(prefix="mentat-loc-") as tmp:
        clone = (work or Path(tmp)) / "loc"
        subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", str(repo), str(clone)], check=True)
        rows = []
        for t in tasks:
            subprocess.run(["git", "checkout", "-q", "-f", "--detach", t["base"]], cwd=clone, check=True)
            subprocess.run(["git", "clean", "-qfd"], cwd=clone, check=True)
            request = t["prompt"] + SUFFIX
            want = targets(t)
            row = {"id": t["id"], "heldout": bool(t.get("heldout")), "targets": want, "modes": {}}
            for mode in modes:
                row["modes"][mode] = score(run_mode(mode, clone, request), want)
            rows.append(row)
        return rows


def aggregate(rows: list[dict], mode: str) -> dict:
    ms = [r["modes"][mode] for r in rows]
    n = len(ms) or 1
    return {
        "n": len(ms),
        "recall": round(100 * sum(m["recall"] for m in ms) / n, 1),
        "hit1": round(100 * sum(m["hit1"] for m in ms) / n, 1),
        "full": round(100 * sum(m["full"] for m in ms) / n, 1),
        "prec": round(100 * sum(m["prec"] for m in ms) / n, 1),
        "listed": round(sum(len(m["listed"]) for m in ms) / n, 1),
        "mrr": round(sum(m.get("mrr", 0.0) for m in ms) / n, 3),
    }


def table(rows: list[dict], modes=MODES) -> str:
    lines = [f"{'split':<8} {'mode':<8} {'n':>3} {'recall':>7} {'hit@1':>6} {'full':>6} {'prec':>6} {'listed':>6} {'mrr':>5}"]
    splits = [("all", rows), ("dev", [r for r in rows if not r["heldout"]]), ("heldout", [r for r in rows if r["heldout"]])]
    for name, sub in splits:
        if not sub:
            continue
        for mode in modes:
            a = aggregate(sub, mode)
            lines.append(f"{name:<8} {mode:<8} {a['n']:>3} {a['recall']:>6.1f}% {a['hit1']:>5.1f}% "
                         f"{a['full']:>5.1f}% {a['prec']:>5.1f}% {a['listed']:>6.1f} {a['mrr']:>5.2f}")
    return "\n".join(lines)


def replay(summaries: list[Path], tasks: list[dict]) -> list[dict]:
    """Prefix replay of recorded bench runs: did the agent edit the right files? (no model, no clone)

    located = every target edited (so a failure is the fix, not localisation), partial = some,
    missed = none, extra = non-test files edited outside the PR's scope.
    """
    by_id = {t["id"]: t for t in tasks}
    rows = []
    for path in summaries:
        for r in json.loads(path.read_text()).get("results", []):
            t = by_id.get(r.get("id"))
            if not t:
                continue
            want = targets(t)
            changed = [f for f in r.get("changed") or [] if not is_test(f) or f in want]
            hit = [f for f in want if f in changed]
            loc = "located" if hit and len(hit) == len(want) else "partial" if hit else "missed"
            rows.append({"id": t["id"], "run": path.parent.name, "category": r.get("category", ""),
                         "loc": loc, "extra": [f for f in changed if f not in want]})
    return rows


def replay_table(rows: list[dict]) -> str:
    lines = [f"{'task':<8} {'runs':>4} {'pass':>4} {'located':>7} {'partial':>7} {'missed':>6} {'extra':>5}"]
    for tid in sorted({r["id"] for r in rows}):
        rs = [r for r in rows if r["id"] == tid]
        c = {k: sum(r["loc"] == k for r in rs) for k in ("located", "partial", "missed")}
        lines.append(f"{tid:<8} {len(rs):>4} {sum(r['category'] == 'pass' for r in rs):>4} {c['located']:>7} "
                     f"{c['partial']:>7} {c['missed']:>6} {sum(bool(r['extra']) for r in rs):>5}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", default=str(REPO), help="git repo with the task base commits (default: this repo)")
    ap.add_argument("--only", default="", help="comma-separated task ids")
    ap.add_argument("--all", action="store_true",
                    help="also score unreviewed tasks (their scope is the real PR's; only the prompt is unchecked)")
    split = ap.add_mutually_exclusive_group()
    split.add_argument("--heldout", action="store_true", help="only held-out tasks")
    split.add_argument("--dev", action="store_true", help="only non-held-out tasks")
    ap.add_argument("--modes", default=",".join(MODES), help=f"comma-separated subset of {', '.join(MODES)}")
    ap.add_argument("--show", action="store_true", help="per-task listed files (dev tasks only unless --only)")
    ap.add_argument("--json", type=Path, default=None, help="write per-task rows here")
    ap.add_argument("--replay", type=Path, nargs="+", default=None, metavar="SUMMARY_JSON",
                    help="score recorded runs' edited files against scope instead of running localisers")
    a = ap.parse_args(argv)

    tasks = json.loads((HERE / "pr_tasks.json").read_text()) if a.all else list(PR_TASKS)
    if a.only:
        want = {x.strip() for x in a.only.split(",") if x.strip()}
        tasks = [t for t in tasks if t["id"] in want]
    elif a.heldout:
        tasks = [t for t in tasks if t.get("heldout")]
    elif a.dev:
        tasks = [t for t in tasks if not t.get("heldout")]
    modes = tuple(m for m in a.modes.split(",") if m)
    bad = [m for m in modes if m not in MODES]
    if bad or not tasks:
        ap.error(f"unknown mode(s) {bad}" if bad else "no tasks selected")

    if a.replay:
        rows = replay(a.replay, json.loads((HERE / "pr_tasks.json").read_text()))
        print(replay_table(rows))
        if a.json:
            a.json.write_text(json.dumps(rows, indent=1))
        return 0
    t0 = time.monotonic()
    rows = evaluate(tasks, Path(a.repo), modes)
    print(table(rows, modes))
    print(f"\n{len(rows)} task(s), {len(modes)} mode(s) in {time.monotonic() - t0:.1f}s")
    if a.show:
        for r in rows:
            if r["heldout"] and not a.only:
                continue   # held-out tasks: aggregate scores only (no per-task autopsy)
            print(f"\n{r['id']} targets: {', '.join(r['targets'])}")
            for mode in modes:
                m = r["modes"][mode]
                print(f"  {mode:<8} recall {m['recall']:.2f}  {', '.join(m['listed'][:8]) or '-'}")
    if a.json:
        a.json.write_text(json.dumps(rows, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
