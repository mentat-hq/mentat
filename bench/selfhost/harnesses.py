"""Other open-source coding harnesses on the self-hosting tasks (bench only, nothing here ships with mentat).

    MENTAT_SEED=42 python3 bench/selfhost/run.py --agent opencode --prs --limit 1800 --hang 600
    MENTAT_SEED=42 python3 bench/selfhost/run.py --agent mini --only pr342,pr206

Each gets the same prompt, clone, time limit and hidden-test scoring as mentat, and its own default prompts, tools and
context handling. All of them talk to Ollama through `Tap`, a local pass-through on 127.0.0.1 that gives every call
mentat's sampling (Ollama's OpenAI endpoint would force top_p to 1.0) and a seed, and logs what the harness sent, the
tokens and the tool calls.
"""

from __future__ import annotations

import contextlib
import hashlib
import http.client
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import tarfile
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

OLLAMA = "http://127.0.0.1:11434"
CTX = 32768  # vast.py's OLLAMA_CONTEXT_LENGTH; `loaded` puts the window the server really gives here
OUT_LIMIT = 8192  # most tokens one reply may use when the harness sets no limit (mentat caps its workers at 9600)
SAMPLING = {"temperature": 1.0, "top_p": 0.95}  # gemma4.Modelfile; top_k 64 still comes from the Modelfile itself
TOOLS = Path(os.environ.get("BENCH_TOOLS") or Path.home() / ".cache" / "mentat-bench" / "tools")
OPENCODE = "2.6.7"  # Dec 22 2026, npm latest
OPENCODE_URL = ("https://registry.npmjs.org/@opencode/cli-linux-x64-baseline/-/"
                f"cli-linux-x64-baseline-{OPENCODE}.tgz")
OPENCODE_SHA512 = ("132c7d834131926d44ba408bf0558e4b00557ee3713941c1273fe1b098e2ce38"
                   "fea010fceaeb577c9f1cb3db9c1a827ebe2a6965edd47ea1526904bafb7f5198")
MINI = "3.1.0"
AGENTS = ("opencode", "mini")
CMD_TIMEOUT = 300  # mini's 30 s default would kill this repo's own test suite
# The commands run.py's DENY refuses for mentat, refused here through shims early in PATH.
DENIED = ("sudo", "ssh", "scp", "rsync", "curl", "wget", "gh", "code", "systemctl", "npm", "pip", "pip3")
BAD_CALL = re.compile(r"invalid|unknown tool|schema|not found: tool|expected", re.IGNORECASE)
OLLAMA_LOG = Path(os.environ.get("BENCH_OLLAMA_LOG") or "/root/ollama.log")


def prepare(agent: str) -> dict:
    """Install the pinned harness if needed; returns {"version", "cmd"} for the run's meta."""
    TOOLS.mkdir(parents=True, exist_ok=True)
    if agent == "opencode":
        exe = TOOLS / f"opencode-{OPENCODE}" / "package" / "bin" / "opencode"
        if not exe.exists():
            blob = urllib.request.urlopen(OPENCODE_URL, timeout=600).read()
            if hashlib.sha512(blob).hexdigest() != OPENCODE_SHA512:
                raise RuntimeError("opencode download does not match its pinned sha512")
            tgz = TOOLS / "opencode.tgz"
            tgz.write_bytes(blob)
            with tarfile.open(tgz) as t:
                t.extractall(TOOLS / f"opencode-{OPENCODE}", filter="data")
        exe.chmod(0o755)
        ver = subprocess.run([str(exe), "--version"], capture_output=True, text=True).stdout.strip()
        return {"version": ver, "cmd": str(exe)}
    venv = TOOLS / f"mini-{MINI}"
    exe = venv / "bin" / "mini"
    if not exe.exists():
        subprocess.run(["uv", "venv", "-q", "--clear", "--python", "3.12", str(venv)], check=True)
        subprocess.run(["uv", "pip", "install", "-q", "--python", str(venv / "bin" / "python"),
                        f"mini-swe-agent=={MINI}"], check=True)
    freeze = subprocess.run(["uv", "pip", "freeze", "--python", str(venv / "bin" / "python")],
                            capture_output=True, text=True).stdout
    lite = re.search(r"^litellm==(\S+)", freeze, re.MULTILINE)
    return {"version": MINI, "litellm": lite.group(1) if lite else "?", "cmd": str(exe)}


