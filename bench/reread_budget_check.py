#!/usr/bin/env python3
"""Free check of a proposed per-file re-read budget (spec: reread-budget-spec.md). Read-only.

Replays saved bench runs (summary.json + <task>/events.jsonl) and asks, call by call: would the proposed rule have
answered this read or search? No model, no GPU, no network. Writes only stdout (and --json FILE).

    python3 reread_budget_check.py [--root ~/.cache/mentat-bench/results] [--repo ~/development/mentat]
        [--loop-tasks pr410,pr210,pr248,pr257] [--skip '*backup*'] [--json out.json]

Arguments come from the "→ name(k='v', ...)" info lines each run saves (values cut at 60 chars).
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import json
import re
import sys
from collections import Counter, deque
from pathlib import Path

ARROW = re.compile(r"^→ (\w+)\((.*)\)$", re.S)
KV = re.compile(r"(\w+)=('(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")")
EDITS = {"write_file", "replace_in_file", "replace_lines", "append_file", "edit_file", "apply_patch", "create_file"}
NOTE = re.compile(r"Automatic note from mentat|^NOT READ|^Already")

# Rule settings. PRIMARY is the one the pass rule judges; the others are printed for information only.
SETTINGS = {
    "primary": {"window": 30, "reads": 4, "searches": 2, "reset_on_edit": False},
    "tighter": {"window": 30, "reads": 3, "searches": 2, "reset_on_edit": False},
    "looser": {"window": 40, "reads": 6, "searches": 3, "reset_on_edit": False},
    "reset_on_edit": {"window": 30, "reads": 4, "searches": 2, "reset_on_edit": True},  # how today's guards count
}


def search_key_fallback(name: str, args: dict) -> str:
    if name in ("search", "find_symbol"):
        pat = str(args.get("pattern") or args.get("name") or args.get("symbol") or "")
        words = " ".join(re.findall(r"[A-Za-z0-9_]{2,}", pat)).lower()
        return f"{words} in {args.get('path') or '.'}" if words else "?"
    return ""


def load_calls(ev: Path, search_key):
    """[(name, args)] in order, plus how many results today's guards answered with a note."""
    calls, notes = [], 0
    with ev.open(errors="replace") as f:
        for line in f:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if not isinstance(e, dict):
                continue
            if e.get("type") == "info":
                m = ARROW.match(str(e.get("text", "")))
                if not m or m.group(1) in ("review", "tripwire"):
                    continue
                args = {}
                for k, v in KV.findall(m.group(2)):
                    try:
                        args[k] = ast.literal_eval(v)
                    except (ValueError, SyntaxError):
                        args[k] = v.strip("'\"")
                calls.append((m.group(1), args))
            elif e.get("type") == "trace":
                calls.append(("#reset", {}))   # a worker run ended: guards start fresh in the next one
            elif e.get("type") == "tool_end" and NOTE.search(str(e.get("detail", ""))):
                notes += 1
    keyed = []
    for name, args in calls:
        if name == "#reset":
            keyed.append(("reset", "", name))
        elif name == "read_file":
            keyed.append(("read", str(args.get("path", "")).removeprefix("./"), _range(args)))
        elif search_key(name, args):
            keyed.append(("search", search_key(name, args), name))
        elif name in EDITS:
            keyed.append(("edit", str(args.get("path", "")).removeprefix("./"), name))
        else:
            keyed.append(("other", "", name))
    return keyed, notes


def _range(args: dict):
    try:
        a = int(args.get("start") or 1)
        return (a, int(args["end"])) if args.get("end") not in (None, "", "None") else (a, None)
    except (TypeError, ValueError):
        return (1, None)


def _overlap(r, q) -> bool:
    """Range r is mostly (COVER 0.8, like RereadGuard) inside earlier range q. Open ends cover to the file end."""
    big = 10 ** 9
    a, b = r[0], r[1] if r[1] is not None else big
    x, y = q[0], q[1] if q[1] is not None else big
    if b == big:
        return y == big and x <= a
    inside = max(0, min(b, y) - max(a, x) + 1)
    return inside >= 0.8 * (b - a + 1)


