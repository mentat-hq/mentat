"""Did our setup hold another harness back? Counts from saved runs only, starts nothing (docs/self-hosting-benchmark.md).

    python3 bench/selfhost/audit_harnesses.py RESULTS_DIR [REGRADED_DIR]

Reads hc-opencode-*, hc-mini-* and the gemma baseline mt-gemma-s4* below RESULTS_DIR; prints one line per run and totals.
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

from compare_harnesses import load

EDIT = re.compile(r"sed -i|<<\s*-?['\"\\]*\w+|write_text|\.write\(|\bpatch\b|git apply|\btee\b|[^2&>]>\s*[\w./]+\.\w+")
CANT = re.compile(r"(can(no|')t|unable to|do(n'| no)t have (the )?(ability|access|tools?)|no (tool|access))[^.\n]{0,60}"
                  r"(run|execut|command|tool|file|shell|access)", re.IGNORECASE)
RAW = re.compile(r"<\|?/?tool_call|tool_code|```(json|tool)?\s*\{\s*\"(name|tool|function|command)\"|\bcall:\w+\{", re.IGNORECASE)
NO_TESTS = re.compile(r"No interpreter found|connectivity is disabled|No module named '?pytest|pytest: (command )?not found")
TESTED = re.compile(r"\b\d+ (passed|failed)\b")
FILE_TOOLS = ("edit", "write", "patch", "apply_patch", "multiedit")


def lines(f: Path) -> list[dict]:
    out = []
    for ln in f.read_text(errors="replace").splitlines() if f.is_file() else []:
        try:
            d = json.loads(ln)
        except json.JSONDecodeError:
            continue
        if isinstance(d, dict):
            out.append(d)
    return out


def edits(call: dict) -> int:
    return sum(n in FILE_TOOLS or (n in ("bash", "shell") and bool(EDIT.search(a)))
               for n, a in zip(call["tool_calls"], call["args"]))


def tap(calls: list[dict]) -> dict:
    ok = [c for c in calls if c.get("status") == 200 and "tool_calls" in c]
    # OpenCode sends its tool list with a summary request too; what tells it apart is one extra message at the end
    # (an odd count) and a plain text reply. A request without tools is the chat title.
    summ = [c for c in ok if c.get("tools") and c.get("messages", 0) % 2 and not c["tool_calls"] and c["text"] and c["finish"] == "stop"]
    work = [c for c in ok if c.get("tools") and c not in summ]
    side = [c for c in ok if not c.get("tools")]
    first = next((c["t"] for c in work if edits(c)), None)
    return {"calls": len(work), "with_tool": sum(bool(c["tool_calls"]) for c in work),
            "asked_tools": sum(len(c["tool_calls"]) for c in work),
            "text_only": sum(not c["tool_calls"] and c["text"] > 0 for c in work),
            "empty": sum(not c["tool_calls"] and not c["text"] for c in work),
            "cut": sum(c["finish"] == "length" for c in work), "side": len(side), "summaries": len(summ),
            "summ_before_edit": sum(first is None or c["t"] < first for c in summ), "edit_calls": sum(map(edits, work)),
            "first_edit_s": first, "first_prompt": work[0]["prompt_tokens"] if work else 0,
            "max_prompt": max((c["prompt_tokens"] for c in ok), default=0),
            "bad_status": Counter(str(c.get("status")) for c in calls if c.get("status") != 200)}


def main() -> None:
    root = Path(sys.argv[1])
    re_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    dirs = {(f.parent, r["id"]): (f, r) for f in root.glob("hc-*/**/summary.json")
            for r in json.loads(f.read_text())["results"]}
    for arm in ("hc-mini", "hc-opencode"):
        tot: Counter = Counter()
        prev, walls = [], []
        print(f"\n== {arm}: per run (from the tap, the harness's own log and summary.json)")
        for (d, tid), (_f, r) in sorted(dirs.items(), key=lambda x: str(x[0])):
            if arm not in str(d) or not r.get("model_calls"):
                continue
            t = tap(lines(d / tid / "calls.jsonl"))
            ev = lines(d / tid / "events.jsonl")
            texts = [str((e.get("part") or {}).get("text") or "") for e in ev if e.get("type") == "text"]
            outs = [json.dumps((e.get("part") or {}).get("state") or {}) for e in ev if e.get("type") == "tool_use"]
            t["tests_ran"] = sum(bool(TESTED.search(x)) for x in outs)
            t["tests_broken"] = sum(bool(NO_TESTS.search(x)) for x in outs)
            t["ran_tools"] = r["tool_calls"]
            t["cant"] = sum(bool(CANT.search(x)) for x in texts + [r.get("final") or ""])
            t["raw_call"] = sum(bool(RAW.search(x)) for x in texts + [r.get("final") or ""])
            t["bad"] = r["invalid_tool_calls"]
            t["errs"] = r["tool_errors"]
            if (d / tid / "traj.json").is_file():
                ms = json.loads((d / tid / "traj.json").read_text()).get("messages") or []
                acts = [str(a.get("command") or a) for m in ms for a in ((m.get("extra") or {}).get("actions") or [])]
                t["edit_calls"] = sum(bool(EDIT.search(a)) for a in acts)
            bs = t.pop("bad_status")
            fe = t.pop("first_edit_s")
            walls.append(r["wall_s"])
            print(d.parent.name if d.name.startswith("s4") else d.name, tid, "PASS" if r["pass"] else r["category"], r["end"], f"{r['wall_s']:.0f}s",
                  f"changed={len(r['changed']) if isinstance(r.get('changed'), list) else r.get('changed')}",
                  " ".join(f"{k}={v}" for k, v in t.items()), f"first_edit={fe}", dict(bs) or "", (r.get("failed") or "")[:80])
            prev.append(f"{tid}: {(r.get('final') or '')[-220:]!r}")
            for k, v in t.items():
                tot[k] += v
            tot["runs"] += 1
            tot["runs_ran_a_tool"] += r["tool_calls"] > 0
            tot["runs_edited"] += t["edit_calls"] > 0
            tot["runs_changed_files"] += bool(r.get("changed"))
            tot["runs_over_2_summaries"] += t["summaries"] > 2
            tot["runs_summary_before_edit"] += t["summ_before_edit"] > 0
            tot["runs_under_2min"] += r["wall_s"] < 120
            tot["end:" + r["end"]] += 1
            tot["cat:" + r["category"]] += 1
        for k in ("first_prompt", "max_prompt"):
            tot.pop(k, None)
        print("TOTAL", json.dumps(tot), "median wall", statistics.median(walls) if walls else None)
        print("last words:", *prev, sep="\n  ")
    base = load(f"{root}/mt-gemma-s4*", re_dir)
    print("\n== same task and seed, regraded" if re_dir else "\n== same task and seed")
    for arm in ("hc-opencode", "hc-mini"):
        other = load(f"{root}/{arm}-s4*", re_dir)
        both = sorted(set(base) & set(other))
        a = {k for k in both if base[k]["pass"]}
        b = {k for k in both if other[k]["pass"]}
        print(f"{arm}: pairs={len(both)} mentat={len(a)} other={len(b)} only_mentat={sorted(a - b)} only_other={sorted(b - a)}"
              f" missing_from_mentat={sorted(set(other) - set(base))}")
    print("\n== mentat passes: status question sent, answered at, done at, saved edits, thinking setting")
    for k, r in sorted(base.items()):
        if r["pass"]:
            print(k, "sent" if r.get("steer_sent") else "not sent", r.get("steered_at_s"), r.get("done_at_s"),
                  "edits", sum(t.get("edits", 0) for t in r.get("traces") or []),
                  "ctx", sorted({t.get("context") for t in r.get("traces") or []}))
    print("sent in", sum(bool(r.get("steer_sent")) for r in base.values()), "of", len(base))


if __name__ == "__main__":
    main()
