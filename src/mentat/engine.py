"""Starts and stops llama.cpp's server for mentat (docs/plans/llama-server.md).

One server in router mode, run by this user on 127.0.0.1: it loads a model on first use and frees it when idle. mentat
writes its preset file, so each model's context, drafter and memory use are fixed there, not guessed by the server.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import secrets
import shutil
import signal
import socket
import subprocess
import time
import urllib.error
import urllib.parse
from pathlib import Path

from . import ctxguard, dockerhub, enginebuild, hardware, llamacpp, llm, sources

DIR = llamacpp.KEY_FILE.parent
MODELS = Path(os.environ.get("MENTAT_MODELS_DIR") or DIR.parent / "models")  # one folder per model, "gemma4:12b" -> gemma4-12b/
IDLE_SECONDS = 600              # then a model leaves the GPU; the next request loads it again
MARGIN_MB = 1024                # GPU memory kept free; the server doesn't count a model's vision file (~0.2-1 GB)
PORTS = range(11435, 11455)      # the first free one: distros in WSL share one network, and accounts share a computer
NOT_READY = 75                  # the agent's exit code when llama.cpp or the model isn't downloaded yet
IMAGE_TOKENS = 512              # gemma's default shows a 300 px panel at ~100 tokens and misreads it; 512 enlarges it and fits one batch
CACHE_MB, CACHE_MB_CPU = 2048, 512  # RAM per model for earlier prompts. The server's own default is 8 GB


def binary() -> str | None:
    """llama-server: MENTAT_LLAMA_SERVER, else mentat's pinned build, else the newest in its engine folder, else the one on PATH."""
    if named := os.environ.get("MENTAT_LLAMA_SERVER", "").strip():
        return os.path.abspath(named) if os.access(named, os.X_OK) else None
    if os.access(pinned := DIR / "llama.cpp" / enginebuild.BUILD / "llama-server", os.X_OK):
        return str(pinned)
    own = [p for p in (DIR / "llama.cpp").glob("**/llama-server") if os.access(p, os.X_OK)]
    return str(max(own, key=lambda p: p.stat().st_mtime)) if own else shutil.which("llama-server")


def behind() -> bool:
    """The server that would start is an older build of mentat's own. One the person named, started or has on PATH is theirs."""
    own, server = DIR / "llama.cpp", binary()
    theirs = os.environ.get("MENTAT_LLAMA_SERVER", "").strip() or os.environ.get("MENTAT_LLAMACPP_API")
    return bool(server and not theirs and Path(server).is_relative_to(own) and not Path(server).is_relative_to(own / enginebuild.BUILD))


def install() -> str:
    """Install the pinned llama-server build. A running server keeps the old one until it restarts."""
    with _lock("install.lock"):
        return enginebuild.install(DIR / "llama.cpp")


def _folder(model: str) -> Path:
    return MODELS / model.replace(":", "-").replace("/", "-")


def files(model: str) -> dict[str, Path]:
    """The model's files on disk: weights, and a vision file and a drafter when there are any. Empty: not here."""
    found = {}
    for f in sorted(_folder(model).glob("*.gguf")):
        found.setdefault("mmproj" if f.name.startswith("mmproj") else "draft" if f.name.startswith("mtp-") else "model", f)
    return found if "model" in found else {}


