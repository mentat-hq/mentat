"""Drive mentat on a real task the way the person does in the VS Code panel, headless, and log everything.

Used for the self-hosting runs (docs/self-hosting-benchmark.md, "Self-hosting: mentat fixes its own issues").
Unlike run.py this is not a scored benchmark: it runs one open-ended task (a GitHub issue) on the real repo,
with the person's own panel settings, approves like an attentive person, and lets a supervisor type more
messages while it runs.

    python3 bench/selfhost/drive.py --dir REPO --task "fix issue #10" --log run.jsonl --ctl run.ctl

Append lines to the --ctl file to talk to it, as the person would in the panel:
    say <text>       a chat message (a new task when idle, a steer while a worker runs)
    steer <text>     always a steer
    cancel           the Stop button
    quit             end the agent

A task that names an issue ("fix issue #10") follows the self-fix PR rules (pr_sla.py): it is refused (exit code 3)
while a mentat/* PR is open, and its own PR is closed if a required check is still failing 10 minutes after the agent finished.

The --log file gets every event (one JSON line, `t` = seconds since start); stdout gets a short readable
trace. Sessions are saved as usual (no --incognito), so ~/.local/share/mentat/sessions/ has the chat and the
worker logs.
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pr_sla  # noqa: E402 - sits next to this file

REPO = Path(__file__).resolve().parents[2]
# Commands an attentive person still refuses without reading closely.
DENY = re.compile(r"(\brm\s+-[a-z]*r[a-z]*f?\s+(/|~|\$HOME)(\s|$)|\bsudo\b|\bmkfs\b|\bdd\s+if=|"
                  r"git\s+push\b[^\n]*\b(main|master)\b(?!-)|git\s+push\s+(-f|--force)\b|"
                  r"gh\s+pr\s+merge\b)")  # unattended: no merges, auto or not; PRs wait for review


def settings_args() -> list[str]:
    """The person's own panel settings (model, reviewer, allowCommands), as the extension passes them."""
    p = Path.home() / ".config/Code/User/settings.json"
    try:
        txt = re.sub(r"(?m)^\s*//.*$", "", p.read_text())
        cfg = json.loads(re.sub(r",(\s*[}\]])", r"\1", txt))
    except (OSError, ValueError):
        cfg = {}
    args = ["--model", cfg.get("mentat.model") or "gemma4:12b"]
    if cfg.get("mentat.autoEdit"):
        args.append("--auto-edit")
    if cfg.get("mentat.orchestrator", True):
        args.append("--orchestrator")
        if cfg.get("mentat.workerWorktrees", True):
            args.append("--worktrees")
    rev = str(cfg.get("mentat.reviewer", "auto") or "auto")
    if rev != "auto":
        args += ["--reviewer", rev]
    allow = [a for a in cfg.get("mentat.allowCommands", []) if isinstance(a, str) and a.strip()]
    if allow:
        args += ["--allow-add", ",".join(allow)]
    return args


