"""Decides whether Qwen can use gh, by the rule in plan.md. Each question is its own GPU job, so chats get a turn between them.
  run.py drive REPO OUT            the whole test: starts one `gpu-run.sh` job per question, stops when the rule is decided
  run.py one REPO OUT ARM TASK     one question (what the job runs)
MENTAT_LLAMACPP_API / GH / GPU_RUN / KEY can be set for a dry run."""
import json, os, queue, re, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
TASKS = json.loads((HERE / "tasks.json").read_text())
LIMIT = int(os.environ.get("LIMIT") or 360)
SEED = "42"
HOME = Path.home()
API = os.environ.get("MENTAT_LLAMACPP_API", "http://127.0.0.1:11435")
KEY = Path(os.environ.get("KEY") or HOME / ".local/share/mentat/engine/key")
MODELS = Path(os.environ.get("MODELS") or HOME / ".local/share/mentat/models")
GH = os.environ.get("GH") or shutil.which("gh")
GPU_RUN = os.environ.get("GPU_RUN", str(HOME / ".cache/mentat/gpu-run.sh"))
SUFFIX = "\n\nOnly look things up, change nothing. I'm away, so don't ask me anything. End with the answer."


def grade(task, text):
    ok = all(re.search(rf"(?<![\w]){p}" if not p.isdigit() else rf"(?<!\d){p}(?!\d)", text) for p in task["all"])
    return ok and not any(re.search(rf"(?<!\d){p}(?!\d)", text) for p in task["not"])


def one(repo, out, arm, tid):
    task = next(t for t in TASKS if t["id"] == tid)
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    stem = out / f"{arm}-{tid}"
    box = Path(tempfile.mkdtemp(prefix="ghbox-", dir="/tmp")); os.chmod(box, 0o700)
    (box / "proj").mkdir(); (box / "home").mkdir(); (box / "proj/README.md").write_text("# mentat\n\nA folder for questions about the GitHub repository mentat-hq/mentat.\n")
    git = ["git", "-C", str(box / "proj")]
    subprocess.run([*git, "init", "-q", "-b", "main"], check=True)
    subprocess.run([*git, "remote", "add", "origin", "https://github.com/mentat-hq/mentat.git"], check=True)
    if arm == "note":
        (box / "proj/.mentat").mkdir(); shutil.copy(HERE / "note.md", box / "proj/.mentat/rules.md")
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "-c", "user.name=test", "-c", "user.email=test@localhost", "commit", "-qm", "start"], check=True)
    port = API.rsplit(":", 1)[1]
    shutil.copy(HERE / "gh-in-box", box / "gh"); os.chmod(box / "gh", 0o755)
    helpers = [subprocess.Popen([sys.executable, str(HERE / "broker.py"), str(box / "gh.sock"), GH, f"{stem}.gh.jsonl"]),
               subprocess.Popen([sys.executable, str(HERE / "relay.py"), "unix", str(box / "llm.sock"), port])]
    for s in ("gh.sock", "llm.sock"):
        for _ in range(50):
            if (box / s).exists(): break
            time.sleep(0.1)
    repo = Path(repo).resolve(); py = Path(os.path.realpath(repo / ".venv/bin/python")).parents[1]
    b = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
    for d in ("/usr", "/bin", "/sbin", "/lib", "/lib64", "/etc"):
        if os.path.exists(d): b += ["--ro-bind", d, d]
    if not str(py).startswith("/usr"): b += ["--ro-bind", str(py), str(py)]
    alias = Path(os.path.join(repo / ".venv/bin", os.readlink(repo / ".venv/bin/python"))).parents[1]  # uv links to a link
    if alias != py and not str(alias).startswith(("/usr", str(repo))): b += ["--ro-bind", str(alias), str(alias)]
    b += ["--ro-bind", str(repo), str(repo), "--bind", str(box / "home"), "/box/home", "--bind", str(box / "proj"), "/box/proj",
          "--ro-bind", str(box / "gh.sock"), "/box/gh.sock", "--ro-bind", str(box / "llm.sock"), "/box/llm.sock",
          "--ro-bind", str(box / "gh"), "/box/bin/gh", "--ro-bind", str(HERE / "relay.py"), "/box/relay.py"]
    if os.path.exists("/usr/bin/gh"): b += ["--ro-bind", str(box / "gh"), "/usr/bin/gh"]
    if KEY.exists(): b += ["--ro-bind", str(KEY), "/box/key"]
    if MODELS.exists(): b += ["--ro-bind", str(MODELS), "/box/models"]
    env = {"HOME": "/box/home", "PATH": f"/box/bin:{repo}/.venv/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "TERM": "dumb", "GH_REPO": "mentat-hq/mentat",
           "MENTAT_LLAMACPP_API": f"http://127.0.0.1:{port}", "MENTAT_LLAMACPP_KEY_FILE": "/box/key", "MENTAT_MODELS_DIR": "/box/models",
           "MENTAT_GPU_LOCK": "/nonexistent", "MENTAT_SEED": SEED, "MENTAT_TRACE_SOURCE": "bench", "PYTHONDONTWRITEBYTECODE": "1"}
    if os.environ.get("MENTAT_VRAM_GB"): env["MENTAT_VRAM_GB"] = os.environ["MENTAT_VRAM_GB"]
    for k, v in env.items(): b += ["--setenv", k, v]
    for nv in ("/dev/nvidia0", "/dev/nvidiactl", "/dev/nvidia-uvm"):  # only so mentat sees which card this is
        if os.path.exists(nv): b += ["--dev-bind", nv, nv]
    inner = f'python3 /box/relay.py tcp {port} /box/llm.sock & sleep 0.7; exec "$@"'
    b += ["--chdir", "/box/proj", "bash", "-c", inner, "x", f"{repo}/.venv/bin/python", "-m", "mentat", "--json", "--dir", "/box/proj",
          "--incognito", "--reviewer", "off", "--orchestrator", "--no-attribution"]
    if os.environ.get("MODEL"): b += ["--model", os.environ["MODEL"]]
    m = {"arm": arm, "task": tid, "end": "limit", "passed": False, "commands": 0, "traces": [], "final": "", "said": ""}
    t0 = time.time(); q = queue.Queue()
    p = subprocess.Popen(b, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(f"{stem}.err", "w"), text=True, bufsize=1)
    threading.Thread(target=lambda: ([q.put(l) for l in p.stdout], q.put(None)), daemon=True).start()
    send = lambda o: (p.stdin.write(json.dumps(o) + "\n"), p.stdin.flush())
    sent = None
    try:
        with open(f"{stem}.events.jsonl", "w") as ev:
            while time.time() - (sent or t0) < (LIMIT if sent else 120):
                try: line = q.get(timeout=1)
                except queue.Empty: continue
                if line is None: m["end"] = "exited"; break
                try: e = json.loads(line)
                except ValueError: continue
                k = e.get("type")
                if k != "heartbeat": ev.write(json.dumps({"t": round(time.time() - t0, 1), **e}) + "\n"); ev.flush()
                if k == "ready" and not sent:
                    m["model"] = e.get("model"); send({"type": "task", "text": task["prompt"] + SUFFIX}); sent = time.time()
                elif k == "trace": m["traces"].append(e.get("trace"))
                elif k in ("say", "text", "token"): m["said"] += str(e.get("text", ""))
                elif k == "approve_command": m["commands"] += 1; send({"type": "approval", "id": e["id"], "approved": True})
                elif k == "approve_edit": send({"type": "approval", "id": e["id"], "approved": True})
                elif k == "approve_access": send({"type": "approval", "id": e["id"], "choice": "no"})
                elif k == "ask": send({"type": "answer", "id": e["id"], "text": "I'm away. Use your best judgment and finish."})
                elif k == "check_diagnostics": send({"type": "diagnostics", "id": e["id"], "errors": []})
                elif k in ("done", "cancelled", "error") and sent and not e.get("idle"):
                    m["end"] = k; m["final"] = str(e.get("text", "")); break
            else:
                if not sent: m["end"] = "never ready"
    finally:
        p.kill()
        for h in helpers: h.kill()
        shutil.rmtree(box, ignore_errors=True)
    m["wall_s"] = round(time.time() - (sent or t0), 1)
    m["passed"] = m["end"] == "done" and grade(task, m["final"] or m["said"])
    m["prompt_tokens_max"] = max([n for t in m["traces"] if t for n in t.get("prompt_tokens", [])] or [0])
    m["valid"] = m["end"] in ("done", "limit")
    Path(f"{stem}.json").write_text(json.dumps(m, indent=1))
    print(json.dumps({k: m[k] for k in ("arm", "task", "end", "passed", "wall_s", "commands", "prompt_tokens_max")}), flush=True)