def preset(names: list[str], tier: hardware.HwTier) -> str:
    """The server's preset file. Everything the server would otherwise pick from free memory is pinned."""
    cpu = tier.name == "cpu"
    # Two slots share the one context. No chat may use more than the worker's part: the server refuses it then, also for a
    # mentat that doesn't know of the second slot. It must not empty the worker's slot while the conductor's is in use.
    slots = ["parallel = 2", "kv-unified = true", f"kv-unified-per-slot = {tier.context - hardware.CONDUCTOR_CTX}",
             "cache-idle-slots = false"] if hardware.second_slot(tier) else ["parallel = 1"]
    out = ["version = 1", "", "[*]", *slots, "fit = off", f"n-gpu-layers = {0 if cpu else 999}", "flash-attn = on",
           "cache-type-k = q8_0", "cache-type-v = q8_0", f"cache-ram = {CACHE_MB_CPU if cpu else CACHE_MB}",
           "ctx-checkpoints = 8",  # default 32, each up to ~170 MB of RAM at 32k: they froze a 31 GB PC (Dec 18)
           f"ctx-size = {tier.context}"]
    if cpu:
        out += ["n-gpu-layers-draft = 0", "no-mmproj-offload = true"]
    for name in names:
        f, entry = files(name), sources.catalog().get(name) or {}
        # The alias is mentat's name: the server reads the part after ":" in a section name as a quantization.
        out += ["", f"[{name.replace(':', '-')}]", f"alias = {name}", f"model = {f['model']}", f"ctx-size = {tier.context}"]
        if "mmproj" in f:
            out.append(f"mmproj = {f['mmproj']}")
            out += ([f"image-min-tokens = {IMAGE_TOKENS}", f"image-max-tokens = {IMAGE_TOKENS}"] if name.startswith(("gemma4", "qwen3.8"))
                    else [f"image-max-tokens = {ctxguard.IMAGE_TOKENS}"])  # never more than mentat counts for a picture
            if entry.get("vision_cpu") and not cpu:
                out.append("mmproj-offload = false")
        if "draft" in f:
            out += [f"model-draft = {f['draft']}", "spec-type = draft-mtp", "spec-draft-n-max = 3"]
        elif entry.get("drafter_built_in"):
            # 6 wrote 17-18% faster than 3 on a 16 GB card; 8 was no faster than 6 (Dec 24 2026).
            out += ["spec-type = ngram-mod,draft-mtp", "spec-draft-n-max = 6"]
    return "\n".join(out) + "\n"


def command(server: str) -> list[str]:
    """Only this machine, a key, no web page, no downloads, no calls from websites. Never add --tools, --agent, --mcp-*,
    --props or --media-path: they let a caller read files or run commands.
    No context shift: a chat that outgrows its window is an error, never a silently forgotten task."""
    port = llamacpp.api().rsplit(":", 1)[1]
    return [server, "--host", "127.0.0.1", "--port", port, "--api-key-file", str(DIR / "key"), "--cors-origins", "localhost",
            "--no-ui", "--offline", "--no-context-shift", "--models-preset", str(DIR / "models.ini"), "--models-max", "2",
            "--models-memory-margin", str(MARGIN_MB), "--sleep-idle-seconds", str(IDLE_SECONDS)]


def _private(path: Path, text: str) -> None:
    """Write a file only this user can read, from the first byte."""
    path.unlink(missing_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(text)


def _write_preset() -> list[str]:
    names = [n for n in sources.catalog() if files(n)]
    _private(DIR / "models.ini", preset(names, hardware.detect()))
    return names


@contextlib.contextmanager
def _lock(name: str = "lock"):
    """Two windows opening at once must not start two servers."""
    DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(DIR / name, "w") as f:
        with contextlib.suppress(ImportError):  # native Windows has no fcntl
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)
        yield


