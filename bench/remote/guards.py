"""Money guards for rented GPUs: what a run really costs, when to give up on a box, which box to pick.

Dec 18 lessons (the person asked how to stop wasting money): caps set too tight to finish a run, boxes that
spent 25 minutes downloading gemma before the first task, and boxes that died before their results were saved.
So:

- `measured()` reads what past runs actually cost (boot, setup with the model download, seconds per task),
  from the results folders vast.py leaves behind, and `need()` turns it into the cap and hours a plan needs.
  `vast.py plan --tasks N` refuses a cap that can't finish N tasks (or flags it with --partial-ok).
- `early_abort()` gives up on a box whose download crawls or that isn't ready to run tasks soon after ssh came
  up: destroying it then costs cents, keeping it costs the run.
- `expected_cost()` ranks offers by what the whole run costs on that host, download time and reliability
  included, not by the hourly price alone.
- `report()` is the after-run account: spent against the estimate, tasks done, dollars that bought nothing.

Pure functions only (no vastai, no ssh) so tests drive them; vast.py does the I/O.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

# Until a tier has measured runs. Setup = rent to first task (boot, apt, Ollama, model pull, uv sync, load).
PRIOR = {"setup_s": 900.0, "task_s": 600.0}
PRIOR_SUITE = {"repo": 600.0, "heldout": 480.0}  # held-out PR tasks take ~5-15 min each; don't pool with fast repo runs
MARGIN = 1.25  # a plan's cap covers the measured cost plus this much; run times vary task to task
BOOT_S = 150  # rent to ssh, typical
USUAL_GB = 15  # a run's download when nobody says: qwen3.8:27b-q3's billed median over 35 cards (Dec 24 2026)
PULL_MBPS = 44  # MB/s, the median of 56 real downloads; it hardly follows the advertised line, but can't exceed it
MIN_MBPS = 20.0  # MB/s: below this a pull of 15 GB takes > 12 min, and the box is dropped
READY_WITHIN = 720  # seconds from ssh up to ready for tasks (a good host needs ~5); past it the box is dropped


# ---------------------------------------------------------------- what past runs cost

def _summary_files(folder: Path) -> list[Path]:
    """summary.json at folder root, or one level down for --cells / --sweep runs."""
    root = folder / "summary.json"
    if root.exists():
        return [root]
    return sorted(folder.glob("*/summary.json"))


def finished_a_run(folder: Path) -> bool:
    """A decision test's rows, as far as they were copied from the box."""
    rows = folder / "rows.jsonl"  # there, but empty, from the start
    return rows.exists() and bool(rows.read_text(errors="replace").strip())


def kept(folder: Path) -> set[str]:
    """What a decision test needs to go on, on another box: its table, its start and the folders of the runs in the table."""
    done = set()
    for line in (folder / "rows.jsonl").read_text(errors="replace").splitlines():
        try:
            done.add(int(json.loads(line)["n"]))
        except (ValueError, LookupError, TypeError, OverflowError, RecursionError):  # cut off, or a line that marks a pair as void
            continue
    return {"rows.jsonl", "start.json", "plan.py"} | {
        f.name for f in folder.iterdir() if (m := re.match(r"(\d+)-", f.name)) and int(m[1]) in done}


def _infer_suite(meta: dict, task_ids: list[str]) -> str:
    if meta.get("suite") in ("heldout", "repo"):
        return str(meta["suite"])
    if any(tid.startswith("pr") and tid[2:].isdigit() for tid in task_ids):
        return "heldout"
    return "repo"


