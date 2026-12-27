"""llama.cpp's server as mentat's engine (docs/plans/llama-server.md). The only one: Ollama,
which it replaced, is being taken out of the code (#706).

llm.py sends every model call. This module turns its request into `/v1/chat/completions` and the reply back into the
chunks the rest of mentat reads (`message`, `done`, `prompt_eval_count`, durations in ns), so callers don't care which
engine answers. What Ollama takes per request but llama-server fixes when it loads a model is left out here and set in
the server's preset: num_ctx, num_gpu, keep_alive, draft_num_predict. A prompt that doesn't fit is refused with its
token count, never cut (context shift is off by default), so truncate/shift need no twin either.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable, Iterator
from functools import lru_cache
from pathlib import Path

from . import hardware

CONFIG = Path.home() / ".config" / "mentat" / "engine"
API = "http://127.0.0.1:11435"
ADAPTER = "adapter.lora"  # a finished add-on in the model's folder, not named .gguf: engine.files would take it for the weights
KEY_FILE = Path.home() / ".local" / "share" / "mentat" / "engine" / "key"  # readable by this user only

# Ollama's defaults, sent in full: llama.cpp's own differ (min_p 0.05), and a GGUF can carry others.
SAMPLING = {"temperature": 0.8, "top_k": 40, "top_p": 0.9, "min_p": 0.0, "repeat_penalty": 1.0, "repeat_last_n": 64,
            "presence_penalty": 0.0, "frequency_penalty": 0.0}


# Never through a proxy: these calls stay on this machine and carry the server's key.
_open = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


def api() -> str:
    """Where the server listens. MENTAT_LLAMACPP_API (tests, a hand-started server) only takes this machine."""
    url = os.environ.get("MENTAT_LLAMACPP_API", "").rstrip("/")
    try:
        parts = urllib.parse.urlparse(url)
        local = parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost", "::1") and parts.port
    except ValueError:
        local = False
    return url if local else _own() or API


def _own() -> str:
    """Where this mentat's own server was last put. engine.start() moves on when another mentat (a second Linux in WSL,
    a second account) or program has the port."""
    try:
        port = int(KEY_FILE.with_name("port").read_text())
    except (OSError, ValueError):
        return ""
    return f"http://127.0.0.1:{port}" if 1024 <= port < 65536 else ""


def headers() -> dict[str, str]:
    from . import engine
    out = {"Content-Type": "application/json"}
    if not engine.ours():  # the key is for no one else
        return out
    try:
        key = Path(os.environ.get("MENTAT_LLAMACPP_KEY_FILE") or KEY_FILE).read_text().strip()
    except OSError:
        key = ""
    return {**out, "Authorization": f"Bearer {key}"} if key else out


# ---------------------------------------------------------------- which models

def models(timeout: float = 3, reload: bool = False) -> list[dict]:
    """The server's models: {"name", "loaded"}. A server started for one model gives no status: it is loaded.
    `reload` makes it read its preset file again. Raises OSError or ValueError when it doesn't answer."""
    with _open(urllib.request.Request(api() + "/models" + "?reload=1" * reload, headers=headers()), timeout=timeout) as resp:
        data = json.loads(resp.read() or b"{}").get("data") or []
    # The server rewrites a name like "x:0.8b" as if it named a quantization; an alias keeps mentat's own name.
    return [{"name": (m.get("aliases") or [m.get("id")])[0],
             "loaded": (m.get("status") or {}).get("value", "loaded") == "loaded"} for m in data]


def busy(model: str) -> bool:
    """Is a loaded model answering someone right now? Any window, terminal or job counts: they share this server."""
    query = urllib.parse.urlencode({"model": model, "autoload": "false"})
    try:
        with _open(urllib.request.Request(f"{api()}/slots?{query}", headers=headers()), timeout=5) as resp:
            return any(slot.get("is_processing") for slot in json.loads(resp.read()))
    except TimeoutError:  # it answers between two steps of its work
        return True
    except (OSError, ValueError, AttributeError):  # it can't say
        return False


def unload(model: str) -> None:
    """Take a model off the GPU and wait until it is gone; the next chat loads it again. Raises OSError or ValueError."""
    body = json.dumps({"model": model}).encode()
    with _open(urllib.request.Request(api() + "/models/unload?wait=1", data=body, headers=headers()), timeout=30) as resp:
        json.loads(resp.read())


def running() -> bool:
    try:
        with _open(api() + "/health", timeout=2) as resp:
            return resp.status == 200
    except urllib.error.HTTPError as e:
        return e.code == 503  # up, still loading
    except (OSError, ValueError):
        return False