def start(wait: float = 20) -> str:
    """Start the server unless it runs. Returns one line for the person; raises RuntimeError with what to fix."""
    with _lock():
        with contextlib.suppress(OSError):  # an old choice of Ollama no longer counts
            llamacpp.CONFIG.unlink(missing_ok=True)
        if up():
            return f"llama.cpp already runs on {llamacpp.api()}"
        if llamacpp.named() and not ours():
            raise RuntimeError(f"a program of another account answers on {llamacpp.api()}, which MENTAT_LLAMACPP_API names; it gets no chat")
        if _pid():  # a new key would lock everyone out of it, and its models would stay in GPU memory
            raise RuntimeError("llama.cpp is running but not answering; run `mentat engine stop`, then try again")
        server = binary()
        if not server:
            raise RuntimeError("llama-server not found. Run `mentat engine install`, or set MENTAT_LLAMA_SERVER")
        names = _write_preset()
        if not names:
            raise RuntimeError(f"no model files in {MODELS}; run `mentat engine get {hardware.detect().model}`")
        with contextlib.suppress(FileNotFoundError):  # the last run's log says why it died
            (DIR / "server.log").replace(DIR / "server.log.1")
        _private(DIR / "server.log", "")
        # LLAMA_* and AIP_* variables set the server's flags too, so one left in the shell could open it up.
        env = {k: v for k, v in os.environ.items() if not k.startswith(("LLAMA_", "AIP_", "MENTAT_"))}
        fixed = bool(llamacpp.named())  # it names a server started by hand
        last = int(llamacpp.api().rsplit(":", 1)[1])
        for port in [last] if fixed else dict.fromkeys([last, *PORTS]):
            if not fixed:
                if not _free(port):  # whatever answers there never gets a chat
                    continue
                _private(DIR / "port", f"{port}\n")
            key = secrets.token_urlsafe(32)
            _private(DIR / "key", key + "\n")
            env["LLAMA_API_KEY"] = key  # each loaded model is a server of its own, which gets the key only this way
            with open(DIR / "server.log", "a") as log:
                proc = subprocess.Popen(command(server), stdout=log, stderr=log, stdin=subprocess.DEVNULL, env=env, cwd=DIR,
                                        start_new_session=True)
            _private(DIR / "pid", f"{proc.pid}\n")
            end = time.monotonic() + wait
            while time.monotonic() < end and proc.poll() is None:
                if llamacpp.running() and _listens(proc.pid, port):
                    return f"llama.cpp started on {llamacpp.api()}: {', '.join(names)}"
                time.sleep(0.2)
            slow = proc.poll() is None
            if slow:
                proc.terminate()
            elif not fixed and not _free(port):  # another one took the port in that moment
                continue
            tail = (DIR / "server.log").read_text(errors="replace").strip().splitlines()[-3:]
            log = f" (its log: {DIR / 'server.log'})" if tail else ""
            raise RuntimeError(f"llama.cpp didn't start{f' within {wait:g} seconds' if slow else ''}{log}: "
                               + (" / ".join(tail) or ("it said nothing" if slow else f"exit code {proc.returncode}")))
        raise RuntimeError(f"other programs use every port from {PORTS[0]} to {PORTS[-1]}; close one of them, then try again")


def _free(port: int) -> bool:
    """Nobody listens there. (Connections that just ended don't count.)"""
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def _listens(pid: int, port: int) -> bool:
    """Is it this process that listens there, and not one that was faster? A Mac can't tell."""
    try:
        rows = [row.split() for row in Path("/proc/net/tcp").read_text().splitlines()[1:]]
    except OSError:
        return True
    sockets = {f"socket:[{row[9]}]" for row in rows if row[3] == "0A" and int(row[1].rpartition(":")[2], 16) == port}
    for fd in Path(f"/proc/{pid}/fd").glob("*"):
        with contextlib.suppress(OSError):  # closed meanwhile
            if os.readlink(fd) in sockets:
                return True
    return False


_ROOT = 0   # Docker's own listener for a server in a container


def _uids(port: int) -> set[int]:
    """The accounts whose programs listen there. Empty when nobody does, or when it can't be told: a Mac, Windows beside WSL."""
    rows: list[list[str]] = []
    for name in ("tcp", "tcp6"):
        with contextlib.suppress(OSError):
            rows += [row.split() for row in Path(f"/proc/net/{name}").read_text().splitlines()[1:]]
    return {int(row[7]) for row in rows if row[3] == "0A" and int(row[1].rpartition(":")[2], 16) == port}


