"""Small-model tool-call format helpers (#366, Dec 19 role factorial).

nemotron-3-nano writes tool calls in Qwen3-Coder XML that Ollama doesn't parse, and can think at length and
then return nothing. These read such calls from the text, bound a thinking-only reply, and let the bench set
the worker's sampling (the vendor's tool-calling settings differ from the Ollama tag's defaults).
"""

from __future__ import annotations

import json
import os
import re

MAX_BAD_CALLS = 3  # tool calls the engine couldn't parse that one run re-asks for
_BAD_CALL_RX = re.compile(r"invalid arguments in call to tool|repair failed to produce valid JSON|"
                          r"error parsing tool call|expected '\{' in tool call|"
                          # Ollama's XML-style parser (Qwen, Ornith; an empty call is a bare EOF), llama.cpp's parser
                          r'XML syntax error|^EOF$|"error":\s*"EOF"|Failed to parse input at pos', re.I)
_REPEAT_RX = re.compile(r"token repeat limit", re.I)


def _bad_tool_call(e: BaseException) -> bool:
    """The engine couldn't parse the model's tool call. A fresh sample usually fixes it, so the turn is
    asked again instead of ending the run (Dec 18, mentat on #10: one malformed replace_in_file ended the worker
    with 'error: invalid arguments in call to tool ...')."""
    return bool(_BAD_CALL_RX.search(str(e)))


# Some small models (nemotron-3-nano, Dec 19 factorial) write tool calls as text that Ollama doesn't parse:
# <tool_call><function=search><parameter=query>x</parameter></function></tool_call>, JSON inside <tool_call>,
# or a JSON list inside <TOOLCALL> (Nemotron Nano 9B v2). Only calls that end the reply count, so prose that
# merely mentions the syntax stays prose.
_START_RX = re.compile(r"<tool_call>|<TOOLCALL>|^[ \t]*<function=", re.MULTILINE)
_XML_CALL_RX = re.compile(r"<function=([\w.-]+)>(.*?)(?:</function>|$)", re.DOTALL)
_XML_PARAM_RX = re.compile(r"<parameter=([\w.-]+)>\n?(.*?)\n?</parameter>", re.DOTALL)
_JSON_CALL_RX = re.compile(r"<tool_call>\s*(\{.*\})\s*(?:</tool_call>\s*)?$", re.DOTALL)
_LIST_CALL_RX = re.compile(r"<TOOLCALL>\s*(\[.*\])\s*(?:</TOOLCALL>\s*)?$", re.DOTALL)
_TAIL_RX = re.compile(r"(?:\s|</?tool_call>|</function>|</?TOOLCALL>)*")
EMPTY_NOTE = ("(Automatic note from mentat, not the person.) Your last reply had no text and no tool call, so "
              "nothing happened. Don't think at length: call one tool now, or if the task is done, reply with a "
              "short summary.")
MAX_EMPTY = 2  # empty or think-capped replies one run re-asks for
# Thinking characters one reply may spend before mentat stops it and asks for an action (about 8k tokens);
# MENTAT_THINK_CAP=0 turns it off.
THINK_CAP = 32000
# MENTAT_CLOSE_THINKING=1 (test, ends Dec 28 2026): the engine ends a worker's long thought itself and the reply goes on
# with all of it in view, instead of mentat dropping it at THINK_CAP. The cap stays behind it, further out.
CLOSE_NOTE = "I have thought enough. I stop and make one tool call with what I decided."
CLOSED_CAP = 48000
# Calls one reply may hold. On llama.cpp a model that writes sample calls in its answer has each one read as real:
# Qwen sent 301 searches in one reply, and 125 writes of made-up files in another (Dec 23, #816).
# The most in an honest reply was 21 reads, in 94,000 saved replies.
MAX_CALLS_PER_REPLY = 40
CALL_TAGS = re.compile(r"</?(?:tool_?call|function|parameter)\b", re.I)  # tool-call syntax inside a text or a path


class NoMarker:
    """Takes gemma's thinking markers out of a streamed reply, also when one is split over chunks (#808)."""
    marks, held = ("<|channel>thought", "<|channel>", "<channel|>"), ""

    def chunk(self, msg: dict, last: bool = False) -> dict:
        """The message without markers. An end that could still become one waits for the next chunk, or for the last."""
        text = self.held + (msg.get("content") or "")
        if not text:
            return msg
        keep = 0 if last else max(n for n in range(min(len(self.marks[0]), len(text) + 1)) if n == 0 or any(
            len(m) > n and m.startswith(text[-n:]) for m in self.marks))
        self.held = text[len(text) - keep:]
        text = text[:len(text) - keep]
        for mark in self.marks:
            text = text.replace(mark, "")
        return {**msg, "content": text}


class CutOffCall(RuntimeError):
    """A tool call written as text that stops mid-way; the message matches _BAD_CALL_RX, so the run re-asks."""


class TooManyCalls(CutOffCall):
    """More calls in one reply than any real step needs."""


def think_cap(extra: dict | tuple = ()) -> int:
    """extra: the call's request fields (worker_extra)."""
    v = os.environ.get("MENTAT_THINK_CAP", "")
    return int(v) if v.isdigit() else CLOSED_CAP if "close_thinking" in extra else THINK_CAP


