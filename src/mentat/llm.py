"""The one place mentat sends a chat to its engine: Ollama's /api/chat, or llama.cpp's server (llamacpp.py).

Every caller (the worker loop, specialists, the orchestrator, the reviewer) builds its request with `body` and
sends it with `chat` (one JSON reply), `chat_streamed` (the same reply, streamed so a silent model is caught) or
`open_stream` (the worker's streamed reply). Only this machine is allowed.
"""
from __future__ import annotations

import http.client
import json
import os
import queue
import re
import socket
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator

from . import ctxguard, gputurn, hardware, llamacpp, ollama

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
SILENT_SECONDS = 60.0  # #429: a warm model that sends nothing this long is stuck; abort and ask once more


class Silent(TimeoutError):
    """A warm model sent nothing for silent_limit() seconds (#429). The caller aborts and asks once more."""


def silent_limit() -> float:
    """Seconds of silence before a warm model call is aborted; 0 turns the check off. MENTAT_SILENT_SECONDS sets
    it (bench A/B), and a slow tier stretches it like every other Ollama wait."""
    raw = os.environ.get("MENTAT_SILENT_SECONDS", "").strip()
    try:
        secs = float(raw) if raw else SILENT_SECONDS
    except ValueError:
        secs = SILENT_SECONDS
    return hardware.wait(secs) if secs > 0 else 0.0


def engine_name() -> str:
    return "llama.cpp" if llamacpp.on() else "Ollama"


def local_models() -> list[str]:
    """The downloaded models. llama.cpp's are files on disk, so its server may be stopped."""
    if not llamacpp.on():
        return ollama.local_models()
    from . import engine
    return [m["name"] for m in engine.models()]


def running() -> bool:
    """Does the engine answer? A llama.cpp server that died is started again: mentat owns it, nothing else would. One
    that was stopped on purpose stays stopped, and one that hangs gets time. Raises RuntimeError when it can't start."""
    if not llamacpp.on():
        return ollama.running()
    from . import engine
    if llamacpp.running():
        return True
    if engine._pid() or not (engine.DIR / "pid").exists():  # stop() deletes the file, a crash leaves it
        return False
    engine.start()
    return True


def memory_line(model: str) -> str:
    """Where the model runs, for the Stats view: "100% GPU · 32768" as `ollama ps` prints it, "loaded", or "idle"."""
    if llamacpp.on():
        return "loaded" if loaded(model) else "idle"
    try:
        out = subprocess.run(["ollama", "ps"], capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.TimeoutExpired):
        return "idle"
    for line in out.splitlines()[1:]:
        if model.split(":")[0] in line:
            parts = [p.strip() for p in re.split(r"\s{2,}", line.strip()) if p.strip()]
            return f"{parts[2]} · {parts[3]}" if len(parts) >= 4 else "idle"
    return "idle"


def loaded(model: str, base: str | None = None) -> bool | None:
    """Is the model in memory already, fully on the GPU? A cold model may take minutes to load, and a model run
    partly or wholly on the CPU leaves the GPU idle while it works, so neither is ever called silent (#429).
    None when Ollama can't say."""
    if os.environ.get("MENTAT_NUM_GPU", "").strip() == "0":
        return False
    if llamacpp.on():
        try:
            return any(m["name"] == model and m["loaded"] for m in llamacpp.models(2))
        except (OSError, ValueError):
            return None
    want = model if ":" in model.rsplit("/", 1)[-1] else model + ":latest"
    try:
        url = local_only((base or ollama.API).rstrip("/") + "/api/ps")
        with urllib.request.urlopen(url, timeout=2) as resp:
            models = json.loads(resp.read() or b"{}").get("models") or []
    except (OSError, ValueError):
        return None
    return any(want in (m.get("name"), m.get("model")) and int(m.get("size_vram") or 0) >= 0.9 * int(m.get("size") or 0)
               for m in models)