def _pid() -> int:
    """The running server mentat started, or 0. A reused pid is not ours: its command line lacks our preset file."""
    try:
        pid = int((DIR / "pid").read_text())
        cmd = Path(f"/proc/{pid}/cmdline").read_bytes()
    except (OSError, ValueError):
        return 0
    return pid if str(DIR / "models.ini").encode() in cmd else 0


def ours() -> bool:
    """Is it mentat's own server that listens where chats go, or one the person started and named? Another program there
    gets neither a chat nor the key."""
    port = urllib.parse.urlparse(llamacpp.api()).port
    if llamacpp.named():
        return not (found := _uids(port)) or found <= {os.getuid(), _ROOT}
    pid = _pid()
    return bool(pid) and _listens(pid, port)


def up() -> bool:
    return ours() and llamacpp.running()


def without_key() -> str:
    """Which part of the engine answers callers that lack the key, or "". An engine from before mentat passed the key on
    to its models counts too, also while no model is loaded. Reads /proc, so it says nothing on a Mac."""
    if not (pid := _pid()):
        return ""
    with contextlib.suppress(OSError):
        if b"LLAMA_API_KEY=" + (DIR / "key").read_bytes().strip() not in Path(f"/proc/{pid}/environ").read_bytes().split(b"\0"):
            return "the next model it loads"
    for f in Path("/proc").glob("[0-9]*/cmdline"):
        with contextlib.suppress(OSError, ValueError, IndexError):  # it ended meanwhile, or isn't a model
            if os.getpgid(child := int(f.parent.name)) != pid or child == pid:
                continue
            args = f.read_bytes().decode(errors="replace").split("\0")
            port = int(args[args.index("--port") + 1])
            if not _refuses(port):
                return f"the model on port {port}"
    return ""


def _refuses(port: int) -> bool:
    try:
        with llamacpp._open(f"http://127.0.0.1:{port}/props", timeout=5):
            return False
    except urllib.error.HTTPError as e:
        return e.code == 401
    except urllib.error.URLError as e:
        return isinstance(e.reason, ConnectionRefusedError)  # not listening yet, or gone
    except OSError:
        return False


def stop(wait: float = 15) -> str:
    """Stop the server mentat started. It stops its models itself, so ask first and kill the group only if it hangs."""
    with _lock():
        pid = _pid()
        if not pid:
            return "llama.cpp was not started by mentat; left alone" if llamacpp.running() else "llama.cpp is not running"
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGTERM)
        end = time.monotonic() + wait
        while _pid() and time.monotonic() < end:
            with contextlib.suppress(ChildProcessError):  # reap it when this process started it
                os.waitpid(pid, os.WNOHANG)
            time.sleep(0.1)
        if _pid():
            with contextlib.suppress(ProcessLookupError):
                os.killpg(pid, signal.SIGKILL)
        for f in ("pid", "key"):
            (DIR / f).unlink(missing_ok=True)
        return "llama.cpp stopped"


def status() -> str:
    lines = ["engine: llamacpp", f"build: {binary() or 'not installed'}"]
    if not up():
        return "\n".join([*lines, "llama.cpp: not running"])
    lines.append(f"llama.cpp: running on {llamacpp.api()}")
    try:
        return "\n".join(lines + [f"  {m['name']}{'  (loaded)' if m['loaded'] else ''}" for m in llamacpp.models()])
    except (OSError, ValueError) as e:
        return "\n".join([*lines, f"  can't list its models: {e}\n  If it stays that way, run `mentat engine stop`, then `mentat engine start`"])