def loaded(model: str, upstream: str = OLLAMA) -> dict:
    """Load the model as the server is set up and say what it got: the window, and that all of it is on the GPU."""
    global CTX
    ask = json.dumps({"model": model, "prompt": "hi", "stream": False, "options": {"num_predict": 1}}).encode()
    urllib.request.urlopen(urllib.request.Request(f"{upstream}/api/generate", ask), timeout=900).read()
    ps = json.loads(urllib.request.urlopen(f"{upstream}/api/ps", timeout=30).read())["models"][0]
    if ps["size_vram"] < ps["size"]:
        raise RuntimeError(f"only {ps['size_vram']} of {ps['size']} bytes of the model are on the GPU")
    CTX = ps["context_length"]
    return {"context": CTX, "vram": ps["size_vram"]}


# ---------------------------------------------------------------- the pass-through

def patch(body: dict, seed: int | None) -> dict:
    """The request as Ollama gets it: the same sampling and seed for every harness, and a reply limit if it has none."""
    out = {**body, **SAMPLING}
    if seed is not None:
        out["seed"] = seed
    if not (out.get("max_tokens") or out.get("max_completion_tokens")):
        out["max_tokens"] = OUT_LIMIT
    if out.get("stream"):
        out["stream_options"] = {**(out.get("stream_options") or {}), "include_usage": True}
    return out


def read_reply(raw: bytes) -> dict:
    """Token counts, finish reason, tool calls and text sizes of one chat reply, streamed or not."""
    r = {"prompt_tokens": 0, "completion_tokens": 0, "finish": None, "tool_calls": [], "args": [], "text": 0, "think": 0}
    text = raw.decode("utf-8", "replace")
    chunks = [ln[5:].strip() for ln in text.splitlines() if ln.startswith("data:")] or [text]
    for c in chunks:
        try:
            d = json.loads(c)
        except json.JSONDecodeError:
            continue
        if not isinstance(d, dict):
            continue
        u = d.get("usage") or {}
        r["prompt_tokens"] = u.get("prompt_tokens") or r["prompt_tokens"]
        r["completion_tokens"] = u.get("completion_tokens") or r["completion_tokens"]
        for ch in d.get("choices") or []:
            m = ch.get("delta") or ch.get("message") or {}
            r["finish"] = ch.get("finish_reason") or r["finish"]
            r["text"] += len(m.get("content") or "")
            r["think"] += len(m.get("reasoning") or m.get("reasoning_content") or "")
            for t in m.get("tool_calls") or []:
                f = t.get("function") or {}
                if f.get("name"):
                    r["tool_calls"].append(f["name"])
                    r["args"].append("")
                if r["args"]:
                    r["args"][-1] += str(f.get("arguments") or "")
    r["args"] = [x[:4000] for x in r["args"]]
    return r