def in_memory(model: str) -> bool | None:
    """Is the model in memory at all, on the GPU or not? For the panel's "loading" line. None when it can't be told."""
    if llamacpp.on():
        return loaded(model)
    try:
        out = subprocess.run(["ollama", "ps"], capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    return any(line.split()[:1] == [model] for line in out.splitlines()[1:])


def behind_gate(base: str | None = None) -> bool:
    """odin's GPU gate holds a chat request while another job has the GPU, and that job may be busy on the CPU.
    Waiting there is a queue, not silence, so nothing counts before the first chunk (#429)."""
    return not llamacpp.on() and (base or ollama.API).rstrip("/") == ollama.DEFAULT_API and ollama.GATE_DROPIN.exists()


def armed(model: str, base: str | None = None) -> tuple[float, bool]:
    """(silence limit, may it count before the first chunk) for one call; a limit of 0 means no check."""
    limit = silent_limit()
    if not limit or loaded(model, base) is not True:
        return 0.0, False
    return limit, not behind_gate(base)


def local_only(url: str) -> str:
    """Every request the agent makes goes through here: refuse anything that isn't this machine."""
    host = urllib.parse.urlparse(url).hostname or ""
    if host not in LOCAL_HOSTS:
        raise PermissionError(f"refusing to connect to {host!r}: mentat agent only talks to this machine")
    return url


def body(model: str, messages: list[dict], num_ctx: int, *, tools: list[dict] | None = None,
         stream: bool = False, options: dict | None = None, **extra) -> dict:
    """The request payload: the same options and never-drop-silently flags on every call."""
    payload: dict = {"model": model, "messages": messages, "stream": stream,
                     "options": options if options is not None else ollama.chat_options(num_ctx),
                     **ctxguard.NO_SILENT_LOSS, **extra}
    if tools:
        payload["tools"] = tools
    return payload


def _url(base: str | None) -> str:
    if llamacpp.on():  # callers name Ollama's address; this engine has its own
        return local_only(llamacpp.api() + "/v1/chat/completions")
    return local_only((base or ollama.API).rstrip("/") + "/api/chat")


def chat(payload: dict, timeout: float, base: str | None = None) -> dict:
    """Send a non-streaming request and return the parsed JSON reply."""
    if llamacpp.on():
        return chat_streamed(payload, timeout, base)
    req = urllib.request.Request(_url(base), data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def chat_streamed(payload: dict, timeout: float, base: str | None = None, silent: bool = False,
                  idle: Callable[[], bool] = lambda: True) -> dict:
    """`chat`, streamed: the same reply shape, but a warm model that sends nothing for silent_limit() seconds while
    `idle()` says the GPU is idle raises Silent instead of holding the caller for `timeout` (#429). `silent` turns
    the check on; `armed` decides the limit and leaves out cold, CPU-run and gate-queued calls."""
    limit, early = armed(str(payload.get("model")), base) if silent else (0.0, False)
    conn, path = open_stream(timeout, base)
    lines: queue.Queue = queue.Queue()
    socks: list = []

    def pump() -> None:
        try:
            for chunk in stream(conn, path, wire({**payload, "stream": True}), socks):
                lines.put(("chunk", chunk))
            lines.put(("end", None))
        except Exception as e:  # noqa: BLE001 - handed to the caller's thread
            lines.put(("err", e))

    threading.Thread(target=pump, daemon=True).start()
    content, thinking, calls, last, got, probed = "", "", [], time.monotonic(), False, 0.0
    try:
        while True:
            try:
                kind, val = lines.get(timeout=0.25)
            except queue.Empty:
                now = time.monotonic()
                if not limit or not (early or got) or now - last < limit or now - probed < 5:
                    continue
                probed = now  # nvidia-smi at most every 5 s
                if idle():
                    abort(conn, socks)
                    raise Silent(f"the model sent nothing for {limit:.0f} s") from None
                continue
            if kind == "err":
                raise val
            if kind == "end":
                raise ConnectionResetError("the engine closed the stream before the reply finished")
            last, got = time.monotonic(), True
            chunk = val
            if chunk.get("error"):
                raise RuntimeError(chunk["error"])
            msg = chunk.get("message") or {}
            content += msg.get("content") or ""
            thinking += msg.get("thinking") or ""
            calls += msg.get("tool_calls") or []
            if chunk.get("done"):
                reply = {"role": msg.get("role") or "assistant", "content": content}
                if thinking:
                    reply["thinking"] = thinking
                if calls:
                    reply["tool_calls"] = calls
                return {**chunk, "message": reply}
    finally:
        conn.auto_open = 0  # as in abort: Ctrl+C while it waits for the GPU
        conn.close()


def wire(payload: dict) -> bytes:
    """The bytes to send for a payload from `body`, in the engine's own format."""
    return json.dumps(llamacpp.request(payload) if llamacpp.on() else payload).encode()


def stream(conn: http.client.HTTPConnection, path: str, data: bytes, socks: list) -> Iterator[dict]:
    """Send a streamed request and yield its reply chunk by chunk, in one shape for both engines. `socks` gets the
    socket, so another thread can `abort` the call."""
    call = _send(conn, path, data, socks)
    return gputurn.turn(conn, json.loads(data)["model"], call) if llamacpp.on() else call


def _send(conn: http.client.HTTPConnection, path: str, data: bytes, socks: list) -> Iterator[dict]:
    on = llamacpp.on()
    try:
        conn.request("POST", path, body=data, headers=llamacpp.headers() if on else {"Content-Type": "application/json"})
    except ConnectionRefusedError:
        if not on:
            raise
        from . import engine
        engine.start()  # it died or was stopped since the last chat, and mentat is what starts it
        conn.close()  # forget the half-sent request; after an abort() it can't connect again
        conn.request("POST", path, body=data, headers=llamacpp.headers())  # with the new server's key
    socks.append(conn.sock)  # getresponse() may hand the socket to the response object
    resp = conn.getresponse()
    if resp.status != 200:
        name = "llama-server" if on else "Ollama"
        raise RuntimeError(f"{name} returned HTTP {resp.status}: {resp.read()[:300]!r}")
    if on:
        yield from llamacpp.chunks(resp)
    else:
        yield from (json.loads(raw) for raw in resp if raw.strip())


def abort(conn: http.client.HTTPConnection, socks: list) -> None:
    """End a streamed request now: the engine stops generating when the client goes away."""
    conn.auto_open = 0  # a call still waiting for the GPU must not connect later
    for sk in socks or [conn.sock]:
        try:
            if sk:
                sk.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
    conn.close()


def open_stream(timeout: float, base: str | None = None) -> tuple[http.client.HTTPConnection, str]:
    """A connection and path for a streamed request; the caller sends the body and reads the lines."""
    url = urllib.parse.urlparse(_url(base))
    return http.client.HTTPConnection(url.hostname, url.port or 80, timeout=timeout), url.path