def models() -> list[dict]:
    """The models on disk: {"name", "bytes", "loaded", "files" (name to sha256)}. A stopped server has none loaded.
    A server started by hand (MENTAT_LLAMACPP_API) can have more."""
    try:
        served = {m["name"]: m["loaded"] for m in llamacpp.models()} if ours() else {}
    except (OSError, ValueError):
        served = {}
    here = [n for n in sources.catalog() if files(n)]
    extra = [n for n in served if n not in here] if os.environ.get("MENTAT_LLAMACPP_API") else []
    return [{"name": n, "bytes": sum(f.stat().st_size for f in files(n).values()), "loaded": served.get(n, False),
             "files": checksums(n)} for n in here] + [{"name": n, "bytes": 0, "loaded": served[n], "files": {}} for n in extra]


def unused() -> list[dict]:
    """What is still on disk of models that mentat no longer has: {"name", "bytes"}. Only remove() knows them."""
    here = [m["name"] for m in models()]  # a server started by hand can still have one
    return [{"name": n, "bytes": sum(f.stat().st_size for f in found.values())} for n in sources.dropped()
            if (found := files(n)) and n not in here]


def checksums(model: str) -> dict[str, str]:
    """File name to sha256, written by get() once a file was checked."""
    try:
        return json.loads((_folder(model) / "sha256.json").read_text())
    except (OSError, ValueError):
        return {}


def complete(model: str) -> bool:
    """True when get() finished for this model and its files are still here. Needs no network."""
    names = checksums(model) if model not in sources.dropped() else {}
    return bool(names) and all((_folder(model) / n).exists() for n in names)


def _wanted(model: str) -> dict[str, tuple[str, dict]]:
    """The files a model needs: name to (Docker Hub repo, layer), read from the pinned manifests."""
    entry, out = sources.catalog()[model], {}
    for ref in filter(None, (entry["docker"], entry.get("drafter"))):
        repo, _, pinned = dockerhub.parse_ref(ref)
        manifest, digest = dockerhub.manifest(repo, pinned, dockerhub.token(repo))
        if digest != pinned:
            raise RuntimeError(f"what Docker Hub sent for {ref.split('@')[0]} is not the copy that mentat was tested with, so nothing was downloaded. {dockerhub.LATER}")
        for layer in dockerhub.gguf_layers(manifest):
            # Only the last part of the name in the manifest: it must not choose another folder
            name = Path((layer.get("annotations") or {}).get("org.cncf.model.filepath") or "model.gguf").name
            if name.startswith("mtp-") != (ref == entry.get("drafter")):
                continue  # the drafter's image carries the vision file again
            out["mmproj.gguf" if name == "model.mmproj" else name] = repo, layer
    return {name: v for name, v in out.items() if name.endswith(".gguf")}


@contextlib.contextmanager
def _or_copied(folder: Path):
    """A download that fails says how the files come here without one."""
    try:
        yield
    except OSError as e:
        raise RuntimeError(f"the download from Docker Hub failed ({e}). {enginebuild.copy_it(folder)}") from None


def get(model: str) -> str:
    """Download a model's missing files from Docker Hub, each checked against the pinned manifest. A running server
    is told about them."""
    if not (sources.catalog().get(model) or {}).get("docker"):
        raise RuntimeError(f"mentat has no copy of {model} to download. `mentat models` lists those that it has")
    folder, new = _folder(model), []
    folder.mkdir(parents=True, exist_ok=True)
    with _lock("get.lock"):  # two downloads of one file would mix their bytes
        have = checksums(model)
        with _or_copied(folder):
            want = _wanted(model)
        for name, (_, layer) in want.items():
            sha, f = layer["digest"].split(":", 1)[1], folder / name
            if f.exists() and f.stat().st_size == layer["size"] and have.get(name) != sha:
                with open(f, "rb") as fh:  # put there by hand: check it once
                    have[name] = hashlib.file_digest(fh, "sha256").hexdigest()
            if not f.exists() or have.get(name) != sha:
                new.append(name)
        need = sum(want[n][1]["size"] for n in new)
        if (free := shutil.disk_usage(folder).free) < need + 2e9:
            raise RuntimeError(f"not enough disk space: {model} needs {need / 1e9:.1f} GB and 2 GB to spare, and {free / 1e9:.1f} GB are free. Make room, for example with "
                               "`mentat engine remove NAME`, or set MENTAT_MODELS_DIR to a folder on another disk")
        for name in new:
            repo, layer = want[name]
            print(f"  {name}")
            part = folder / f"{name}.part"  # never a half file under the real name
            try:  # a token lasts 5 minutes, less than one big file can take
                with _or_copied(folder):
                    dockerhub.download_layer(repo, layer, dockerhub.token(repo), part).replace(folder / name)
            finally:
                part.unlink(missing_ok=True)
            have[name] = layer["digest"].split(":", 1)[1]
        (folder / "sha256.json").write_text(json.dumps({n: have[n] for n in want}, indent=1) + "\n")
    return f"{model}: " + (f"downloaded {', '.join(new)}{refresh()}" if new else "nothing missing")


