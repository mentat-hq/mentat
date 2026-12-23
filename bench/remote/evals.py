#!/usr/bin/env python3
"""Hands-off rental evals: a queue of GitHub issues, one weekly approval, a timer that runs them. Dev tooling on odin.

    python3 bench/remote/evals.py queue                 # the eval issues and whether each is runnable
    python3 bench/remote/evals.py bundle [--post]       # this week's plans; --post opens the batch issue
    python3 bench/remote/evals.py tick                  # (timer) run an approved batch, sweep, comment results
    python3 bench/remote/evals.py status                # batches and where each eval stands

The queue: open issues of Type "Eval" opened by the repo owner, each with a fenced spec block (the last one in the
body or in an owner comment wins, so a comment updates it):

    ```eval
    tier: high          # vast.py tier (default high)
    cap: 2              # dollars per box (default 2, the per-plan default)
    hours: 2            # wall clock per box (default 2)
    tasks: 10           # optional: plan --tasks, refused if the cap can't finish them
    model: gemma4:12b
    interruptible: no
    args: --review-eval nemotron-3-nano:4b --repeat 3 --fixup   # vast.py run options (allowlisted)
    bench: --only a,b   # run.py arguments (after --)
    blocked: needs PR 317 (the twin tier)                       # any text: skipped until removed
    ```

The approval: each Monday `bundle --post` makes one `vast.py plan` per runnable eval (cheapest first,
up to `--budget N` if given) and opens one "Eval batch" issue with every plan's text. A plan of $5 or
less (`vast.py plan --auto`, bench/remote/plan.py) is pre-approved and runs without asking; its spend is
posted after. Bigger ones wait for one 👍 reaction on the batch issue (👎 or closing it drops them). The plans get
a 7-day approval window, and their ids bind what the issue shows.

The runs: the hourly `tick` runs the pre-approved plans, and the rest once approved, one box at a time through `vast.py run`, which
keeps every guard (reserve, per-box cap, 90% wind-down, reaper, destroy). Then `vast.py sweep`, a comment with the
results and cost on each eval issue, and a summary on the batch issue. No Claude session watches any of it; a
later session scores the results from the comments. An eval re-enters the queue only when its spec changes.

Talks to GitHub through the `gh` login and to Vast through vast.py. Uses no local GPU.
"""

from __future__ import annotations

import argparse
import calendar
import fcntl
import hashlib
import json
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vast import TIERS  # noqa: E402 - sits next to this file; importing it calls nothing
import plan as plans  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = "mentat-hq/mentat"
OWNER = "reshdesu"  # approver login, not the repo owner; only the owner's issues and comments can put work (and money) in the queue
STATE = Path.home() / ".cache" / "mentat-bench" / "evals"
RESULTS = Path.home() / ".cache" / "mentat-bench" / "results"
MAX_CAP = 10.0  # most dollars one eval's spec may ask for
PER_PLAN = 2.0  # default cap per eval
TTL_H = 7 * 24  # the batch can be approved any time in its week
MARK = "<!-- mentat-eval-batch -->"
DEFAULTS = {"tier": "high", "cap": PER_PLAN, "hours": 2.0, "tasks": None, "model": "gemma4:12b",
            "interruptible": False, "args": "", "bench": "", "blocked": ""}
# vast.py run options a spec may pass, and whether each takes a value. Anything else is refused.
RUN_OPTS = {"--only": True, "--review-eval": True, "--repeat": True, "--fixup": False, "--sync-every": True,
            "--engine": True}


def log(msg: str) -> None:
    print(f"[{time.strftime('%F %T')}] {msg}", flush=True)


# ---------------------------------------------------------------- specs (pure)

def spec_block(texts: list[str]) -> str | None:
    """The last ```eval block in these texts (issue body first, then owner comments in order)."""
    found = None
    for t in texts:
        for m in re.finditer(r"```eval[^\n]*\n(.*?)```", t or "", re.S):
            found = m.group(1)
    return found