class Tap:
    """http://127.0.0.1:<port>/v1 in front of Ollama. One line per model call goes to `log`; the first request is
    kept whole next to it (system prompt and tool list, for the record)."""

    def __init__(self, log: Path, seed: int | None, upstream: str = OLLAMA):
        self.log, self.seed, self.upstream = log, seed, upstream
        self.last = self.t0 = time.time()
        self.calls: list[dict] = []
        self.lock, self.n = threading.Lock(), 0
        self.open: set[http.client.HTTPConnection] = set()  # calls Ollama is still working on
        tap = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"  # the reply ends when the connection closes, so streams pass as they come

            def log_message(self, *_a) -> None:
                pass

            def do_GET(self) -> None:
                tap.forward(self, None)

            def do_POST(self) -> None:
                tap.forward(self, self.rfile.read(int(self.headers.get("Content-Length") or 0)))

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/v1"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def forward(self, h: BaseHTTPRequestHandler, data: bytes | None) -> None:
        chat = data is not None and h.path.endswith("/chat/completions")
        row = {"t": round(time.time() - self.t0, 2)}
        if chat:
            asked = json.loads(data)
            row["asked"] = {k: asked[k] for k in ("temperature", "top_p", "seed", "max_tokens", "reasoning_effort",
                                                  "stream") if asked.get(k) is not None}
            with self.lock:
                self.n += 1
                # A new seed per call: with one seed, a harness that restarts from a summary gets the very same reply
                # again and circles until the time limit (OpenCode on pr342, Dec 22).
                body = patch(asked, None if self.seed is None else self.seed * 10000 + self.n)
            data = json.dumps(body).encode()
            row.update(messages=len(body.get("messages") or []), tools=len(body.get("tools") or []), chars=len(data))
            first = self.log.with_name("first-request.json")
            if not first.exists():
                first.write_text(json.dumps(body, indent=1))
        raw = b""
        start, first_byte = time.time(), None
        conn = http.client.HTTPConnection(urllib.parse.urlsplit(self.upstream).netloc, timeout=1800)
        self.open.add(conn)
        try:
            conn.request(h.command, h.path, body=data, headers={"Content-Type": "application/json"})
            resp = conn.getresponse()
            row["status"] = resp.status
            h.send_response(resp.status)
            h.send_header("Content-Type", resp.headers.get("Content-Type") or "application/json")
            h.end_headers()
            while chunk := resp.read1(65536):
                first_byte = first_byte or time.time()
                raw += chunk
                h.wfile.write(chunk)
                h.wfile.flush()
        except (OSError, http.client.HTTPException) as e:  # the harness hung up, the task ended, or Ollama is gone
            row["error"] = f"{type(e).__name__}: {e}"[:200]
        finally:
            self.open.discard(conn)
            conn.close()  # Ollama stops writing for a caller that is gone
            self.last = time.time()
        if chat:
            row.update(read_reply(raw), first_s=round((first_byte or time.time()) - start, 2),
                       wall_s=round(time.time() - start, 2))
            if row.get("status") != 200:
                row["body"] = raw[:500].decode("utf-8", "replace")
            with self.lock:
                self.calls.append(row)
                with self.log.open("a") as f:
                    f.write(json.dumps(row) + "\n")

    def close(self) -> None:
        for conn in list(self.open):  # a call left running would hold Ollama's one slot in the next task
            if conn.sock:
                with contextlib.suppress(OSError):
                    conn.sock.shutdown(socket.SHUT_RDWR)
        self.srv.shutdown()
        self.srv.server_close()


# ---------------------------------------------------------------- per harness: command, config, reading its log