def _typed(value: str, kind: str):
    """A parameter's text as the type its tool schema asks for; text stays text."""
    if kind in ("integer", "number"):
        try:
            return int(value.strip()) if kind == "integer" else float(value.strip())
        except ValueError:
            return value
    if kind in ("boolean", "array", "object"):
        try:
            return json.loads(value.strip())
        except json.JSONDecodeError:
            return value
    return value


def text_tool_calls(content: str, tools: list[dict]) -> tuple[list[dict], str]:
    """Tool calls a model wrote as text at the end of its reply, for tools it has, and the text before them.
    ([], content) if none. Raises CutOffCall for a call that stops inside a parameter."""
    m = _START_RX.search(content)
    if not m:
        return [], content
    schema = {t["function"]["name"]: (t["function"].get("parameters") or {}).get("properties") or {} for t in tools}
    head, region = content[:m.start()], content[m.start():]
    calls: list[dict] = []
    if "<function=" in region:
        pos = 0
        for c in _XML_CALL_RX.finditer(region):
            name, body = c.group(1), c.group(2)
            if name not in schema or not _TAIL_RX.fullmatch(region[pos:c.start()].replace("<tool_call>", "")):
                return [], content
            params = _XML_PARAM_RX.findall(body)
            if body.count("<parameter=") != len(params) or (not params and not c.group(0).endswith("</function>")):
                raise CutOffCall(f"error parsing tool call: {name} written as text stops mid-way")
            props = schema[name]
            calls.append({"function": {"name": name, "arguments": {
                k: _typed(v, str((props.get(k) or {}).get("type", "string"))) for k, v in params}}})
            pos = c.end()
        if not calls or not _TAIL_RX.fullmatch(region[pos:]):
            return [], content
    else:
        j = _JSON_CALL_RX.search(region) or _LIST_CALL_RX.search(region)
        if not j or j.start() != 0:
            if region.startswith("<TOOLCALL>") or region.startswith("<tool_call>"):
                raise CutOffCall("error parsing tool call: a call written as text stops mid-way")
            return [], content
        try:
            found = json.loads(j.group(1))
        except json.JSONDecodeError:
            raise CutOffCall("error parsing tool call: a call written as text is not valid JSON") from None
        for d in found if isinstance(found, list) else [found]:
            name = d.get("name") if isinstance(d, dict) else None
            if name not in schema:
                return [], content
            args = d.get("arguments", d.get("parameters")) or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            calls.append({"function": {"name": name, "arguments": args if isinstance(args, dict) else {}}})
    return calls, head.strip()


def after_stream(ui, content: str, calls: list, tools: list[dict] | tuple, capped: bool, thinking: str) -> tuple:
    """(calls, content, extra reply fields) once a streamed reply ends: calls written as text are read (#366), and
    a reply stopped for thinking too long is marked so the run asks for an action. No tools means the reply holds
    no call: a summary that names the tool-call tags is just text (#696)."""
    if not calls and content and tools:
        calls, content = text_tool_calls(content, tools)
        if calls:
            ui.info(f"(read {len(calls)} tool call(s) the model wrote as text)")
    if capped:
        ui.info(f"(stopped a reply that only thought for {len(thinking)} characters)")
    elif CLOSE_NOTE in thinking:
        ui.info(f"(ended a thought of {len(thinking)} characters; then {'a tool call' if calls else 'text' if content else 'nothing'})")
    if len(calls) > MAX_CALLS_PER_REPLY:  # none of them runs, and the run asks again, as for a call it can't read
        raise TooManyCalls(f"error parsing tool call: the reply held {len(calls)} calls, more than {MAX_CALLS_PER_REPLY}. "
                           "Send only the next few, and never write sample calls in a reply")
    return calls, content, ({"think_capped": True} if capped else {})


def retry_empty(reply: dict, capped: bool, done_reason: str) -> bool:
    """A reply stopped for thinking too long (not one cut off at the length limit) is asked again; its thinking
    is dropped so it doesn't fill the context. Plain empty replies go to nudges.empty_answer (#380)."""
    if not capped or reply.get("tool_calls") or done_reason == "length":
        return False
    reply.pop("thinking", None)
    return True


def worker_extra(effort: str = "", condensing: bool = False, think_off: bool = False) -> tuple[dict, dict]:
    """(Ollama options, request fields) the bench sets for the worker: MENTAT_WORKER_OPTIONS is a JSON object
    of options (e.g. temperature, top_p, num_predict), MENTAT_WORKER_THINK=false|true sets `think`.
    effort: the model's thinking level for a worker (sources.worker_effort). Empty: nothing is sent.
    think_off: this one reply comes without a thought."""
    opts: dict = {}
    raw = os.environ.get("MENTAT_WORKER_OPTIONS", "")
    if raw:
        try:
            got = json.loads(raw)
            opts = got if isinstance(got, dict) else {}
        except json.JSONDecodeError:
            pass
    think = os.environ.get("MENTAT_WORKER_THINK", "").lower()
    extra: dict = {"think": think == "true"} if think in ("true", "false") else {}
    if think_off:
        return opts, {"think": False}
    if effort:
        extra["effort"] = effort
        if os.environ.get("MENTAT_CLOSE_THINKING") == "1" and not condensing:
            extra["close_thinking"] = CLOSE_NOTE
    return opts, extra