def parse_spec(block: str | None) -> tuple[dict | None, str]:
    """(spec, "") or (None, why it can't run)."""
    if block is None:
        return None, "no ```eval block"
    s = dict(DEFAULTS)
    for line in block.splitlines():
        line = re.sub(r"\s+#.*$", "", line).strip()
        if not line:
            continue
        k, sep, v = line.partition(":")
        k, v = k.strip().lower(), v.strip()
        if not sep or k not in DEFAULTS:
            return None, f"unknown line {line!r}"
        try:
            if k in ("cap", "hours"):
                s[k] = float(v)
            elif k == "tasks":
                s[k] = int(v) if v else None
            elif k == "interruptible":
                s[k] = v.lower() in ("yes", "true", "1", "on")
            else:
                s[k] = v
        except ValueError:
            return None, f"bad value for {k}: {v!r}"
    if s["tier"] not in TIERS:
        return None, f"tier {s['tier']} is not one of {', '.join(TIERS)}"
    if not (0 < s["cap"] <= MAX_CAP) or not (0 < s["hours"] <= 12):
        return None, f"cap must be in (0, {MAX_CAP}] and hours in (0, 12]"
    try:
        run_opts(s["args"]), shlex.split(s["bench"])
    except ValueError as e:
        return None, str(e)
    return s, ""


def run_opts(args: str) -> list[str]:
    """The spec's vast.py run options, checked against RUN_OPTS."""
    words, out, i = shlex.split(args), [], 0
    while i < len(words):
        w = words[i]
        if w not in RUN_OPTS:
            raise ValueError(f"option {w} is not allowed in a spec (allowed: {', '.join(RUN_OPTS)})")
        out.append(w)
        if RUN_OPTS[w]:
            if i + 1 >= len(words):
                raise ValueError(f"{w} needs a value")
            out.append(words[i + 1])
            i += 1
        i += 1
    return out


def spec_hash(s: dict) -> str:
    return hashlib.sha256(json.dumps(s, sort_keys=True).encode()).hexdigest()[:10]


def prefix(num: int) -> str:
    return f"eval{num}-"


def plan_cmd(num: int, title: str, s: dict, auto: bool = False) -> list[str]:
    what = f"#{num}: " + " ".join(x for x in (s["args"], ("run.py " + s["bench"]) if s["bench"] else "") if x)
    cmd = ["plan", "--why", f"eval #{num}: " + re.sub(r"^eval:\s*", "", title, flags=re.I), "--what", what if what != f"#{num}: " else f"#{num}: run.py",
           "--tier", s["tier"], "--run", prefix(num), "--cap", str(s["cap"]), "--hours", str(s["hours"]),
           "--model", s["model"], "--ttl-hours", str(TTL_H)]
    if s["tasks"]:
        cmd += ["--tasks", str(s["tasks"])]
    if s["interruptible"]:
        cmd.append("--interruptible")
    return cmd + (["--auto"] if auto else [])


def run_cmd(item: dict, stamp: str) -> list[str]:
    s = item["spec"]
    cmd = ["run", "--approve", item["plan"], "--tier", s["tier"], "--run", f"{prefix(item['issue'])}{stamp}",
           "--cap", str(s["cap"]), "--hours", str(s["hours"]), "--model", s["model"], *run_opts(s["args"])]
    if s["interruptible"]:
        cmd.append("--interruptible")
    bench = shlex.split(s["bench"])
    return cmd + (["--", *bench] if bench else [])


def fit_budget(items: list[dict], budget: float) -> tuple[list[dict], list[dict]]:
    """Cheapest caps first, until the budget is used: (in this batch, waits for next week)."""
    take, wait, used = [], [], 0.0
    for it in sorted(items, key=lambda x: (x["spec"]["cap"], x["issue"])):
        if used + it["spec"]["cap"] <= budget + 1e-9:
            take.append(it)
            used += it["spec"]["cap"]
        else:
            wait.append(it)
    return take, wait


def approval(reactions: list[dict], owner: str, since: float) -> str:
    """"yes", "no" or "" from the owner's reactions made after the batch was posted."""
    got = ""
    for r in reactions:
        if (r.get("user") or {}).get("login") != owner:
            continue
        when = calendar.timegm(time.strptime(r["created_at"], "%Y-%m-%dT%H:%M:%SZ"))
        if when + 60 < since:
            continue
        if r["content"] == "-1":
            return "no"  # a no anywhere wins
        if r["content"] == "+1":
            got = "yes"
    return got


