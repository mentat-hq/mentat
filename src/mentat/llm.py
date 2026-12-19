"""The one place mentat talks to Ollama's /api/chat (issue 349).

Every caller (the worker loop, specialists, the orchestrator, the reviewer) builds its request with `body` and
sends it with `chat` (one JSON reply) or `open_stream` (the worker's streamed reply). Only this machine is allowed.
"""
from __future__ import annotations

import http.client
import json
import urllib.parse
import urllib.request

from . import ctxguard, ollama

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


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


def open_stream(timeout: float, base: str | None = None) -> tuple[http.client.HTTPConnection, str]:
    """A connection and path for a streamed request; the caller sends the body and reads the lines."""
    url = urllib.parse.urlparse(_url(base))
    return http.client.HTTPConnection(url.hostname, url.port or 80, timeout=timeout), url.path
