#!/usr/bin/env python3
"""The GPU queue: the job holding ~/.cache/mentat/gpu.lock, the jobs waiting in gpu-wait.sh or on the
lock, the model Ollama has loaded and VRAM use. It never touches a job or the lock.
Standard library only, so it also runs as a plain file (gpu-wait.sh --install copies it beside itself).

    mentat gpu [--json]                        # installed CLI
    python3 ~/.cache/mentat/gpu_queue.py       # anywhere, no venv
    python3 scripts/gpu_queue.py --json        # from the repo
    gpu_queue.py --free                        # gpu-run.sh, once it holds the lock: unload llama.cpp's idle models
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request

LOCK = os.environ.get("MENTAT_GPU_LOCK") or os.path.expanduser("~/.cache/mentat/gpu.lock")
HOME = os.path.expanduser("~")


def _boot_time():
    try:
        with open("/proc/stat") as f:
            for line in f:
                if line.startswith("btime"):
                    return int(line.split()[1])
    except OSError:  # native Windows or macOS: no /proc; the CLI only imports this module there
        pass
    return 0


_HZ = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100  # os.sysconf is Unix-only
_BOOT = _boot_time()


def _procs():
    """pid -> {ppid, start (epoch s), argv, cwd} for every process we can read."""
    out = {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open(f"/proc/{d}/stat") as f:
                stat = f.read()
            with open(f"/proc/{d}/cmdline", "rb") as f:
                argv = [a.decode(errors="replace") for a in f.read().split(b"\0") if a]
        except OSError:
            continue
        fields = stat[stat.rindex(")") + 2:].split()
        try:
            cwd = os.readlink(f"/proc/{d}/cwd")
        except OSError:
            cwd = ""
        out[int(d)] = {"ppid": int(fields[1]), "start": _BOOT + int(fields[19]) / _HZ, "argv": argv, "cwd": cwd}
    return out


def _lock_holders():
    """pids holding a flock on gpu.lock, from /proc/locks (blocked waiters show as '->' lines)."""
    try:
        ino = os.stat(LOCK).st_ino
    except OSError:
        return set(), set()
    held, blocked = set(), set()
    with open("/proc/locks") as f:
        for line in f:
            parts = line.split()
            waiting = len(parts) > 1 and parts[1] == "->"
            if waiting:
                parts = parts[:1] + parts[2:]
            if len(parts) > 5 and parts[1] == "FLOCK" and parts[5].endswith(f":{ino}"):
                (blocked if waiting else held).add(int(parts[4]))
    return held, blocked


def _short(path):
    return path.replace(HOME, "~", 1) if path.startswith(HOME) else path


def _where(cwd):
    """A readable place: a worktree or bench folder name, else the folder."""
    m = re.search(r"/\.worktrees/([^/]+)", cwd) or re.search(r"/\.cache/mentat-bench/([^/]+)", cwd)
    if m:
        return m.group(1)
    return os.path.basename(cwd.rstrip("/")) or cwd


def _label(cmd):
    """A readable name for a job command line."""
    if not cmd:
        return "job"
    m = re.search(r"bench/selfhost/run\.py(.*)", cmd)
    if m:
        rest = m.group(1)
        only = re.search(r"--only[ =]([^ ]+)", rest)
        out = re.search(r"--out[ =]([^ ]+)", rest)
        if only:
            cases = only.group(1).split(",")
            return "bench " + cases[0] + (f" +{len(cases) - 1}" if len(cases) > 1 else "")
        return "bench " + (os.path.basename(out.group(1)) if out else "selfhost")
    toks = cmd.split()
    for i, tok in enumerate(toks):
        base = os.path.basename(tok)
        if re.search(r"\.(py|sh|mjs|js)$", base) and base not in ("gpu-wait.sh", "gpu_queue.py"):
            name = re.sub(r"\.(py|sh|mjs|js)$", "", base).replace("_", " ").replace("-", " ")
            arg = next((a for a in toks[i + 1:i + 2] if not a.startswith("-") and "/" not in a), "")
            return (name + " " + arg[:28]).strip()
    return os.path.basename(toks[0])


def _after_lock(cmd):
    """The command a shell line runs under `flock .../gpu.lock`, if any."""
    m = re.search(r"flock\s+\S*gpu\.lock\s+(.+?)(?:\s*(?:;|&&|\|\||\||>|2>|<)|'|$)", cmd)
    return m.group(1) if m else ""


def jobs(now=None):
    now = now or time.time()
    procs = _procs()
    held, blocked = _lock_holders()

    def shell_line(pid):
        argv = procs.get(pid, {}).get("argv", [])
        return " ".join(argv)

    running, waiting, seen = [], [], set()
    for pid, p in procs.items():
        line = " ".join(p["argv"])
        argv0 = p["argv"][0] if p["argv"] else ""
        named = argv0[len("gpu-job:"):] if argv0.startswith("gpu-job:") else ""
        is_flock = (named or os.path.basename(argv0) == "flock") and "gpu.lock" in line
        if is_flock and pid in held:
            cmd = " ".join(p["argv"][2:])
            running.append({"name": named or _label(cmd), "where": _where(p["cwd"]), "pid": pid,
                            "since": p["start"], "seconds": int(now - p["start"]), "cmd": cmd})
        elif is_flock:
            cmd = " ".join(p["argv"][2:])
            waiting.append({"name": named or _label(cmd), "where": _where(p["cwd"]), "pid": pid, "on": "lock",
                            "since": p["start"], "seconds": int(now - p["start"]), "cmd": cmd})
        elif any(os.path.basename(a) == "gpu-run.sh" for a in p["argv"][:2]):
            parent0 = (procs.get(p["ppid"], {}).get("argv") or [""])[0]
            if parent0.startswith("gpu-job:"):
                continue  # the memory watch gpu-run.sh leaves beside its running job, not a waiting job
            # gpu-run.sh between gpu-wait.sh and flock: its memory guard waits for free RAM.
            if any(os.path.basename(c["argv"][1] if len(c["argv"]) > 1 else "") == "gpu-wait.sh"
                   for c in procs.values() if c["ppid"] == pid):
                continue  # still in gpu-wait.sh, listed there under its name
            args = p["argv"][2:] if os.path.basename(p["argv"][0]) != "gpu-run.sh" else p["argv"][1:]
            seen.add(pid)
            waiting.append({"name": args[0] if args else "gpu-run", "where": _where(p["cwd"]), "pid": pid,
                            "on": "ram", "since": p["start"], "seconds": int(now - p["start"]),
                            "cmd": " ".join(args[1:])})
        elif any(os.path.basename(a) == "gpu-wait.sh" for a in p["argv"][:2]):
            if p["ppid"] in seen or "--install" in p["argv"]:
                continue
            seen.add(p["ppid"])
            args = p["argv"][2:] if os.path.basename(p["argv"][0]) != "gpu-wait.sh" else p["argv"][1:]
            given = " ".join(a for a in args[1:] if not a.startswith("-"))
            cmd = _after_lock(shell_line(p["ppid"])) or shell_line(p["ppid"])
            waiting.append({"name": given or _label(cmd), "where": _where(p["cwd"]), "pid": pid,
                            "on": "idle", "since": p["start"], "seconds": int(now - p["start"]), "cmd": cmd})
    for pid in held - {r["pid"] for r in running}:
        # A holder that is not flock(1), e.g. a Python job taking the lock itself.
        p = procs.get(pid)
        if p:
            cmd = " ".join(p["argv"])
            running.append({"name": _label(cmd), "where": _where(p["cwd"]), "pid": pid,
                            "since": p["start"], "seconds": int(now - p["start"]), "cmd": cmd})
    _merge_gate(running, waiting, procs, now)
    waiting.sort(key=lambda w: w["since"])
    return running, waiting


GATE_STATE = os.environ.get("MENTAT_GPU_GATE_STATE") or os.path.expanduser("~/.cache/mentat/gpu-gate.json")


def _merge_gate(running, waiting, procs, now):
    """Calls queued in the Ollama gate (gpugate.py): its turn shows the caller, its queue joins ours."""
    try:
        with open(GATE_STATE) as f:
            gate = json.load(f)
    except (OSError, ValueError):
        return
    gpid = gate.get("pid")
    if gpid not in procs:
        return
    running[:] = [r for r in running if r["pid"] != gpid]
    r = gate.get("running")
    if r:
        running.append({"name": r.get("name") or "ollama call", "where": r.get("where", ""), "pid": r.get("pid") or gpid,
                        "since": r.get("since", now), "seconds": int(now - r.get("since", now)), "cmd": r.get("path", ""),
                        "via": "gate"})
    for w in gate.get("waiting") or []:
        waiting.append({"name": w.get("name") or "ollama call", "where": w.get("where", ""), "pid": w.get("pid") or gpid,
                        "on": "gate", "since": w.get("queued", now), "seconds": int(now - w.get("queued", now)),
                        "cmd": w.get("path", "")})


def ollama():
    try:
        api = os.environ.get("MENTAT_OLLAMA_API", "").rstrip("/") or "http://127.0.0.1:11434"
        with urllib.request.urlopen(api + "/api/ps", timeout=3) as r:
            data = json.load(r)
    except Exception as e:  # noqa: BLE001 - Ollama down is a state, not an error
        return {"up": False, "error": str(e), "models": []}
    models = [{"name": m.get("name"), "vram_mb": round(m.get("size_vram", 0) / 2**20),
               "size_mb": round(m.get("size", 0) / 2**20), "context": m.get("context_length"),
               "until": m.get("expires_at")} for m in data.get("models", [])]
    return {"up": True, "models": models}


def free_llamacpp():
    """Unload the models of mentat's llama.cpp server, so a job gets the whole GPU. The next chat loads them again."""
    try:
        with open(os.path.expanduser("~/.local/share/mentat/engine/key")) as f:
            key = f.read().strip()
        api = os.environ.get("MENTAT_LLAMACPP_API", "").rstrip("/")
        api = api if api.startswith("http://127.0.0.1:") and api[17:].isdigit() else "http://127.0.0.1:11435"

        def call(path, body=None):
            req = urllib.request.Request(api + path, data=body and json.dumps(body).encode(),
                                         headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(req, timeout=30) as r:
                return json.load(r)
        for m in call("/models").get("data") or []:
            if (m.get("status") or {}).get("value") in ("loaded", "loading", "sleeping"):
                call("/models/unload?wait=1", {"model": m["id"]})
    except (OSError, ValueError, KeyError):  # no such server here, or it is stopped
        pass


def gpu():
    if not shutil.which("nvidia-smi"):
        return None
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.used,memory.total,utilization.gpu",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5).stdout
        name, used, total, util = [x.strip() for x in out.splitlines()[0].split(",")]
        return {"name": name, "used_mb": int(used), "total_mb": int(total), "util": int(util)}
    except Exception:  # noqa: BLE001
        return None


def snapshot():
    now = time.time()
    running, waiting = jobs(now)
    return {"time": now, "host": os.uname().nodename, "running": running, "waiting": waiting,
            "ollama": ollama(), "gpu": gpu()}


def _dur(s):
    s = int(s)
    if s < 60:
        return f"{s}s"
    if s < 3600:
        return f"{s // 60}m"
    return f"{s // 3600}h{s % 3600 // 60:02d}m"


def text(snap):
    lines = []
    g = snap["gpu"]
    if g:
        lines.append(f"gpu  {g['used_mb'] / 1024:.1f}/{g['total_mb'] / 1024:.0f} GB  {g['util']}%  {g['name']}")
    o = snap["ollama"]
    if not o["up"]:
        lines.append("ollama  down")
    else:
        lines.append("ollama  " + (", ".join(f"{m['name']} ({m['vram_mb'] / 1024:.1f} GB)" for m in o["models"])
                                   or "no model loaded"))
    if snap["running"]:
        for r in snap["running"]:
            lines.append(f"run  {r['name']}  [{r['where']}]  {_dur(r['seconds'])}  pid {r['pid']}")
    else:
        lines.append("run  nothing holds the lock")
    for w in snap["waiting"]:
        lines.append(f"wait {w['name']}  [{w['where']}]  {_dur(w['seconds'])} on {w['on']}  pid {w['pid']}")
    if not snap["waiting"]:
        lines.append("queue  empty")
    return "\n".join(lines)


def available():
    """True on a machine that uses the GPU lock (odin), so the gpu_status tool is offered only there."""
    return os.path.exists(LOCK)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--free" in argv:
        free_llamacpp()
        return 0
    snap = snapshot()
    if "--json" in argv:
        json.dump(snap, sys.stdout)
        sys.stdout.write("\n")
    else:
        print(text(snap))
    return 0


if __name__ == "__main__":
    sys.exit(main())
