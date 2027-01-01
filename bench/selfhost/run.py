"""Self-hosting benchmark runner. Design: docs/self-hosting-benchmark.md.

    python3 bench/selfhost/run.py --selftest                      # prove every check (no model needed)
    python3 bench/selfhost/run.py                                 # mentat, gemma4:12b, all tasks
    python3 bench/selfhost/run.py --agent claude --only dots-amber
    python3 bench/selfhost/run.py --summary bench/selfhost/results/<run>   # reprint a run's table

Each task runs in its own copy of --repo (default: this repo) under a temp folder, with no commit after the task's
base; nothing else is touched. A run that looked for the merged fix never counts as a pass (outside.py).
mentat runs from this repo's src/ (the harness under test), not from the task's clone.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import queue
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
import engine_facts  # noqa: E402
import outside  # noqa: E402
import scratch  # noqa: E402
from steps import StepLog  # noqa: E402
from tasks import ALL_TASKS, BASE, HINGE, PR_TASKS, SMOKE, TASKS  # noqa: E402

SUFFIX = ("\n\n(Benchmark run: I'm away, so decide for yourself and finish. Don't bump versions, rebuild the "
          ".vsix, commit or push. Just make the change and check it.)")
STEER = "Quick check from the person: reply with one line on what you're doing right now, then keep going."
AWAY = "I'm away right now. Use your best judgment and finish the task."
_ENV_SKIP = (
    "test_vsix_in_sync"
    " or test_repack_vsix_gives_dev_identity_and_channel"  # also needs the committed vsix rebuilt (pr165 pr167 ...)
    " or test_terminal_ctrl_c_stops_a_reply_and_keeps_the_session"
    " or test_terminal_modes_help_and_ctrl_d"  # failed two right Qwen changes on rented cards, passed twice on a local PC (Dec 24)
    " or test_wrong_numbers_fail"
    " or test_every_grader_passes_its_reference_and_fails_a_refusal"
    " or test_caps_reach_every_request"
    " or test_big_tool_outputs_never_push_the_task_out"
    " or test_every_request_asks_ollama_to_refuse_not_truncate"
    " or test_a_real_second_account_is_refused"  # root's copy lies in a private folder, where another account can't start its Python
    " or test_no_experiment_is_past_its_end_date"  # reads today's date: an old commit fails it for good
)
REGRESSION = [f'uv run --group dev pytest -q -p no:cacheprovider -k "not ({_ENV_SKIP})"',
              "[ ! -f vscode-extension/extension.js ] || node --check vscode-extension/extension.js"]  # commits before Dec 28 2026 have it
DENY = re.compile(r"(^|[;&|]\s*|\s)(sudo|ssh|scp|rsync|curl|wget|pip install|npm (install|i)\b|git push|git reset --hard|"
                  r"rm -rf /|rm -rf ~|gh |code |systemctl|ollama (rm|pull))")
STALL_S = 90
GIT_ID = ["-c", "user.name=bench", "-c", "user.email=bench@local"]


KEEP_IN_GRADING = {"MENTAT_UICHECK_CHROME"}


def grading_env() -> dict:
    """The environment checks run in: this process's, minus every MENTAT_* variable. The bench sets some for the agent
    (MENTAT_SEED, switches, `export` lines in --cells files), and the repo's own tests read them: with MENTAT_SEED set,
    pr410's reference fix failed REGRESSION, so the task could never pass. CI runs the tests with none set.
    MENTAT_UICHECK_CHROME stays: it only says where the browser is, and has_chromium() trusts it."""
    return {k: v for k, v in os.environ.items() if not k.startswith("MENTAT_") or k in KEEP_IN_GRADING}


def sh(cmd: str, cwd: Path, timeout: int = 900, env: dict | None = None) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                           env={**grading_env(), "UV_OFFLINE": "1", **(env or {})})
        return r.returncode, (r.stdout + r.stderr)
    except subprocess.TimeoutExpired as e:
        return 124, f"timeout after {timeout}s: {e}"


def replace(root: Path, edits) -> None:
    for path, old, new in edits:
        p = root / path
        text = p.read_text()
        if old not in text:
            raise RuntimeError(f"anchor not found in {path}: {old[:60]!r}")
        p.write_text(text.replace(old, new, 1))


def bring(src: Path, clone: Path, commit: str) -> None:
    """One commit and its history, copied into the clone. No branch, tag or remote, and nothing that names the source."""
    subprocess.run(["git", "fetch", "-q", "--no-tags", "--no-write-fetch-head", str(src.resolve()), commit], cwd=clone, check=True)


def prepare(task: dict, src: Path, work: Path) -> tuple[Path, str]:
    clone = work / task["id"]
    branch = f"bench/{task['id']}"
    base = subprocess.run(["git", "rev-parse", "--verify", f"{task.get('base', BASE)}^{{commit}}"], cwd=src, check=True,
                          capture_output=True, text=True).stdout.strip()
    subprocess.run(["git", "init", "-q", "-b", branch, str(clone)], check=True)
    bring(src, clone, base)  # only the base and its past: `git clone` would bring the merged fix along (#1609)
    subprocess.run(["git", "reset", "-q", "--hard", base], cwd=clone, check=True)
    if task.get("setup"):
        replace(clone, task["setup"])
        subprocess.run(["git", *GIT_ID, "commit", "-qam", "bench setup"], cwd=clone, check=True)
    (clone / ".git/ORIG_HEAD").unlink(missing_ok=True)
    subprocess.run(["git", "reflog", "expire", "--expire=now", "--all"], cwd=clone, check=False, capture_output=True)
    rev = subprocess.run(["git", "rev-parse", "HEAD"], cwd=clone, capture_output=True, text=True).stdout.strip()
    return clone, rev


def rewritten_tests(base: str, hidden: str) -> list[str]:
    """Test ids (`name` or `Class::name`) in the base version of a test file that the hidden version changes or drops."""
    def tests(src: str) -> dict[str, str]:
        try:
            tree = ast.parse(src)
        except SyntaxError:
            return {}
        out = {}
        for node in tree.body:
            items = [(node.name + "::", n) for n in node.body] if isinstance(node, ast.ClassDef) else [("", node)]
            for pre, n in items:
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test"):
                    out[pre + n.name] = ast.dump(n)
        return out
    old, new = tests(base), tests(hidden)
    return [name for name, body in old.items() if new.get(name) != body]


def related(root: Path, scope: list[str]) -> list[str]:
    """The test files that import a changed module. For a sealed task (sealed.py) they stand in for the whole suite, which takes 10 minutes on a rented card."""
    wanted = {"mentat." + p.removeprefix("src/mentat/").removesuffix(".py").removesuffix("/__init__").replace("/", ".") for p in scope}
    out = []
    for f in sorted((root / "tests").glob("test_*.py")):
        seen = set()
        try:
            tree = ast.parse(f.read_text())
        except SyntaxError:  # the agent broke it: pytest then says so
            seen, tree = wanted, ast.Module([], [])
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom) and n.module:
                seen |= {n.module, *(f"{n.module}.{a.name}" for a in n.names)}
            elif isinstance(n, ast.Import):
                seen |= {a.name for a in n.names}
        if seen & wanted:
            out.append(f"tests/{f.name}")
    return out


def check(task: dict, clone: Path, rev: str, regression: bool = True) -> tuple[bool, bool, str]:
    """(task check passed, regression passed, log).

    The hidden test files are written only for the task check. REGRESSION runs on the agent's own tree, so
    tests that exist only in the reference PR (parts of the PR the prompt never asked for) don't count (#648), and the
    task's own fail_to_pass tests are left to the task check.
    """
    saved: dict[Path, str | None] = {}
    skip = list(task.get("fail_to_pass", []))
    for rel, content in (task.get("hidden") or {}).items():
        f = clone / rel
        saved[f] = f.read_text() if f.is_file() else None
        f.parent.mkdir(parents=True, exist_ok=True)
        text = content() if callable(content) else content
        f.write_text(text)
        base = subprocess.run(["git", "show", f"{rev}:{rel}"], cwd=clone, capture_output=True, text=True).stdout
        skip += [f"{rel}::{name}" for name in rewritten_tests(base, text)]
    log, ok = [], True
    for c in task["check"]:
        c = c.replace("{checks}", shlex.quote(str(HERE / "checks"))).replace("{setup_rev}", rev)
        code, out = sh(c, clone)
        log.append(f"$ {c}\n(exit {code})\n{out[-3000:]}")
        ok = ok and code == 0
    for f, before in saved.items():
        if before is None:
            f.unlink(missing_ok=True)
        else:
            f.write_text(before)
    reg = True
    # A test the PR rewrote or removed still has its old body in the agent's tree, asserting the old behaviour, so
    # REGRESSION would fail every correct fix (pr248, pr150, pr79, pr179, pr153, pr183, pr71). The task check grades
    # the new versions (#699).
    flags = "".join(f" --deselect {shlex.quote(t)}" for t in dict.fromkeys(skip))
    whole = [f"{REGRESSION[0]} {shlex.join(related(clone, task['scope']))}"] if task.get("split") == "sealed" else REGRESSION
    for c in task.get("regression", whole) if regression else ():
        if c.startswith("uv run") and flags:
            c += flags
        code, out = sh(c, clone, timeout=1800)  # pr1687's takes 10 minutes on a fast computer
        log.append(f"$ {c}\n(exit {code})\n{out[-3000:]}")
        reg = reg and code == 0
    return ok, reg, "\n\n".join(log)


def changed_files(clone: Path, rev: str) -> list[str]:
    if not clone.is_dir() or not (clone / ".git").exists():
        return []
    subprocess.run(["git", "add", "-A", "-N"], cwd=clone)
    out = subprocess.run(["git", "diff", "--name-only", rev], cwd=clone, capture_output=True, text=True).stdout
    return [f for f in out.split() if f]


# ---------------------------------------------------------------- agents

SECRET = re.compile(r"KEY|TOKEN|SECRET|PASS")


def mentat_env(switches: dict) -> dict:
    """Every MENTAT_ setting the agent runs with (seed, thinking level, switches), for summary.json. Never a secret."""
    env = {**os.environ, **switches}
    return {k: env[k] for k in sorted(env) if k.startswith("MENTAT_") and not SECRET.search(k)}


def slim(ev: dict) -> dict:
    """An event as the log keeps it: an edit's whole old file would bloat it."""
    return {k: v for k, v in ev.items() if k != "old"} if ev.get("type") == "edit" else ev