def batch_body(take: list[dict], wait: list[dict], skipped: list[str]) -> str:
    ask = [x for x in take if not x.get("auto")]
    auto = [x for x in take if x.get("auto")]
    out = [MARK]
    if ask:
        out += [f"**React 👍 to approve the {len(ask)} plan(s) under \"Needs your 👍\" (up to "
                f"${sum(x['spec']['cap'] for x in ask):.2f}).** 👎 or closing this issue drops them.", ""]
    if auto:
        out += [f"{len(auto)} plan(s) are pre-approved ({plans.auto_rule()}) and start "
                "on the next hourly tick; their spend goes to the Rental spend ledger issue.", ""]
    out += ["Runs go one box at a time, each under its own cap with the 90% wind-down, and every box is destroyed "
            "after. Results are posted as a comment on each eval issue.", ""]
    for name, group in (("Needs your 👍", ask), ("Pre-approved", auto)):
        if group:
            out += [f"## {name}", ""]
        for x in group:
            out += [f"### #{x['issue']} {x['title']}", "```", x["text"], "```", ""]
    if wait:
        out += ["Waiting for next week (over budget): " + ", ".join(f"#{x['issue']}" for x in wait), ""]
    if skipped:
        out += ["Not planned:", *[f"- {s}" for s in skipped], ""]
    return "\n".join(out)


def result_comment(item: dict, dest: Path, code: int, logtail: str) -> str:
    meta = {}
    if (dest / "vast.json").exists():
        meta = json.loads((dest / "vast.json").read_text())
    cost = meta.get("cost")
    head = (f"Rental eval run `{dest.name}` (plan {item['plan']}): {meta.get('end') or f'exit {code}'}, "
            f"cost ${cost:.2f}" if isinstance(cost, (int, float)) else
            f"Rental eval run `{dest.name}` (plan {item['plan']}): exit {code}, nothing was rented")
    parts = [head + f" of the ${item['spec']['cap']:.2f} cap."]
    if meta.get("offer"):
        parts.append(f"Card: {meta['offer'].get('gpu_name')}, tasks done: {meta.get('tasks_done')}, "
                     f"box destroyed: {meta.get('destroyed')}.")
    for name in ("summary.md", "fixup.md"):
        if (dest / name).exists():
            parts += ["", f"**{name}**", "", (dest / name).read_text()[:25000]]
    if not any((dest / n).exists() for n in ("summary.md", "fixup.md")):
        parts += ["", "No summary was written. Last lines of the run log:", "```", logtail[-3000:], "```"]
    parts += ["", f"Full results on odin: `{dest}`. Scoring is left for the next Claude check-in."]
    return "\n".join(parts)


# ---------------------------------------------------------------- I/O

def gh(*args: str, stdin: str | None = None) -> str:
    r = subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise RuntimeError(f"gh {' '.join(args[:3])}: {r.stderr.strip()[:300]}")
    return r.stdout


def vast(args: list[str], logf: Path | None = None, timeout: float | None = None) -> tuple[int, str]:
    cmd = [sys.executable, str(HERE / "vast.py"), *args]
    if logf is None:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout + r.stderr
    with logf.open("a") as f:
        f.write(f"\n$ {shlex.join(cmd)}\n")
        f.flush()
        r = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, timeout=timeout)
    return r.returncode, logf.read_text()[-4000:]


def close_issue(num: int, comment: str) -> None:
    try:
        gh("issue", "comment", str(num), "--repo", REPO, "--body", comment)
        gh("issue", "close", str(num), "--repo", REPO)
    except RuntimeError as e:  # already closed by the person, or a hiccup: the state is what counts
        log(f"#{num}: {e}")


def load_state() -> dict:
    p = STATE / "state.json"
    return json.loads(p.read_text()) if p.exists() else {"evals": {}, "batches": []}


def save_state(st: dict) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = STATE / "state.json.tmp"
    tmp.write_text(json.dumps(st, indent=1))
    tmp.replace(STATE / "state.json")


