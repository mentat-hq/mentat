#!/usr/bin/env python3
"""Zero-dependency summary report over mentat JSONL trace files (#509/#510).

Usage:
    python3 scripts/trace_report.py                  # latest local use/selffix traces
    python3 scripts/trace_report.py --bench          # latest bench traces
    python3 scripts/trace_report.py path/to/file.jsonl
"""

from __future__ import annotations

import argparse
import json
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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Summarize mentat JSONL trace records.")
    ap.add_argument("files", nargs="*", help="JSONL trace files (default: newest file in traces dir)")
    ap.add_argument("--bench", action="store_true", help="read from bench traces dir instead of user traces dir")
    ap.add_argument("--limit", type=int, default=40, help="most recent N records to print")
    args = ap.parse_args(argv)
    if args.files:
        paths = [Path(f) for f in args.files]
    else:
        folder = trace.bench_traces_dir() if args.bench else trace.traces_dir()
        paths = sorted(folder.glob("*.jsonl"))[-3:] if folder.is_dir() else []
    print(render_table(load_records(paths), limit=args.limit))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