def refresh() -> str:
    """Tell a running server about models that came or went. The ones that stay keep running. Returns what to add to
    the message: the files are fine even when the server doesn't answer."""
    with _lock():
        if not _pid():
            return ""
        try:
            _write_preset()
            llamacpp.models(10, reload=True)
            return ""
        except (OSError, ValueError):
            return " (llama.cpp didn't answer: run `mentat engine stop`, the next chat starts it with the new list)"


def check(model: str) -> dict:
    """One small question that needs a tool, as `mentat doctor --speed` and setup ask it: {"tok_s", "tools"}."""
    tool = {"type": "function", "function": {
        "name": "read_file", "description": "Read a file from the project and return its text.",
        "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}}
    ask = [{"role": "user", "content": "What is in the file calc.py? Use the read_file tool."}]
    body = llm.body(model, ask, hardware.detect().context, tools=[tool], options={"temperature": 0})
    try:
        out = llm.chat(body, 600)
    except llamacpp.OpenThoughtCall:
        out = llm.chat({**body, "think": False}, 600)
    calls = [c["function"] for c in out["message"].get("tool_calls") or []]
    seconds = out["eval_duration"] / 1e9
    return {"tok_s": round(out["eval_count"] / seconds, 1) if seconds else 0.0,
            "tools": any(c["name"] == "read_file" and "calc.py" in str(c["arguments"].get("path")) for c in calls)}


def uninstall() -> None:
    """Stop the server and delete its program, key and settings. The models stay: remove() deletes those."""
    stop()
    shutil.rmtree(DIR, ignore_errors=True)
    llamacpp.CONFIG.unlink(missing_ok=True)


def unload(model: str = "", force: bool = False) -> str:
    """Take one model, or every loaded one, off the GPU. The next chat loads it again. A model that is answering stays,
    and so do the others: every window and terminal shares this server."""
    gone = [m["name"] for m in models() if m["loaded"] and model in ("", m["name"])]
    if not force and any(llamacpp.busy(name) for name in gone):
        raise RuntimeError("The GPU is in use. Try again when mentat has finished, also in other windows")
    for name in gone:
        llamacpp.unload(name)
    return f"unloaded {', '.join(gone)}" if gone else f"{model or 'nothing'} was {'not ' if model else ''}loaded"


def remove(model: str) -> str:
    """Delete a model's own files (only names mentat knows, only .gguf files) and its folder when that leaves it empty."""
    if model not in [*sources.catalog(), *sources.dropped()] or not files(model):
        raise RuntimeError(f"{model} isn't among the downloaded models in {MODELS}. `mentat engine models` lists them")
    unload(model)
    folder = files(model)["model"].parent
    size = sum(f.stat().st_size for f in folder.glob("*.gguf"))
    for f in folder.glob("*.gguf"):
        f.unlink()
    (folder / "sha256.json").unlink(missing_ok=True)
    with contextlib.suppress(OSError):
        folder.rmdir()
    return f"removed {model} ({size / 1e9:.1f} GB){refresh()}"
