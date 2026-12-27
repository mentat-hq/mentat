"""Open loops: anything launched or promised that finishes later is recorded here, so results are never forgotten.

One append-only file, `<root>/.mentat/loops.jsonl`. The latest line for an id is its current record. Code writes
the records; the model only supplies `why`. Standard library only.

    id, kind (tmux|ssh|gpu|ci|worker|promise), opened_at, session, why, probe, on_done, deadline (mandatory),
    state (open|done|failed|stale|collected), prs (PR numbers, read by `mentat loops done`)

A probe is a small dict, run by `poll()`:
    {"probe": "file", "path": P}   done when P exists; a file holding a non-zero number means failed
    {"probe": "pid", "pid": N}     done when process N is gone
    None                          nothing to probe (a promise): stays open until the deadline, then stale

done is not collected: a finished loop stays "uncollected" in `block()` until `collect()` or `dismiss()`.
Anything past its deadline, or that cannot be probed, becomes stale and is shown, never dropped.
"""
import json
import os
import secrets
import stat
import time
from pathlib import Path

KINDS = ("tmux", "ssh", "gpu", "ci", "worker", "promise")
STATES = ("open", "done", "failed", "stale", "collected")
BLOCK_LINES = 10


def path_for(root: Path) -> Path:
    return Path(root) / ".mentat" / "loops.jsonl"


def _open(root: Path, mode: str):
    """The list itself, never through a link: a command can put one in its place, or in the place of its folder."""
    p = path_for(root)
    if os.open not in os.supports_dir_fd:  # Windows
        return open(p, mode, encoding="utf-8", errors="replace")
    folder = os.open(p.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        f = open(p.name, mode, encoding="utf-8", errors="replace",
                 opener=lambda name, flags: os.open(name, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o666, dir_fd=folder))
    finally:
        os.close(folder)
    if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
        f.close()
        raise OSError(f"{p} is not a file")
    return f


def _append(root: Path, rec: dict) -> None:
    path_for(root).parent.mkdir(parents=True, exist_ok=True)
    with _open(root, "a") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")


def _whole(rec: dict) -> bool:
    return (all(isinstance(rec.get(k), str) for k in ("id", "state", "kind", "why")) and isinstance(rec.get("probe") or {}, dict)
            and all(type(rec.get(k, 0)) in (int, float) for k in ("deadline", "opened_at")))


def load(root: Path) -> dict[str, dict]:
    """Replay the file: id -> latest record. Unreadable lines are skipped, not fatal."""
    out: dict[str, dict] = {}
    try:
        with _open(root, "r") as f:
            lines = f.read().splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict) and isinstance(rec.get("id"), str):
            out[rec["id"]] = {**out.get(rec["id"], {}), **rec}
    return {k: r for k, r in out.items() if _whole(r)}


def open_loop(root: Path, kind: str, why: str, deadline: float, probe: dict | None = None,
              on_done: str = "", session: str = "", now: float | None = None,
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
                   "prs": [int(x) for x in prs or []]})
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
            if not p.is_file():
                return "open"
            with open(p, errors="replace") as f:
                txt = f.read(100).strip()
            return "failed" if txt.lstrip("-").isdigit() and int(txt) != 0 else "done"
        if t == "pid":
            try:
                os.kill(int(probe["pid"]), 0)
            except ProcessLookupError:
                return "done"
            except PermissionError:
                pass
            return "open"
    except (KeyError, TypeError, ValueError, OSError):
        return "stale"
    return "stale"


def poll(root: Path, now: float | None = None) -> list[dict]:
    """Probe every open loop once. Returns the loops whose state changed."""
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
        _set(root, rec["id"], state=st, closed_at=now)
        changed.append({**rec, "state": st})
    return changed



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
    return "Open loops / uncollected:\n" + "\n".join("".join(c if c.isprintable() else " " for c in row) for row in rows)


def _ago(secs: float) -> str:
    m = int(abs(secs) // 60)
    s = f"{m // 60}h{m % 60:02d}m" if m >= 60 else f"{m}m"
    return f"in {s}" if secs >= 0 else f"{s} ago"
