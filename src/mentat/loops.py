"""Open loops: anything launched or promised that finishes later is recorded here, so results are never forgotten.

One append-only file, `<root>/.mentat/loops.jsonl`. The latest line for an id is its current record. Code writes
the records; the model only supplies `why`. Standard library only.

    id, kind (tmux|ssh|gpu|ci|worker|promise), opened_at, session, why, probe, on_done, deadline (mandatory),
    state (open|done|failed|stale|collected), result_path, prs (PR numbers, read by `mentat loops done`)

A probe is a small dict, run by `poll()`:
    {"probe": "file", "path": P}   done when P exists; a file holding a non-zero number means failed
    {"probe": "pid", "pid": N}     done when process N is gone
    {"probe": "cmd", "cmd": C}     C exits 0 = done, 1 = still running, anything else = failed
    None                          nothing to probe (a promise): stays open until the deadline, then stale

done is not collected: a finished loop stays "uncollected" in `block()` until `collect()` or `dismiss()`.
Anything past its deadline, or that cannot be probed, becomes stale and is shown, never dropped.
"""
import json
import os
import secrets
import shutil
import subprocess
import time
from pathlib import Path

KINDS = ("tmux", "ssh", "gpu", "ci", "worker", "promise")
STATES = ("open", "done", "failed", "stale", "collected")
BLOCK_LINES = 10


def path_for(root: Path) -> Path:
    return Path(root) / ".mentat" / "loops.jsonl"


def _append(root: Path, rec: dict) -> None:
    p = path_for(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")


def load(root: Path) -> dict[str, dict]:
    """Replay the file: id -> latest record. Unreadable lines are skipped, not fatal."""
    out: dict[str, dict] = {}
    p = path_for(root)
    if not p.exists():
        return out
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict) and rec.get("id"):
            out[rec["id"]] = {**out.get(rec["id"], {}), **rec}
    return out


def open_loop(root: Path, kind: str, why: str, deadline: float, probe: dict | None = None,
              on_done: str = "", session: str = "", result_path: str = "", now: float | None = None,
              prs: list[int] | None = None) -> str:
    """Record a new loop and return its id. A deadline (epoch seconds, in the future) is mandatory."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}, not {kind!r}")
    now = time.time() if now is None else now
    if not deadline or deadline <= now:
        raise ValueError("a loop needs a deadline in the future")
    if not why.strip():
        raise ValueError("a loop needs a why")
    lid = secrets.token_hex(4)
    _append(root, {"id": lid, "kind": kind, "opened_at": now, "session": session, "why": why.strip()[:200],
                   "probe": probe, "on_done": on_done, "deadline": deadline, "state": "open",
                   "result_path": result_path, "prs": [int(x) for x in prs or []]})
    return lid


def _set(root: Path, lid: str, **fields) -> None:
    _append(root, {"id": lid, **fields})


def run_probe(probe: dict | None) -> str:
    """'open', 'done', 'failed' or 'stale' (the probe itself is broken)."""
    if not probe:
        return "open"  # a promise: nothing to probe, the deadline makes it stale
    t = probe.get("probe")
    try:
        if t == "file":
            p = Path(probe["path"])
            if not p.exists():
                return "open"
            txt = p.read_text(errors="replace").strip()
            return "failed" if txt.lstrip("-").isdigit() and int(txt) != 0 else "done"
        if t == "pid":
            try:
                os.kill(int(probe["pid"]), 0)
            except ProcessLookupError:
                return "done"
            except PermissionError:
                pass
            return "open"
        if t == "cmd":
            rc = subprocess.run(probe["cmd"], shell=True, capture_output=True, timeout=30).returncode
            return "done" if rc == 0 else "open" if rc == 1 else "failed"
    except (KeyError, ValueError, OSError, subprocess.SubprocessError):
        return "stale"
    return "stale"


def poll(root: Path, now: float | None = None) -> list[dict]:
    """Probe every open loop once. Returns the loops whose state changed. On completion the result is copied
    to result_path (when the probe names a file) before anything else runs."""
    now = time.time() if now is None else now
    changed = []
    for rec in load(root).values():
        if rec.get("state") != "open":
            continue
        st = run_probe(rec.get("probe"))
        if st == "open" and now > rec.get("deadline", 0):
            st = "stale"
        if st == "open":
            continue
        if st in ("done", "failed"):
            _save_result(rec)
        _set(root, rec["id"], state=st, closed_at=now)
        changed.append({**rec, "state": st})
    return changed


def _save_result(rec: dict) -> None:
    src = (rec.get("probe") or {}).get("path")
    dst = rec.get("result_path")
    if src and dst and Path(src).exists() and Path(src) != Path(dst):
        try:
            Path(dst).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
        except OSError:
            pass


def collect(root: Path, lid: str) -> bool:
    """The result was read and used."""
    rec = load(root).get(lid)
    if not rec or rec["state"] == "open":
        return False
    _set(root, lid, state="collected")
    return True


def dismiss(root: Path, lid: str) -> bool:
    """Give up on a loop on purpose (any state): recorded as collected."""
    if lid not in load(root):
        return False
    _set(root, lid, state="collected", dismissed=True)
    return True


def uncollected(root: Path) -> list[dict]:
    """Everything the model or person still owes attention: done, failed and stale loops, oldest first."""
    recs = [r for r in load(root).values() if r.get("state") in ("done", "failed", "stale")]
    return sorted(recs, key=lambda r: r.get("opened_at", 0))


def block(root: Path, now: float | None = None) -> str:
    """The 'Open loops / uncollected' block put at the top of each turn; '' when there is nothing."""
    now = time.time() if now is None else now
    recs = load(root).values()
    live = sorted((r for r in recs if r["state"] == "open"), key=lambda r: r.get("deadline", 0))
    rows = [f"- {r['id']} {r['state'].upper()} {r['kind']}: {r['why']}" + (f" -> {r['on_done']}" if r.get("on_done") else "")
            for r in uncollected(root)]
    rows += [f"- {r['id']} open {r['kind']}: {r['why']} (check by {_ago(r['deadline'] - now)})" for r in live]
    if not rows:
        return ""
    if len(rows) > BLOCK_LINES:
        rows = rows[:BLOCK_LINES - 1] + [f"- ... and {len(rows) - BLOCK_LINES + 1} more (mentat loops)"]
    return "Open loops / uncollected:\n" + "\n".join(rows)


def _ago(secs: float) -> str:
    m = int(abs(secs) // 60)
    s = f"{m // 60}h{m % 60:02d}m" if m >= 60 else f"{m}m"
    return f"in {s}" if secs >= 0 else f"{s} ago"