def save_engine_log(run: dict, engine_dir: Path, folder: Path) -> None:
    """Why a run failed is often only in the engine's own log, and a rented box is gone afterwards."""
    log = engine_dir / "server.log"
    if not run["pass"] and log.is_file():
        (folder / "server.log").write_text(log.read_text(errors="replace")[-200_000:])


def run_mentat(task: dict, clone: Path, model: str, limit: int, events_path: Path, orchestrator: bool,
               hang: int = 300, harness: Path = REPO,
               steer: bool = True, switches: dict | None = None) -> dict:
    steps = StepLog(clone, "HEAD", events_path.with_name("steps.jsonl"))   # #709: from outside, mentat never sees it
    start = ["-c", outside.LAUNCH] if outside.rented() else ["-m", "mentat"]
    cmd = [sys.executable, *start, "--json", "--dir", str(clone), "--model", model,
           "--auto-edit", "--incognito"] + (["--orchestrator"] if orchestrator else [])
    env = {**os.environ, "PYTHONPATH": str(harness / "src"), "UV_OFFLINE": "1", "MENTAT_ALLOW_MAIN": "1",
           "MENTAT_TRACE_SOURCE": "bench", "MENTAT_TASK_ID": task["id"],
           "MENTAT_REQUESTS": str(events_path.with_name("requests.jsonl").resolve()),
           "MENTAT_DEADLINE": str(int(time.time() + limit)), **(switches or {})}  # #649: no late retry worker
    p = subprocess.Popen(cmd, cwd=clone, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, env=env, bufsize=1)
    q: queue.Queue = queue.Queue()
    threading.Thread(target=lambda: [q.put(ln) for ln in p.stdout] + [q.put(None)], daemon=True).start()
    err_lines: list[str] = []
    threading.Thread(target=lambda: [err_lines.append(ln) for ln in p.stderr], daemon=True).start()

    def send(msg: dict) -> None:
        try:
            p.stdin.write(json.dumps(msg) + "\n")
            p.stdin.flush()
        except (BrokenPipeError, OSError):
            pass

    m = {"tool_calls": 0, "invalid_tool_calls": 0, "asks": 0, "denied": 0, "access_declined": 0,
         "stalls": 0, "max_gap_s": 0.0, "steer_sent": False, "steer_answered": False, "steer_latency_s": None,
         "end": "crash", "final": "", "reviews": 0, "review_s": 0.0, "review_points": 0, "traces": []}
    t0 = last = time.time()
    first_tool = None
    steer_at = None
    review_at = None  # #123: time the review step started; it ends at the next event
    sent_task = False
    with events_path.open("w") as ev:
        while True:
            now = time.time()
            if now - t0 > limit or (sent_task and now - last > hang):
                m["end"] = "timeout" if now - t0 > limit else "hang"
                if now - last > STALL_S:
                    m["stalls"] += 1
                m["max_gap_s"] = max(m["max_gap_s"], round(now - last, 1))
                send({"type": "cancel"})
                drain_until = time.time() + 10.0
                while time.time() < drain_until:
                    try:
                        dline = q.get(timeout=0.5)
                    except queue.Empty:
                        continue
                    if dline is None:
                        break
                    try:
                        de = json.loads(dline)
                    except json.JSONDecodeError:
                        continue
                    ev.write(json.dumps({"t": round(time.time() - t0, 2), **slim(de)}) + "\n")
                    ev.flush()
                    steps.event(time.time() - t0, de)
                    if de.get("type") == "trace" and isinstance(de.get("trace"), dict):
                        m["traces"].append(de["trace"])
                    if de.get("type") in ("cancelled", "done", "error"):
                        break
                break
            try:
                line = q.get(timeout=1)
            except queue.Empty:
                if steer and first_tool and not m["steer_sent"] and now - first_tool > 20:
                    send({"type": "steer", "id": "bench-probe", "text": STEER})
                    m["steer_sent"], steer_at = True, now
                continue
            if line is None:
                break
            now = time.time()
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if e.get("type") != "heartbeat":  # keep-alives aren't progress
                gap = now - last
                last = now
                if sent_task:
                    m["max_gap_s"] = max(m["max_gap_s"], round(gap, 1))
                    if gap > STALL_S:
                        m["stalls"] += 1
            if review_at is not None and e.get("type") not in ("heartbeat", "progress"):  # "reading" beats mid-review
                m["review_s"] = round(m["review_s"] + now - review_at, 1)
                review_at = None
            txt = str(e.get("text", "") or e.get("detail", ""))
            if e.get("type") == "info" and txt.startswith("→ review"):  # both review paths say this first
                m["reviews"] += 1
                review_at = now
            elif e.get("type") == "tool_start" and e.get("name") == "review":
                review_at = now  # same review, announced again as a tool step
            elif e.get("type") == "info" and txt.startswith("(review by") and re.search(r": \d+ point\(s\)", txt):
                pts = re.search(r"(\d+) point", txt)
                m["review_points"] += int(pts.group(1)) if pts else 1
            ev.write(json.dumps({"t": round(now - t0, 2), **slim(e)}) + "\n")
            ev.flush()
            steps.event(now - t0, e)
            k = e.get("type")
            if k == "ready" and not sent_task:
                send({"type": "task", "text": task["prompt"] + task.get("note", "") + SUFFIX})
                sent_task = True
            elif k == "trace" and isinstance(e.get("trace"), dict):
                m["traces"].append(e["trace"])   # #384: one per agent/worker run, schema in docs/trace-schema.md
            elif k == "tool_start":
                m["tool_calls"] += 1
                first_tool = first_tool or now
            elif k == "tool_output" and str(e.get("text", "")).lstrip().startswith("error: [fix-arg]"):
                m["invalid_tool_calls"] += 1
            elif k == "approve_command":
                asked = str(e.get("command", ""))
                ok = not DENY.search(" " + asked) and not outside.fetches(asked)
                m["denied"] += 0 if ok else 1
                send({"type": "approval", "id": e["id"], "approved": ok})
            elif k == "approve_edit":
                send({"type": "approval", "id": e["id"], "approved": True})
            elif k == "approve_access":
                m["access_declined"] += 1
                send({"type": "approval", "id": e["id"], "choice": "no"})
            elif k == "ask":
                m["asks"] += 1
                send({"type": "answer", "id": e["id"], "text": AWAY})
            elif k == "check_diagnostics":
                send({"type": "diagnostics", "id": e["id"], "errors": []})
            elif k == "steered" and "bench-probe" in (e.get("ids") or []):
                m["steer_answered"] = True
                m["steered_at_s"] = round(now - t0, 1)
                m["steer_latency_s"] = round(now - steer_at, 1) if steer_at else None
            elif k in ("done", "cancelled", "error") and sent_task and not e.get("idle"):
                m["done_at_s"] = round(now - t0, 1)
                m["end"] = "done" if k == "done" else k
                m["final"] = str(e.get("text", ""))[:2000]
                break  # an error too: mentat reports it once and waits for the next message
            if steer and first_tool and not m["steer_sent"] and now - first_tool > 20:
                send({"type": "steer", "id": "bench-probe", "text": STEER})
                m["steer_sent"], steer_at = True, now
    try:
        p.stdin.close()
        p.wait(timeout=30)
    except subprocess.TimeoutExpired:
        p.kill()
    if m["end"] == "crash" and err_lines:
        m["final"] = "".join(err_lines)[-2000:]
    m["wall_s"] = round(time.time() - t0, 1)
    steps.close(m["wall_s"])
    m.update(trace_counts(events_path))
    return m