def replay(keyed, s) -> list[bool]:
    """For each call: True if the rule would answer it (a read of a file already read >= s['reads'] times, or a
    search already made >= s['searches'] times, in the last s['window'] calls)."""
    win: deque = deque(maxlen=s["window"])
    fired = []
    for kind, key, _ in keyed:
        if kind == "reset":
            win.clear()
            fired.append(False)
            continue
        if kind == "edit" and s["reset_on_edit"]:
            win = deque(((k, x) for k, x in win if not (k == "read" and x == key) and k != "search"), maxlen=s["window"])
        limit = s["reads"] if kind == "read" else s["searches"] if kind == "search" else None
        fired.append(limit is not None and bool(key) and sum(1 for k, x in win if (k, x) == (kind, key)) >= limit)
        win.append((kind, key))
    return fired


def late_repeats(keyed) -> list[int]:
    """Indexes, in the last third, of real repeats within the same worker run: a read of lines mostly read before
    (same file, 80% overlap, like RereadGuard) or a search with the same key. A finer grain than the rule's own
    (any range of the file), so coverage can fail."""
    searches, reads, out, start = set(), {}, [], len(keyed) * 2 // 3
    for i, (kind, key, extra) in enumerate(keyed):
        if kind == "reset":
            searches, reads = set(), {}
        elif kind == "search" and key:
            if i >= start and key in searches:
                out.append(i)
            searches.add(key)
        elif kind == "read" and key:
            if i >= start and any(_overlap(extra, q) for q in reads.get(key, [])):
                out.append(i)
            reads.setdefault(key, []).append(extra)
    return out


