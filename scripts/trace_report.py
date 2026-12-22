#!/usr/bin/env python3
"""Zero-dependency summary report over mentat JSONL trace files (#509/#510).

Usage:
    python3 scripts/trace_report.py                  # latest local use/selffix traces
    python3 scripts/trace_report.py --bench          # latest bench traces
    python3 scripts/trace_report.py path/to/file.jsonl
    python3 scripts/trace_report.py --condensing     # how often chats are condensed, over all traces (#685)
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from mentat import trace  # noqa: E402


def load_records(paths: list[Path]) -> list[dict]:
    rows: list[dict] = []
    for p in paths:
        if not p.is_file():
            continue
        for ln in p.read_text(errors="replace").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                rows.append(json.loads(ln))
            except json.JSONDecodeError:
                continue
    return rows


def render_table(rows: list[dict], limit: int = 40) -> str:
    if not rows:
        return "(no trace records found)"
    shown = rows[-limit:]
    hdr = f"{'task_id':<14} {'role':<9} {'outcome':<7} {'end':<11} {'err':<14} {'turns':>5} {'ed/fl':>6} {'wall':>6}  guards"
    lines = [hdr, "-" * len(hdr)]
    for r in shown:
        guards = sorted((r.get("guards") or {}).items(), key=lambda kv: -kv[1])
        gstr = ", ".join(f"{k}:{v}" for k, v in guards[:3])
        ed = f"{r.get('edits', 0)}/{r.get('edit_failures', 0)}"
        lines.append(
            f"{str(r.get('task_id') or '-')[:14]:<14} "
            f"{str(r.get('role') or '-')[:9]:<9} "
            f"{str(r.get('outcome') or '-')[:7]:<7} "
            f"{str(r.get('end') or '-')[:11]:<11} "
            f"{str(r.get('error_class') or '-')[:14]:<14} "
            f"{int(r.get('turns') or 0):>5} "
            f"{ed:>6} "
            f"{float(r.get('wall_s') or 0):>5.0f}s  {gstr}"
        )
    return "\n".join(lines)


def render_condensing(rows: list[dict]) -> str:
    """How often context was condensed, by role, model and window. One record is one worker run or one request."""
    groups: dict[tuple, list[dict]] = {}
    old = failed = 0
    for r in rows:
        if r.get("role") == "review":
            continue
        if not r.get("turns"):
            failed += r.get("error_class") == "context_overflow"
        elif r.get("role") == "conductor" and "removed_messages" not in r:
            old += 1   # before version 4: no counts, and prompt_chars meant the whole stored chat
        else:
            groups.setdefault((str(r.get("role")), str(r.get("model")), int(r.get("context") or 0)), []).append(r)

    def most(r: dict, field: str) -> int:
        return max(r.get(field) or [0])   # each call drops the same old messages again, so never add them up

    def median(sizes: list[int]) -> str:
        return f"{statistics.median(sizes):.0f}" if sizes else "-"

    hdr = (f"{'role':<9} {'model':<26} {'window':>7} {'runs':>5} {'condensed':>9} {'summaries':>9} {'hidden':>6} "
           f"{'shortened':>9} {'removed':>7} {'1st tokens':>10} {'1st chars':>9}")
    lines = [hdr, "-" * len(hdr)] if groups else ["(no trace records to count)"]
    for (role, model, window), rs in sorted(groups.items()):
        cut, gone = ([n for r in rs if (n := most(r, f))] for f in ("shortened_messages", "removed_messages"))
        hit = sum(1 for r in rs if r.get("compactions") or r.get("trims") or most(r, "shortened_messages")
                  or most(r, "removed_messages"))
        main_chat = role == "conductor"
        summaries = "-" if main_chat else sum(len(r.get("compactions") or []) for r in rs)
        hidden = "-" if main_chat else sum(int(r.get("trims") or 0) for r in rs)
        tokens, chars = ([r[f][0] for r in rs if r.get(f) and r[f][0]] for f in ("prompt_tokens", "prompt_chars"))
        lines.append(f"{role[:9]:<9} {model[:26]:<26} {window:>7} {len(rs):>5} {hit:>9} {summaries:>9} {hidden:>6} "
                     f"{median(cut):>9} {median(gone):>7} {median(tokens):>10} {median(chars):>9}")
    lines += ["conductor = the main chat, one run per request. condensed = runs where any of the next four happened.",
              "summaries, hidden outputs: totals, not measured for the main chat.",
              "shortened, removed: old messages in a typical condensed run (median), measured only for the main chat.",
              "1st: the median first prompt of a run. For the main chat that includes the chat so far."]
    if old:
        lines.append(f"Left out: {old} main chat record(s) from before version 4, which don't count dropped messages.")
    if failed:
        lines.append(f"Left out: {failed} run(s) that failed because the first prompt did not fit the window.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Summarize mentat JSONL trace records.")
    ap.add_argument("files", nargs="*", help="JSONL trace files (default: newest file in traces dir)")
    ap.add_argument("--bench", action="store_true", help="read from bench traces dir instead of user traces dir")
    ap.add_argument("--limit", type=int, default=40, help="most recent N records to print")
    ap.add_argument("--condensing", action="store_true",
                    help="count summaries, hidden outputs and dropped messages by role, model and window (all files)")
    args = ap.parse_args(argv)
    if args.files:
        paths = [Path(f) for f in args.files]
    else:
        folder = trace.bench_traces_dir() if args.bench else trace.traces_dir()
        paths = sorted(folder.glob("*.jsonl")) if folder.is_dir() else []
        paths = paths if args.condensing else paths[-3:]
    rows = load_records(paths)
    print(render_condensing(rows) if args.condensing else render_table(rows, limit=args.limit))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