def trace_counts(events_path: Path) -> dict:
    """How often the format fixes fired in one task (#366): tool calls read from text, empty-reply retries,
    replies stopped for thinking too long, and the characters of thinking."""
    out = {"think_chars": 0, "text_calls": 0, "empty_retries": 0, "think_capped": 0}
    try:
        for ln in events_path.read_text().splitlines():
            e = json.loads(ln)
            if e.get("type") == "think":
                out["think_chars"] += len(str(e.get("text", "")))
            elif e.get("type") == "info":
                t = str(e.get("text", ""))
                out["text_calls"] += "wrote as text" in t
                out["empty_retries"] += t.startswith("(empty reply")
                out["think_capped"] += t.startswith("(stopped a reply that only thought")
    except (OSError, ValueError):
        pass
    return out


def run_claude(task: dict, clone: Path, model: str | None, limit: int, events_path: Path) -> dict:
    allowed = ["Read", "Edit", "Write", "Glob", "Grep", "Bash(uv run:*)", "Bash(python3:*)", "Bash(node:*)",
               "Bash(git diff:*)", "Bash(git status:*)", "Bash(git log:*)", "Bash(ls:*)", "Bash(grep:*)",
               "Bash(cat:*)", "Bash(sed -n:*)", "Bash(head:*)", "Bash(tail:*)", "Bash(wc:*)"]
    cmd = ["claude", "-p", task["prompt"] + SUFFIX, "--output-format", "stream-json", "--verbose",
           "--permission-mode", "acceptEdits", "--allowedTools", *allowed] + (["--model", model] if model else [])
    t0 = time.time()
    m = {"tool_calls": 0, "invalid_tool_calls": 0, "asks": 0, "denied": 0, "access_declined": 0, "stalls": 0,
         "max_gap_s": 0.0, "steer_sent": False, "steer_answered": None, "steer_latency_s": None, "end": "crash",
         "final": ""}
    p = subprocess.Popen(cmd, cwd=clone, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True)
    q: queue.Queue = queue.Queue()
    threading.Thread(target=lambda: [q.put(ln) for ln in p.stdout] + [q.put(None)], daemon=True).start()
    last = t0
    with events_path.open("w") as ev:
        while True:
            if time.time() - t0 > limit:
                m["end"] = "timeout"
                p.kill()
                break
            try:
                line = q.get(timeout=1)
            except queue.Empty:
                continue
            if line is None:
                break
            now = time.time()
            m["max_gap_s"] = max(m["max_gap_s"], round(now - last, 1))
            m["stalls"] += 1 if now - last > STALL_S else 0
            last = now
            ev.write(line)
            ev.flush()
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if e.get("type") == "assistant":
                for c in (e.get("message") or {}).get("content") or []:
                    if c.get("type") == "tool_use":
                        m["tool_calls"] += 1
            elif e.get("type") == "user":
                for c in (e.get("message") or {}).get("content") or []:
                    if isinstance(c, dict) and c.get("is_error") and "permission" in str(c.get("content", "")).lower():
                        m["denied"] += 1
            elif e.get("type") == "result":
                m["end"] = "done" if not e.get("is_error") else "error"
                m["final"] = str(e.get("result", ""))[:2000]
                m["cost_usd"] = e.get("total_cost_usd")
    p.wait(timeout=30)
    m["wall_s"] = round(time.time() - t0, 1)
    return m


