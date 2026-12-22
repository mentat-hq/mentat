"""Spend plans for rented GPUs: an agent proposes, the person approves, only then vast.py rents.

Person's rule (Dec 18): agents decide when testing needs money, but nothing is rented until the person has
reviewed a plan (what runs, which cards, how many boxes, per-box cap and hours, total ceiling, credit,
finish time) and said yes. `vast.py plan ...` writes the plan and prints it with an id; `vast.py run` refuses
without `--approve <id>` (or MENTAT_VAST_PLAN=<id>) and checks the run against it. An agent passes the id only
after the person approved that exact plan in words. This is a process gate with an audit trail, not a lock.

The id is a hash of everything the person saw, so editing the saved plan voids it. One plan covers several
runs and their relaunches (a box that crashes at launch can be started again) while the money committed under
it stays within its ceiling: finished runs count what they cost, running ones count their full cap, and a run
whose process died without recording a cost counts its full cap.

Pure functions here (no vastai calls) so tests can drive them; vast.py does the I/O.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import time
from contextlib import contextmanager
from pathlib import Path

PLANS = Path.home() / ".cache" / "mentat-bench" / "plans"
# Pre-approval (person, Dec 22): a plan whose ceiling is AUTO_CAP or less runs without asking; its spend is reported
# after. Anything bigger needs the person's yes. There is no weekly cap: the prepaid Vast credit is the ceiling, so
# auto top-up must stay off. MENTAT_VAST_WEEKLY=N puts a weekly cap (Monday 00:00 America/New_York) back.
WEEKLY = float(os.environ.get("MENTAT_VAST_WEEKLY") or "inf")
AUTO_CAP = 5.0
WEEK_TZ = "America/New_York"
# The ledger starts here (person, Dec 19: the earlier $10.27 was setup; tonight's laptop-suite runs count). The first
# budget period runs from it to Monday Dec 28 00:00 ET; after that, weeks are Monday to Monday.
LEDGER_START = 1797650100  # 2026-12-19 03:15 UTC = Dec 18 22:15 ET
TTL_H = 24  # an unused approval goes stale: credit, prices and the reason change
BOUND = ("why", "what", "tier", "prefix", "cap", "hours", "boxes", "ceiling", "model", "interruptible", "created")
BOUND_IF_SET = ("tasks", "ttl_h", "auto")  # newer fields: bound when present, so plans made before them keep their ids


def plan_id(p: dict) -> str:
    keys = BOUND + tuple(k for k in BOUND_IF_SET if p.get(k) is not None)
    blob = json.dumps({k: p.get(k) for k in keys}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:10]


def make_plan(*, why: str, what: str, tier: str, prefix: str, cap: float, hours: float, boxes: int,
              ceiling: float | None, model: str, interruptible: bool, commit: str, credit: float,
              reserve: float, price: float | None, dl_cost: float, now: float, tasks: int | None = None,
              fit: dict | None = None, ttl_h: float | None = None, auto: bool = False) -> tuple[dict | None, str]:
    """Returns (plan, "") or (None, reason it can't be proposed). `fit` is guards.check_cap's numbers for
    `tasks` tasks per box: what past runs say a box needs, so the likely cost is a measured one. `ttl_h` (bound
    into the id) keeps the approval open longer than TTL_H, for the weekly eval batch the person approves later."""
    if not why.strip() or not what.strip():
        return None, "say why the run needs money (--why) and what runs (--what)"
    if cap <= 0 or hours <= 0 or boxes < 1:
        return None, "--cap and --hours must be > 0 and --boxes >= 1"
    ceiling = round(cap * boxes if ceiling is None else ceiling, 2)
    if ceiling < cap:
        return None, f"ceiling ${ceiling} is below one box's cap ${cap}"
    if credit - ceiling < reserve:
        return None, (f"ceiling ${ceiling} would leave less than the ${reserve} reserve of the ${credit:.2f} credit; "
                      f"lower --cap/--boxes/--ceiling")
    p = {"why": why.strip(), "what": what.strip(), "tier": tier, "prefix": prefix, "cap": cap, "hours": hours,
         "boxes": boxes, "ceiling": ceiling, "model": model, "interruptible": interruptible,
         "created": round(now), "expires": round(now + (ttl_h or TTL_H) * 3600), "commit": commit, "credit": round(credit, 2),
         "price": price, "likely": None if price is None else round(min(ceiling, (price * hours + dl_cost) * boxes), 2)}
    if tasks:
        p["tasks"] = tasks
    if ttl_h:
        p["ttl_h"] = ttl_h
    if auto:  # pre-approved (vast.py checks auto_ok before setting it)
        p["auto"] = True
    if fit:
        p["fit"] = fit
        if price is not None:  # measured setup + tasks, no margin: what a box most likely costs
            secs = fit["m_setup_s"] + min(tasks or 0, fit["fit"]) * fit["m_task_s"]
            p["likely"] = round(min(ceiling, (price * secs / 3600 + dl_cost) * boxes), 2)
    p["id"] = plan_id(p)
    return p, ""


def auto_rule() -> str:
    """The pre-approval rule in words, for plans, help and batch issues."""
    return f"${AUTO_CAP:.0f} or less" + ("" if WEEKLY == float("inf") else f", inside the ${WEEKLY:.0f}/week budget")


def render(p: dict) -> str:
    """The text an agent posts for the person, as is."""
    end = p["created"] + p["hours"] * 3600
    f = p.get("fit")
    if p.get("likely") is None:
        likely = "unknown (no matching offer right now)"
    elif f:
        likely = (f"~${p['likely']:.2f} (best offer now ${p['price']:.3f}/h; {f['m_source']} from {f['m_runs']} past "
                  f"run(s): setup {f['m_setup_s'] // 60} min + {f['m_task_s'] // 60} min per task)")
    else:
        likely = (f"~${p['likely']:.2f} (cheapest offer now ${p['price']:.3f}/h x {p['hours']} h x {p['boxes']} box(es), "
                  f"plus download)")
    fits = []
    if f:
        fits = [f"- Per box it fits ~{f['fit']} of {f['tasks']} task(s)"
                + (" (all of them)" if f["fit"] >= f["tasks"] else
                   f": NOT all; a full run needs cap ${f['need_cap']:.2f} and {f['need_hours']} h")]
    head = (f"GPU rental plan {p['id']} (pre-approved: {auto_rule()})"
            if p.get("auto") else f"GPU rental plan {p['id']} (nothing is rented until you approve it)")
    return "\n".join([
        head,
        f"- Why: {p['why']}",
        f"- What runs: {p['what']} (model {p['model']}, mentat {p['commit'][:7]}, run names {p['prefix']}*)",
        f"- Cards: tier {p['tier']}, {'interruptible (bid)' if p['interruptible'] else 'on-demand'}, "
        f"up to {p['boxes']} box(es) at once",
        f"- Per box: cap ${p['cap']:.2f}, at most {p['hours']} h, then destroyed",
        f"- Total ceiling: ${p['ceiling']:.2f}, relaunches included",
        f"- Likely cost: {likely}",
        *fits,
        f"- Credit now: ${p['credit']:.2f}",
        f"- Results by: {time.strftime('%H:%M %Z', time.localtime(end))} "
        f"({time.strftime('%H:%M', time.gmtime(end))} UTC) at the latest if started now",
        f"- Approval expires: {time.strftime('%b %d %H:%M %Z', time.localtime(p['expires']))}",
    ])


def save(p: dict, root: Path | None = None) -> Path:
    root = root or PLANS
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"{p['id']}.json"
    path.write_text(json.dumps(p, indent=1))
    return path


def load(pid: str, root: Path | None = None) -> tuple[dict | None, str]:
    root = root or PLANS
    path = root / f"{pid}.json"
    if not path.exists():
        return None, f"no plan {pid} in {root}; make one with `vast.py plan ...` and get it approved"
    p = json.loads(path.read_text())
    if plan_id(p) != pid:
        return None, f"plan {pid} was edited after it was made; make a new plan and get it approved"
    return p, ""


def check_run(p: dict, *, tier: str, run: str, cap: float, hours: float, model: str, interruptible: bool,
              now: float) -> list[str]:
    """What in this run is outside the approved plan (empty = fine)."""
    bad = []
    expires = p["created"] + p["ttl_h"] * 3600 if p.get("ttl_h") else p["expires"]  # a bound ttl wins over edits
    if now > expires:
        bad.append(f"plan {p['id']} expired {time.strftime('%b %d %H:%M', time.localtime(expires))}")
    if tier != p["tier"]:
        bad.append(f"tier {tier} is not the plan's {p['tier']}")
    if not run.startswith(p["prefix"]):
        bad.append(f"run name {run} does not start with the plan's {p['prefix']}")
    if cap > p["cap"]:
        bad.append(f"cap ${cap} is above the plan's per-box ${p['cap']}")
    if hours > p["hours"]:
        bad.append(f"{hours} h is above the plan's {p['hours']} h")
    if model != p["model"]:
        bad.append(f"model {model} is not the plan's {p['model']}")
    if interruptible != p["interruptible"]:
        bad.append("interruptible differs from the plan")
    return bad


# ---------------------------------------------------------------- launches under a plan

def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


@contextmanager
def _locked(pid: str, root: Path):
    root.mkdir(parents=True, exist_ok=True)
    with (root / f"{pid}.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state_path = root / f"{pid}.state.json"
        state = json.loads(state_path.read_text()) if state_path.exists() else {"launches": []}
        yield state
        state_path.write_text(json.dumps(state, indent=1))


def committed(p: dict, launches: list[dict], alive=pid_alive) -> tuple[float, int]:
    """(dollars committed under the plan, boxes running now)."""
    money, running = 0.0, 0
    for x in launches:
        if x.get("ended"):
            money += float(x.get("cost") or 0)
        elif alive(int(x["pid"])):
            money += float(x["cap"])
            running += 1
        else:  # died without recording: assume the worst
            money += float(x["cap"])
    return round(money, 4), running


def reserve(p: dict, *, run: str, cap: float, pid: int, now: float, root: Path | None = None,
            alive=pid_alive) -> str:
    """Record a launch if it fits the plan; returns "" or why not."""
    root = root or PLANS
    with _locked(p["id"], root) as state:
        money, running = committed(p, state["launches"], alive)
        if running >= p["boxes"]:
            return f"plan {p['id']} already has {running} of {p['boxes']} box(es) running"
        if money + cap > p["ceiling"] + 1e-9:
            return (f"plan {p['id']}: ${money:.2f} committed + this ${cap:.2f} cap would pass the "
                    f"${p['ceiling']:.2f} ceiling; a bigger budget needs a new approved plan")
        state["launches"].append({"run": run, "cap": cap, "pid": pid, "started": round(now)})
    return ""


def update(pid_plan: str, pid: int, root: Path | None = None, **fields) -> None:
    root = root or PLANS
    with _locked(pid_plan, root) as state:
        for x in reversed(state["launches"]):
            if x["pid"] == pid and not x.get("ended"):
                x.update(fields)
                return


def summary(p: dict, root: Path | None = None, alive=pid_alive) -> str:
    root = root or PLANS
    path = root / f"{p['id']}.state.json"
    launches = json.loads(path.read_text())["launches"] if path.exists() else []
    money, running = committed(p, launches, alive)
    spent = sum(float(x.get("cost") or 0) for x in launches if x.get("ended"))
    return (f"{p['id']}  {p['prefix']:<16} {len(launches)} launch(es), {running} running, "
            f"spent ${spent:.2f}, committed ${money:.2f} of ${p['ceiling']:.2f}")


# ---------------------------------------------------------------- weekly spend

def week_start(now: float, tz: str = WEEK_TZ) -> float:
    """Epoch seconds of the latest Monday 00:00 in `tz`."""
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    def monday(t: float) -> datetime:
        d = datetime.fromtimestamp(t, ZoneInfo(tz))
        return (d - timedelta(days=d.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    first_end = (monday(LEDGER_START) + timedelta(days=14)).timestamp()
    if LEDGER_START <= now < first_end:
        return float(LEDGER_START)
    return monday(now).timestamp()


def close(pid_plan: str, root: Path | None = None) -> None:
    """Mark a plan finished: from now on the week's total counts what it spent, not its ceiling."""
    with _locked(pid_plan, root or PLANS) as state:
        state["closed"] = True


def week_spend(now: float, root: Path | None = None, alive=pid_alive, skip: str = "") -> dict:
    """What this week has spent and holds: every launch started this week counts its cost (or its full cap while
    running or dead without a cost), and an open pre-approved plan holds its whole ceiling until it expires or is
    closed, so two small plans can't both count on the same money. `skip`: a plan id to leave out."""
    root = root or PLANS
    start = week_start(now)
    spent = held = 0.0
    rows = []
    for f in sorted(root.glob("*.json")) if root.exists() else []:
        if f.name.endswith(".state.json"):
            continue
        p = json.loads(f.read_text())
        if p.get("id") == skip:
            continue
        sp = root / f"{p['id']}.state.json"
        state = json.loads(sp.read_text()) if sp.exists() else {"launches": []}
        launches = [x for x in state["launches"] if x.get("started", 0) >= start]
        money, _ = committed(p, launches, alive)
        expires = p["created"] + p["ttl_h"] * 3600 if p.get("ttl_h") else p["expires"]
        hold = 0.0
        if p.get("auto") and p["created"] >= start and not state.get("closed") and now <= expires:
            hold = max(0.0, p["ceiling"] - money)
        if money or hold:
            rows.append({"plan": p["id"], "prefix": p["prefix"], "auto": bool(p.get("auto")),
                         "committed": round(money, 2), "held": round(hold, 2)})
        spent += money
        held += hold
    return {"week_start": start, "committed": round(spent, 2), "held": round(held, 2),
            "left": round(WEEKLY - spent - held, 2), "rows": rows}


def auto_ok(ceiling: float, week: dict) -> str:
    """"" if a plan with this ceiling is pre-approved, else why the person has to approve it."""
    if ceiling > AUTO_CAP + 1e-9:
        return f"ceiling ${ceiling:.2f} is above the ${AUTO_CAP:.2f} pre-approved size"
    if ceiling > week["left"] + 1e-9:
        return f"only ${max(week['left'], 0):.2f} of the ${WEEKLY:.2f} weekly budget is left"
    return ""


def week_text(week: dict) -> str:
    from datetime import datetime
    day = datetime.fromtimestamp(week["week_start"]).strftime("%b %d %H:%M")
    left = "no weekly cap" if WEEKLY == float("inf") else f"${week['left']:.2f} of ${WEEKLY:.2f} left"
    lines = [f"Week from {day}: ${week['committed']:.2f} spent or running, ${week['held']:.2f} held by open "
             f"pre-approved plans, {left}"]
    lines += [f"- {r['plan']} {r['prefix']}{' (pre-approved)' if r['auto'] else ''}: ${r['committed']:.2f}"
              + (f" + ${r['held']:.2f} held" if r["held"] else "") for r in week["rows"]]
    return "\n".join(lines)


# ---------------------------------------------------------------- account watch

TOPUP_MIN = 5.0  # a credit rise this big between two samples is a top-up


def watch_flags(samples: list[dict], week: dict, others: list[dict], slack: float = 1.0) -> list[tuple[str, str]]:
    """(key, text) warnings from hourly credit samples ({"t", "credit"}) this week: any top-up, or the
    account's credit falling by more than mentat-bench launches account for (spend outside the plans), or boxes
    on the account that aren't mentat-bench ones. The key dedupes a warning within the week."""
    start = week["week_start"]
    rows = sorted((x for x in samples if x["t"] >= start), key=lambda x: x["t"])
    topups, drop = [], 0.0
    for a, b in zip(rows, rows[1:]):
        d = b["credit"] - a["credit"]
        if d >= TOPUP_MIN:
            topups.append(round(d, 2))
        elif d < 0:
            drop -= d
    flags = []
    if topups:  # credit is the ceiling, so the person should see every top-up
        flags.append((f"topups-{len(topups)}", f"{len(topups)} top-up(s) this week (${sum(topups):.2f}). If you "
                      f"didn't add it, Vast auto top-up is on: switch it off, prepaid credit is the ceiling"))
    if drop > week["committed"] + slack:
        flags.append((f"outside-{int(drop - week['committed'])}", f"credit fell ${drop:.2f} this week but mentat-bench "
                      f"runs account for ${week['committed']:.2f}: spend outside the plans?"))
    for i in others:
        flags.append((f"box-{i.get('id')}", f"instance {i.get('id')} ({i.get('label') or 'no label'}, "
                      f"{i.get('gpu_name')}) is on the account and isn't a mentat-bench box"))
    return flags


# ---------------------------------------------------------------- leftovers

def reaper_iids(proc: Path = Path("/proc")) -> set[int]:
    """Instance ids that a live `vast*.py reap <iid> ...` watchdog (any copy of the script) is guarding."""
    got: set[int] = set()
    for d in proc.glob("[0-9]*"):
        try:
            argv = (d / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        argv = [a.decode(errors="replace") for a in argv]
        for i, a in enumerate(argv[:-1]):
            if a == "reap" and i and "vast" in argv[i - 1]:
                try:
                    got.add(int(float(argv[i + 1])))
                except ValueError:
                    pass
    return got


def orphans(insts: list[dict], guarded: set[int], label: str, now: float, grace: float = 600) -> list[dict]:
    """mentat-bench instances nobody watches any more: no live reaper or run owns them, and older than
    `grace` seconds (a box rented a moment ago gets its reaper right after). Unknown age is left alone."""
    out = []
    for i in insts:
        if not str(i.get("label") or "").startswith(label) or int(i["id"]) in guarded:
            continue
        start = i.get("start_date")
        if start is None or now - float(start) < grace:
            continue
        out.append(i)
    return out
