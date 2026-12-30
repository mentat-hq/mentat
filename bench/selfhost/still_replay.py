#!/usr/bin/env python3
"""When would mentat's no-progress rules have spoken up in saved worker runs? Free: it only reads the logs.

  python3 bench/selfhost/still_replay.py ~/.local/share/mentat/sessions

Reads worker logs (NAME.workers/STAMP.json, also inside benchmark results). For each run it prints how it ended and the tool call at
which the red-tests rule (churn.StillGuard) and the stuck-file rule (orchestrator.stuck_on_file) act. A rule that ends runs must
not act in a run that finished (docs/self-hosting-benchmark.md). A log holds no command output, so an old entry's `passed` and
`ran` are worked out from its result line and its command, and one tool call counts as one reply.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from mentat import churn, orchestrator, prtext  # noqa: E402

EDITS = ("write_file", "append_file", "replace_in_file", "replace_lines")


def as_today(entry: dict) -> dict:
    """An entry as today's mentat would keep it."""
    e = dict(entry)
    if e.get("kind") != "command" or "passed" in e or "ran" in e:
        return e
    what = str(e.get("what", ""))
    label = "" if what.startswith("check: ") else prtext.check_label(what)
    if e.pop("check", None) and not label:
        e.pop("result", None)
    if label and e.get("status") in ("ok", "failed"):
        e.update(check=label, passed=e["status"] == "ok" and not prtext.red_line("exit code 0\n" + str(e.get("result", ""))))
    elif not label and e.get("status") == "ok" and (ran := prtext.scripts_run(what, "exit code 0\nfine")):
        e["ran"] = ran
    return e


def replay(log: dict) -> dict:
    """The tool calls (from 1) at which each rule acts, 0 for never."""
    actions = [as_today(a) for a in log.get("actions") or []]
    guard = churn.StillGuard(str(log.get("brief") or ""), lambda name: Path("/nowhere") / name)
    out = {"calls": 0, "note": 0, "stop": 0, "stuck": 0, "longest": 0}
    left = [a for a in actions if a.get("kind") in ("edit", "command", "chart") and not str(a.get("what", "")).startswith("check: ")]
    done: list[dict] = []
    for i, step in enumerate(log.get("timeline") or [], 1):
        tool = str(step.get("tool", ""))
        kind = "command" if tool == "run_command" else "edit" if tool in EDITS else "chart" if tool == "chart" else ""
        entry = left.pop(0) if kind and left and left[0]["kind"] == kind else None
        guard.record(entry, tool)
        done += [entry] if entry else []
        said = guard.verdict()
        out["longest"] = max(out["longest"], guard.still)
        guard.noted |= said == "nudge"
        out["note"] = out["note"] or i * (said == "nudge")
        out["stop"] = out["stop"] or i * (said == "stop")
        out["stuck"] = out["stuck"] or i * bool(orchestrator.stuck_on_file(done))
        out["calls"] = i
    return out | {"unmatched": len(left)}


def ended(log: dict) -> str:
    said = " ".join(str(log.get("summary") or "").split())
    bad = log.get("cancelled") or not said or said.startswith(("Stopped", "(Stopped", "NOT finished", "error"))
    return ("cut   " if bad else "finish") + " " + said[:60]


def main(places: list[str]) -> int:
    files = sorted({f for p in places for f in Path(p).expanduser().rglob("*.workers/*.json")})
    seen = wrong = 0
    for f in files:
        try:
            log = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if not isinstance(log, dict) or not log.get("timeline"):
            continue
        r, how = replay(log), ended(log)
        seen += 1
        wrong += bool(r["stop"]) and how.startswith("finish")
        print(f"{f.parent.name[:12]}/{f.stem} calls {r['calls']:3} longest-still {r['longest']:3} note {r['note']:3} stop {r['stop']:3} "
              f"stuck-file {r['stuck']:3} unmatched {r['unmatched']} | {how}")
    print(f"{seen} runs, {wrong} finished ones stopped by the red-tests rule")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:] or ["~/.local/share/mentat/sessions"]))