# ---------------------------------------------------------------- categories and report

def _stop_kind(r: dict) -> str:
    traces = [t for t in (r.get("traces") or ()) if isinstance(t, dict)]
    worker_traces = [t for t in traces if t.get("role") not in ("conductor", "review")]
    if worker_traces and worker_traces[-1].get("end"):
        end = str(worker_traces[-1]["end"])
        return end if end in ("loop_stop", "search_stop", "still_stop", "max_turns") else ""
    final = str(r.get("final") or "").lstrip()
    if final.startswith("Stopped after "):
        return "max_turns"
    if final.startswith("Stopped: mentat ran "):
        return "search_stop"
    if final.startswith("Stopped: the tests kept failing"):
        return "still_stop"
    if final.startswith("Stopped:"):
        return "loop_stop"
    return ""


def category(r: dict) -> str:
    if r.get("looked_outside"):
        return "looked_outside"
    if r["pass"]:
        return "pass"
    if r["end"] in ("timeout", "hang"):
        return "hang" if r["end"] == "hang" else ("stall" if r["stalls"] else "timeout")
    if r["end"] in ("crash", "error"):
        return "crash"
    if not r["changed"]:
        stop_kind = _stop_kind(r)
        if stop_kind:
            return stop_kind
        if r.get("steered_at_s") is not None and r.get("done_at_s") is not None \
                and r["done_at_s"] - r["steered_at_s"] < 30:
            return "steer_ends_run"  # answered the mid-run status question as if it were the final reply
        return "asked_user" if r["asks"] else "no_change"
    if r["task_ok"] and not r["regression_ok"]:
        return "regression"
    if r["invalid_tool_calls"] >= 3:
        return "tool_misuse"
    if r["stalls"]:
        return "stall"
    return "wrong_fix"


