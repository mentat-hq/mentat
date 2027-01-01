#!/usr/bin/env python3
"""Run the self-hosting bench on a rented Vast.ai GPU, and always destroy the machine afterwards.

    python3 bench/remote/vast.py search --tier low                  # cheapest matching offers, rents nothing
    python3 bench/remote/vast.py plan --tier high --run screen- --boxes 3 --cap 1 --hours 2 \
        --why "screen 3 switches, own GPU is busy" --what "run.py --only a,b,c with each switch on"
                                                                    # prints a plan + id for the person; rents nothing
    python3 bench/remote/vast.py run --approve <id> --tier high --run screen-x --cap 1 --hours 2 -- --limit 1800
    python3 bench/remote/vast.py list                               # instances, plans, spend per run
    python3 bench/remote/vast.py report [PLAN_ID]                   # spent vs estimate, tasks done, waste
    python3 bench/remote/vast.py sweep                              # destroy mentat-bench boxes nothing watches any more
    python3 bench/remote/vast.py kill                               # destroy every mentat-bench instance (--all: every one)

Nothing rents without a plan the person approved (their rule, Dec 18): post the `plan` output as is, wait for
their yes, then pass its id to every `run` under it (or export MENTAT_VAST_PLAN=<id>). See bench/remote/plan.py.
Pre-approval (Dec 22): `plan --auto` is pre-approved when its ceiling is $5 or less. There is no weekly cap (the
prepaid credit is the ceiling); every run is posted, with the week so far, to the "Rental spend ledger" issue.
`vast.py week` shows the week; `vast.py watch` (hourly) flags any top-up or spend outside the plans there too. Anything bigger still needs the person's yes.

Needs `vastai set api-key` on this machine. The key never leaves it: the GPU box gets only the public mentat repo.
Results land in ~/.cache/mentat-bench/results/<run>-vast-<tier> (synced after every task and every few minutes, so a lost box
still leaves partial results). Remote GPUs need their own baseline: compare pass/fail with a local run, not timings.

Money guards (bench/remote/guards.py, Dec 18): `plan --tasks N` refuses a cap that past runs say can't finish N
tasks; offers are ranked by what the whole run costs on that host (download speed and reliability included);
a box whose model download crawls, or that isn't running tasks 10 min after ssh came up, is destroyed at once;
every run ends with a report (spent vs estimate, tasks done, dollars that bought nothing) kept in the ledger.

Four things destroy the machine, whatever happens: a finally/signal handler in this process, a detached
reaper process that outlives it (wall-clock deadline and dollar cap, checked through `vastai show instances`),
the same two checks in the main loop, and a watchdog on the box itself from the moment its container starts.
A run moves itself into its own systemd scope, so a kill of the app that started it doesn't take it along.
Many launchers share one API quota, so those checks read one cached listing with a shared backoff (listing()).
A 429 or an outage says nothing about a box: it never counts toward giving it up, and the cap and deadline still apply.
"""

from __future__ import annotations

import argparse
import ast
import base64
import contextlib
import fcntl
import functools
import json
import math
import os
import random
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import guards  # noqa: E402 - sits next to this file
import plan as plans  # noqa: E402

REPO_URL = "https://github.com/mentat-hq/mentat.git"
# Each GitHub run (.github/workflows/evals.yml) sets MENTAT_LAUNCHER=gh-<run id>: its boxes get a label of their own, so
# its `kill`, another run's and another machine's `sweep` never touch each other's boxes.
LAUNCHER = os.environ.get("MENTAT_LAUNCHER", "")
LABEL = f"mentat-{LAUNCHER}" if LAUNCHER else "mentat-bench"
BASE_IMAGE = "ubuntu:24.04"  # python 3.12 for the scripts here, uv brings mentat its own; mentat's llama.cpp build brings its own CUDA runtime
MIN_DISK_GB = 40  # the least a box is rented with; disk_gb() asks for more when the run downloads more
SYSTEM_GB = 13  # engine, checkout, venvs and system on a real card (Dec 24 2026: 40 rented, 27.0 free with no model)
RUN_GB = 7  # room for the runs themselves


PACKAGES_GB = 1  # apt, uv and the wheels, on top of the model files (Dec 24 2026 bills: 15.0 GB for a 14.07 GB model)
FALLBACK_GB = 14  # a model whose size can't be read (offline, not in mentat's list)
KEY = Path.home() / ".ssh" / "vast_bench"
RESULTS = Path.home() / ".cache" / "mentat-bench" / "results"
LOST_LOG = RESULTS.parent / "logs" / "vast-lost-output.log"  # output of runs whose terminal or parent went away
LEDGER = Path.home() / ".cache" / "mentat-bench" / "vast-spend.jsonl"  # one line per run: what it cost
RESERVE = 1.0  # dollars of credit no run may eat into (person's rule, Dec 18)
# Limits, so a cap never loses finished work: at WIND_DOWN of the cap (or of the hours) no new task starts and the
# one running may finish; at HARD this process pulls the results and destroys the box; the detached reaper only
# acts at the full cap or deadline, so it is a backstop that never races the final pull.
WIND_DOWN = 0.90
HARD = 0.97
HARD_SECS = 180  # this process stops this long before the deadline the reaper enforces


def limits(cap: float, started: float, deadline: float) -> dict:
    """Dollar and clock points for winding down and for the final pull, all inside the reaper's cap and deadline."""
    span = deadline - started
    return {"soft_cost": cap * WIND_DOWN, "hard_cost": cap * HARD,
            "soft_time": started + span * WIND_DOWN, "hard_time": deadline - min(HARD_SECS, span * (1 - HARD))}
COMMON = "num_gpus=1 reliability>0.99 inet_down>=200 rentable=true"
TIERS = {  # gpu_ram is in GB; a 4090 reports 23.99, so 23.5 means "24 GB"
    "high": "gpu_name in [RTX_4090,RTX_5090] gpu_ram>=23.5",  # a 5090 wins when its cost per run is lower
    "5090": "gpu_name=RTX_5090 gpu_ram>=31",  # 32 GB: room for a ~20 GB model at 32k
    "3090": "gpu_name=RTX_3090 gpu_ram>=23.5",  # the used-card value option against a 5090
    "4060ti": "gpu_name=RTX_4060_Ti gpu_ram>=15.5 cpu_ram>=30 cpu_ram<=70",  # like the maintainer's PC: 16 GB card, ~31 GB RAM
    "low": "gpu_name=RTX_3060 gpu_ram>=7.5",  # the 8 GB and 12 GB 3060s; the cheapest wins
    # For tests on the processor: 32 of its threads are 16 real cores. Any small card will do, it only has to pass the setup's check.
    # Cheap ones with a low fee per download, so that a small cap lasts for its test.
    "cores": "gpu_name in [RTX_3060,RTX_3060_Ti,RTX_3070,RTX_4060,RTX_4060_Ti] gpu_ram>=7.5 cpu_cores_effective>=32 inet_down>=500 "
             "inet_down_cost<=0.005 dph_total<=0.095",
}
# Relative LLM decode speed (tokens/s on the same model), 4090 = 1. Token generation is memory-bound, and a 5090
# has 1.79 TB/s against 1.01 TB/s; 1.5 is a conservative prior until a same-task run on both measures it.
SPEED = {"RTX 4090": 1.0, "RTX 5090": 1.5}
SSH_OPTS = ["-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR",
            "-o", "ConnectTimeout=20", "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=4", "-o", "BatchMode=yes"]