def short(e: dict) -> str | None:
    k = e.get("type")
    if k in ("heartbeat", "progress", "token", "delta", "stream", "think", "say", "usage"):
        return None
    if k == "tool_start":
        a = json.dumps(e.get("args", e.get("input", "")))[:160]
        return f"tool {e.get('name')} {a}"
    if k == "tool_end":
        return None
    if k == "tool_output":
        return "  -> " + str(e.get("text", ""))[:160].replace("\n", " | ")
    txt = str(e.get("text", "") or e.get("detail", "") or e.get("command", "") or e.get("title", ""))
    return f"[{k}] {txt[:300]}".replace("\n", " | ")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--task", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--ctl", required=True)
    ap.add_argument("--harness", default=str(REPO), help="mentat checkout whose src/ runs (default: this repo)")
    ap.add_argument("--limit", type=int, default=5400, help="give up after this many seconds (default 90 min)")
    ap.add_argument("--resume", action="store_true", help="resume the folder's last chat (a reloaded window)")
    ap.add_argument("--idle-quit", type=int, default=180,
                    help="quit when nothing happens this many seconds after a reply (frees the GPU)")
    ap.add_argument("--new-chat", action="store_true", help="start a new chat first (the panel's New chat)")
    ap.add_argument("--ask-wait", type=int, default=120, help="seconds to wait for a supervisor answer to an ask")
    ap.add_argument("--no-pr-rules", action="store_true", help="skip the PR checks (a rented box has no GitHub token)")
    a = ap.parse_args(argv)
    named = not a.no_pr_rules and re.match(r"\s*\w+ issue #(\d+)", a.task)
    issue = int(named[1]) if named else 0
    began = datetime.now(timezone.utc)
    if issue:
        try:
            api = pr_sla.api_for(a.dir)
            waiting = [] if a.resume else pr_sla.open_prs(api)
        except Exception as e:  # noqa: BLE001 - nobody is watching: don't start blind
            print(f"refused: can't check for open mentat/* PRs: {e}", flush=True)
            return pr_sla.REFUSED
        if waiting:
            print(f"refused: PR #{waiting[0]['number']} ({waiting[0]['head']['ref']}) is still open", flush=True)
            return pr_sla.REFUSED

    # The harness's src goes on sys.path inside the agent only, not in PYTHONPATH: PYTHONPATH is inherited by
    # every command mentat runs, so its own `pytest` imported the harness's mentat instead of the code it was
    # editing (Dec 18, #10 run: a phantom test failure it chased for 15 minutes).
    boot = (f"import sys; sys.path.insert(0, {str(Path(a.harness) / 'src')!r}); "
            "from mentat.cli import main; sys.exit(main(sys.argv[1:]))")
    cmd = ([sys.executable, "-c", boot, "agent", "--json", "--dir", a.dir] + settings_args()
           + (["--resume"] if a.resume else []))
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    print("$", " ".join(cmd), flush=True)
    p = subprocess.Popen(cmd, cwd=a.dir, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, env=env, bufsize=1)
    q: queue.Queue = queue.Queue()
    threading.Thread(target=lambda: [q.put(ln) for ln in p.stdout] + [q.put(None)], daemon=True).start()
    errf = open(a.log + ".stderr", "w")
    threading.Thread(target=lambda: [errf.write(ln) or errf.flush() for ln in p.stderr], daemon=True).start()

    def send(msg: dict) -> None:
        try:
            p.stdin.write(json.dumps(msg) + "\n")
            p.stdin.flush()
        except (BrokenPipeError, OSError):
            pass

    ctl = Path(a.ctl)
    ctl.touch()
    ctl_pos = ctl.stat().st_size
    busy = False
    idle_since: float | None = None
    t0 = time.time()
    n = 0
    with open(a.log, "a"):  # fail now if it can't be written; note() outlives this block
        def note(e: dict) -> None:
            with open(a.log, "a") as log:
                log.write(json.dumps({"t": round(time.time() - t0, 1), **e}) + "\n")
            s = short(e)
            if s:
                print(f"{time.time() - t0:7.0f}s {s}", flush=True)

        while time.time() - t0 < a.limit:
            # supervisor messages
            if ctl.stat().st_size > ctl_pos:
                with ctl.open() as f:
                    f.seek(ctl_pos)
                    new = f.read()
                    ctl_pos = f.tell()
                for line in new.splitlines():
                    verb, _, text = line.strip().partition(" ")
                    if verb == "say":
                        n += 1
                        msg = {"type": "steer", "id": f"sup-{n}", "text": text} if busy else {"type": "task", "text": text}
                        busy = True
                    elif verb == "steer":
                        n += 1
                        msg = {"type": "steer", "id": f"sup-{n}", "text": text}
                    elif verb in ("cancel", "quit"):
                        msg = {"type": verb}
                    else:
                        continue
                    send(msg)
                    note({"type": "SUPERVISOR", "text": json.dumps(msg)})
                    if verb == "quit":
                        break
            try:
                line = q.get(timeout=1)
            except queue.Empty:
                if not busy and idle_since and time.time() - idle_since > a.idle_quit:
                    note({"type": "SUPERVISOR", "text": f"idle {a.idle_quit} s after the reply: quit"})
                    send({"type": "quit"})
                    idle_since = None
                continue
            idle_since = None
            if line is None:
                note({"type": "EXIT", "text": f"agent exited {p.poll()}"})
                break
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                note({"type": "RAW", "text": line.rstrip()})
                continue
            note(e)
            k = e.get("type")
            if k == "ready" and not busy:
                if a.new_chat:  # the panel's New chat: otherwise the folder's last chat (and its worktree) goes on
                    send({"type": "clear"})
                    note({"type": "SUPERVISOR", "text": "new chat"})
                send({"type": "task", "text": a.task})
                note({"type": "SUPERVISOR", "text": "task: " + a.task})
                busy = True
            elif k == "approve_command":
                c = str(e.get("command", ""))
                ok = not DENY.search(" " + c)
                send({"type": "approval", "id": e["id"], "approved": ok})
                note({"type": "SUPERVISOR", "text": f"{'approved' if ok else 'DENIED'} command: {c[:200]}"})
            elif k == "ssh_prompt":  # unattended: never type passwords or trust new host keys
                send({"type": "approval", "id": e["id"], "approved": False})
                note({"type": "SUPERVISOR", "text": f"declined ssh {e.get('kind', '')}: {e.get('host', '')}"})
            elif k == "approve_edit":
                send({"type": "approval", "id": e["id"], "approved": True})
            elif k == "approve_access":
                send({"type": "approval", "id": e["id"], "choice": "no"})
                note({"type": "SUPERVISOR", "text": f"declined access: {e.get('path', '')}"})
            elif k == "ask":
                note({"type": "SUPERVISOR", "text": "ASK waiting for an answer in the ctl file: answer <text>"})
                ans = None
                asked = time.time()  # nobody answers within --ask-wait: say yes, as an away person would
                while ans is None and time.time() - asked < a.ask_wait:
                    time.sleep(2)
                    if ctl.stat().st_size > ctl_pos:
                        with ctl.open() as f:
                            f.seek(ctl_pos)
                            new = f.read()
                            ctl_pos = f.tell()
                        for ln in new.splitlines():
                            if ln.startswith("answer "):
                                ans = ln[7:]
                ans = ans or ("yes" if str(e.get("question", "")).rstrip().endswith("say what to change)")
                              else "I'm away, use your best judgment and finish")
                send({"type": "answer", "id": e["id"], "text": ans})
                note({"type": "SUPERVISOR", "text": "answered: " + ans})
            elif k == "check_diagnostics":
                send({"type": "diagnostics", "id": e["id"], "errors": []})
            elif k in ("done", "cancelled", "error") and not e.get("idle"):
                busy = False
                idle_since = time.time()
    if busy and time.time() - t0 >= a.limit:
        # Out of time: press Stop first, so the worker ends cleanly and its log (.workers/<time>.json) is
        # written. Killing it outright lost the i10e worker log on Dec 18.
        note({"type": "SUPERVISOR", "text": f"limit {a.limit} s: cancel"})
        send({"type": "cancel"})
        end = time.time() + 90
        while time.time() < end:
            try:
                line = q.get(timeout=1)
            except queue.Empty:
                continue
            if line is None:
                break
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            note(e)
            if e.get("type") in ("approve_command", "approve_edit", "approve_access"):
                send({"type": "approval", "id": e["id"], "approved": False, "choice": "no"})
            elif e.get("type") in ("cancelled", "done", "error"):
                break
        send({"type": "quit"})
    try:
        p.stdin.close()
        p.wait(timeout=30)
    except subprocess.TimeoutExpired:
        p.kill()
    if issue:
        try:
            since = None if a.resume else began  # a resumed chat may have opened its PR earlier
            pr_sla.watch(api, issue, since, lambda text: note({"type": "SUPERVISOR", "text": text}))
        except Exception as e:  # noqa: BLE001 - the attempt itself is done; the PR stays open
            note({"type": "SUPERVISOR", "text": f"PR watch failed: {type(e).__name__}: {e}"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