def row(meta: dict, folder: Path) -> dict:
    """One rented run as the guards see it: its vast.json plus the tasks its summary.json(s) say finished."""
    done, bench_s, task_ids = 0, 0.0, []
    for summary in _summary_files(folder):
        try:
            res = [r for r in json.loads(summary.read_text()).get("results", []) if r.get("end") != "stopped_zero"]
            done += len(res)
            bench_s += sum(float(r.get("wall_s") or 0) for r in res)
            task_ids.extend(str(r.get("id") or "") for r in res)
        except (OSError, ValueError, TypeError, AttributeError):  # the box wrote it: a bad one must not lose what the run cost
            pass
    offer = meta.get("offer") or {}
    return {"run": meta.get("run"), "tier": meta.get("tier"), "plan": meta.get("plan"), "gpu": offer.get("gpu_name"),
            "price": offer.get("_price"), "inet_down": offer.get("inet_down"), "setup_s": meta.get("setup_s"),
            "rented_s": meta.get("rented_s"), "cost": meta.get("cost"), "end": meta.get("end"),
            "tasks_done": done, "task_wall_s": round(bench_s), "aborted": meta.get("aborted"),
            "pull_mbs": meta.get("pull_mbs"), "suite": _infer_suite(meta, task_ids)}


def history(results: Path) -> list[dict]:
    """One row per rented run that left a vast.json (results/<run>-vast-<tier>/)."""
    rows = []
    for meta_path in sorted(results.glob("*-vast-*/vast.json")):
        try:
            m = json.loads(meta_path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if m.get("instance"):  # else it never rented
            rows.append(row(m, meta_path.parent))
    return rows


def _p75(xs: list[float]) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(0.75 * len(xs)))]


def measured(rows: list[dict], tier: str, suite: str | None = None) -> dict:
    """Setup seconds (75th percentile: plan for a slowish box) and seconds per task (whole bench time over
    tasks finished, so clone and check time count) for a tier (and optional suite), from past runs; the prior
    where there are none."""
    mine = [r for r in rows if r.get("tier") == tier]
    setups = [float(r["setup_s"]) for r in mine if r.get("setup_s")]
    timed = [r for r in mine if r.get("setup_s") and r.get("rented_s") and r.get("tasks_done")
             and (suite is None or r.get("suite", "repo") == suite)]
    task_prior = PRIOR_SUITE.get(suite, PRIOR["task_s"]) if suite else PRIOR["task_s"]
    out = {"setup_s": PRIOR["setup_s"], "task_s": task_prior, "runs": len(mine), "source": "prior"}
    if setups:
        out["setup_s"] = _p75(setups)
        if suite is None:
            out["source"] = "measured"
    if timed:
        out["task_s"] = sum(float(r["rented_s"]) - float(r["setup_s"]) for r in timed) / sum(
            int(r["tasks_done"]) for r in timed)
        out["source"] = "measured"
    out["setup_s"], out["task_s"] = round(out["setup_s"]), round(out["task_s"])
    return out


def need(price: float, dl_cost: float, tasks: int, m: dict, margin: float = MARGIN) -> tuple[float, float]:
    """(dollars, hours) one box needs to set up and finish `tasks` tasks, with the margin."""
    secs = (m["setup_s"] + tasks * m["task_s"]) * margin
    return round(price * secs / 3600 + dl_cost, 2), round(secs / 3600, 2)