def opencode_config(model: str, url: str) -> dict:
    """OpenCode's documented Ollama provider with the model's real limits. It keeps its own summary settings, except
    in a window under 48k: there its smallest buffer (16k tokens) would take a third or more, so the plain 15% is set.
    Nobody is there to answer a permission question, so everything is allowed except the web, as in mentat's arm."""
    small = {"compaction": {"buffer": CTX * 15 // 100}} if CTX < 49152 else {}
    return {
        "$schema": "https://opencode.ai/config.json", "model": f"ollama/{model}", "update": "disable",
        "share": "disabled", **small,
        "permissions": [{"action": "*", "resource": "*", "effect": "allow"},
                        *({"action": x, "resource": "*", "effect": "deny"} for x in ("webfetch", "websearch", "question"))],
        "providers": {"ollama": {"name": "Ollama", "package": "aisdk:@ai-sdk/openai-compatible",
                                 "settings": {"baseURL": url, "apiKey": "ollama"},
                                 "models": {model: {"name": model, "limit": {"context": CTX, "output": OUT_LIMIT}}}}},
    }


def command(agent: str, exe: str, model: str, url: str, prompt: str, home: Path, clone: Path) -> tuple[list, dict]:
    if agent == "opencode":
        cfg = home / "config" / "opencode" / "opencode.json"
        cfg.parent.mkdir(parents=True)
        cfg.write_text(json.dumps(opencode_config(model, url), indent=1))
        env = {f"XDG_{k}_HOME": str(home / k.lower()) for k in ("CONFIG", "DATA", "STATE")}
        env["XDG_CACHE_HOME"] = str(TOOLS / "opencode-cache")  # what it fetches on first use is fetched once per box
        # uv keeps its packages and its Python under those folders too; without these no `uv run pytest` works there
        for var, what in (("UV_CACHE_DIR", "cache"), ("UV_PYTHON_INSTALL_DIR", "python")):
            env[var] = subprocess.run(["uv", what, "dir"], capture_output=True, text=True).stdout.strip()
        env |= {f"OPENCODE_DISABLE_{k}": "1" for k in ("AUTOUPDATE", "MODELS_FETCH", "FREE_MODELS")}
        return [exe, "run", "--standalone", "--print-logs", "--auto", "--format", "json", "-m", f"ollama/{model}",
                prompt], env
    cmd = [exe, "-y", "--exit-immediately", "-l", "0", "-o", str(home / "traj.json"), "-t", prompt,
           "-c", "mini.yaml", "-c", f"model.model_name=openai/{model}", "-c", f"model.model_kwargs.api_base={url}",
           "-c", "model.model_kwargs.api_key=ollama", "-c", "model.cost_tracking=ignore_errors",
           "-c", f"model.context_window={CTX}", "-c", f"environment.timeout={CMD_TIMEOUT}"]
    return cmd, {"MSWEA_CONFIGURED": "true", "MSWEA_GLOBAL_CONFIG_DIR": str(home), "MSWEA_COST_TRACKING": "ignore_errors"}


def read_opencode(lines: list[str]) -> dict:
    out = {"tool_calls": 0, "invalid_tool_calls": 0, "tool_errors": 0, "errors": [], "final": "", "failed": ""}
    for ln in lines:
        try:
            e = json.loads(ln)
        except json.JSONDecodeError:
            continue
        part = e.get("part") or {}
        if e.get("type") == "tool_use":
            st = part.get("state") or {}
            out["tool_calls"] += 1
            if st.get("status") == "error":
                err = json.dumps(st.get("error"))
                out["tool_errors"] += 1
                out["errors"].append(f"{part.get('tool')}: {err}"[:200])
                out["invalid_tool_calls"] += bool(BAD_CALL.search(err))
        elif e.get("type") == "text":
            out["failed"] = ""
            out["final"] = str(part.get("text") or "")[:2000]
        elif e.get("type") == "error":
            out["failed"] = json.dumps(e.get("error"))[:500]
    return out


def read_mini(traj: Path) -> dict:
    out = {"tool_calls": 0, "invalid_tool_calls": 0, "tool_errors": 0, "errors": [], "final": "", "failed": ""}
    try:
        d = json.loads(traj.read_text())
    except (OSError, ValueError):
        return {**out, "failed": "no trajectory"}
    for m in d.get("messages") or []:
        x = m.get("extra") or {}
        out["tool_calls"] += len(x.get("actions") or [])
        out["invalid_tool_calls"] += x.get("interrupt_type") == "FormatError"
        out["tool_errors"] += x.get("returncode") not in (None, 0)
        if m.get("role") == "assistant" and m.get("content"):
            out["final"] = str(m["content"])[:2000]
    info = d.get("info") or {}
    out["compactions"] = (info.get("context") or {}).get("n_compactions", 0)
    if info.get("exit_status") != "Submitted":
        out["failed"] = info.get("exit_status") or "stopped without submitting"
    return out


def shims(d: Path) -> Path:
    """Stand-ins for the commands mentat's arm is refused, each leaving a line in denied.log."""
    b = d / "bin"
    b.mkdir()
    for n in DENIED:
        if not shutil.which(n):
            continue  # a stand-in for a missing command would change what the repo's own tests see
        f = b / n
        f.write_text(f"#!/bin/sh\necho {n} >>{d}/denied.log\necho '{n}: not allowed here' >&2\nexit 126\n")
        f.chmod(0o755)
    return b


def check_tests_run(clone: Path, env: dict) -> None:
    """Stop the run, not score it, when the repo's tests can't start in the environment the harness gets."""
    p = subprocess.run(["uv", "run", "--group", "dev", "pytest", "--version"], cwd=clone, env=env, capture_output=True,
                       text=True, stdin=subprocess.DEVNULL)
    if p.returncode:
        raise RuntimeError(f"the harness could not run this repo's tests: {(p.stdout + p.stderr)[-500:]}")


def run(agent: str, tool: dict, prompt: str, clone: Path, model: str, limit: int, hang: int, events_path: Path,
        upstream: str = OLLAMA) -> dict:
    """One task. Returns the same fields run_mentat does, so category() and table() read it unchanged."""
    seed = os.environ.get("MENTAT_SEED", "")
    tdir = events_path.parent
    for old in ("calls.jsonl", "first-request.json"):
        (tdir / old).unlink(missing_ok=True)
    log_at = OLLAMA_LOG.stat().st_size if OLLAMA_LOG.exists() else 0
    tap = Tap(tdir / "calls.jsonl", int(seed) if seed.isdigit() else None, upstream)
    m = {"tool_calls": 0, "invalid_tool_calls": 0, "asks": 0, "denied": 0, "access_declined": 0, "stalls": 0,
         "max_gap_s": 0.0, "steer_sent": False, "steer_answered": None, "steer_latency_s": None, "end": "crash",
         "final": ""}
    with tempfile.TemporaryDirectory(prefix=f"bench-{agent}-", ignore_cleanup_errors=True) as tmp:
        home = Path(tmp)
        cmd, extra = command(agent, tool["cmd"], model, tap.url, prompt, home, clone)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CONTAINER_API", "VAST", "MENTAT_"))}
        env.update(extra, PATH=f"{shims(home)}:{env['PATH']}", UV_OFFLINE="1", PWD=str(clone))
        check_tests_run(clone, env)
        t0 = last = time.time()
        with events_path.open("w") as ev, (tdir / "stderr.log").open("w") as err:
            p = subprocess.Popen(cmd, cwd=clone, stdin=subprocess.DEVNULL, stdout=ev, stderr=err, env=env,
                                 start_new_session=True)
            size = 0
            while p.poll() is None:
                time.sleep(0.5)
                now, new = time.time(), events_path.stat().st_size
                if new != size or tap.open or tap.last > last:  # output, or the model at work: both are progress
                    size, last = new, now
                m["max_gap_s"] = max(m["max_gap_s"], round(now - last, 1))
                if now - t0 > limit or now - last > hang:
                    m["end"] = "timeout" if now - t0 > limit else "hang"
                    break
            rc = p.poll()
            try:  # the whole group: a test run the harness left behind would skew the next task
                os.killpg(p.pid, signal.SIGTERM)
                time.sleep(2)
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait(timeout=30)
        m["wall_s"] = round(time.time() - t0, 1)
        if agent == "mini":
            read = read_mini(home / "traj.json")
            if (home / "traj.json").exists():
                (tdir / "traj.json").write_bytes((home / "traj.json").read_bytes())
        else:
            read = read_opencode(events_path.read_text(errors="replace").splitlines())
        m["denied"] = len((home / "denied.log").read_text().splitlines()) if (home / "denied.log").exists() else 0
    tap.close()
    m.update(read, rc=rc)
    if m["end"] == "crash" and rc == 0:
        m["end"] = "error" if m["failed"] else "done"
    cut = 0
    if OLLAMA_LOG.exists():  # /v1 drops the oldest messages without telling the harness; only Ollama's log says so
        with OLLAMA_LOG.open("rb") as f:
            f.seek(log_at)
            cut = f.read().count(b"truncating input")
    ok = [c for c in tap.calls if c.get("status") == 200]
    m.update(model_calls=len(tap.calls), model_errors=len(tap.calls) - len(ok),
             empty_replies=sum(not c["tool_calls"] and not c["text"] for c in ok),
             cut_replies=sum(c["finish"] == "length" for c in ok),
             truncated_prompts=cut, max_prompt=max([c["prompt_tokens"] for c in ok], default=0),
             completion_tokens=sum(c["completion_tokens"] for c in ok),
             model_s=round(sum(c["wall_s"] for c in ok), 1))
    return m