def log(msg: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    try:
        print(line, flush=True)
    except OSError:  # whoever read our output was killed: a box must not be lost over a log line
        with contextlib.suppress(OSError):
            LOST_LOG.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(LOST_LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
            os.dup2(fd, 1), os.dup2(fd, 2)
            print(line, flush=True)


def own_scope() -> None:
    """Re-run this command in a systemd scope of its own. systemd-oomd kills a whole control group at once: on Dec 23
    it stopped the Claude app and, inside its group, every launcher and reaper. Without a user systemd: no change."""
    if os.environ.get("MENTAT_OWN_SCOPE") or not shutil.which("systemd-run"):
        return
    os.environ["MENTAT_OWN_SCOPE"] = "1"
    cmd = ["systemd-run", "--user", "--scope", "--quiet", "--collect"]
    try:
        if subprocess.run([*cmd, "true"], capture_output=True, timeout=20).returncode:
            return
    except (OSError, subprocess.TimeoutExpired):
        return
    os.execvp(cmd[0], [*cmd, "--", sys.executable, os.path.abspath(__file__), *sys.argv[1:]])


class NoAnswer(RuntimeError):
    """An outage: a 5xx, a timeout or no connection. Like a 429 it says nothing about any box, and giving up can't
    help, because destroying goes through the same API (#690)."""


class RateLimited(NoAnswer):
    """Vast answered 429, or our turn to ask has not come. It says nothing about any box."""


def rate_limited(r: subprocess.CompletedProcess) -> bool:
    """On a 429 vastai exits 0 with the error on stderr. The bare digits prove nothing (an id, a price, a port),
    and neither does the text inside a good listing (a box's status_msg can quote Docker Hub's 429)."""
    said = (r.stderr + ("" if r.stdout.lstrip()[:1] in ("[", "{") else r.stdout))[-4000:]
    return any(x in said for x in ('"status_code": 429', "error 429", "429 Client Error", "Too Many Requests"))


def outage(r: subprocess.CompletedProcess) -> bool:
    """vastai exits 0 on a 5xx (see rate_limited) and dies with requests' traceback when it can't connect."""
    last = (r.stderr.strip().splitlines() or [""])[-1]
    return not r.stdout.strip() and bool(re.search(
        r'"status_code": 5\d\d|^(requests|urllib3)\.exceptions\.\w*(Connection|Timeout|SSL|Proxy|Protocol|Chunked)', last))


def vast(*args: str, check: bool = True, patient: bool = True) -> object:
    """patient=False is one quick try for periodic checks: `--retry 1` also turns off vastai's own retries."""
    cmd = ["vastai", *args, "--raw", *([] if patient else ["--retry", "1"])]
    for wait in (5, 15, 45, 90, 0) if patient else (0,):  # back off on 429, as many boxes poll at once
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        limited = rate_limited(r)
        if not wait or not limited:
            break
        time.sleep(wait)
    if limited:
        raise RateLimited(f"vastai {' '.join(args[:2])}: rate limited (429)")
    if outage(r):
        raise NoAnswer(f"vastai {' '.join(args[:2])}: no answer: {r.stderr.strip()[-200:]}")
    if r.returncode and check:
        raise RuntimeError(f"vastai {' '.join(args[:2])} failed: {(r.stderr or r.stdout).strip()[-400:]}")
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return r.stdout


def credit(patient: bool = True) -> float:
    if budget := os.environ.get("MENTAT_VAST_CREDIT"):  # this launcher's key may not read the account
        return float(budget)
    u = vast("show", "user", patient=patient)
    return float(u.get("credit", 0))


def instances(mine_only: bool = True, patient: bool = True) -> list[dict]:
    got = vast("show", "instances", patient=patient)
    if not isinstance(got, list):  # an API error page is not "no instances": callers must not read it as gone
        raise RuntimeError(f"vastai show instances: unexpected reply {str(got)[:200]}")
    return [i for i in got if not mine_only or str(i.get("label") or "").startswith(f"{LABEL}-")]


# Every launcher and reaper on this machine polls the same account (#683), so they share one listing.
CACHE = Path.home() / ".cache" / "mentat-bench" / "instances.json"
FIELDS = ("id", "label", "actual_status", "status_msg", "dph_total", "gpu_name", "start_date")
LIST_FRESH = 30  # seconds a shared listing answers without asking again
BACKOFF_MAX = 60  # for the one shared listing: at 300 a booting box stayed unseen while older launchers took the quota


def _read_cache() -> dict:
    try:
        got = json.loads(CACHE.read_text())
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def _write_cache(data: dict) -> None:
    """Atomic and mode 0600 (mkstemp). Best effort: a full disk must not fail a money check."""
    with contextlib.suppress(OSError):
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=CACHE.parent, prefix=CACHE.name)
        with os.fdopen(fd, "w") as f:
            json.dump(data, f)
        os.replace(tmp, CACHE)


def _num(cache: dict, key: str) -> float:
    return cache[key] if isinstance(cache.get(key), (int, float)) else 0


def _rows(cache: dict, since: float) -> list[dict] | None:
    """The cached rows if their fetch started at or after `since` (and not in the future: the clock jumped)."""
    return cache.get("rows") if since <= _num(cache, "at") <= time.time() else None


def _hold_back(cache: dict) -> None:
    left = _num(cache, "limited_until") - time.time()
    if 0 < left <= BACKOFF_MAX:  # further ahead than any backoff: the clock jumped
        raise RateLimited(f"vastai show instances: rate limited or down, next try in {left:.0f}s")


def _note_limit(cache: dict) -> None:
    """Hold every launcher's next question back: 30 s at first, then 30 to 60 s, uneven so as not to stay in step
    with another poller."""
    wait = min(max(2 * _num(cache, "backoff"), 30), BACKOFF_MAX)
    _write_cache({**cache, "backoff": wait, "limited_until": time.time() + random.uniform(30, wait)})


def _fetch(cache: dict) -> list[dict]:
    at = time.time()  # when the question was asked: a box rented after this may be missing from the answer
    try:
        rows = [{k: i[k] for k in FIELDS if k in i} for i in instances(mine_only=False, patient=False)]
    except (NoAnswer, subprocess.TimeoutExpired) as e:
        _note_limit(cache)
        if isinstance(e, NoAnswer):
            raise
        raise NoAnswer(f"vastai show instances: {e}") from e
    _write_cache({"at": at, "rows": rows, "backoff": 0, "limited_until": 0})
    return rows


def listing(since: float | None = None) -> list[dict]:
    """instances(mine_only=False) as shared by all launchers, only FIELDS kept, asked for at or after `since`
    (default: LIST_FRESH seconds ago). One process asks at a time."""
    want = time.time() - LIST_FRESH if since is None else since
    try:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        lock = CACHE.with_suffix(".lock").open("a")
    except OSError:
        return _fetch({})  # no lock file: check anyway
    with lock:
        for _ in range(20):
            mine = False
            with contextlib.suppress(BlockingIOError):
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                mine = True
            cache = _read_cache()
            if (rows := _rows(cache, want)) is not None:
                return rows
            _hold_back(cache)
            if mine:
                return _fetch(cache)
            time.sleep(1)  # someone else is asking: take their answer
    raise RateLimited("vastai show instances: another process is still asking")  # not this box's failure


def instance(iid: int) -> dict | None:
    """The box's row, or None only if a listing asked for after this call began lacks it: a cached one from
    before the box was rented must never read as gone."""
    asked = time.time()
    for since in (None, asked):
        for i in listing(since):
            if int(i["id"]) == iid:
                return i
    return None


def destroy(iid: int) -> bool:
    """Destroy and confirm it is gone; retried, because this is the step that must not fail."""
    for attempt in range(6):
        try:  # inside the try: vastai waits out a 429 itself, which can hit the timeout
            subprocess.run(["vastai", "destroy", "instance", str(iid), "-y"], capture_output=True, text=True, timeout=120)
            time.sleep(5)
            # asked directly: never the cache, and not held back by the shared backoff
            if all(int(i["id"]) != iid for i in instances(mine_only=False)):
                return True
        except Exception:  # noqa: BLE001 - API hiccup: try again
            pass
        time.sleep(10 * (attempt + 1))
    return False


_SHARED: set[float] = set()  # credit0 of runs that saw another box: their credit drop isn't theirs


def drop_unanswered(label: str) -> bool:
    """Vast never answered a rent request, so a box nobody watches may exist: destroy whatever carries its label."""
    for _ in range(30):
        time.sleep(60)
        try:
            return all([destroy(int(i["id"])) for i in instances() if i.get("label") == label])
        except Exception as e:  # noqa: BLE001 - still down
            log(f"can't check for a box labelled {label} yet: {e}")
    return False


def spent(inst: dict | None, started: float, dph: float, credit0: float, dl_cost: float = 0.0) -> float:
    """Dollars this run has cost: the larger of the hourly price times the time it has existed (plus the
    bandwidth estimate) and the drop in account credit. Vast bills in arrears, so the estimate leads."""
    if inst is not None:
        dph = float(inst.get("dph_total") or dph)
    est = dph * (time.time() - started) / 3600 + dl_cost
    try:
        # The credit drop is account-wide: with other boxes running it isn't this run's cost (Dec 18: six
        # parallel boxes each counted all six and stopped at their $1.2 cap after 20 minutes).
        # Vast bills in arrears, so a box that ran earlier in this run's life (another thread's, now gone) still
        # lowers the credit later (Dec 18: compact75 stopped at "$2.38" after $0.56 of its own). Once more than one
        # box was seen, the drop stays unusable for this run.
        # since=started: a listing from before this box was rented would count one box too few.
        if credit0 not in _SHARED and len(listing(since=started)) > 1:
            _SHARED.add(credit0)
        _hold_back(_read_cache())
        drop = credit0 - credit(patient=False) if credit0 not in _SHARED else 0.0
    except Exception:  # noqa: BLE001
        drop = 0.0
    return round(max(est, drop), 4)


# ---------------------------------------------------------------- what a run downloads

@functools.lru_cache(maxsize=None)
def model_gb(model: str) -> float:
    """The size of a model's files, from mentat's pinned manifests. Never stops or crashes a launch."""
    if model == "none":  # a test plan that brings its own model, or needs none
        return 0
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
        from mentat import engine
        return sum(layer["size"] for _, layer in engine._wanted(model).values()) / 1e9
    except Exception as e:  # noqa: BLE001
        log(f"can't read the size of {model} ({e}); counting {FALLBACK_GB} GB")
        return FALLBACK_GB


def setup_gb(a: argparse.Namespace) -> float:
    """GB the setup downloads: --model, each --pull model and the packages."""
    models = dict.fromkeys([a.model, *(getattr(a, "pull", "") or "").split(",")])
    return sum(model_gb(m) for m in models if m) + PACKAGES_GB


def download_gb(a: argparse.Namespace) -> float:
    """GB the whole run downloads: the setup's, plus what a test plan says it fetches itself (DOWNLOAD_GB)."""
    says = ladder_says(a.ladder, "DOWNLOAD_GB") if getattr(a, "ladder", None) else None
    return setup_gb(a) + (says if type(says) in (int, float) and says > 0 else 0)


def disk_gb(a: argparse.Namespace) -> int:
    """Disk to rent: the downloads, the system and room for the runs (Dec 24 2026: 27 GB were free for a 37 GB model)."""
    return max(MIN_DISK_GB, math.ceil(download_gb(a) + SYSTEM_GB + RUN_GB))


def ready_within(a: argparse.Namespace) -> float:
    """--ready-within, or else READY_WITHIN plus the time for a setup download beyond the usual size."""
    if (given := getattr(a, "ready_within", None)) is not None:
        return given
    extra = 0 if getattr(a, "install_test", False) else max(0, setup_gb(a) - guards.USUAL_GB)  # its setup has no model
    return guards.READY_WITHIN + extra * 1000 / guards.PULL_MBPS


# ---------------------------------------------------------------- offers

def offers(tier: str, interruptible: bool, hours: float, allow_cn: bool = False, limit: int = 8,
           avoid: tuple = (), gb: float = guards.USUAL_GB, disk: int = MIN_DISK_GB) -> list[dict]:
    # The tier last: when both name a field, vastai keeps the last one
    got = vast("search", "offers", f"{COMMON} {TIERS[tier]} disk_space>={disk}", "-t", "bid" if interruptible else "on-demand",
               "-o", "dph_total", "--limit", "40")
    got = [o for o in (got if isinstance(got, list) else [])
           if (allow_cn or not str(o.get("geolocation") or "").endswith(", CN"))  # GitHub and Docker Hub pulls crawl there
           and o.get("machine_id") not in [machine for machine, _ in avoid]]  # the hosts that just failed
    # And their places, if others have one: on Dec 24 four machines in one place lost their network on and off.
    got = [o for o in got if not o.get("geolocation") or o["geolocation"] not in [place for _, place in avoid]] or got
    for o in got:
        o["_price"] = (o["min_bid"] * 1.2 + o.get("storage_cost", 0) * disk / 730) if interruptible else o["dph_total"]
        # Cost per run, not per hour: a faster card finishes the same tasks sooner (person's call, Dec 18), and a
        # host with slow downloads spends paid minutes pulling the model first (guards.expected_cost).
        o["_speed"] = SPEED.get(str(o.get("gpu_name")), 1.0)
        o["_est"] = guards.expected_cost(o, hours / o["_speed"], interruptible, gb)
    return sorted(got, key=lambda o: o["_est"])[:limit]


def show_offers(rows: list[dict], hours: float) -> None:
    print(f"{'id':>9}  {'gpu':<9} {'GB':>3} {'$/h':>6} {'$/GB dl':>7} {'Mb/s dn':>7} {'est ' + str(hours) + 'h':>8}  "
          f"{'rel':>6}  where")
    for o in rows:
        print(f"{o['id']:>9}  {o['gpu_name']:<9} {round(o['gpu_ram'] / 1024):>3} {o['_price']:>6.3f} "
              f"{float(o.get('inet_down_cost') or 0):>7.4f} {float(o.get('inet_down') or 0):>7.0f} {o['_est']:>8.3f}  "
              f"{o.get('reliability2', o.get('reliability', 0)):>6.4f}  {o.get('geolocation')}")


# ---------------------------------------------------------------- ssh

def ensure_key() -> None:
    if not KEY.exists():
        KEY.parent.mkdir(mode=0o700, exist_ok=True)
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "mentat-bench", "-f", str(KEY)], check=True)
    if LAUNCHER:  # its Vast key may not change the account: attach_key gives this key to its own box only
        return
    pub = KEY.with_suffix(".pub").read_text().strip()
    have = vast("show", "ssh-keys")
    if not any(pub.split()[1] in str(k.get("public_key", k)) for k in (have if isinstance(have, list) else [])):
        vast("create", "ssh-key", pub, "-y")
        log("added ~/.ssh/vast_bench.pub to the Vast account (new instances get it)")