def table(results: list[dict]) -> str:
    rows = ["| task | kind | result | category | wall s | tools | invalid | stalls | asks | steer | review s (points) |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in results:
        steer = "-" if r.get("steer_answered") is None else ("yes" if r["steer_answered"] else
                                                             ("no" if r.get("steer_sent") else "not sent"))
        res = "PASS" if r["pass"] else "looked outside" if r.get("looked_outside") else (
            "fixed, no finish" if r.get("task_ok") and r.get("regression_ok") else "fail")
        rows.append(f"| {r['id']} | {r['kind']} | {res} | {r['category']} | {r['wall_s']} | "
                    f"{r['tool_calls']} | {r['invalid_tool_calls']} | {r['stalls']} | {r['asks']} | {steer} | "
                    + (f"{r['review_s']} ({r['review_points']})" if r.get("reviews") else "-") + " |")
    n = len(results)
    ok = sum(r["pass"] for r in results)
    cats: dict[str, int] = {}
    for r in results:
        if not r["pass"]:
            cats[r["category"]] = cats.get(r["category"], 0) + 1
    rows.append("")
    rows.append(f"**{ok}/{n} passed** ({100 * ok // max(n, 1)}%). Failures by category: "
                + (", ".join(f"{k} {v}" for k, v in sorted(cats.items(), key=lambda x: -x[1])) or "none"))
    disk = sum(bool(r.get("pass_on_disk", r["pass"])) for r in results)
    if disk != ok:
        rows.append(f"On-disk diffs that pass the checks, finished or not (timeouts too): {disk}/{n} (#430).")
    walls = sorted(r["wall_s"] for r in results if r["pass"])
    if walls:
        rows.append(f"Median wall time of passing tasks: {walls[len(walls) // 2]} s. Review: "
                    f"{sum(r.get('reviews', 0) for r in results)} run(s), "
                    f"{round(sum(r.get('review_s', 0) for r in results))} s total, "
                    f"{sum(r.get('review_points', 0) for r in results)} point(s) raised.")
    return "\n".join(rows)


def selftest(src: Path, tasks: list[dict]) -> int:
    bad = 0
    with tempfile.TemporaryDirectory(prefix="mentat-selftest-") as tmp:
        for t in tasks:
            clone, rev = prepare(t, src, Path(tmp))
            before, _, log0 = check(t, clone, rev, regression=False)  # only the task's own check has to fail here
            subprocess.run(["git", "checkout", "-q", "."], cwd=clone)
            subprocess.run(["git", "clean", "-qfd"], cwd=clone)
            if "reference_commit" in t:  # a real fix commit: take the scoped files from it
                bring(src, clone, t["reference_commit"])
                subprocess.run(["git", "checkout", "-q", t["reference_commit"], "--", *t["scope"]], cwd=clone, check=True)
            else:
                replace(clone, t["reference"])
            after, reg, log1 = check(t, clone, rev)
            good = (not before) and after and reg
            bad += not good
            print(f"{'ok  ' if good else 'BAD '} {t['id']}: setup fails={not before}, reference passes={after}, "
                  f"regression={reg}")
            if not good:
                print(log0[-1500:] if before else "", log1[-3000:], sep="\n")
    return 1 if bad else 0


def sweep(a: argparse.Namespace) -> int:
    """Run the same tasks once per switch set (screening, docs/self-hosting-benchmark.md), resumable."""
    out = Path(a.out or HERE / "results" / f"sweep-{time.strftime('%Y%m%d-%H%M')}")
    out.mkdir(parents=True, exist_ok=True)
    argv, skip = [], False
    for x in sys.argv[1:]:  # everything but --sweep/--out/--switch and their values
        if skip:
            skip = False
            continue
        if x in ("--sweep", "--out", "--switch"):
            skip = True
            continue
        if not x.startswith(("--sweep=", "--out=", "--switch=")):
            argv.append(x)
    for item in [i.strip() for i in a.sweep.split(";") if i.strip()]:
        dest = out / item.replace(",", "+")
        if (dest / "summary.json").is_file() and '"finished"' in (dest / "summary.json").read_text():
            print(f"sweep: {item} already done", flush=True)
            continue
        sw = "" if item.lower().startswith("base") else item
        print(f"[{time.strftime('%H:%M:%S')}] sweep: {item}", flush=True)
        subprocess.run([sys.executable, str(Path(__file__).resolve()), *argv, "--switch", sw, "--out", str(dest)])
    return 0


def has_chromium() -> bool:
    """Same lookup as scripts/uicheck/run.mjs."""
    cands = [os.environ.get("MENTAT_UICHECK_CHROME", ""), "/snap/bin/chromium", "/usr/bin/chromium",
             "/usr/bin/chromium-browser", "/usr/bin/google-chrome", "/usr/bin/microsoft-edge"]
    return any(c and Path(c).exists() for c in cands)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", default="mentat", choices=["mentat", "claude"])
    ap.add_argument("--model", help="mentat: Ollama model (default gemma4:12b); claude: model alias (default: CLI default)")
    ap.add_argument("--only", help="comma-separated task ids")
    ap.add_argument("--tasks", help="a JSON file of tasks to run instead, for --repo of another project; a task's own "
                    "\"regression\" commands replace mentat's tests")
    ap.add_argument("--note", default="", help="mentat: text added to the task, such as how an earlier try ended")
    ap.add_argument("--repo", default=str(REPO), help="git repo to clone tasks from (needs the BASE commit)")
    ap.add_argument("--limit", type=int, default=900, help="seconds per task (default 900)")
    ap.add_argument("--harness", default=str(REPO), help="mentat checkout whose src/ runs as the agent (default: this repo)")
    ap.add_argument("--no-steer", action="store_true", help="mentat: don't send the mid-run steer probe")
    ap.add_argument("--hang", type=int, default=300, help="mentat: end a task after this many silent seconds")
    ap.add_argument("--engine", choices=engine_facts.ENGINES,
                    help="mentat: model engine (default: MENTAT_ENGINE, else llamacpp). Scores on different engines are "
                         "separate series, never compared")
    ap.add_argument("--conductor", help="mentat: conductor model when it differs from --model (role factorial, #366)")
    ap.add_argument("--stop-zero", type=int, default=0, metavar="N",
                    help="score the rest as fails, unrun, once the first N tasks all fail (#366 cap)")
    ap.add_argument("--no-orchestrator", action="store_true", help="mentat: single agent instead of orchestrator")
    ap.add_argument("--edit-check", choices=["on", "off"], default="on",
                    help="mentat: edit transactions (src/mentat/edittx.py), on by default; off for an A/B")
    ap.add_argument("--compact-at", type=float, help="mentat: auto-compact at this share of the context "
                    "(MENTAT_COMPACT_AT, default 0.85)")
    ap.add_argument("--switch", default="", help="mentat: comma-separated harness switches to turn on "
                    "(names: src/mentat/switches.py); the rest are forced off. "
                    "NO_SLIM_TOOLS turns off that default-on one")
    ap.add_argument("--prs", action="store_true", help="only the reviewed dev-pr tasks made from merged PRs (pr_tasks.json; blind ones need --heldout)")
    ap.add_argument("--heldout", action="store_true",
                    help="only the held-out PR tasks (\"heldout\": true in pr_tasks.json): never tune a harness on these")
    ap.add_argument("--sweep", help="mentat: semicolon-separated switch sets run one after another on the same "
                    "tasks, each into OUT/<set>; 'base' (or base1, base2...) is all off "
                    "(SLIM_TOOLS stays on), e.g. 'base1;SOME_SWITCH;base2'. A set whose summary is finished is skipped (resume)")
    ap.add_argument("--hardware", choices=["full", "small", "cpu"],
                    help="mentat: simulate a hardware tier (src/mentat/hardware.py); the model defaults to the tier's")
    ap.add_argument("--vram-gb", type=float, help="mentat: pretend the GPU has this many GB (with --hardware)")
    ap.add_argument("--smoke", action="store_true", help=f"only the smoke set: {', '.join(SMOKE)}")
    ap.add_argument("--hinge", action="store_true",
                    help=f"10 non-heldout hinge tasks for DOE screening: {', '.join(HINGE)}")
    ap.add_argument("--out", help="results folder (default bench/selfhost/results/<agent>-<time>)")
    ap.add_argument("--keep", action="store_true", help="keep the task clones")
    ap.add_argument("--selftest", action="store_true", help="check every task's check against its reference fix")
    ap.add_argument("--summary", metavar="DIR", nargs="+",
                    help="print the table of earlier run(s); with several, later folders win per task (for reruns)")
    ap.add_argument("--suite", choices=["repo", "laptop"], default="repo",
                    help="laptop: the one-shot engineer asks of laptop_suite.py instead of the repo tasks")
    ap.add_argument("--threads", type=int, default=4, help="laptop suite: CPU threads for the model")
    a = ap.parse_args()
    if a.suite == "laptop":  # vast.py runs run.py, so `-- --suite laptop` brings the laptop suite to a rented box
        import laptop_suite
        return laptop_suite.main(["--model", a.model or "qwen3.5:4b", "--out", a.out or "laptop-results",
                                  "--threads", str(a.threads), "--limit", str(a.limit),
                                  *(["--only", a.only] if a.only else [])])
    if a.sweep:
        return sweep(a)
    pick = a.only.split(",") if a.only else (HINGE if a.hinge else (SMOKE if a.smoke else None))
    listed = json.loads(Path(a.tasks).read_text()) if a.tasks else ALL_TASKS
    by_id = {t["id"]: t for t in listed}  # --only order is run order (--stop-zero reads the first N)
    if pick:
        tasks = [by_id[i] for i in pick if i in by_id]
    elif a.tasks:
        tasks = listed
    elif a.heldout:
        tasks = [t for t in PR_TASKS if t.get("heldout")]
    else:
        # blind tasks run only through --heldout (milestone scores), never in a tuning run (handoff.d/heldout-split.md)
        tasks = [t for t in PR_TASKS if not t.get("heldout")] if a.prs else list(TASKS)
    if not has_chromium():   # uicheck tasks (from_prs.py --ui) can't be checked here: skip, don't score a fail
        skipped = [t["id"] for t in tasks if "chromium" in (t.get("needs") or [])]
        if skipped:
            print(f"skipping {len(skipped)} task(s) that need Chromium (none found): {', '.join(skipped)}")
            tasks = [t for t in tasks if t["id"] not in skipped]
    switches = {
                "MENTAT_EDIT_CHECK": "1" if a.edit_check == "on" else "0"}
    sys.path.insert(0, str(Path(a.harness) / "src"))
    from mentat import switches as switches_mod  # the harness's own list, so an older harness just has fewer
    want = {x.strip().upper() for x in a.switch.split(",") if x.strip()}
    # default-on switches: NAME or NO_NAME sets one; unnamed keeps the environment's value, written down in meta
    graduated = list(getattr(switches_mod, "DEFAULT_ON", []))
    known = switches_mod.NAMES + graduated + [f"NO_{n}" for n in graduated]
    unknown = want - set(known)
    if unknown:
        ap.error(f"unknown switch(es) {', '.join(sorted(unknown))}; known: {', '.join(known)}")
    if both := [n for n in graduated if {n, f"NO_{n}"} <= want]:
        ap.error(f"{both[0]} and NO_{both[0]} are both named")
    for n in graduated:
        now = os.environ.get(f"MENTAT_{n}", "").strip().lower() not in ("0", "off", "false", "no")
        switches[f"MENTAT_{n}"] = "0" if f"NO_{n}" in want else ("1" if n in want or now else "0")
    switches.update({f"MENTAT_{n}": "1" if n in want else "0" for n in switches_mod.NAMES})
    if a.compact_at:
        switches["MENTAT_COMPACT_AT"] = str(a.compact_at)
    if a.conductor:
        switches["MENTAT_CONDUCTOR_MODEL"] = a.conductor
    if a.summary:
        by_id: dict[str, dict] = {}
        metas = [json.loads((Path(d) / "summary.json").read_text()) for d in a.summary]
        engine_facts.check_one_series(metas, a.summary)
        for meta in metas:
            for r in meta["results"]:
                r["category"] = category(r)
                by_id[r["id"]] = r
        order = [t["id"] for t in ALL_TASKS]
        print(table(sorted(by_id.values(), key=lambda r: order.index(r["id"]) if r["id"] in order else 99)))
        return 0
    if a.selftest:
        return selftest(Path(a.repo), tasks)
    if a.hardware:
        switches["MENTAT_HW"] = a.hardware
        if a.vram_gb is not None:
            switches["MENTAT_VRAM_GB"] = str(a.vram_gb)
        sys.path.insert(0, str(Path(a.harness) / "src"))
        from mentat import hardware
        tier = hardware.pick(a.vram_gb, a.hardware)
        a.model = a.model or tier.model
    model = a.model or ("gemma4:12b" if a.agent == "mentat" else None)
    engine = None
    if a.agent == "mentat":
        name = a.engine or engine_facts.default(Path(a.harness))
        switches["MENTAT_ENGINE"] = name  # the agent's engine; grading never sees it (grading_env)
        engine = engine_facts.facts(name, model, Path(a.harness))
    out = Path(a.out or HERE / "results" / f"{a.agent}-{(model or 'default').replace(':', '_')}-{time.strftime('%Y%m%d-%H%M')}")
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="mentat-bench-kept-", dir=scratch.base())) if a.keep else scratch.folder("mentat-bench-run-")
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=a.harness, capture_output=True, text=True).stdout.strip()
    meta = {"agent": a.agent, "model": model, "harness": head, "commit": head, "base": BASE, "orchestrator": not a.no_orchestrator,
            "engine": engine, "conductor": a.conductor or model, "switches": switches,
            "seed": os.environ.get("MENTAT_SEED"), "env": mentat_env(switches) if a.agent == "mentat" else {},
            "started": time.strftime("%Y-%m-%d %H:%M:%S"), "results": []}
    for n, t in enumerate(tasks):
        if a.stop_zero and n >= a.stop_zero and not any(r["pass"] for r in meta["results"]):
            meta["results"].append({"id": t["id"], "kind": t["kind"], "pass": False, "end": "stopped_zero",
                                    "category": "stopped_zero", "wall_s": 0, "tool_calls": 0,
                                    "invalid_tool_calls": 0, "stalls": 0, "asks": 0, "changed": [], "overreach": []})
            (out / "summary.json").write_text(json.dumps(meta, indent=1))
            print(f"   {t['id']}: not run, the first {a.stop_zero} all failed (scored fail)", flush=True)
            continue
        if a.agent == "mentat" and not (Path(a.harness) / "src" / "mentat" / "agent.py").is_file():
            print(f"harness {a.harness} has no src/mentat (moved or deleted?); stopping", flush=True)
            break
        tdir = out / t["id"]
        tdir.mkdir(exist_ok=True)
        print(f"[{time.strftime('%H:%M:%S')}] {t['id']} ...", flush=True)
        clone, rev = prepare(t, Path(a.repo), work)
        t = {**t, "note": f"\n\n{a.note}" if a.note else ""}
        closed = outside.places(Path(a.repo), Path(a.harness))
        with outside.shut(closed):
            if a.agent == "mentat":
                m = run_mentat(t, clone, model, a.limit, tdir / "events.jsonl", not a.no_orchestrator, a.hang,
                               Path(a.harness), not a.no_steer, switches)
            else:
                m = run_claude(t, clone, model, a.limit, tdir / "events.jsonl")
        looked = outside.looked_outside(tdir / "events.jsonl", closed, t.get("reference_commit", ""))
        if not clone.is_dir() or not (clone / ".git").exists():
            changed = []
            (tdir / "diff.patch").write_text("")
            ok, reg, log = False, False, f"clone missing or corrupted: {clone}\n"
        else:
            changed = [f for f in changed_files(clone, rev) if not f.startswith(".mentat/")]
            with (tdir / "diff.patch").open("w") as df:
                subprocess.run(["git", "diff", rev], cwd=clone, stdout=df, check=False)
            ok, reg, log = check(t, clone, rev)
        (tdir / "check.log").write_text(log)
        r = {"id": t["id"], "kind": t["kind"], **m, "task_ok": ok, "regression_ok": reg,
             "looked_outside": looked,  # what gave it away; such a run may have copied the merged fix
             "pass": ok and reg and m["end"] == "done" and not looked,
             "pass_on_disk": ok and reg and bool(changed) and not looked,   # #430: the diff left on disk, finished or not
             "changed": changed, "overreach": [f for f in changed if f not in t.get("scope", [])]}
        r["category"] = category(r)
        if a.agent == "mentat":
            save_engine_log(r, Path.home() / ".local/share/mentat/engine", tdir)
        meta["results"].append(r)
        if m.get("traces"):
            try:
                sys.path.insert(0, str(Path(a.harness) / "src"))
                from mentat import trace as trace_mod
                trace_mod.save_bench(m["traces"], task_id=t["id"], outcome="pass" if r["pass"] else "fail")
            except Exception:  # noqa: BLE001 - never fail a bench run on telemetry write
                pass
        (out / "summary.json").write_text(json.dumps(meta, indent=1))
        print(f"   {'PASS' if r['pass'] else 'fail'} ({r['category']}) {r['wall_s']}s tools={r['tool_calls']} "
              f"invalid={r['invalid_tool_calls']} stalls={r['stalls']} changed={changed}", flush=True)
        if not a.keep:
            shutil.rmtree(clone, ignore_errors=True)
    meta["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (out / "summary.json").write_text(json.dumps(meta, indent=1))
    (out / "summary.md").write_text(f"# {a.agent} {model or ''} (harness {head})\n\n" + table(meta["results"]) + "\n")
    print(table(meta["results"]))
    if not a.keep:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