def drive(repo, out):
    out = Path(out).resolve(); out.mkdir(parents=True, exist_ok=True)
    def arm(name, stop_at=None):
        won = 0
        for i, t in enumerate(TASKS):
            f = out / f"{name}-{t['id']}.json"
            for _ in range(2):
                if f.exists() and json.loads(f.read_text())["valid"]: break
                f.unlink(missing_ok=True)
                cmd = [sys.executable, str(HERE / "run.py"), "one", repo, str(out), name, t["id"]]
                subprocess.run([GPU_RUN, f"gh-test-{name}-{t['id']}", *cmd] if GPU_RUN else cmd)
            if not f.exists() or not json.loads(f.read_text())["valid"]: return None
            won += json.loads(f.read_text())["passed"]
            if stop_at and won >= stop_at: break
            if name == "note" and won + len(TASKS) - 1 - i <= 2: break
        return won
    bare = arm("bare", 4); note = None
    if bare is None: v = "no verdict: a run broke twice for a reason outside the model"
    elif bare >= 4: v = "bare is enough: build nothing"
    else:
        note = arm("note")
        v = ("no verdict: a run broke twice for a reason outside the model" if note is None else
             "park service work and drop MCP for workers" if note <= 2 else
             "build notes that load by name" if note >= bare + 2 else "no note loader, use gh as it is")
    head = subprocess.run(["git", "-C", repo, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    (out / "verdict.json").write_text(json.dumps({"bare": bare, "note": note, "verdict": v, "commit": head}, indent=1))
    print("VERDICT", bare, note, v)


if __name__ == "__main__":
    {"one": one, "drive": drive}[sys.argv[1]](*sys.argv[2:])