def queue() -> list[dict]:
    """Open Eval issues by the owner, with the spec from the body and the owner's comments."""
    rows = json.loads(gh("issue", "list", "--repo", REPO, "--state", "open", "--search", "type:Eval",
                         "--limit", "100", "--json", "number,title,body,author,comments,url"))
    out = []
    for r in rows:
        if MARK in (r.get("body") or "") or (r.get("author") or {}).get("login") != OWNER:
            continue
        texts = [r.get("body") or ""] + [c["body"] for c in r.get("comments") or []
                                         if (c.get("author") or {}).get("login") == OWNER]
        spec, why = parse_spec(spec_block(texts))
        if spec and spec["blocked"]:
            spec, why = None, f"blocked: {spec['blocked']}"
        out.append({"issue": r["number"], "title": r["title"], "url": r["url"], "spec": spec, "why": why})
    return sorted(out, key=lambda x: x["issue"])


def pending(st: dict) -> list[dict]:
    return [b for b in st["batches"] if b["status"] in ("posted", "approved", "running")]


def cmd_queue(_a) -> int:
    st = load_state()
    for q in queue():
        done = st["evals"].get(str(q["issue"]), {})
        state = ("done" if q["spec"] and done.get("hash") == spec_hash(q["spec"]) else
                 "runnable" if q["spec"] else q["why"])
        print(f"#{q['issue']:<5} {state:<40} {q['title'][:60]}")
    return 0


def cmd_bundle(a) -> int:
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / "tick.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # never edit the state while a tick is running a box
        return bundle(a)


def bundle(a) -> int:
    st = load_state()
    live = pending(st)
    stale = live and all(b["status"] == "posted" and time.time() > b["posted"] + 6 * 86400 for b in live)
    if live and not stale and (not a.force or any(b["status"] != "posted" for b in live)):
        log(f"batch #{live[0]['issue']} is {live[0]['status']}; nothing bundled (--force replaces an unapproved one)")
        return 0
    subprocess.run(["git", "-C", str(HERE), "fetch", "-q", "origin", "main"], timeout=120)  # plans pin origin/main
    items, skipped = [], []
    for q in queue():
        if not q["spec"]:
            skipped.append(f"#{q['issue']}: {q['why']}")
        elif st["evals"].get(str(q["issue"]), {}).get("hash") == spec_hash(q["spec"]):
            continue  # ran already; a changed spec puts it back
        else:
            items.append(q)
    take, wait = fit_budget(items, a.budget)
    planned = []
    for x in take:
        auto = x["spec"]["cap"] <= plans.AUTO_CAP
        code, out = vast(plan_cmd(x["issue"], x["title"], x["spec"], auto), timeout=300) if auto else (1, "")
        if code:  # too big, or an optional weekly cap is used up: the same plan, for the person's 👍
            auto = False
            code, out = vast(plan_cmd(x["issue"], x["title"], x["spec"]), timeout=300)
        m = re.search(r"GPU rental plan (\w+) ", out)
        if code or not m:
            skipped.append(f"#{x['issue']}: plan refused: {out.strip().splitlines()[-1] if out.strip() else code}")
            continue
        text = re.split(r"\n\n\(For the agent|\n\n\(Pre-approved", out[m.start():])[0].strip()
        planned.append({**x, "plan": m.group(1), "text": text, "hash": spec_hash(x["spec"]), "auto": auto})
    body = batch_body(planned, wait, skipped)
    print(body)
    if not planned:
        log("no plan to approve this week")
        return 0
    if not a.post:
        log("dry run: --post opens the batch issue")
        return 0
    for b in pending(st):  # --force or last week's: the old batch is replaced; what didn't run is in this one
        b["status"] = "superseded"
        close_issue(b["issue"], "Superseded by a newer batch.")
    ask = sum(x["spec"]["cap"] for x in planned if not x["auto"])
    title = (f"Eval batch {time.strftime('%b %d')}: " + (f"approve with 👍 (up to ${ask:.2f})" if ask else
                                                          "pre-approved, running"))
    url = gh("issue", "create", "--repo", REPO, "--title", title, "--body-file", "-", stdin=body).strip()
    num = int(url.rstrip("/").split("/")[-1])
    st["batches"].append({"issue": num, "posted": time.time(), "status": "posted",
                          "items": [{k: x[k] for k in ("issue", "title", "plan", "spec", "hash", "auto")}
                                    for x in planned]})
    save_state(st)
    log(f"batch posted: {url}")
    return 0