def tasks_that_fit(price: float, dl_cost: float, cap: float, hours: float, m: dict, margin: float = MARGIN) -> int:
    if price <= 0:
        return 0
    secs = min((cap - dl_cost) * 3600 / price, hours * 3600) / margin - m["setup_s"]
    return max(0, int(secs // max(1, m["task_s"])))


def check_cap(*, price: float | None, dl_cost: float, cap: float, hours: float, tasks: int, m: dict,
              partial_ok: bool) -> tuple[list[str], dict]:
    """Problems with a plan's per-box cap/hours for `tasks` tasks (empty = it can finish), and the numbers."""
    if price is None or tasks <= 0:
        return [], {}
    dollars, hrs = need(price, dl_cost, tasks, m)
    fit = tasks_that_fit(price, dl_cost, cap, hours, m)
    info = {"need_cap": dollars, "need_hours": hrs, "fit": fit, "tasks": tasks, **{f"m_{k}": v for k, v in m.items()}}
    bad = []
    if cap < dollars:
        bad.append(f"cap ${cap:.2f} is below the ~${dollars:.2f} {tasks} task(s) need")
    if hours < hrs:
        bad.append(f"{hours} h is below the ~{hrs} h {tasks} task(s) need")
    if bad and not partial_ok:
        bad.append(f"it fits ~{fit} of {tasks} task(s) ({m['source']}: setup {m['setup_s'] // 60} min, "
                   f"{m['task_s'] // 60} min per task); raise --cap/--hours, lower --tasks, or pass --partial-ok")
        return bad, info
    return [], info


# ---------------------------------------------------------------- picking a host

def expected_cost(o: dict, run_hours: float, interruptible: bool = False, gb: float = USUAL_GB) -> float:
    """What the whole run costs on this offer: the bench time, plus the time to download `gb` (PULL_MBPS, or the
    host's advertised line if that is slower), plus the bandwidth fee on `gb`, over the chance the host holds up."""
    price = float(o["_price"])
    mbs = min(PULL_MBPS, max(1.0, float(o.get("inet_down") or 200)) / 8)  # inet_down is Mb/s; unknown = the search floor
    pull_s = gb * 1000 / mbs
    rel = float(o.get("reliability2") or o.get("reliability") or 0.95)
    if interruptible:
        rel *= 0.9  # a bid box can be taken back mid-run
    cost = price * (run_hours + (BOOT_S + pull_s) / 3600) + float(o.get("inet_down_cost") or 0) * gb
    return round(cost / max(0.5, min(1.0, rel)), 4)


# ---------------------------------------------------------------- watching setup

PROBE = ("cat /root/setup.rc 2>/dev/null || echo rc=; echo; grep -o 'PHASE [a-z]*' /root/setup.log | tail -1; "
         "echo bytes=$(du -c -s -B1 /root/.ollama/models /root/.cache/mentat /root/.local/share/mentat/models 2>/dev/null"
         " | tail -1 | cut -f1)")
# /root/.cache/mentat: mentat.sources downloads Docker Hub layers there before Ollama imports them (#412).
# /root/.local/share/mentat/models: `mentat engine get` writes llama.cpp's GGUF files there (engine.MODELS).


def parse_probe(out: str) -> dict:
    """{'rc': int|None, 'phase': str, 'bytes': int} from PROBE's output. du counts blocks on disk, so the
    sparse file Ollama preallocates for a pull shows what has really arrived."""
    st = {"rc": None, "phase": "", "bytes": 0}
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("rc=") and line[3:].lstrip("-").isdigit():
            st["rc"] = int(line[3:])
        elif line.startswith("PHASE "):
            st["phase"] = line[6:]
        elif line.startswith("bytes=") and line[6:].isdigit():
            st["bytes"] = int(line[6:])
    return st


def early_abort(samples: list[tuple[float, dict]], now: float, ssh_up: float, ready_within: float = READY_WITHIN,
                min_mbps: float = MIN_MBPS, window: float = 90) -> str:
    """Why to give up on this box now ("" = keep going). samples: (time, parse_probe result), oldest first.
    A pull is judged once, over its first `window` seconds. Later windows run into the checksum and the tool-call
    test, still phase "pull" but with nothing arriving, and got good hosts destroyed. A download that crawls or
    stalls after that is left to `ready_within`."""
    if now - ssh_up > ready_within:
        last = samples[-1][1] if samples else {}
        return (f"not ready {ready_within // 60:.0f} min after ssh came up (at {last.get('phase') or 'start'}, "
                f"{last.get('bytes', 0) / 1e9:.1f} GB of the model)")
    pulling = [(t, s) for t, s in samples if s.get("phase") == "pull"]
    end = next((i for i, (t, _) in enumerate(pulling) if t - pulling[0][0] >= window), None)
    if end:
        sizes = [s["bytes"] for _, s in pulling[:end + 1]]
        rate = (sizes[-1] - sizes[0]) / (pulling[end][0] - pulling[0][0]) / 1e6
        # Bytes shrink when a finished Docker Hub download is imported into Ollama and its cache file deleted:
        # that is progress, not a slow host. Flat at the end = a small model that is already here.
        shrank = any(b < a for a, b in zip(sizes, sizes[1:]))
        if rate < min_mbps and not shrank and sizes[-1] > sizes[-2]:
            return f"model download at {rate:.1f} MB/s (< {min_mbps:.0f}); a faster host is cheaper"
    return ""


def pull_rate(samples: list[tuple[float, dict]]) -> float | None:
    """Average MB/s over the whole pull, for the record."""
    pulling = [(t, s) for t, s in samples if s.get("phase") == "pull"]
    if len(pulling) < 2 or pulling[-1][0] <= pulling[0][0]:
        return None
    return round((pulling[-1][1]["bytes"] - pulling[0][1]["bytes"]) / (pulling[-1][0] - pulling[0][0]) / 1e6, 1)


# ---------------------------------------------------------------- after the run

def wasted(row: dict) -> float:
    """Dollars that bought no task result: all of it when no task finished, else the time after the last
    finished task (a task cut off by the cap or a dying box)."""
    cost = float(row.get("cost") or 0)
    rented = float(row.get("rented_s") or 0)
    if not row.get("tasks_done") or not rented:
        return round(cost, 4)
    used = float(row.get("setup_s") or 0) + float(row.get("task_wall_s") or 0)
    return round(cost * max(0.0, rented - used) / rented, 4) if rented > used * 1.05 else 0.0


def report(plan: dict, rows: list[dict]) -> tuple[str, dict]:
    """Spent against the plan's estimate, tasks finished, and what bought nothing, for one plan's runs."""
    spent = round(sum(float(r.get("cost") or 0) for r in rows), 4)
    done = sum(int(r.get("tasks_done") or 0) for r in rows)
    waste = round(sum(wasted(r) for r in rows), 4)
    aborted = [r for r in rows if r.get("aborted")]
    setups = [float(r["setup_s"]) for r in rows if r.get("setup_s")]
    est = plan.get("likely")
    facts = {"plan": plan.get("id"), "runs": len(rows), "spent": spent, "estimate": est, "tasks_done": done,
             "tasks_planned": (plan.get("tasks") or 0) * len({r.get("run") for r in rows}) or None,
             "wasted": waste, "aborted": len(aborted), "per_task": round(spent / done, 4) if done else None,
             "setup_s_max": round(max(setups)) if setups else None}
    lines = [f"Plan {plan.get('id')} ({plan.get('prefix')}*): {len(rows)} run(s), spent ${spent:.2f}"
             + (f" of ~${est:.2f} estimated ({(spent / est - 1) * 100:+.0f}%)" if est else ""),
             f"- Tasks finished: {done}" + (f" of {facts['tasks_planned']} planned" if facts["tasks_planned"] else "")
             + (f", ${spent / done:.3f} each" if done else ""),
             f"- Bought nothing: ${waste:.2f}" + (f" ({len(aborted)} box(es) dropped early)" if aborted else "")]
    lessons = []
    if est and spent > est * 1.25:
        lessons.append("cost ran over the estimate by more than 25%: the next plan uses these measured times")
    if setups and max(setups) > PRIOR["setup_s"]:
        lessons.append(f"slowest setup took {max(setups) / 60:.0f} min: early abort and host ranking should catch that")
    if spent and waste / spent > 0.2:
        lessons.append(f"{waste / spent:.0%} of the money bought no result")
    for r in rows:
        if r.get("aborted"):
            lessons.append(f"{r.get('run')}: dropped, {r['aborted']}")
    if lessons:
        lines.append("- Lessons: " + "; ".join(lessons))
    return "\n".join(lines), facts