def family(model: str) -> str:
    m = model.lower()
    return next((f for f in ("gemma", "qwen", "ornith") if f in m), m or "?")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="~/.cache/mentat-bench/results")
    ap.add_argument("--repo", default="~/development/mentat", help="to reuse mentat's own search key")
    ap.add_argument("--loop-tasks", default="pr410,pr210,pr248,pr257")
    ap.add_argument("--skip", default="*backup*", help="comma-separated globs of result folders to leave out")
    ap.add_argument("--json")
    a = ap.parse_args()
    try:
        sys.path.insert(0, str(Path(a.repo).expanduser() / "src"))
        from mentat.churn import search_key  # type: ignore
    except Exception as e:  # noqa: BLE001
        raise SystemExit(f"can't import mentat.churn from --repo ({e}); shell greps would be missed")
    root, loop_tasks, skip = Path(a.root).expanduser(), set(a.loop_tasks.split(",")), a.skip.split(",")
    rows, no_args = [], 0
    for summ in sorted(root.glob("**/summary.json")):
        run = str(summ.parent.relative_to(root))
        if any(fnmatch.fnmatch(run, g) for g in skip):
            continue
        try:
            meta = json.loads(summ.read_text())
        except ValueError:
            continue
        for r in meta.get("results", []) if isinstance(meta, dict) else []:
            tid, end, ok = r.get("id"), str(r.get("end", "")), bool(r.get("pass"))
            if not ok and "timeout" not in end:
                continue
            ev = summ.parent / str(tid) / "events.jsonl"
            if not ev.exists():
                continue
            keyed, notes = load_calls(ev, search_key)
            if not keyed:
                no_args += 1
                continue
            late = late_repeats(keyed)
            third = len(keyed) - len(keyed) * 2 // 3
            n = sum(1 for k, _, _ in keyed if k != "reset")
            # a loop: a timeout on a known loop task, or any timeout whose last third is mostly repeated reads/searches
            # a loop: a timeout with 60+ calls on a known loop task, or with a last third at least half real repeats;
            # a slow timeout with few calls is not a loop
            group = ("pass" if ok else "loop" if n >= 60 and (tid in loop_tasks or len(late) * 2 >= third)
                     else "other_timeout")
            row = {"run": run, "task": tid, "model": family(str(meta.get("model", "?"))), "exact": meta.get("model"),
                   "group": group, "calls": n, "top": Counter(f"{k}:{x}" for k, x, _ in keyed
                                                           if k in ("read", "search")).most_common(3), "late_repeats": len(late), "old_guard_notes": notes}
            for name, s in SETTINGS.items():
                f = replay(keyed, s)
                first = next((i for i, x in enumerate(f) if x), None)
                row[name] = {"trips": sum(f), "first": first,
                             "early": first is not None and first < len(keyed) * 2 // 3,
                             "coverage": round(sum(f[i] for i in late) / len(late), 2) if late else None}
            rows.append(row)
    med = lambda xs: sorted(xs)[len(xs) // 2] if xs else None  # noqa: E731
    print(f"runs read: {len(rows)} (skipped {no_args} with no saved arguments)")
    print("\n| setting | model | loop timeouts | tripped | tripped early | median coverage | passes | passes tripped | "
          "passes with 2+ trips |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    verdict = {}
    for name in SETTINGS:
        for fam in sorted({r["model"] for r in rows}):
            lo = [r for r in rows if r["model"] == fam and r["group"] == "loop"]
            ps = [r for r in rows if r["model"] == fam and r["group"] == "pass" and r["calls"] >= 30]
            cov = [r[name]["coverage"] for r in lo if r[name]["coverage"] is not None]
            pt = [r[name]["trips"] for r in ps if r[name]["trips"]]
            p2 = sum(1 for t in pt if t >= 2)
            print(f"| {name} | {fam} | {len(lo)} | {sum(1 for r in lo if r[name]['trips'])} | "
                  f"{sum(1 for r in lo if r[name]['early'])} | {med(cov)} | {len(ps)} | {len(pt)} | {p2} |")
            verdict[(name, fam)] = (lo, ps, med(cov), len(pt), p2)
    print("\nToday's guards already answered with a note: median per loop timeout "
          f"{med([r['old_guard_notes'] for r in rows if r['group'] == 'loop'])}, per pass "
          f"{med([r['old_guard_notes'] for r in rows if r['group'] == 'pass'])}")
    print("\nRuns per model (worth-doing check for Qwen: loop timeouts vs all its runs):")
    for fam in sorted({r["model"] for r in rows}):
        g = Counter(r["group"] for r in rows if r["model"] == fam)
        print(f"{fam}: loop timeouts {g['loop']} (on other tasks: "
              f"{sum(1 for r in rows if r['model'] == fam and r['group'] == 'loop' and r['task'] not in loop_tasks)}), "
              f"other timeouts {g['other_timeout']}, passes {g['pass']}")
    print("\nQwen loop timeouts, top repeated keys (exact model names):")
    for r in rows:
        if r["model"] == "qwen" and r["group"] == "loop":
            print(f"  {r['run']} {r['task']} ({r['exact']}, {r['calls']} calls): {r['top']}")
    print("\nPASS RULE (primary setting, written before the run):")
    print("  per model: median coverage >= 0.6; first trip before the last third in >= 2/3 of loop timeouts;")
    print("  trips in <= 15% of passing runs with 30+ calls (20+ such runs needed); 2+ trips in <= 5% of them.")
    print("  gemma needs >= 10 loop timeouts to judge, Qwen >= 5. BUILD only if gemma passes AND Qwen passes.")
    print("  Qwen with < 5 loop timeouts: NOT WORTH IT, since Qwen becomes the default code model.")
    result = {}
    for fam in ("gemma", "qwen"):
        if (("primary", fam)) not in verdict:
            result[fam] = "none"
            print(f"  {fam}: no runs")
            continue
        lo, ps, cov, pt, p2 = verdict[("primary", fam)]
        need = 10 if fam == "gemma" else 5
        if len(lo) < need:
            result[fam] = "few"
            print(f"  {fam}: {len(lo)} loop timeouts, under {need}")
            continue
        early = sum(1 for r in lo if r["primary"]["early"])
        checks = [("median coverage >= 0.6", cov is not None and cov >= 0.6),
                  ("early in >= 2/3", early * 3 >= 2 * len(lo)),
                  ("quiet in >= 85% of passes", len(ps) >= 20 and pt * 100 <= 15 * len(ps)),
                  ("2+ trips in <= 5% of passes", len(ps) >= 20 and p2 * 100 <= 5 * len(ps))]
        result[fam] = "pass" if all(v for _, v in checks) else "fail"
        print(f"  {fam}: " + "; ".join(f"{c} {'ok' if v else 'NO'}" for c, v in checks)
              + f" -> {result[fam].upper()} (loop timeouts {len(lo)}, passes judged {len(ps)})")
    final = ("BUILD" if result.get("gemma") == "pass" and result.get("qwen") == "pass" else
             "NOT WORTH IT (Qwen hardly loops)" if result.get("gemma") == "pass" and result.get("qwen") in ("few", "none")
             else "DROP")
    print(f"  VERDICT: {final}")
    if a.json:
        Path(a.json).write_text(json.dumps(rows, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