def attach_key(iid: int) -> bool:
    """vastai can exit 0 on an error, so only its own "success" counts."""
    try:
        said = str(vast("attach", "ssh", str(iid), KEY.with_suffix(".pub").read_text().strip(), check=False))
    except (NoAnswer, subprocess.TimeoutExpired) as e:
        said = str(e)
    ok = bool(re.search(r"success\W+true", said, re.IGNORECASE))
    log(f"ssh key {'attached' if ok else 'NOT attached'}: {said.strip()[:200]}")
    return ok


def ssh_target(iid: int) -> tuple[str, int] | None:
    """root@host and port, or None while Vast has not published them yet (a fresh box can show running first)."""
    _hold_back(_read_cache())  # ssh-url is a full listing on the same quota
    try:
        url = str(vast("ssh-url", str(iid), check=False, patient=False)).strip().strip('"')  # ssh://root@host:port
    except NoAnswer:
        _note_limit(_read_cache())
        raise
    host, _, port = url.removeprefix("ssh://").rpartition(":")
    return (host, int(port)) if host and port.isdigit() else None


def ssh(target: tuple[str, int], cmd: str, timeout: int = 600, quiet: bool = False) -> tuple[int, str]:
    host, port = target
    try:
        # Every call is a heartbeat for the on-box watchdog (WATCHDOG): if this launcher, its reaper and its PC all
        # die, the box destroys itself once the heartbeat goes stale.
        r = subprocess.run(["ssh", "-i", str(KEY), "-p", str(port), *SSH_OPTS, host, "touch /root/.hb 2>/dev/null; " + cmd],
                           capture_output=True, text=True, timeout=timeout)
        out = r.stdout + r.stderr
        code = r.returncode
    except subprocess.TimeoutExpired:
        code, out = 124, f"ssh timeout after {timeout}s"
    if not quiet and code:
        log(f"ssh exit {code}: {out.strip()[-600:]}")
    return code, out


OURS = ("vast.json", "status.json", "launcher.log", "reaper.log")  # written here: the box may not replace them


