#!/usr/bin/env python3
"""Read-only digest of bench timeout runs: which tool-call loop repeats.

Reads only files already saved under the results root (summary.json, <task>/events.jsonl). No model, no GPU,
no network, no writes except the report on stdout (and --json FILE if given). Light on memory: one events file at
a time, streamed line by line.

    python3 loop_digest.py [--root ~/.cache/mentat-bench/results] [--tasks pr410,pr210,pr248,pr257]
                           [--runs 'm1-*,fix696-*,mt-*,sci1-*'] [--all-ends] [--json out.json]

Per timeout run: calls, distinct calls, the most repeated (tool, target) pairs, the most common 2-4 call cycles,
how many calls re-read a file with no edit since, how many test/command runs repeat with the same failure, and the
share of calls in the last third that were repeats. A summary table per task and per model follows.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
from collections import Counter
from pathlib import Path

READS = {"read_file", "read", "view", "open_file", "cat", "search", "grep", "list_dir", "ls", "find", "glob"}
EDITS = {"write_file", "replace_in_file", "replace_lines", "append_file", "edit_file", "apply_patch", "edit", "create_file", "insert"}
RUNS = {"run", "run_command", "shell", "bash", "run_tests", "test", "exec"}


def target(name: str, detail: str) -> str:
    """The thing a call is about: a path for reads and edits, the command for runs, trimmed."""
    d = " ".join(str(detail).split())
    m = re.search(r"[\w./-]+\.(?:py|js|ts|md|json|toml|txt|yml|yaml|css|html)\b", d)
    if name in RUNS or not m:
        return d[:80]
    return m.group(0)


def load_events(path: Path):
    starts, ends = [], []
    guards: Counter = Counter()
    switches: dict = {}
    with path.open(errors="replace") as f:
        for line in f:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if not isinstance(e, dict):
                continue
            k = e.get("type")
            if k == "tool_start" and e.get("name") not in ("review", "tripwire"):
                starts.append((e.get("t", 0), str(e.get("name", "")), str(e.get("detail", ""))))
            elif k == "tool_end":
                ends.append((str(e.get("name", "")), str(e.get("status", "")), str(e.get("detail", ""))))
            elif k == "info" and "compacted" in str(e.get("text", "")):
                starts.append((e.get("t", 0), "#compaction", ""))
            elif k == "trace" and isinstance(e.get("trace"), dict):
                tr = e["trace"]
                guards.update({g: int(c or 0) for g, c in (tr.get("guards") or {}).items()})
                switches.update(tr.get("switches") or {})
    return starts, ends, guards, switches


def digest(starts, ends, guards=None, switches=None) -> dict:
    calls = [(n, target(n, d)) for _, n, d in starts if n != "#compaction"]
    keys = [f"{n}:{t}" for n, t in calls]
    pairs = Counter(keys)
    cycles: Counter = Counter()
    for k in (2, 3, 4):
        for i in range(len(keys) - k + 1):
            win = tuple(keys[i:i + k])
            if len(set(win)) == k:
                cycles[" > ".join(win)] += 1
    reread, edited_since = 0, {}
    seen_read: set[str] = set()
    for n, t in calls:
        if n in EDITS:
            edited_since[t] = True
            seen_read.discard(t)
        elif n in READS:
            if t in seen_read:
                reread += 1
            seen_read.add(t)
    fails = Counter(f"{n}:{d[:60]}" for n, s, d in ends if n in RUNS and s and s not in ("ok", "done", "success"))
    third = keys[len(keys) * 2 // 3:]
    first_two = Counter(keys[:len(keys) * 2 // 3])
    late_repeats = sum(1 for k in third if first_two[k] or third.count(k) > 1)
    late_reads = sum(1 for k in third if k.split(":", 1)[0] in READS and (first_two[k] or third.count(k) > 1))
    guards = guards or Counter()
    kinds = Counter("edit" if n in EDITS else "read" if n in READS else "run" if n in RUNS else n for n, _ in calls)
    return {"calls": len(calls), "distinct": len(pairs), "compactions": sum(1 for _, n, _ in starts if n == "#compaction"),
            "kinds": dict(kinds), "top_pairs": pairs.most_common(5), "top_cycles": cycles.most_common(3),
            "rereads_no_edit": reread, "repeat_failures": [(k, c) for k, c in fails.most_common(3) if c > 1],
            "late_repeat_share": round(late_repeats / len(third), 2) if third else 0.0,
            "late_repeated_reads": late_reads, "guards": dict(guards),
            "trimmed_reread_shadow": guards.get("trimmed_reread_shadow", 0) + guards.get("trimmed_reread", 0),
            "guard_recorded": any(str(k).upper().startswith("TRIMMED_REREAD") for k in (switches or {}))}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="~/.cache/mentat-bench/results")
    ap.add_argument("--tasks", default="pr410,pr210,pr248,pr257")
    ap.add_argument("--runs", default="*", help="comma-separated globs on result folder names")
    ap.add_argument("--all-ends", action="store_true", help="digest every run, not only timeouts")
    ap.add_argument("--json")
    a = ap.parse_args()
    root = Path(a.root).expanduser()
    tasks = set(a.tasks.split(","))
    globs = a.runs.split(",")
    rows = []
    for summ in sorted(root.glob("**/summary.json")):  # rental runs keep it one folder deeper
        run = str(summ.parent.relative_to(root))
        if not any(fnmatch.fnmatch(run, g) for g in globs):
            continue
        try:
            meta = json.loads(summ.read_text())
        except ValueError:
            continue
        model = meta.get("model", "?")
        for r in meta.get("results", []):
            tid = r.get("id")
            if tid not in tasks:
                continue
            end = str(r.get("end", ""))
            if not a.all_ends and "timeout" not in end:
                continue
            ev = summ.parent / tid / "events.jsonl"
            if not ev.exists():
                rows.append({"run": run, "task": tid, "model": model, "end": end, "missing": "events.jsonl"})
                continue
            d = digest(*load_events(ev))
            rows.append({"run": run, "task": tid, "model": model, "end": end, "pass": r.get("pass"), **d})
    for r in rows:
        print(f"\n== {r['run']} {r['task']} ({r['model']}, end={r['end']}, pass={r.get('pass')})")
        if r.get("missing"):
            print("   no events.jsonl")
            continue
        print(f"   calls {r['calls']}, distinct {r['distinct']}, compactions {r['compactions']}, kinds {r['kinds']}")
        print(f"   re-reads with no edit since: {r['rereads_no_edit']}; late repeat share: {r['late_repeat_share']}")
        for k, c in r["top_pairs"]:
            print(f"   x{c:<3} {k[:110]}")
        for k, c in r["top_cycles"]:
            print(f"   cycle x{c:<3} {k[:150]}")
        for k, c in r["repeat_failures"]:
            print(f"   same failure x{c}: {k}")
    print("\n| task | model | runs | median calls | median distinct | median re-reads | median late repeat |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    groups: dict = {}
    for r in rows:
        if not r.get("missing"):
            groups.setdefault((r["task"], r["model"]), []).append(r)
    med = lambda xs: sorted(xs)[len(xs) // 2] if xs else "-"  # noqa: E731
    for (t, m), rs in sorted(groups.items()):
        print(f"| {t} | {m} | {len(rs)} | {med([x['calls'] for x in rs])} | {med([x['distinct'] for x in rs])} | "
              f"{med([x['rereads_no_edit'] for x in rs])} | {med([x['late_repeat_share'] for x in rs])} |")
    # Step 1 of the TRIMMED_REREAD test (run with --all-ends): trips in timeouts vs passing runs, and coverage =
    # trips / repeated reads in the last third (an upper bound: trips are counted per run, not per call).
    rec = [r for r in rows if not r.get("missing") and r.get("guard_recorded")]
    if rec:
        to = [r for r in rec if "timeout" in r["end"]]
        ok = [r for r in rec if r.get("pass")]
        tripped = sum(1 for r in to if r["trimmed_reread_shadow"])
        cov = sorted(min(1.0, r["trimmed_reread_shadow"] / r["late_repeated_reads"]) for r in to if r["late_repeated_reads"])
        print(f"\nSTEP 1: runs with the guard recorded: {len(rec)} (timeouts {len(to)}, passes {len(ok)})")
        print(f"  timeouts where it tripped: {tripped}/{len(to)}; passes where it tripped: "
              f"{sum(1 for r in ok if r['trimmed_reread_shadow'])}/{len(ok)}")
        print(f"  median trips per timeout {med([r['trimmed_reread_shadow'] for r in to])}, per pass "
              f"{med([r['trimmed_reread_shadow'] for r in ok])}; median coverage of late repeated reads "
              f"{med(cov) if cov else '-'} (upper bound)")
        passed = to and tripped * 2 >= len(to) and cov and med(cov) >= 0.5
        print(f"  rule (trips in >= half the timeouts AND median coverage >= 0.5): {'PASS' if passed else 'FAIL'}")
    else:
        print("\nSTEP 1: no run recorded TRIMMED_REREAD in its trace switches")
    if a.json:
        Path(a.json).write_text(json.dumps(rows, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
