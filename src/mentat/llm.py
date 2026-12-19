"""The one place mentat talks to Ollama's /api/chat (issue 349).

Every caller (the worker loop, specialists, the orchestrator, the reviewer) builds its request with `body` and
sends it with `chat` (one JSON reply), `chat_streamed` (the same reply, streamed so a silent model is caught) or
`open_stream` (the worker's streamed reply). Only this machine is allowed.
"""
from __future__ import annotations

import http.client
import json
import os
import queue
import socket
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Callable

from . import ctxguard, hardware, ollama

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


def loaded(model: str, base: str | None = None) -> bool | None:
    """Is the model in memory already, fully on the GPU? A cold model may take minutes to load, and a model run
    partly or wholly on the CPU leaves the GPU idle while it works, so neither is ever called silent (#429).
    None when Ollama can't say."""
    if os.environ.get("MENTAT_NUM_GPU", "").strip() == "0":
        return False
    want = model if ":" in model.rsplit("/", 1)[-1] else model + ":latest"
    try:
        url = local_only((base or ollama.API).rstrip("/") + "/api/ps")
        with urllib.request.urlopen(url, timeout=2) as resp:
            models = json.loads(resp.read() or b"{}").get("models") or []
    except (OSError, ValueError):
        return None
    return any(want in (m.get("name"), m.get("model")) and int(m.get("size_vram") or 0) >= 0.9 * int(m.get("size") or 0)
               for m in models)


def behind_gate(base: str | None = None) -> bool:
    """odin's GPU gate holds a chat request while another job has the GPU, and that job may be busy on the CPU.
    Waiting there is a queue, not silence, so nothing counts before the first chunk (#429)."""
    return (base or ollama.API).rstrip("/") == ollama.DEFAULT_API and ollama.GATE_DROPIN.exists()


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
    return local_only((base or ollama.API).rstrip("/") + "/api/chat")


def chat(payload: dict, timeout: float, base: str | None = None) -> dict:
    """Send a non-streaming request and return Ollama's parsed JSON reply."""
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
            conn.request("POST", path, body=json.dumps({**payload, "stream": True}).encode(),
                         headers={"Content-Type": "application/json"})
            socks.append(conn.sock)  # getresponse() may hand the socket to the response object
            resp = conn.getresponse()
            if resp.status != 200:
                raise RuntimeError(f"Ollama returned HTTP {resp.status}: {resp.read()[:300]!r}")
            for raw in resp:
                if raw.strip():
                    lines.put(("line", raw))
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
                raise ConnectionResetError("Ollama closed the stream before the reply finished")
            last, got = time.monotonic(), True
            chunk = json.loads(val)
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
        conn.close()


def abort(conn: http.client.HTTPConnection, socks: list) -> None:
    """End a streamed request now: Ollama stops generating when the client goes away."""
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