def pull(target: tuple[str, int], remote: str, dest: Path) -> None:
    host, port = target
    dest.mkdir(parents=True, exist_ok=True)
    e = " ".join(["ssh", "-i", shlex.quote(str(KEY)), "-p", str(port), *SSH_OPTS])
    try:
        subprocess.run(["rsync", "-az", "--no-links", "--chmod=u+rwX", *(f"--exclude=/{f}" for f in OURS), "--timeout=120", "-e", e, f"{host}:{remote}", str(dest) + "/"],
                       capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        log(f"rsync of {remote} timed out; the next sync retries")


def push(target: tuple[str, int], src: Path, remote: str) -> None:
    """A decision test's finished runs, onto the box that goes on with it."""
    host, port = target
    e = " ".join(["ssh", "-i", shlex.quote(str(KEY)), "-p", str(port), *SSH_OPTS])
    r = subprocess.run(["rsync", "-az", "--no-links", *(f"--include=/{f}{'/***' if (src / f).is_dir() else ''}" for f in sorted(guards.kept(src))),
                        "--exclude=*", "--mkpath", "--timeout=120", "-e", e, f"{src}/", f"{host}:{remote}"], capture_output=True, text=True, timeout=600, check=False)
    if r.returncode:
        raise Stop(f"could not copy the finished runs: {r.stderr[-200:].strip()}")


# On-box watchdog (#366, after the Dec 19 twin box kept billing): destroys the box from inside, through the
# per-instance key Vast puts in CONTAINER_API_KEY (it can only start, stop or destroy this one instance), past the
# deadline or when nothing has ssh'd in for STALE seconds. Args: deadline epoch, stale seconds.
WATCHDOG = r"""
LEFT=$1; STALE=$2; IDLE=${3:-2700}; UNTIL=${4:-9999999999}
exec 9>/root/.watchdog.lock; ! command -v flock >/dev/null || flock -n 9 || exit 0  # one per box
up() { cut -d. -f1 /proc/uptime; }  # monotonic: a clock change can't move the deadline
DEADLINE=$(( $(up) + LEFT ))
# progress: the newest of setup.log and any results summary; nothing new for IDLE s = a stuck box
prog() { ls -t --time-style=+%s -l /root/setup.log /root/results/*/summary.json /root/results/*/*/summary.json 2>/dev/null | awk 'NR==1{print $6}'; }
get() { v=$(printenv "$1"); [ -n "$v" ] || v=$(tr '\0' '\n' </proc/1/environ | sed -n "s/^$1=//p" | head -1); echo "$v"; }
ID=$(get CONTAINER_ID); KEY=$(get CONTAINER_API_KEY)
touch /root/.hb
echo "$(date +%T) watchdog: id=$ID key=$([ -n "$KEY" ] && echo yes || echo no) deadline=$DEADLINE stale=$STALE"
while sleep 30; do
  now=$(date +%s); hb=$(stat -c %Y /root/.hb 2>/dev/null || echo 0); pg=$(prog); pg=${pg:-$now}
  if [ "$(up)" -gt "$DEADLINE" ] || [ "$now" -gt "$UNTIL" ] || [ $((now - hb)) -gt "$STALE" ] || [ $((now - pg)) -gt "$IDLE" ]; then
    echo "$(date +%T) destroying: uptime=$(up) deadline=$DEADLINE heartbeat_age=$((now - hb)) progress_age=$((now - pg))"
    command -v curl >/dev/null || apt-get update -qq >/dev/null 2>&1; command -v curl >/dev/null || apt-get install -y -qq curl >/dev/null 2>&1
    curl -s -m 60 -X DELETE -H "Authorization: Bearer $KEY" "https://console.vast.ai/api/v0/instances/$ID/"; echo
    sleep 90
  fi
done
"""
WATCHDOG_STALE = 1800  # no ssh from the launcher for 30 min: launcher, reaper and their PC are all gone
WATCHDOG_MARGIN = 600  # past the launcher's deadline: the launcher and its reaper act first
WATCHDOG_IDLE = 2700  # no setup line or finished task for 45 min (a task is capped at 10 min + hang): stuck


def watchdog_start(deadline: float) -> str:
    """Shell that starts the on-box watchdog. The box is rented with it (--onstart-cmd), so a box whose launcher dies
    before the first ssh still ends itself (Dec 23: three ran for 6 h). A restarted container starts it again, so it
    also gets the deadline as a date, an hour late in case the box's clock is off."""
    left = int(deadline - time.time()) + WATCHDOG_MARGIN
    stale = int(os.environ.get("MENTAT_WATCHDOG_STALE") or WATCHDOG_STALE)  # a smaller one tests it
    return ("cat > /root/watchdog.new <<'MENTAT_WD_EOF'\n" + WATCHDOG + "\nMENTAT_WD_EOF\n"
            "mv /root/watchdog.new /root/watchdog.sh\n"  # a new file: a running watchdog keeps reading its own
            f"(setsid nohup bash /root/watchdog.sh {left} {stale} {WATCHDOG_IDLE} {int(deadline) + WATCHDOG_MARGIN + 3600} "
            ">>/root/watchdog.log 2>&1 </dev/null &)\n")


# Dec 24 2026: some machines lose their network for a moment, and `curl | sh` hid a failed download.
AGAIN = r"""again() {{ for pause in 15 45; do "$@" && return; sleep $pause; done; "$@"; }}
get_tools() {{ apt-get update -qq && apt-get install -y -qq "$@" >/dev/null; }}
get_uv() {{ curl -LsSf https://astral.sh/uv/install.sh -o /root/uv.sh && sh /root/uv.sh; }}
"""

# Before anything big is downloaded: on Dec 24 2026 three of five boxes broke, 10 to 13 minutes after they were rented. Lookups fail on
# and off, so one round proves little.
CHECK = r"""
echo PHASE check
bad() {{ echo "CHECK FAILED: $*"; exit 76; }}
timeout 30 nvidia-smi >/dev/null || bad "the graphics card does not answer"
free=$(df -Pk /root 2>/dev/null | awk 'NR==2 && $4 ~ /^[0-9]+$/ {{print int($4 * 1024 / 1e9)}}')  # empty if df says nothing clear
[ -z "$free" ] || [ "$free" -ge {need_gb} ] || bad "only $free GB of disk are free, this run needs {need_gb}"
for _ in 1 2 3 4 5 6; do
  for h in github.com astral.sh pypi.org files.pythonhosted.org registry-1.docker.io huggingface.co; do
    timeout 10 getent hosts $h >/dev/null || bad "$h can not be looked up"
  done
  sleep 5
done
"""

SETUP = AGAIN + r"""
PS4='+ $(date +%T) '
set -eux
""" + CHECK + r"""
touch ~/.no_auto_tmux
export DEBIAN_FRONTEND=noninteractive
echo PHASE install
for c in git python3 node rsync curl zstd pgrep; do command -v $c >/dev/null || need=1; done
[ -z "${{need:-}}" ] || again get_tools git python3 nodejs rsync curl zstd ca-certificates procps
command -v uv >/dev/null || again get_uv
{engine_install}
echo PHASE mentat
[ -d /root/mentat ] || again git clone -q {repo} /root/mentat
cd /root/mentat  # a line each: set -e lets a failure inside an && list pass, and the test would run on other code
again git fetch -q origin {commit}
git checkout -q FETCH_HEAD
export PATH=$HOME/.local/bin:$PATH
again uv sync -q --group dev
echo PHASE pull
{engine_pull}
# The tasks' regression check runs `uv run` offline in a clone of the task's base commit, whose build backend
# can differ from main's: fill uv's cache for each base now, while the network is on (Dec 19: every check failed).
# The held-out PR tasks each have their own base, so theirs are filled too.
for b in $(python3 -c "import sys; sys.path.insert(0, 'bench/selfhost'); import tasks; print(' '.join(sorted({{t.get('base', tasks.BASE) for t in tasks.TASKS + [t for t in tasks.PR_TASKS if t.get('heldout')]}})))"); do
  [ -d /root/warm-$b ] || git worktree add -q -f --detach /root/warm-$b $b
  (cd /root/warm-$b && again uv sync -q --group dev)
done
echo PHASE load
{engine_load}
{engine_probe}
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
{{ nvidia-smi --query-gpu=pcie.link.gen.max,pcie.link.width.current --format=csv,noheader; grep -m1 'model name' /proc/cpuinfo; nproc; }} >/root/host.txt 2>&1 || true  # host specs: speed numbers are per host
echo PHASE ready
"""

NO_SUDO = "this machine blocks sudo (no new privileges)"  # a few Vast hosts do, seen on Dec 24 2026

# --install-test: only what builds the wheel. install_test.sh installs the rest the way a new user does.
INSTALL_SETUP = AGAIN + r"""
set -eux
! grep -q "NoNewPrivs:.*1" /proc/self/status || exit 75  # sudo can't work here, and a new user needs it
""" + CHECK + r"""
touch ~/.no_auto_tmux
export DEBIAN_FRONTEND=noninteractive
echo PHASE install
again get_tools git python3 rsync curl ca-certificates procps sudo
again get_uv
export PATH=$HOME/.local/bin:$PATH
echo PHASE mentat
[ -d /root/mentat ] || again git clone -q {repo} /root/mentat
cd /root/mentat  # a line each: set -e lets a failure inside an && list pass, and the test would run on other code
again git fetch -q origin {commit}
git checkout -q FETCH_HEAD
uv build -q --wheel --out-dir /root/wheel
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader | tee /root/host.txt
ls /root/wheel
echo PHASE ready
"""

# What a box runs to set up mentat's engine (docs/plans/llama-server.md). Ollama boxes were removed on Dec 24 2026:
# a run pinned to a commit without `mentat engine` is refused before anything is rented.
ENGINE_SETUP = {
    # mentat's own pinned llama.cpp build and model store: the same path users get. `engine get` before `engine
    # start`: the server reads its model list only when it starts.
    "llamacpp": {
        "install": "",  # needs the checkout: done after `uv sync`, in the pull phase
        "pull": """export MENTAT_ENGINE=llamacpp
pulled() {{ tail -40 /root/pull.log; exit 1; }}  # the reason goes into setup.log, which the launcher saves
echo PHASE engine  # its own phase: the slow-download guard judges only the model files, which PROBE counts
again get_tools libgomp1 libstdc++6 >>/root/pull.log 2>&1 || pulled  # the image has neither
again uv run -q mentat engine install >>/root/pull.log 2>&1 || pulled
echo PHASE pull
for m in {model} {extra}; do [ -n "$m" ] || continue; again uv run -q mentat engine get $m >>/root/pull.log 2>&1 || pulled; done
uv run -q mentat engine models --json >/root/models.txt  # every file's sha256, kept with the results""",
        "load": """export MENTAT_ENGINE=llamacpp
{start}
echo "ready: $(git rev-parse --short HEAD), python $(python3 -V | cut -d' ' -f2), node $(node -v), $(uv run -q mentat engine status | tr '\\n' ' ')"
""",
        "probe": """uv run -q python bench/remote/engine_probe.py {model} >/root/probe-toks.txt 2>&1 || {{ cat /root/probe-toks.txt; exit 1; }}  # loads it; tok/s
cat /root/probe-toks.txt
# A server that fell back to the CPU would pass every check and burn the cap at a tenth of the speed
nvidia-smi --query-compute-apps=used_memory --format=csv,noheader | grep -q . ||
  [ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | sort -n | tail -1)" -gt 1000 ] ||  # some hosts list no processes
  {{ echo "model is not on the GPU"; exit 1; }}""",
    },
}


def engine_missing(commit: str) -> str:
    """Why a llama.cpp box can't work at this commit, checked before anything is rented ('' = it can)."""
    cli = subprocess.run(["git", "show", f"{commit}:src/mentat/cli.py"], capture_output=True, text=True, check=False,
                         cwd=Path(__file__).resolve().parent)
    if cli.returncode:
        return f"can't read src/mentat/cli.py at {commit[:9]} (fetch it first?)"
    m = re.search(r'add_parser\("engine".*?choices=\[([^\]]*)\]', cli.stdout, re.DOTALL)
    have = set(re.findall(r'"(\w+)"', m.group(1))) if m else set()
    lack = [w for w in ("install", "get", "models", "start") if w not in have]
    return f"mentat at {commit[:9]} has no `mentat engine {'|'.join(lack)}`: pin a newer --commit" if lack else ""


def setup_script(a: argparse.Namespace, commit: str) -> str:
    """SETUP filled in for the run's engine."""
    need_gb = math.ceil(download_gb(a) + SYSTEM_GB)  # free at the start, checked before anything big is downloaded
    if getattr(a, "install_test", False):
        return INSTALL_SETUP.format(repo=REPO_URL, commit=commit, need_gb=need_gb)
    extra = " ".join(shlex.quote(m) for m in (getattr(a, "pull", "") or "").split(",") if m) or "''"
    none = a.model == "none"
    start = "uv run -q mentat engine start" if not none or extra != "''" else ": # llama-server needs a model to start"
    fill = {"model": "''" if none else shlex.quote(a.model), "extra": extra, "start": start}
    steps = {f"engine_{k}": v.format(**fill) for k, v in ENGINE_SETUP["llamacpp"].items()}
    if none:  # the probe and the GPU check need a loaded model
        steps["engine_probe"] = ""
    return SETUP.format(repo=REPO_URL, commit=commit, model=fill["model"], need_gb=need_gb, **steps)


# ---------------------------------------------------------------- run

class Stop(BaseException):
    """Not an Exception: a stop signal landing in an API check must not be swallowed as a failed check."""


STOPS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


def setup(target: tuple[str, int], a: argparse.Namespace, commit: str, ssh_up: float, meta: dict, guard,
          dest: Path) -> str:
    """Run SETUP on the box in the background and watch it: a crawling model download, or a box not ready
    `--ready-within` seconds after ssh came up, is given up on at once (guards.early_abort). Returns the log."""
    script = setup_script(a, commit)
    launch = (watchdog_start(getattr(a, "_deadline", time.time() + 86400)) + "sleep 1; "  # no-op if onstart ran it
              "cat > /root/setup.sh <<'MENTAT_SETUP_EOF'\n" + script + "\nMENTAT_SETUP_EOF\n"
              "rm -f /root/setup.rc; (setsid nohup bash -c 'bash /root/setup.sh >/root/setup.log 2>&1; "
              "echo rc=$? >/root/setup.rc' </dev/null >/dev/null 2>&1 &); echo launched")
    code, out = ssh(target, launch, timeout=60)
    if code or "launched" not in out:
        raise Stop(f"setup did not start: {out[-300:]}")
    _, wd = ssh(target, "cat /root/watchdog.log; command -v flock >/dev/null && flock -n /root/.watchdog.lock true "
                "&& echo NOT RUNNING", timeout=60, quiet=True)
    meta["watchdog"] = wd.strip()[-200:]
    if "key=yes" not in wd or "id=" not in wd or "id= " in wd or "NOT RUNNING" in wd:
        raise Stop(f"on-box watchdog has no instance key or isn't running, so the box could outlive this launcher: {wd[-200:]}")
    samples: list = []
    st: dict = {}
    limit_s = ready_within(a)
    while True:
        time.sleep(15)
        guard("setup")
        code, out = ssh(target, guards.PROBE, timeout=40, quiet=True)
        if code == 0:
            st = guards.parse_probe(out)
            samples.append((time.time(), st))
            if st["rc"] is not None:
                break
        why = guards.early_abort(samples, time.time(), ssh_up, limit_s, getattr(a, "min_mbs", guards.MIN_MBPS))
        if why:
            meta["aborted"], meta["pull_mbs"] = why, guards.pull_rate(samples)
            ssh(target, "cat /root/setup.log", timeout=60, quiet=True)
            raise Stop(f"early abort, destroying while it is cheap: {why}")
    meta["pull_mbs"] = guards.pull_rate(samples)
    _, text = ssh(target, "cat /root/setup.log", timeout=60, quiet=True)
    (dest / "setup.log").write_text(text)
    if st["rc"] == 75:
        raise Stop(NO_SUDO)
    if st["rc"] == 76:
        raise Stop("first check: " + (re.findall(r"^CHECK FAILED: (.*)", text, re.MULTILINE) or ["?"])[-1][:120])
    if st["rc"] != 0:
        raise Stop(f"setup failed (exit {st['rc']}); see setup.log")
    return text


def plan_report(p: dict) -> str:
    rows = [r for r in guards.history(RESULTS) if r.get("plan") == p["id"]]
    text, facts = guards.report(p, rows)
    out = RESULTS.parent / "plan-reports.jsonl"
    with out.open("a") as f:  # every report as it stood after each run, so estimates can be checked later
        f.write(json.dumps({"when": time.strftime("%Y-%m-%d %H:%M"), **facts}) + "\n")
    return text


def gate(a: argparse.Namespace) -> tuple[dict | None, str]:
    """The approved plan this run falls under, or why it may not start."""
    pid = a.approve or os.environ.get("MENTAT_VAST_PLAN", "")
    if not pid:
        return None, ("no approved plan. Make one with `vast.py plan ...`, post its text to the person, and pass "
                      "--approve <id> only after they said yes to it")
    p, why = plans.load(pid)
    if p is None:
        return None, why
    bad = plans.check_run(p, tier=a.tier, run=a.run, cap=a.cap, hours=a.hours, model=a.model,
                          interruptible=a.interruptible, now=time.time())
    if bad:
        return None, f"outside plan {pid}: " + "; ".join(bad)
    if p.get("auto"):  # pre-approved only at the pre-approved size, and while an optional weekly cap has room
        if p["ceiling"] > plans.AUTO_CAP + 1e-9:
            return None, (f"pre-approved plan {pid}: ceiling ${p['ceiling']:.2f} is above the ${plans.AUTO_CAP:.2f} "
                          f"pre-approved size; ask the person")
        others = plans.week_spend(time.time(), skip=pid)
        own = plans.week_spend(time.time())
        mine = sum(r["committed"] for r in own["rows"] if r["plan"] == pid)
        if others["committed"] + others["held"] + mine + a.cap > plans.WEEKLY + 1e-9:
            return None, (f"pre-approved plan {pid} no longer fits this week's ${plans.WEEKLY:.2f} budget "
                          f"(${others['committed'] + others['held'] + mine:.2f} spent or held); ask the person")
    return p, ""


def ladder_says(path: str, name: str) -> object:
    """A constant such as MODEL = "..." from a decision test's plan. Read, not run: this process can hold the Vast key."""
    got = [n.value for n in ast.parse(Path(path).read_text()).body if isinstance(n, ast.Assign)
           and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)]
    return got[-1].value if got and isinstance(got[-1], ast.Constant) else None