# ---------------------------------------------------------------- request

@lru_cache
def _model_sampling(model: str) -> dict:
    """The model's own settings, from the PARAMETER lines of the file mentat gives Ollama for the same model."""
    from . import dockerhub, sources
    family = (sources.catalog().get(model) or {}).get("modelfile")
    out: dict = {}
    for line in dockerhub.modelfile_text(family).splitlines() if family else ():
        word, _, rest = line.partition(" ")
        name, _, value = rest.partition(" ")
        if word == "PARAMETER" and name in SAMPLING:
            out[name] = json.loads(value)
    return out


@lru_cache
def _thinks_in_tags(model: str) -> bool:
    from . import sources
    return bool((sources.catalog().get(model) or {}).get("think_tags"))


def _messages(messages: list[dict]) -> list[dict]:
    """mentat's messages as OpenAI ones: call ids, arguments as text, images as data URLs. Ids count within one reply,
    so trimming old messages never changes the text of the ones that stay (the prompt cache depends on it)."""
    last_user = max((i for i, m in enumerate(messages) if m.get("role") == "user"), default=-1)
    out, waiting = [], []
    for i, m in enumerate(messages):
        msg: dict = {"role": m.get("role"), "content": m.get("content") or ""}
        if m.get("images"):
            msg["content"] = [{"type": "text", "text": msg["content"]}, *(
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img}"}} for img in m["images"])]
        if m.get("thinking") and i > last_user:  # older thinking is not sent, as with Ollama
            msg["reasoning_content"] = m["thinking"]
        if m.get("tool_calls"):
            calls = [(c.get("function") or {}) for c in m["tool_calls"]]
            args = [f.get("arguments") or {} for f in calls]
            msg["tool_calls"] = [{"id": f"call_{n}", "type": "function", "function": {
                "name": f.get("name") or "", "arguments": a if isinstance(a, str) else json.dumps(a, ensure_ascii=False)}}
                for n, (f, a) in enumerate(zip(calls, args))]
            waiting = [(c["id"], c["function"]["name"]) for c in msg["tool_calls"]]
        elif m.get("role") == "tool":
            call, name = waiting.pop(0) if waiting else ("call_0", "")
            msg.update(tool_call_id=call, name=m.get("tool_name") or name)
        out.append(msg)
    return out


def request(payload: dict) -> dict:
    """The /v1/chat/completions body for a payload built by llm.body. Always streamed; counts come at the end."""
    opts = payload.get("options") or {}
    out = {"model": payload["model"], "messages": _messages(payload["messages"]), "stream": True,
           "stream_options": {"include_usage": True}, "return_progress": True,
           **SAMPLING, **_model_sampling(payload["model"]),
           **{k: v for k, v in opts.items() if k in SAMPLING or k in ("seed", "stop")}}
    if hardware.conductor_ctx():
        out["id_slot"] = int(payload.get("slot") or 0)  # unnamed, the server would put a call where another chat is cached
    if int(opts.get("num_predict") or -1) > 0:
        out["max_tokens"] = int(opts["num_predict"])
    if payload.get("tools"):
        out["tools"] = payload["tools"]
        if _thinks_in_tags(payload["model"]):
            out["reasoning_format"] = "none"  # the thought comes as text, tags and all: Thought tells if it was finished
    if payload.get("format") == "json":
        out["response_format"] = {"type": "json_object"}
    if payload.get("think") is not None:
        out["chat_template_kwargs"] = {"enable_thinking": bool(payload["think"])}
    if payload.get("adapter"):
        out["lora"] = [{"id": 0, "scale": 1.0}]  # without this field the preset's 0 holds
    if payload.get("effort"):
        out["chat_template_kwargs"] = {**out.get("chat_template_kwargs", {}), "reasoning_effort": payload["effort"]}
    return out


# ---------------------------------------------------------------- reply

class OpenThoughtCall(RuntimeError):
    """A tool call that began inside an unfinished thought: it isn't run. The text matches toolfmt._BAD_CALL_RX, so the
    model is asked again."""

    def __init__(self) -> None:
        super().__init__("error parsing tool call: it began inside an unfinished thought")


class Thought:
    """Splits a reply that starts with <think> into thinking and answer, also when a tag is split over chunks."""
    OPEN, CLOSE = "<think>", "</think>"

    def __init__(self) -> None:
        self.state, self.held = "start", ""  # start -> lead -> think -> gap (the empty lines around a thought) -> text

    def split(self, text: str, last: bool = False) -> tuple[str, str]:
        """(thinking, answer) so far. What could still become a tag waits for the next chunk, or for the last."""
        text, self.held = self.held + text, ""
        thinking = ""
        if self.state == "start":
            if not last and len(text) < len(self.OPEN) and self.OPEN.startswith(text):
                self.held = text
                return "", ""
            self.state = "lead" if text.startswith(self.OPEN) else "text"
            text = text.removeprefix(self.OPEN)
        if self.state == "lead":  # the line break after the tag isn't part of the thought
            text = text.lstrip()
            self.state = "think" if text else "lead"
        if self.state == "think":
            thinking, closed, rest = text.partition(self.CLOSE)
            if closed:
                self.state, thinking, text = "gap", thinking.rstrip(), rest
            else:
                keep = 0 if last else next((n for n in range(len(self.CLOSE) - 1, 0, -1)
                                            if thinking.endswith(self.CLOSE[:n])), 0)
                body = thinking[:len(thinking) - keep]
                body = body if last else body.rstrip()  # line breaks before the closing tag aren't part of it either
                self.held, thinking, text = thinking[len(body):], body, ""
        if self.state == "gap":
            text = text.lstrip()
            self.state = "text" if text else "gap"
        return thinking, text if self.state == "text" else ""

    @property
    def open(self) -> bool:
        return self.state in ("lead", "think")


def _calls(parts: dict[int, dict], cut: bool) -> list[dict]:
    """The finished tool calls. A call the token limit cut off is dropped (done_reason says "length")."""
    out = []
    for _, p in sorted(parts.items()):
        try:
            args = json.loads(p["arguments"] or "{}")
            if not isinstance(args, dict):
                raise ValueError("arguments are not an object")
        except ValueError as e:
            if cut:
                continue
            raise RuntimeError(f"error parsing tool call {p['name']}: {e}") from None  # toolfmt re-asks on this text
        out.append({"function": {"name": p["name"], "arguments": args}})
    return out


def chunks(lines: Iterable[bytes], raw_thought: bool = False) -> Iterator[dict]:
    """The server's event stream as mentat's chunks. Two kinds are new: {"progress": {total, processed, ...}} while it
    reads the prompt, and {"drafting": n} while it writes a tool call (Ollama is silent in both). Ends without a `done`
    chunk if the stream just stops. raw_thought: the request asked for the thought as text."""
    parts: dict[int, dict] = {}
    reason, last, thought = "", {}, Thought() if raw_thought else None
    for raw in lines:
        line = raw.strip()
        if not line.startswith(b"data:"):  # blank lines and keep-alive pings say nothing about the model
            continue
        data = line[5:].strip()
        if data == b"[DONE]":
            break
        ev = json.loads(data)
        if ev.get("error"):
            err = ev["error"]
            yield {"error": str(err.get("message") if isinstance(err, dict) else err)}
            return
        if ev.get("prompt_progress"):
            yield {"progress": ev["prompt_progress"]}
        if ev.get("usage"):
            last = ev
        for choice in ev.get("choices") or []:
            delta = choice.get("delta") or {}
            thinking, content = delta.get("reasoning_content") or "", delta.get("content") or ""
            if thought:
                thinking, content = thought.split(content, last=bool(choice.get("finish_reason")))
            msg = {k: v for k, v in (("content", content), ("thinking", thinking)) if v}
            if msg:
                yield {"message": msg}
            if delta.get("tool_calls") and thought and thought.open:
                raise OpenThoughtCall()
            for c in delta.get("tool_calls") or []:
                part, fn = parts.setdefault(int(c.get("index") or 0), {"name": "", "arguments": ""}), c.get("function") or {}
                part["name"] += fn.get("name") or ""
                part["arguments"] += fn.get("arguments") or ""
                yield {"drafting": sum(len(p["arguments"]) for p in parts.values())}
            reason = choice.get("finish_reason") or reason
    if not reason:
        return
    usage, t = last.get("usage") or {}, last.get("timings") or {}
    cut = reason == "length"
    calls = _calls(parts, cut)
    yield {"message": {"role": "assistant", "content": "", **({"tool_calls": calls} if calls else {})},
           "done": True, "done_reason": "length" if cut else "stop",
           "prompt_eval_count": int(usage.get("prompt_tokens") or 0),  # the whole prompt, cached part included
           "cached_count": int(t.get("cache_n") or 0), "eval_count": int(usage.get("completion_tokens") or 0),
           "prompt_eval_duration": int(float(t.get("prompt_ms") or 0) * 1e6),
           "eval_duration": int(float(t.get("predicted_ms") or 0) * 1e6)}