def run_batch(b: dict, st: dict, approved: bool) -> None:
    """Run what may run: pre-approved items always, the rest once the batch is approved."""
    logf = STATE / f"batch-{b['issue']}.log"
    for item in b["items"]:
        if item.get("status") in ("done", "failed", "dropped", "expired") or not (item.get("auto") or approved):
            continue
        stamp = time.strftime("%m%d%H%M")
        item["status"], item["run"] = "running", f"{prefix(item['issue'])}{stamp}"
        save_state(st)
        log(f"#{item['issue']}: vast.py run under plan {item['plan']}")
        code, tail = vast(run_cmd(item, stamp), logf=logf, timeout=(item["spec"]["hours"] + 1) * 3600)
        vast(["sweep"], logf=logf, timeout=900)
        plans.close(item["plan"])  # the week's total now counts what it spent, not its ceiling
        dest = RESULTS / f"{item['run']}-vast-{item['spec']['tier']}"
        item["status"] = "done" if code == 0 else "failed"
        item["code"] = code
        st["evals"][str(item["issue"])] = {"hash": item["hash"], "run": item["run"], "code": code, "when": time.time()}
        save_state(st)
        try:
            gh("issue", "comment", str(item["issue"]), "--repo", REPO, "--body-file", "-",
               stdin=result_comment(item, dest, code, tail))
        except RuntimeError as e:
            log(f"#{item['issue']}: comment failed: {e}")
    if any(i.get("status") not in ("done", "failed", "dropped", "expired") for i in b["items"]):
        return  # waiting for the 👍 on the rest
    lines = [f"- #{i['issue']}: {i.get('status')} (`{i.get('run')}`)" for i in b["items"]]
    b["status"] = "done"
    save_state(st)
    close_issue(b["issue"], "Batch finished:\n" + "\n".join(lines))


def cmd_tick(_a) -> int:
    STATE.mkdir(parents=True, exist_ok=True)
    code, out = vast(["watch"], timeout=300)  # the account watch runs every hour, batch or not
    if code:
        log(f"watch failed: {out.strip()[-300:]}")
    with (STATE / "tick.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0  # a batch is running; the next tick checks again
        st = load_state()
        for b in pending(st):
            approved = b["status"] in ("approved", "running")
            if not approved:
                waiting = [i for i in b["items"] if not i.get("auto")]
                verdict = ""
                if waiting:
                    info = json.loads(gh("issue", "view", str(b["issue"]), "--repo", REPO, "--json", "state"))
                    reacts = json.loads(gh("api", f"repos/{REPO}/issues/{b['issue']}/reactions", "--paginate"))
                    verdict = "no" if info["state"] != "OPEN" else approval(reacts, OWNER, b["posted"])
                    if verdict == "" and time.time() > b["posted"] + TTL_H * 3600:
                        verdict = "expired"
                if verdict in ("no", "expired"):  # the pre-approved ones still run
                    for i in waiting:
                        i["status"] = "dropped" if verdict == "no" else "expired"
                elif verdict == "yes":
                    b["status"], b["approved"], approved = "approved", time.time(), True
                    gh("issue", "comment", str(b["issue"]), "--repo", REPO, "--body",
                       "Approved; running one box at a time.")
                save_state(st)
            run_batch(b, st, approved)
        save_state(st)
    return 0


def cmd_status(_a) -> int:
    st = load_state()
    for b in st["batches"][-5:]:
        print(f"batch #{b['issue']} {b['status']} posted {time.strftime('%b %d %H:%M', time.localtime(b['posted']))}")
        for i in b["items"]:
            print(f"   #{i['issue']} plan {i['plan']} {i.get('status', 'waiting')} {i.get('run', '')}")
    if not st["batches"]:
        print("no batches yet")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("queue")
    b = sub.add_parser("bundle")
    b.add_argument("--post", action="store_true", help="open the batch issue (default: print it only)")
    b.add_argument("--budget", type=float, default=float("inf"), help="most dollars this batch may plan (default: no limit)")
    b.add_argument("--force", action="store_true", help="replace a batch that is posted but not approved")
    sub.add_parser("tick")
    sub.add_parser("status")
    a = ap.parse_args()
    return {"queue": cmd_queue, "bundle": cmd_bundle, "tick": cmd_tick, "status": cmd_status}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