def test_hours(a: argparse.Namespace) -> float:
    """How long a decision test may still start runs: its plan's HOURS, less for one pair, and less what a lost box already used."""
    says = ladder_says(a.ladder, "HOURS")
    hours = says if isinstance(says, (int, float)) and 0 < says < 24 else 1e9
    if getattr(a, "only", None):  # each arm once, 30 minutes and its grading
        arms = [n.value for n in ast.parse(Path(a.ladder).read_text()).body if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "ARMS" for t in n.targets) and isinstance(n.value, ast.Dict)]
        hours = min(hours, 0.6 * len(arms[-1].keys)) if arms else hours
    return hours - (a._used if getattr(a, "_go_on", False) else 0)


def own_hours(a: argparse.Namespace) -> float | None:
    """The time limit that follows from what runs: the card's start plus the test's own worst case. It only ends a stuck
    job, since the box goes as soon as the test ends. None = nothing to go by."""
    if getattr(a, "install_test", False):
        return 0.75  # 11 minutes on Dec 24, twice that, and 22 to get a ready card
    if getattr(a, "ladder", None):
        return test_hours(a) + 1.25  # its last run may start at HOURS and take 30 minutes
    if not a.only or getattr(a, "cells", None):
        return None
    return round(0.5 + 0.6 * len(a.only.split(",")), 2)  # 30 minutes a task, plus cloning and grading


