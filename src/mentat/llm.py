"""The one place mentat sends a chat to its engine, llama.cpp's server (llamacpp.py).

Every caller (the worker loop, specialists, the orchestrator) builds its request with `body` and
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
import threading
import time
import urllib.parse
from collections.abc import Callable, Iterator

from . import gputurn, hardware, llamacpp, nudges, requestlog

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
DEFAULT_NUM_CTX = 32768
SILENT_SECONDS = 60.0  # #429: a warm model that sends nothing this long is stuck; abort and ask once more


def chat_options(num_ctx: int = DEFAULT_NUM_CTX, **extra) -> dict:
    """One options dict for every call (#84) so identical num_ctx is sent on every call and KV cache is preserved."""
    opts: dict = {"num_ctx": hardware.max_ctx(int(num_ctx or DEFAULT_NUM_CTX))}
    if os.environ.get("MENTAT_NUM_GPU", "").isdigit():  # hardware tiers: 0 = simulate a machine without a GPU
        opts["num_gpu"] = int(os.environ["MENTAT_NUM_GPU"])
    if os.environ.get("MENTAT_SEED", "").isdigit():  # bench: a fixed sampling seed (#366)
        opts["seed"] = int(os.environ["MENTAT_SEED"])
    temp = os.environ.get("MENTAT_TEMPERATURE", "").strip()
    if temp:  # headless runs that must repeat (#376); unset = the model's own default
        try:
            t = float(temp)
            if 0 <= t < float("inf"):  # nan and inf would make the request invalid JSON
                opts["temperature"] = t
        except ValueError:
            pass
    opts.update(extra)
    return opts


class Silent(TimeoutError):
    """A warm model sent nothing for silent_limit() seconds (#429). The caller aborts and asks once more."""


def silent_limit() -> float:
    """Seconds of silence before a warm model call is aborted; 0 turns the check off. MENTAT_SILENT_SECONDS sets
    it (bench A/B), and a slow tier stretches it like every other wait."""
    raw = os.environ.get("MENTAT_SILENT_SECONDS", "").strip()
    try:
        secs = float(raw) if raw else SILENT_SECONDS
    except ValueError:
        secs = SILENT_SECONDS
    return hardware.wait(secs) if secs > 0 else 0.0


def engine_name() -> str:
    return "llama.cpp"


def trouble(e: BaseException) -> str:
    """Why a run ended, for the chat of the page and the terminal."""
    return f"error talking to {engine_name()}: {str(e).rstrip('.') or type(e).__name__}. Try again. If it stays, run `mentat doctor --speed`"


def local_models() -> list[str]:
    """The downloaded models: files on disk, so the server may be stopped."""
    from . import engine
    return [m["name"] for m in engine.models()]


def running() -> bool:
    """Does the engine answer? A llama.cpp server that died is started again: mentat owns it, nothing else would. One
    that was stopped on purpose stays stopped, and one that hangs gets time. Raises RuntimeError when it can't start."""
    from . import engine
    if engine.up():
        return True
    if engine._pid() or not (engine.DIR / "pid").exists():  # stop() deletes the file, a crash leaves it
        return False
    engine.start()
    return True


def memory_line(model: str) -> str:
    """Is the model in memory, for the Stats view: "loaded" or "idle"."""
    return "loaded" if loaded(model) else "idle"


def loaded(model: str) -> bool | None:
    """Is the model in memory already? A cold one may take minutes to load, and one run on the CPU leaves the GPU idle
    while it works, so neither is ever called silent (#429). None when the server can't say."""
    if os.environ.get("MENTAT_NUM_GPU", "").strip() == "0":
        return False
    return in_memory(model)


def in_memory(model: str) -> bool | None:
    """Has the server loaded the model? None when it can't say."""
    try:
        return any(m["name"] == model and m["loaded"] for m in llamacpp.models(2))
    except (OSError, ValueError):
        return None


def silence_limit(model: str) -> float:
    """The silence limit for one call; 0 means no check."""
    limit = silent_limit()
    return limit if limit and loaded(model) is True else 0.0


def local_only(url: str) -> str:
    """Every request the agent makes goes through here: refuse anything that isn't this machine."""
    host = urllib.parse.urlparse(url).hostname or ""
    if host not in LOCAL_HOSTS or re.search(r"[\\\s\x00-\x1f]", url):  # a browser reads a backslash as a slash: another host
        raise PermissionError(f"refusing to connect to {host!r}: mentat agent only talks to this machine")
    return url


def body(model: str, messages: list[dict], num_ctx: int, *, tools: list[dict] | None = None,
         stream: bool = False, options: dict | None = None, **extra) -> dict:
    """The request payload, with the same options on every call. llamacpp.request turns it into the server's own.
    A chat that names MCP is sent with one more line than is stored (nudges.with_mcp_line)."""
    payload: dict = {"model": model, "messages": nudges.with_mcp_line(messages), "stream": stream,
                     "options": options if options is not None else chat_options(num_ctx),
                     **extra}
    if tools:
        payload["tools"] = tools
    return payload


def chat(payload: dict, timeout: float) -> dict:
    """Send a request and return the whole reply."""
    return chat_streamed(payload, timeout)


def chat_streamed(payload: dict, timeout: float, silent: bool = False,
                  idle: Callable[[], bool] = lambda: True, stopped: Callable[[], bool] = lambda: False,
                  piece: Callable[[str], object] = lambda _: None) -> dict:
    """`chat`, streamed: the same reply shape, but a warm model that sends nothing for silent_limit() seconds while
    `idle()` says the GPU is idle raises Silent instead of holding the caller for `timeout` (#429). `silent` turns
    the check on; `silence_limit` leaves out cold and CPU-run models. Once `stopped()` is true the call ends at once, so
    the engine is free for the next one. `piece` hears what each piece is: thinking, writing or drafting (a tool call)."""
    limit = silence_limit(str(payload.get("model"))) if silent else 0.0
    conn, path = open_stream(timeout)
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
    content, thinking, calls, last, probed = "", "", [], time.monotonic(), 0.0
    try:
        while True:
            if stopped():
                abort(conn, socks)
                raise ConnectionAbortedError("stopped by the person")
            try:
                kind, val = lines.get(timeout=0.25)
            except queue.Empty:
                now = time.monotonic()
                if not limit or now - last < limit or now - probed < 5:
                    continue
                probed = now  # nvidia-smi at most every 5 s
                if idle():
                    abort(conn, socks)
                    raise Silent(f"the model sent nothing for {limit:.0f} s") from None
                continue
            if kind == "err":
                abort(conn, socks)  # a reply given up here mustn't go on in the engine
                raise val
            if kind == "end":
                raise ConnectionResetError("the model engine ended the reply before it was finished")
            last = time.monotonic()
            chunk = val
            if chunk.get("error"):
                raise RuntimeError(chunk["error"])
            msg = chunk.get("message") or {}
            if kind := "drafting" if "drafting" in chunk else "thinking" if msg.get("thinking") else "writing" if msg.get("content") else "":
                piece(kind)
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
    """The bytes to send for a payload from `body`, in the server's own format."""
    sent = llamacpp.request(payload)
    if (path := os.environ.get("MENTAT_REQUESTS")) and os.environ.get("MENTAT_TRACE_SOURCE") == "bench":
        requestlog.record(path, sent)
    return json.dumps(sent).encode()


def stream(conn: http.client.HTTPConnection, path: str, data: bytes, socks: list) -> Iterator[dict]:
    """Send a streamed request and yield its reply chunk by chunk. `socks` gets the
    socket, so another thread can `abort` the call."""
    return gputurn.turn(conn, _send(conn, path, data, socks))


def _send(conn: http.client.HTTPConnection, path: str, data: bytes, socks: list) -> Iterator[dict]:
    from . import engine
    try:
        if not engine.ours():
            raise ConnectionRefusedError
        conn.port = urllib.parse.urlparse(llamacpp.api()).port  # it may have moved since this call was opened
        conn.request("POST", path, body=data, headers=llamacpp.headers())
    except ConnectionRefusedError:
        engine.start()  # it died or was stopped since the last chat, and mentat is what starts it
        conn.close()  # forget the half-sent request; after an abort() it can't connect again
        conn.port = urllib.parse.urlparse(llamacpp.api()).port
        conn.request("POST", path, body=data, headers=llamacpp.headers())  # with the new server's key
    socks.append(conn.sock)  # getresponse() may hand the socket to the response object
    resp = conn.getresponse()
    if resp.status != 200:
        raise RuntimeError(f"llama-server returned HTTP {resp.status}: {resp.read()[:300]!r}")
    # a quote inside a message is escaped, so this only finds the request's own field
    yield from llamacpp.chunks(resp, raw_thought=b'"reasoning_format": "none"' in data)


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


def open_stream(timeout: float) -> tuple[http.client.HTTPConnection, str]:
    """A connection and path for a streamed request; the caller sends the body and reads the lines."""
    url = urllib.parse.urlparse(local_only(llamacpp.api() + "/v1/chat/completions"))
    return http.client.HTTPConnection(url.hostname, url.port or 80, timeout=timeout), url.path