def run(a: argparse.Namespace) -> int:
    if a.hours is None:
        a.hours = own_hours(a)
    if not a.hours:
        log("refusing to rent: pass --hours, only an install test, --only and --ladder have a limit of their own")
        return 2
    plan, why = gate(a)
    if plan is None:
        log(f"refusing to rent: {why}")
        return 2
    if (test := getattr(a, "ladder", None)) and (wants := ladder_says(test, "MODEL")) != a.model:
        log(f"refusing to rent: {test} tests {wants}, but --model is {a.model}")
        return 2
    if a.model == "none" and not (test and any(isinstance(n, ast.FunctionDef) and n.name == "run"
                                               for n in ast.parse(Path(test).read_text()).body)):
        log("refusing to rent: --model none needs --ladder with a plan that has its own run(); tasks need a model")
        return 2
    # Past WIND_DOWN of the hours the test is stopped without a verdict, and the box needs about 15 minutes to be ready.
    if test and ((left := test_hours(a)) <= 0 or a.hours * WIND_DOWN < left + 0.25):
        log(f"refusing to rent: {test} may take {left:.2f} h plus 15 minutes of setup; --hours {a.hours} is too short")
        return 2
    left = credit()
    if left - a.cap < RESERVE:
        log(f"cap ${a.cap} would leave less than the ${RESERVE} reserve of the ${left:.2f} credit; refusing")
        return 2
    commit = a.commit or plan.get("commit") or subprocess.run(
        ["git", "rev-parse", "origin/main"], capture_output=True, text=True, check=True).stdout.strip()
    fresh = getattr(a, "install_test", False)
    if not fresh and (why := engine_missing(commit)):
        log(f"refusing to rent: {why}")
        return 2
    dest = RESULTS / f"{a.run}-vast-{a.tier}"
    dest.mkdir(parents=True, exist_ok=True)
    ensure_key()
    credit0 = credit()
    deadline = time.time() + a.hours * 3600
    a._deadline = deadline  # the on-box watchdog's deadline (plus WATCHDOG_MARGIN)
    gb = download_gb(a)
    rows = offers(a.tier, a.interruptible, a.hours, a.allow_cn, avoid=getattr(a, "_avoid", ()), gb=gb, disk=disk_gb(a))
    if not rows:
        log("no matching offer right now")
        return 3
    show_offers(rows[:5], a.hours)
    iid = None
    meta: dict = {"run": a.run, "tier": a.tier, "commit": commit, "cap": a.cap, "hours": a.hours,
                  "interruptible": a.interruptible, "credit_before": credit0, "bench_args": a.bench,
                  "plan": plan["id"], "engine": "llamacpp"}
    reaper = None
    full = plans.reserve(plan, run=a.run, cap=a.cap, pid=os.getpid(), now=time.time())
    if full:
        log(f"refusing to rent: {full}")
        return 2

    def on_signal(sig, _frame):
        a._stopped = sig  # run_with_retry: told to stop is not "the box never came up" (#825)
        raise Stop(f"signal {sig}")

    for s in STOPS:
        signal.signal(s, on_signal)
    started = time.time()
    try:
        if getattr(a, "_stopped", None):
            raise Stop(f"signal {a._stopped}")  # it came during the first box's cleanup
        for o in rows[:3]:  # an offer can vanish between search and rent
            if o["_price"] * a.hours > a.cap:
                log(f"offer {o['id']} at ${o['_price']:.3f}/h could exceed the ${a.cap} cap in {a.hours} h; skipped")
                continue
            args = ["create", "instance", str(o["id"]), "--image",
                    getattr(a, "image", None) or BASE_IMAGE, "--disk", str(disk_gb(a)), "--ssh", "--direct",
                    "--label", f"{LABEL}-{a.run}-{plan['id']}-until{time.strftime('%H%MZ', time.gmtime(deadline))}",
                    "--onstart-cmd", watchdog_start(deadline), "--cancel-unavail"]
            if a.interruptible:
                args += ["--bid_price", f"{o['min_bid'] * 1.2:.4f}"]
            r = "rate limited"
            try:  # --retry 1: vastai's own waits could outlast our timeout
                r = vast(*args, "--retry", "1", check=False)
            except RateLimited:
                pass
            except (NoAnswer, subprocess.TimeoutExpired) as e:  # trying another offer could rent twice
                label = args[args.index("--label") + 1]
                sure = drop_unanswered(label)
                raise Stop(f"no answer to the rent request ({e}); " + ("no box is left from it" if sure else
                           f"a box labelled {label} may be running: run `vast.py sweep`")) from e
            if isinstance(r, dict) and r.get("new_contract"):
                iid, started = int(r["new_contract"]), time.time()
                meta["offer"] = {k: o.get(k) for k in ("id", "gpu_name", "gpu_ram", "_price", "inet_down_cost", "geolocation",
                                                       "reliability2", "cpu_name", "cuda_max_good", "inet_down", "_est", "machine_id",
                                                       "pci_gen", "gpu_lanes", "pcie_bw", "cpu_cores_effective",
                                                       "cpu_ram", "disk_bw")}
                break
            log(f"offer {o['id']} not rented: {str(r)[:200]}")
        if iid is None:
            log("could not rent any offer")
            return 3
        meta["instance"] = iid
        plans.update(plan["id"], os.getpid(), iid=iid)
        meta["dl_cost"] = round(float(meta["offer"]["inet_down_cost"] or 0) * gb, 4)
        log(f"rented instance {iid} ({meta['offer']['gpu_name']}, {meta['offer']['geolocation']}, "
            f"${meta['offer']['_price']:.3f}/h); cap ${a.cap}, deadline in {a.hours} h")
        reaper = subprocess.Popen([sys.executable, __file__, "reap", str(iid), str(deadline), str(a.cap), str(credit0),
                                   str(started), str(meta["offer"]["_price"]), str(meta["dl_cost"])],
                                  start_new_session=True, stdout=(dest / "reaper.log").open("a"), stderr=subprocess.STDOUT)

        seen: dict = {}
        lim = limits(a.cap, started, deadline)

        def guard(where: str) -> dict | None:
            try:
                inst = instance(iid)
                seen.update(inst=inst, fails=0, limited=False)
            except NoAnswer as e:  # neither counts as a failure nor clears the count
                if not seen.get("limited"):
                    log(f"{e}; going on with the last known state, cap and deadline still apply")
                seen["limited"] = True
                inst = seen.get("inst", {})
            except Exception as e:  # noqa: BLE001 - a Vast API hiccup is not a dead box; cap and deadline still apply
                seen["fails"], seen["limited"] = seen.get("fails", 0) + 1, False
                log(f"vast API check failed ({seen['fails']}x): {e}")
                if seen["fails"] >= 10:
                    raise Stop("Vast API unreachable for 10 checks in a row") from e
                inst = seen.get("inst", {})
            cost = spent(inst, started, meta["offer"]["_price"], credit0, meta["dl_cost"])
            meta["cost_so_far"] = cost
            write_status(dest, meta, where)
            if cost >= lim["hard_cost"]:
                raise Stop(f"dollar cap: ${cost:.3f} >= {HARD:.0%} of ${a.cap} ({where})")
            if time.time() > lim["hard_time"]:
                raise Stop(f"wall-clock limit of {a.hours} h ({where})")
            seen["soft"] = cost >= lim["soft_cost"] or time.time() > lim["soft_time"]
            return inst

        errors = 0
        while True:  # boot
            inst = guard("boot")
            status = (inst or {}).get("actual_status")
            if inst is None:
                raise Stop("instance disappeared while booting")
            if status == "running":
                break
            if not seen.get("limited") and not seen.get("fails"):  # old news doesn't count
                errors = errors + 1 if str(inst.get("status_msg")).startswith("Error") else 0
            if errors == 6:  # over a minute: "Error: GPU error, unable to start instance" doesn't go away
                raise Stop(f"the machine can't start the box: {str(inst['status_msg'])[:120]}")
            # While Vast does not answer the status is old news, so a box gets three times as long to be seen running.
            wait = a.boot_timeout * (3 if seen.get("limited") else 1)
            if time.time() - started > wait:
                raise Stop(f"not running after {wait}s (status {status}, {inst.get('status_msg')})")
            time.sleep(15)
        attached = not LAUNCHER or attach_key(iid)
        while True:  # running, but the ssh address can lag behind
            try:
                target, limited = ssh_target(iid), False
                if target:
                    break
            except (NoAnswer, subprocess.TimeoutExpired):
                limited = True
            guard("ssh address")
            wait = a.boot_timeout * (3 if limited or seen.get("limited") else 1)
            if time.time() - started > wait:
                raise Stop(f"no ssh address after {wait}s")
            time.sleep(60 if limited else 10)
        for n in range(20):
            if ssh(target, "true", timeout=40, quiet=True)[0] == 0:
                break
            guard("ssh")
            if not attached and not (attached := attach_key(iid)) and n >= 5:
                raise Stop("Vast doesn't accept our ssh key for this box")
            time.sleep(10)
        else:  # Dec 24 2026: a box refused our key for 15 minutes
            raise Stop("no ssh login")
        ssh_up = time.time()
        meta["ssh_s"] = round(ssh_up - started)
        log(f"ssh up after {meta['ssh_s']}s; setting up ("
            + ("install test" if fresh else f"llama.cpp, {a.model}") + f", mentat {commit[:7]})")
        out = setup(target, a, commit, ssh_up, meta, guard, dest)
        meta["setup_s"] = round(time.time() - started)
        log(f"setup done after {meta['setup_s']}s"
            + (f" (model pulled at {meta['pull_mbs']} MB/s)" if meta.get("pull_mbs") else "") + ": "
            + " | ".join(out.strip().splitlines()[-3:]))
        guard("setup")
        bench = ["python3", "bench/selfhost/run.py", "--engine", "llamacpp", "--model", a.model,
                 "--out", f"/root/results/{a.run}", *a.bench]
        if a.only:
            bench += ["--only", a.only]
        if getattr(a, "cells", None):
            # Several run.py runs in a row on one box, each into its own folder (role factorial, #366). Each line
            # of the file: <cell name> <run.py args...>. A finished cell (summary.md) is skipped on a rerun.
            lines = [ln.split(None, 1) for ln in Path(a.cells).read_text().splitlines() if ln.strip()
                     and not ln.startswith("#")]
            steps = [f"{n} {rest}" if n == "export" else  # an `export A=1` line sets env for the cells after it
                     f"[ -f /root/results/{a.run}/{n}/summary.md ] || python3 bench/selfhost/run.py --model "
                     f"{shlex.quote(a.model)} --out /root/results/{a.run}/{n} "
                     f"--engine llamacpp {rest}" for n, rest in lines]
            bench = ["sh", "-c", "; ".join(steps)]
        if getattr(a, "ladder", None):
            # A decision test that stops and scores itself (#909). When it ends, the box goes like after any bench.
            plan_b64 = base64.b64encode(Path(a.ladder).read_bytes()).decode()
            code, out = ssh(target, f"echo {plan_b64} | base64 -d >/root/ladder-plan.py")
            if code:
                raise Stop(f"could not copy the plan: {out[-300:]}")
            bench = ["python3", "bench/selfhost/ladder.py", "/root/ladder-plan.py", "--out", f"/root/results/{a.run}",
                     *(["--pair", a.only] if a.only else [])]
            if getattr(a, "_go_on", False):
                push(target, dest, f"/root/results/{a.run}/")
        if fresh:
            bench = ["sh", "-c", f"bash bench/remote/install_test.sh /root/wheel/mentat-*.whl /root/results/{shlex.quote(a.run)}"]
        # Peak system RAM, VRAM and the engine's status, sampled every 10 s next to the results (synced with them).
        # RAM from the container's cgroup (v2 memory.peak/current, v1 max_usage): free shows the whole shared host.
        cg = ("$(cat /sys/fs/cgroup/memory.peak 2>/dev/null || cat /sys/fs/cgroup/memory/memory.max_usage_in_bytes "
              "2>/dev/null || echo 0) $(cat /sys/fs/cgroup/memory.current 2>/dev/null || cat "
              "/sys/fs/cgroup/memory/memory.usage_in_bytes 2>/dev/null || echo 0)")
        sampler = (f"(setsid nohup sh -c 'while sleep 10; do echo \"$(date +%T) {cg}\"; done "
                   f">>/root/results/{a.run}/cgroup-mem.log' </dev/null >/dev/null 2>&1 &); ")
        sampler = (f"mkdir -p /root/results/{a.run} && " + sampler + f"cp /root/probe-toks.txt /root/models.txt /root/watchdog.log /root/host.txt "
                   f"/root/results/{a.run}/ 2>/dev/null; "
                   + ("" if fresh else
                      f"(setsid nohup sh -c 'cd /root/mentat; export PATH=$HOME/.local/bin:$PATH MENTAT_ENGINE=llamacpp; "
                      f"while sleep 30; do echo \"== $(date +%T)\"; uv run -q mentat engine status; done "
                      f">>/root/results/{a.run}/engine-status.log' </dev/null >/dev/null 2>&1 &); ")
                   + f"(setsid nohup sh -c 'while sleep 10; do echo \"$(date +%T) $(free -m | awk \"/Mem:/{{print \\$3}}\") "
                   f"$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)\"; done "
                   f">>/root/results/{a.run}/mem-vram.log' </dev/null >/dev/null 2>&1 &); ")
        cmd = (f"{sampler}cd /root/mentat && export PATH=$HOME/.local/bin:$PATH && "
               f"(setsid nohup {' '.join(map(shlex.quote, bench))} >/root/results-{a.run}.log 2>&1 </dev/null & echo $!)")
        # The parentheses matter: without them `&` backgrounds the whole `cd && export && nohup` list, and that
        # subshell keeps ssh's stdout open until the bench ends, so any run over 10 min hit the ssh timeout.
        code, out = ssh(target, f"mkdir -p /root/results && {cmd}")
        pid = out.strip().splitlines()[-1] if code == 0 else ""
        if not pid.isdigit():
            raise Stop(f"bench did not start: {out[-300:]}")
        log(f"bench running (pid {pid}): {' '.join(bench[2:])}")
        last_sync, last_mark, winding = time.time(), "", False
        marks = (f"/root/results/{a.run}/rows.jsonl" if getattr(a, "ladder", None) else  # a row is written after its run's summary
                 f"/root/results/{a.run}/summary.json /root/results/{a.run}/*/summary.json")
        while True:
            time.sleep(30)
            inst = guard("bench")
            if inst is None or inst.get("actual_status") not in ("running", None):
                raise Stop(f"instance is {(inst or {}).get('actual_status', 'gone')} (interrupted?)")
            # run.py rewrites summary.json after every task (ladder.py adds a row), so its mtime marks "a task finished". Exit 0 = still
            # running, 1 = finished (gone or a zombie nobody reaped: PID 1 in a container may not reap); anything
            # else (255 ssh error, 124 timeout) is a hiccup, never "finished"
            code, out = ssh(target, f'stat -c %Y $(ls -t {marks} 2>/dev/null '
                                    f'| head -1) 2>/dev/null || echo 0; '
                                    f's=$(ps -o stat= -p {pid}); [ -n "$s" ] && [ "${{s#Z}}" = "$s" ] || exit 1',
                            timeout=60, quiet=True)
            if code not in (0, 1):
                continue  # the guard above still bounds time and money
            mark = (out.strip().splitlines() or [""])[0]
            task_done = mark != last_mark and mark != "0"
            if task_done or time.time() - last_sync > a.sync_every or code:
                pull(target, f"/root/results/{a.run}/", dest)
                pull(target, f"/root/results-{a.run}.log", dest)
                last_sync, last_mark = time.time(), mark
            if code:
                break
            if seen.get("soft") and not winding:
                winding = True
                log(f"near the cap or time limit (${meta['cost_so_far']:.3f} of ${a.cap}): no new task; "
                    "the one running may finish")
            elif winding and task_done:
                ssh(target, f"kill {pid}; sleep 2; pkill -f bench/selfhost/run.py; true", timeout=60, quiet=True)
                pull(target, f"/root/results/{a.run}/", dest)
                pull(target, f"/root/results-{a.run}.log", dest)
                meta["end"] = "wound down near the cap; finished tasks synced"
                log(meta["end"])
                return 0
        if fresh and not install_passed(dest):
            meta["end"] = "install test FAILED"
            log("install test FAILED; results synced")
            return 1
        if getattr(a, "ladder", None) and (why := never_began(dest)):
            raise Stop(f"{NEVER_BEGAN}: {why}")
        meta["end"] = "done"
        log("bench finished; results synced")
        return 0
    except Stop as e:
        meta["end"] = f"stopped: {e}"
        log(f"stopping: {e}")
        if iid is not None and "target" in locals():
            try:
                pull(target, f"/root/results/{a.run}/", dest)
                pull(target, f"/root/results-{a.run}.log", dest)
            except (Exception, Stop):  # noqa: BLE001 - a second signal
                pass
        spent_up = str(e).startswith(("dollar cap", "wall-clock limit"))
        # A decision test goes on elsewhere from the rows that were copied, unless its verdict came along too.
        lost = getattr(a, "ladder", None) and str(e).startswith("instance is") and not (dest / "verdict.json").exists()
        # No other box when the plan itself is wrong: a mistake in its code, or the check failed the same way on the last box too.
        failed = str(e).startswith(NEVER_BEGAN) and re.sub(r"[\d.]+", "", str(e))
        other = failed and not OURS_TO_FIX.search(failed) and failed != getattr(a, "_failed", None)
        a._failed = failed
        if ("setup_s" not in meta or lost or other) and meta.get("offer") and not spent_up:  # run_with_retry tries another host
            a._start_failed = meta["offer"].get("machine_id"), meta["offer"].get("geolocation")
        return 1
    finally:
        signal.pthread_sigmask(signal.SIG_BLOCK, STOPS)  # nothing interrupts the destroy, nor the commands it runs
        for s in STOPS:
            signal.signal(s, lambda sig, _frame: setattr(a, "_stopped", sig))  # noted once unblocked
        if iid is not None:
            gone = destroy(iid)
            meta["destroyed"] = gone
            meta["rented_s"] = round(time.time() - started)
            log(f"instance {iid} {'destroyed' if gone else 'NOT confirmed destroyed: run `vast.py kill`'} "
                f"after {meta['rented_s']}s")
            if reaper and gone:
                reaper.terminate()
            time.sleep(20)  # let billing catch up before reading the credit
            try:
                meta["credit_after"] = credit()
                meta["cost_credit_drop"] = round(credit0 - meta["credit_after"], 4)
            except Exception:  # noqa: BLE001
                pass
            meta["cost_estimate"] = round(meta["offer"]["_price"] * meta["rented_s"] / 3600 + meta["dl_cost"], 4)
            # This run's own cost: the credit drop is account-wide, so it only counts when this was the only box
            # (spent() checks that; its last value is cost_so_far). Never the raw drop with others running.
            meta["cost"] = round(max(meta["cost_estimate"], meta.get("cost_so_far", 0.0)), 4)
            log(f"cost: ~${meta['cost_estimate']:.3f} by price x time + download; credit ${credit0:.3f} -> "
                f"${meta.get('credit_after', float('nan')):.3f} so far (Vast may bill the last minutes later)")
        if first := getattr(a, "_first", None):
            meta["first_try_cost"] = first[0]
        a._first = (round(meta.get("cost", 0.0) + (first[0] if first else 0), 4), meta.get("destroyed") is not False)  # all boxes so far
        if iid or not first:  # a second try that rented nothing leaves the first box's outcome and cost to read
            write_status(dest, meta, "ended")
            row = guards.row(meta, dest)
            meta["tasks_done"], meta["wasted"] = row["tasks_done"], guards.wasted(row)
            (dest / "vast.json").write_text(json.dumps(meta, indent=1))
        plans.update(plan["id"], os.getpid(), ended=round(time.time()), cost=meta.get("cost", 0.0),
                     end=meta.get("end"))
        if iid is not None:
            with LEDGER.open("a") as f:
                f.write(json.dumps({"when": time.strftime("%Y-%m-%d %H:%M"), "run": a.run, "tier": a.tier,
                                    "gpu": meta["offer"]["gpu_name"], "end": meta.get("end"),
                                    "rented_s": meta.get("rented_s"), "cost": meta.get("cost"),
                                    "credit_drop": meta.get("cost_credit_drop"), "plan": plan["id"],
                                    "estimate": meta.get("cost_estimate"), "credit_after": meta.get("credit_after"),
                                    "setup_s": meta.get("setup_s"), "tasks_done": meta.get("tasks_done"),
                                    "wasted": meta.get("wasted"), "aborted": meta.get("aborted"),
                                    "pull_mbs": meta.get("pull_mbs"),
                                    "inet_down": meta["offer"].get("inet_down")}) + "\n")
        if (dest / "summary.md").exists():
            print((dest / "summary.md").read_text())
        log(f"results: {dest}")
        if iid is not None:  # the after-run account for the whole plan so far (person's ask, Dec 18)
            print(plan_report(plan))
            cost = meta.get("cost")
            post_spend(f"Run `{a.run}` (plan {plan['id']}{', pre-approved' if plan.get('auto') else ''}): "
                       f"{str(meta.get('end')).split(':')[0]}, ${cost if cost is not None else float('nan'):.2f} of the ${a.cap:.2f} cap "
                       f"on {meta['offer']['gpu_name']}.")
        signal.pthread_sigmask(signal.SIG_UNBLOCK, STOPS)


NEVER_BEGAN = "the test's own check failed before its first run"
OURS_TO_FIX = re.compile(r"the plan failed: (Name|UnboundLocal|Attribute|Import|ModuleNotFound|Type|Syntax|Indentation|Index|Key)Error\b")  # as ladder.py names it


def never_began(dest: Path) -> str:
    """Why a decision test ended without a single run, mostly a box that can't do it."""
    if any(dest.glob("[0-9][0-9][0-9]-*")):  # ladder.py makes a run's folder before it starts it
        return ""
    try:
        said = json.loads((dest / "verdict.json").read_text())
        if said["decided"]:
            return ""
    except (OSError, ValueError, LookupError, TypeError):
        return ""
    return str(said.get("verdict"))[:300]


def install_passed(dest: Path) -> bool:
    """The install test reached its last step and no step failed."""
    text = (dest / "summary.md").read_text() if (dest / "summary.md").is_file() else ""
    return "- pass: demo" in text and "FAIL" not in text


def write_status(dest: Path, meta: dict, phase: str) -> None:
    """status.json next to the results: where the run is, so a morning check reads one small file per run."""
    try:
        (dest / "status.json").write_text(json.dumps({
            "when": time.strftime("%Y-%m-%d %H:%M:%S"), "phase": phase, "run": meta.get("run"),
            "instance": meta.get("instance"), "cost": round(meta.get("cost_so_far") or 0, 4), "cap": meta.get("cap"),
            "end": meta.get("end"), "destroyed": meta.get("destroyed"),
            "cells_done": sorted(p.parent.name for p in dest.glob("*/summary.md"))}, indent=1))
    except OSError:
        pass


def run_with_retry(a: argparse.Namespace) -> int:
    """run(), and again on another host while the box never got as far as a first run (Dec 19: a container networking error on the
    host; Dec 24: name lookups, a card that didn't start), or went offline during a decision test, which then goes on from its
    finished runs. Never after a signal. Three boxes at most, within the plan's ceiling: a mistake
    of our own in the setup would break every box until the money is gone."""
    cap, a._avoid = a.cap, ()
    for tries in ("first-try", "second-try", ""):
        began = time.time()
        rc = run(a)
        bad = getattr(a, "_start_failed", None)
        spent, gone = getattr(a, "_first", (0.0, True))
        if not tries or rc != 1 or bad is None or not gone or spent >= cap or getattr(a, "_stopped", None):
            break
        dest = RESULTS / f"{a.run}-vast-{a.tier}"
        a._go_on = bool(getattr(a, "ladder", None)) and guards.finished_a_run(dest)
        log(f"{'lost the box' if a._go_on else 'no usable box'} on host {bad}; "
            + ("going on elsewhere from the finished runs" if a._go_on else "one more try elsewhere"))
        a._avoid, a._start_failed = (*a._avoid, bad), None
        a.cap = round(cap - spent, 4)  # all boxes together stay within the cap, and so within the plan's ceiling
        a._used = getattr(a, "_used", 0) + (time.time() - began) / 3600
        a.hours = round(a.hours - (time.time() - began) / 3600, 3)  # and within the time: run() refuses when the test no longer fits
        keep = guards.kept(dest) if a._go_on else set()
        shutil.rmtree(dest / tries, ignore_errors=True)
        (dest / tries).mkdir(parents=True)
        for f in dest.iterdir():  # else this box's verdict could pass for the next one's
            if f.name not in (*OURS, "first-try", "second-try") and f.name not in keep:
                f.replace(dest / tries / f.name)
    return rc


def reap(iid: int, deadline: float, cap: float, credit0: float, started: float, dph: float, dl: float) -> int:
    """Detached watchdog: outlives the main process (even a kill -9) and destroys at the deadline or cap."""
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    log(f"reaper for {iid}: deadline {time.strftime('%H:%M', time.localtime(deadline))}, cap ${cap}")
    inst: dict = {}  # the last known row: cap and deadline are enforced even while Vast can't be asked
    while True:
        try:
            inst = instance(iid)
            if inst is None:
                log("instance gone; reaper done")
                return 0
        except Exception as e:  # noqa: BLE001 - keep watching
            log(f"reaper check failed: {e}")
        try:
            cost = spent(inst, started, dph, credit0, dl)
            if time.time() > deadline or cost >= cap:
                log(f"reaper destroying {iid}: cost ${cost:.3f}, {'past deadline' if time.time() > deadline else 'cap'}")
                destroy(iid)
        except Exception as e:  # noqa: BLE001 - keep watching
            log(f"reaper destroy failed: {e}")
        time.sleep(60)


def make_plan(a: argparse.Namespace) -> int:
    commit = subprocess.run(["git", "rev-parse", a.commit or "origin/main"], capture_output=True, text=True,
                            check=True).stdout.strip()  # a sha, so the plan says exactly what runs
    gb = download_gb(a)
    rows = offers(a.tier, a.interruptible, a.hours, a.allow_cn, gb=gb, disk=disk_gb(a))
    price = rows[0]["_price"] if rows else None
    dl = float(rows[0].get("inet_down_cost") or 0) * gb if rows else 0.0
    fit = None
    if a.tasks:  # what past runs say this many tasks need (guards.measured), so the cap can finish them
        what_l = (a.what or "").lower()
        suite = a.suite or ("heldout" if ("heldout" in what_l or "held-out" in what_l) else "repo")
        m = guards.measured(guards.history(RESULTS), a.tier, suite=suite)
        bad, fit = guards.check_cap(price=price, dl_cost=dl, cap=a.cap, hours=a.hours, tasks=a.tasks, m=m,
                                    partial_ok=a.partial_ok)
        if bad:
            log("no plan: " + "; ".join(bad))
            return 2
    auto = False
    if a.auto:
        week = plans.week_spend(time.time())
        no = plans.auto_ok(round(a.ceiling if a.ceiling is not None else a.cap * a.boxes, 2), week)
        if no:
            log(f"not pre-approved: {no}. Make it without --auto and get the person's yes")
            return 2
        auto = True
    p, why = plans.make_plan(why=a.why, what=a.what, tier=a.tier, prefix=a.run, cap=a.cap, hours=a.hours,
                             boxes=a.boxes, ceiling=a.ceiling, model=a.model, interruptible=a.interruptible,
                             commit=commit, credit=credit(), reserve=RESERVE, price=price, dl_cost=dl,
                             now=time.time(), tasks=a.tasks, fit=fit or None, ttl_h=a.ttl_hours, auto=auto)
    if p is None:
        log(f"no plan: {why}")
        return 2
    plans.save(p)
    print(plans.render(p))
    if auto:
        print(f"\n(Pre-approved: run it with  vast.py run --approve {p['id']} --tier {a.tier} --run {a.run}<name> "
              f"--cap {a.cap} --hours {a.hours} ...  and report the spend after.)")
        return 0
    print(f"\n(For the agent: post the lines above as is and wait for the person's yes. Then\n"
          f" vast.py run --approve {p['id']} --tier {a.tier} --run {a.run}<name> --cap {a.cap} --hours {a.hours} ...)")
    return 0


SPEND_ISSUE = os.environ.get("MENTAT_SPEND_ISSUE", "345")  # the one "Rental spend ledger" issue


def post_spend(line: str) -> None:
    """Comment the line and this week's spend on the "Rental spend ledger" issue (SPEND_ISSUE), so the person sees
    every pre-approved dollar after the fact. It never creates an issue: a search-based lookup missed after the repo
    moved and filed 20 duplicates (#345). Best effort: a GitHub hiccup never fails a run."""
    text = line + "\n\n" + (f"(Started by {LAUNCHER}, which doesn't know the week's total.)" if LAUNCHER else
                           plans.week_text(plans.week_spend(time.time())))
    print(text)
    try:
        r = subprocess.run(["gh", "issue", "comment", SPEND_ISSUE, "--repo", "mentat-hq/mentat", "--body-file", "-"],
                           input=text, capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise RuntimeError(r.stderr.strip()[:200])
    except Exception as e:  # noqa: BLE001
        log(f"spend note not posted: {e}")


CREDIT_LOG = Path.home() / ".cache" / "mentat-bench" / "credit.jsonl"  # hourly samples for the watch


def watch_cmd(_a: argparse.Namespace) -> int:
    """Hourly (from evals.py tick): sample the credit, and flag on the spend ledger issue any top-up, credit
    falling faster than mentat-bench runs explain, or boxes that aren't ours. Each flag once a week."""
    now = time.time()
    with CREDIT_LOG.open("a") as f:
        f.write(json.dumps({"t": round(now), "credit": round(credit(), 4)}) + "\n")
    samples = [json.loads(x) for x in CREDIT_LOG.read_text().splitlines() if x.strip()]
    week = plans.week_spend(now)
    others = [i for i in instances(mine_only=False) if not str(i.get("label") or "").startswith(("mentat-bench", "mentat-gh-", "mentat-github-"))]
    seen_path = CREDIT_LOG.with_name("watch-flags.json")
    seen = json.loads(seen_path.read_text()) if seen_path.exists() else {}
    wk = str(int(week["week_start"]))
    new = [(k, t) for k, t in plans.watch_flags(samples, week, others) if k not in seen.get(wk, [])]
    for _, t in new:
        log(f"WATCH: {t}")
    if new:
        post_spend("**Watch:** " + " ".join(t for _, t in new))
        seen = {wk: seen.get(wk, []) + [k for k, _ in new]}
        seen_path.write_text(json.dumps(seen))
    else:
        log(f"watch ok: credit ${samples[-1]['credit']:.2f}, week ${week['committed']:.2f}")
    return 0


def week_cmd(_a: argparse.Namespace) -> int:
    print(plans.week_text(plans.week_spend(time.time())))
    return 0


def report_cmd(a: argparse.Namespace) -> int:
    if a.plan_id:
        p, why = plans.load(a.plan_id)
        if p is None:
            log(why)
            return 2
        found = [p]
    else:
        found = [json.loads(f.read_text()) for f in sorted(plans.PLANS.glob("*.json"))
                 if not f.name.endswith(".state.json")] if plans.PLANS.exists() else []
        found = [p for p in found if p.get("created", 0) > time.time() - 86400]
    rows = guards.history(RESULTS)
    for p in found:
        print(guards.report(p, [r for r in rows if r.get("plan") == p["id"]])[0] + "\n")
    if not found:
        print("no plans from the last 24 h")
    return 0


def sweep_github(dry_run: bool) -> int:
    """Destroy the boxes of GitHub runs that have ended: a crashed one can't do it itself. No clear answer: leave it."""
    ok, repo = True, os.environ.get("GITHUB_REPOSITORY", "mentat-hq/mentat")
    for i in instances(mine_only=False):
        run = re.match(r"mentat-gh-(\d+)-", str(i.get("label") or ""))
        if not run:
            continue
        try:
            r = subprocess.run(["gh", "api", f"repos/{repo}/actions/runs/{run[1]}", "--jq", ".status"], capture_output=True, text=True, timeout=30)
            status = r.stdout.strip() if r.returncode == 0 else "unknown"
        except subprocess.TimeoutExpired:
            status = "unknown"
        said = "left"
        if status == "completed":
            gone = dry_run or destroy(int(i["id"]))
            said, ok = "dry run" if dry_run else ("destroyed" if gone else "NOT destroyed"), ok and gone
        print(f"{i['id']} {i['label']}: its GitHub run is {status} -> {said}")
    return 0 if ok else 1


def sweep(a: argparse.Namespace) -> int:
    """Destroy mentat-bench boxes that no live run or reaper on this machine watches (leftovers)."""
    guarded = plans.reaper_iids()
    if plans.PLANS.exists():  # a run between renting and starting its reaper
        for f in plans.PLANS.glob("*.state.json"):
            for x in json.loads(f.read_text())["launches"]:
                if x.get("iid") and not x.get("ended") and plans.pid_alive(int(x["pid"])):
                    guarded.add(int(x["iid"]))
    left = plans.orphans(instances(), guarded, LABEL, time.time(), a.grace)
    for i in left:
        print(i["id"], i.get("label"), i.get("actual_status"), "->",
              "dry run" if a.dry_run else ("destroyed" if destroy(int(i["id"])) else "NOT destroyed"))
    print(f"{len(left)} leftover(s); {len(guarded)} box(es) watched by a live run or reaper")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("--tier", choices=TIERS, default="low")
    s.add_argument("--interruptible", action="store_true")
    s.add_argument("--hours", type=float, default=1)
    s.add_argument("--allow-cn", action="store_true", help="include hosts in China (downloads are often slow)")
    pl = sub.add_parser("plan", help="propose a rental for the person to approve; rents nothing")
    pl.add_argument("--why", required=True, help="why this testing needs money (one sentence)")
    pl.add_argument("--what", required=True, help="what runs: tasks, switches, runs")
    pl.add_argument("--tier", choices=TIERS, required=True)
    pl.add_argument("--run", required=True, help="run-name prefix every run under the plan starts with")
    pl.add_argument("--boxes", type=int, default=1, help="most boxes running at once")
    pl.add_argument("--cap", type=float, required=True, help="dollar cap per box")
    pl.add_argument("--hours", type=float, required=True, help="wall-clock limit per box")
    pl.add_argument("--ceiling", type=float, help="total dollars for the plan, relaunches included (default boxes x cap)")
    pl.add_argument("--commit", help="mentat commit (default: origin/main now)")
    pl.add_argument("--model", default="gemma4:12b")
    pl.add_argument("--interruptible", action="store_true")
    pl.add_argument("--allow-cn", action="store_true")
    pl.add_argument("--tasks", type=int, help="tasks each box runs; the plan is refused if the cap can't finish them")
    pl.add_argument("--suite", choices=("repo", "heldout"), default=None,
                    help="task suite for per-task timing (default: inferred from --what if heldout is mentioned)")
    pl.add_argument("--auto", action="store_true", help=f"pre-approved: refused unless the ceiling is "
                    f"{plans.auto_rule()}")
    pl.add_argument("--ttl-hours", type=float, help=f"approval stays open this long (default {plans.TTL_H} h)")
    pl.add_argument("--partial-ok", action="store_true", help="allow a cap that fits only some of --tasks (flagged)")
    r = sub.add_parser("run")
    r.add_argument("--approve", metavar="PLAN_ID",
                   help="id of the plan the person approved (or MENTAT_VAST_PLAN); required")
    r.add_argument("--tier", choices=TIERS, required=True)
    r.add_argument("--run", required=True, help="run name; results go to ~/.cache/mentat-bench/results/<run>-vast-<tier>")
    r.add_argument("--only", help="comma-separated task ids (default: run.py's full set). With --ladder: one TASK-SEED, this card's pair")
    r.add_argument("--cap", type=float, required=True, help="dollar cap for this run; the box is destroyed at it")
    r.add_argument("--hours", type=float, help="hard wall-clock limit, boot to destroy (default: from what runs, own_hours)")
    r.add_argument("--commit", help="mentat commit to bench (default: origin/main)")
    r.add_argument("--model", default="gemma4:12b")
    r.add_argument("--interruptible", action="store_true", help="bid pricing: cheaper, can be stopped by the host")
    r.add_argument("--allow-cn", action="store_true", help="include hosts in China (downloads are often slow)")
    r.add_argument("--boot-timeout", type=int, default=600, help="seconds from rent to a running box with ssh")
    r.add_argument("--ready-within", type=int,
                   help=f"seconds from ssh up to ready for tasks; past it the box is destroyed (default "
                        f"{guards.READY_WITHIN}, longer when the setup downloads over {guards.USUAL_GB} GB)")
    r.add_argument("--min-mbs", type=float, default=guards.MIN_MBPS,
                   help="MB/s: a slower model download destroys the box (judged over 90 s)")
    r.add_argument("--image", default=None, help="Docker image (default: ubuntu:24.04)")
    r.add_argument("--sync-every", type=int, default=300, help="seconds between partial result syncs")
    r.add_argument("--install-test", action="store_true", help="instead of the task suite: build the commit's wheel "
                   "and install it as a new user would, then doctor and the demo test (install_test.sh)")
    r.add_argument("--cells", metavar="FILE", help="run several run.py runs in a row, one per line: <name> <args>; "
                   "each into <run>/<name> (role factorial, #366)")
    r.add_argument("--ladder", metavar="PLAN.py", help="run a decision test that stops and scores itself (bench/selfhost/ladder.py)")
    r.add_argument("--engine", choices=list(ENGINE_SETUP), default="llamacpp",
                   help="model engine on the box: mentat's pinned llama.cpp build and model store, the only one since "
                        "Dec 24 2026 (needs a --commit that has `mentat engine install|get`)")
    r.add_argument("--pull", default="", metavar="MODELS", help="comma-separated models to pull besides --model")
    r.add_argument("bench", nargs="*", help="after --: extra run.py arguments")
    sub.add_parser("list")
    sub.add_parser("week", help="this week's rental spend")
    sub.add_parser("watch", help="sample the credit; flag top-ups, outside spend and foreign boxes (hourly)")
    rp = sub.add_parser("report", help="spent vs estimate, tasks done and money that bought nothing, per plan")
    rp.add_argument("plan_id", nargs="?", help="default: every plan from the last 24 h")
    sw = sub.add_parser("sweep", help="destroy mentat-bench boxes no live run or reaper here watches")
    sw.add_argument("--dry-run", action="store_true")
    sw.add_argument("--github", action="store_true", help="instead: the boxes of GitHub runs that have ended")
    sw.add_argument("--grace", type=float, default=600, help="leave boxes younger than this many seconds")
    k = sub.add_parser("kill")
    k.add_argument("--all", action="store_true", help="every instance on the account, not only mentat-bench ones")
    p = sub.add_parser("reap")
    for n in ("iid", "deadline", "cap", "credit0", "started", "dph", "dl"):
        p.add_argument(n, type=float)
    a = ap.parse_args()
    if a.cmd == "search":
        show_offers(offers(a.tier, a.interruptible, a.hours, a.allow_cn), a.hours)
        return 0
    if a.cmd == "run":
        own_scope()
        return run_with_retry(a)
    if a.cmd == "plan":
        return make_plan(a)
    if a.cmd == "week":
        return week_cmd(a)
    if a.cmd == "watch":
        return watch_cmd(a)
    if a.cmd == "sweep":
        return sweep_github(a.dry_run) if a.github else sweep(a)
    if a.cmd == "report":
        return report_cmd(a)
    if a.cmd == "reap":
        return reap(int(a.iid), a.deadline, a.cap, a.credit0, a.started, a.dph, a.dl)
    rows = instances(mine_only=a.cmd == "kill" and not a.all)
    for i in rows:
        print(i["id"], i.get("label"), i.get("actual_status"), i.get("gpu_name"), f"${i.get('dph_total', 0):.3f}/h")
    if a.cmd == "kill":
        gone = [destroy(int(i["id"])) for i in rows]
        for i, ok in zip(rows, gone):
            print(i["id"], "destroyed" if ok else "NOT destroyed")
        if not all(gone):
            return 1
    print(f"{len(rows)} instance(s); credit ${credit():.2f}")
    if a.cmd == "list" and LEDGER.exists():
        runs = [json.loads(x) for x in LEDGER.read_text().splitlines() if x.strip()]
        for x in runs:
            print(f"  {x['when']}  {x['run']:<24} {x['gpu']:<9} {x['end'] or '':<12.12} ${x['cost'] or 0:.3f}")
        print(f"spent on {len(runs)} run(s): ${sum(x['cost'] or 0 for x in runs):.3f}")
    if a.cmd == "list" and plans.PLANS.exists():
        for f in sorted(plans.PLANS.glob("*.json")):
            if not f.name.endswith(".state.json"):
                p = json.loads(f.read_text())
                if p.get("expires", 0) > time.time() - 86400:
                    print("plan " + plans.summary(p))
    return 0


if __name__ == "__main__":
    sys.exit(main())
