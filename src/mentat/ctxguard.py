"""Never send the model more than fits in num_ctx (the context-overflow guard).

An engine that quietly drops old messages to make room drops the task first. llama.cpp's server refuses such a prompt
instead (it runs with --no-context-shift, engine.py), and an error in the middle of a run is still a lost run.

mentat therefore:
- counts tokens before every request (calibrated estimate, below) and fits the messages into
  budget(num_ctx) by masking old tool output, then cutting the newest tool output, then
  cutting old chat text. The system prompt (message 0) and the protected messages (the task, the newest
  message) are never touched. If they alone don't fit, ContextOverflow is raised instead of sending;
- checks the server's prompt count (prompt_eval_count) afterwards (check_counts) and reports loudly when the window was full
  or the count is far below what was sent.

Tokens are estimated from characters, which costs no request. CHARS_PER_TOKEN is deliberately low (over-counts) until a
real reply reports its count (Calibration), and even then 5% too many are counted. With the switch WIDE_DROP, windows from
WIDE_CTX up go by the server's count as it is, and drop old content only when the room for a reply is really needed.
"""

from __future__ import annotations

import json
import os
import re
from typing import Callable

from . import switches

CHARS_PER_TOKEN = 3.0      # conservative start: code/JSON measures ~3.2-4 on gemma, prose ~4
MIN_CHARS_PER_TOKEN = 1.5  # floor, so one odd reading can't make the guard absurdly strict
RESERVE_OUTPUT = 4096      # tokens kept free for the reply (a BIG_WRITE is ~4k tokens)
MARGIN = 0.05              # plus 5% of the window for estimate error, below WIDE_CTX
WIDE_CTX = 24576           # with WIDE_DROP, from here up: no margin, the server's own count, DROP_ROOM instead of SWA_HIGH_RATIO
DROP_ROOM = 1024           # wide windows: old content is dropped this many tokens before fit() cuts or compact() summarizes
IMAGE_TOKENS = 1024        # Ollama counts 768 per clip image, engine.IMAGE_TOKENS caps llama.cpp at 512; round up
MASK_NOTE = "(old output removed to fit the context window)"
TRIM_NOTE = "(old output removed to save space)"
CUT_NOTE = "\n...(cut to fit the context window; ask for a smaller part)...\n"
SWA_HIGH_RATIO = 0.75       # trigger batch masking above 75% of num_ctx (wide windows: DROP_ROOM)
SWA_TARGET_RATIO = 0.45     # drop to 45% in one block so KV prefix stays stable across turns
SWA_KEEP_RECENT_TOOLS = 5   # keep last N=5 tool outputs verbatim for gemma4:12b's 2,048-token SWA window


def wide(num_ctx: int, switch: str = "WIDE_DROP") -> bool:
    """Is this window large enough for the rules of that switch, and is it on?"""
    return num_ctx >= WIDE_CTX and switches.on(switch)


class ContextOverflow(RuntimeError):
    """The parts that must never be dropped (system prompt, task, newest message) don't fit on their own."""


class Calibration:
    """Characters per token, learned from the server's prompt_eval_count via a bounded EMA so a single dense
    turn never permanently locks the guard into over-counting."""

    def __init__(self, cpt: float = CHARS_PER_TOKEN):
        self.cpt = cpt
        self.dense = 0.0  # tokens on top for each digit and each character beyond ASCII, while a refused request is fitted
        self._usual: float | None = None

    def refused(self, messages: list[dict], tools: list | None, tokens: int) -> None:
        """The server refused these messages as too long and counted `tokens` (0: it didn't say). Until the next reply the
        estimate adds up to that count. Digits and text that isn't ASCII get the difference: they are what plain text
        doesn't tell, and hiding a table then counts for what it is, while the system prompt and the task stay cheap."""
        usual = self.usual()
        more = tokens * 1.02 - estimate(messages, tools, self)
        if not tokens or more <= 0:
            self.cpt = max(MIN_CHARS_PER_TOKEN, self.cpt * 0.8)
            return
        self._usual, dense = usual, sum(map(_dense, messages))
        self.dense = min(MAX_DENSE, more / dense) if dense else 0.0
        self._for_all(more - self.dense * dense, messages, tools)  # dense in another way, base64 for one

    def _for_all(self, more: float, messages: list[dict], tools: list | None) -> None:
        plain = _active_message_chars(messages) + (len(json.dumps(tools)) if tools else 0)
        if more > 1 and plain:
            self.cpt = plain / (plain / self.cpt + more)

    def spread(self, messages: list[dict], tools: list | None) -> bool:
        """Give the difference to every character instead: with digits in the task, too much of it falls on what must stay.
        False if it is already so."""
        if not self.dense:
            return False
        more, self.dense = self.dense * sum(map(_dense, messages)), 0.0
        self._for_all(more, messages, tools)
        return True

    def usual(self) -> float:
        """Back to the estimate from before a refused request."""
        if self._usual is not None:
            self.cpt, self._usual, self.dense = self._usual, None, 0.0
        return self.cpt

    def cut_chars(self, text: str, tokens: int) -> int:
        """How many characters of this text make so many tokens."""
        return int(tokens * self.cpt) if not self.dense or not text else \
            int(tokens * len(text) / (len(text) / self.cpt + self.dense * len(_DENSE.findall(text))))

    def observe(self, chars: int, tokens: int, num_ctx: int = 0) -> None:
        self.usual()
        if chars < 2000 or tokens <= 0 or chars / tokens > 8.0:
            return  # too small to say anything, or an incremental prefix-cache-hit delta
        if wide(num_ctx):  # no margin behind this one: denser text counts at once, lighter text bit by bit
            seen = chars / tokens
            self.cpt = max(MIN_CHARS_PER_TOKEN, min(4.5, seen, 0.7 * self.cpt + 0.3 * seen))
            return
        seen = (chars / tokens) * 0.95
        self.cpt = max(MIN_CHARS_PER_TOKEN, min(3.8, 0.7 * self.cpt + 0.3 * seen))


_DENSE = re.compile(r"[0-9]|[^\x00-\x7f]")
MAX_DENSE = 3.0


_UNSENT = ("images", "steer")  # a picture counts on its own; corrections.STEER is mentat's mark, not sent


def _text(m: dict) -> str:
    return json.dumps({k: v for k, v in m.items() if k not in _UNSENT}, ensure_ascii=False)


def _dense(m: dict) -> int:
    return len(_DENSE.findall(_text(m)))


def message_chars(m: dict) -> int:
    """Its text and tool calls. A picture's base64 is no text: estimate() counts IMAGE_TOKENS for each one."""
    return len(_text(m))


def _last_user_idx(messages: list[dict]) -> int:
    for i in range(len(messages) - 1, -1, -1):
        if messages[i].get("role") == "user":
            return i
    return -1


def _pop_thinking(m: dict) -> int:
    """Remove `thinking` from an assistant message in place; return characters saved."""
    if m.get("role") != "assistant" or "thinking" not in m:
        return 0
    before = message_chars(m)
    m.pop("thinking", None)
    return max(0, before - message_chars(m))


def strip_dead_thinking(messages: list[dict]) -> int:
    """Drop `thinking` on assistant messages before the latest `user` turn.
    the models' chat templates omit older thinking from the rendered prompt, so keeping it
    in `messages` bloats ctxguard.estimate() and triggers false-positive compactions;
    thinking after the latest `user` turn is rendered (KV cache prefix) and only stripped
    in batch by swa_block_mask() / legacy_trim() when context grows."""
    last_user = _last_user_idx(messages)
    if last_user <= 0:
        return 0
    stripped = 0
    for i in range(last_user):
        if _pop_thinking(messages[i]):
            stripped += 1
    return stripped


def _active_message_chars(messages: list[dict]) -> int:
    last_user = _last_user_idx(messages)
    total = 0
    for i, m in enumerate(messages):
        if i < last_user and m.get("role") == "assistant" and "thinking" in m:
            total += message_chars({k: v for k, v in m.items() if k != "thinking"})
        else:
            total += message_chars(m)
    return total


def estimate(messages: list[dict], tools: list | None = None, cal: Calibration | None = None) -> int:
    """Estimated prompt tokens for messages + tool schemas (the tool list is part of the prompt too)."""
    cal = cal or Calibration()
    chars = _active_message_chars(messages) + (len(json.dumps(tools)) if tools else 0)
    images = sum(len(m.get("images") or []) for m in messages)
    return int(chars / cal.cpt + (cal.dense and cal.dense * sum(map(_dense, messages)))) + images * IMAGE_TOKENS + 8 * len(messages)  # + per-message template tokens


def prompt_chars(messages: list[dict], tools: list | None = None) -> int:
    """Characters sent, for Calibration. 0 with pictures: the engine's count includes them, so it says nothing about text."""
    if any(m.get("images") for m in messages):
        return 0
    return _active_message_chars(messages) + (len(json.dumps(tools)) if tools else 0)


def budget(num_ctx: int, reserve: int = RESERVE_OUTPUT) -> int:
    """Most prompt tokens we will send: the window minus room for the reply and, unless wide(), a safety margin."""
    if wide(num_ctx):
        return num_ctx - min(reserve, num_ctx // 4)
    reserve = min(reserve, num_ctx // 4)  # tiny windows (tests, 4k models) still leave room for a prompt
    return int(num_ctx - reserve - num_ctx * MARGIN)


def shorten(text: str, keep_chars: int) -> str:
    """Head and tail of text, the middle replaced by a note: errors and results tend to be at the end."""
    if len(text) <= keep_chars + len(CUT_NOTE):
        return text
    head = max(0, keep_chars // 3)
    tail = max(0, keep_chars - head)
    return text[:head] + CUT_NOTE + (text[-tail:] if tail else "")


def fit(messages: list[dict], num_ctx: int, tools: list | None = None, protect: set[int] | None = None,
        cal: Calibration | None = None, reserve: int = RESERVE_OUTPUT) -> list[str]:
    """Shrink messages IN PLACE until the estimate fits budget(num_ctx). Returns what was done (for a log
    line), [] if nothing was needed. Never touches message 0 (system), protected indexes or the last message.
    Step 4 can delete messages, so callers find their protected messages again by identity afterwards.
    Raises ContextOverflow if even the untouchable parts don't fit."""
    strip_dead_thinking(messages)
    cal = cal or Calibration()
    limit = budget(num_ctx, reserve)
    est = estimate(messages, tools, cal)
    if est <= limit:
        return []
    keep = {0, len(messages) - 1} | set(protect or ())
    untouchable = [m for i, m in enumerate(messages)
                   if (i in keep or m.get("role") == "system") and m.get("role") != "tool"]
    if estimate(untouchable, tools, cal) > limit:
        raise ContextOverflow(
            f"the system prompt, the task and the newest message alone need ~{estimate(untouchable, tools, cal)} "
            f"tokens, more than the {limit} that fit in a {num_ctx}-token window. Start a new chat or shorten "
            "the request.")
    done: list[str] = []

    def over() -> int:
        return estimate(messages, tools, cal) - limit

    # 1. Mask old tool output, oldest first (observation masking: cheap, keeps the cache prefix longest).
    tools_idx = [i for i, m in enumerate(messages) if m.get("role") == "tool" and i not in keep]
    newest_tool = tools_idx[-1] if tools_idx else None
    masked = 0
    for i in tools_idx[:-1]:
        if over() <= 0:
            break
        c = str(messages[i].get("content") or "")
        if len(c) > 200 and not _is_masked(c):
            messages[i]["content"] = c.splitlines()[0][:80] + "\n" + MASK_NOTE if c else MASK_NOTE
            masked += 1
    if masked:
        done.append(f"masked {masked} old tool outputs")
    # 2. Cut the newest tool output (and any protected tool output that isn't the system/task) to what's left.
    for i in [j for j in (newest_tool,) if j is not None] + [len(messages) - 1]:
        excess = over()
        if excess <= 0:
            break
        m = messages[i]
        if m.get("role") != "tool":
            continue
        c = str(m.get("content") or "")
        keep_chars = max(400, len(c) - cal.cut_chars(c, excess) - len(CUT_NOTE) - 64)
        if keep_chars < len(c):
            m["content"] = shorten(c, keep_chars)
            done.append(f"cut a {len(c)}-character tool output to {len(m['content'])}")
    # 3. Drop remaining old thinking and cut old chat text (assistant/user turns between the protected ones).
    cut = 0
    for i, m in enumerate(messages):
        if over() <= 0:
            break
        if i in keep or m.get("role") == "system":
            continue
        if _pop_thinking(m):
            cut += 1
    for i, m in enumerate(messages):
        if over() <= 0:
            break
        if i in keep or m.get("role") == "system":
            continue
        c = m.get("content")
        if isinstance(c, str) and len(c) > 600:
            m["content"] = shorten(c, 400)
            cut += 1
        if m.get("images"):
            m["images"] = []
            m["content"] = str(m.get("content") or "") + "\n(image removed to fit the context window)"
            cut += 1
    if cut:
        done.append(f"shortened {cut} old messages")
    # 4. Remove whole old messages (never system, protected or the newest), oldest first, leaving one note in
    #    their place. This keeps the task and says that something is gone.
    if over() > 0:
        protected_ids = {id(messages[i]) for i in keep if 0 <= i < len(messages)}
        removed = 0
        note_msg: dict | None = None
        i = 1
        while over() > 0 and i < len(messages) - 1:
            m = messages[i]
            if id(m) in protected_ids or m is note_msg or m.get("role") == "system":
                i += 1
                continue
            del messages[i]
            removed += 1
            text = f"(Automatic note from mentat, not the person.) {removed} earlier messages were removed to fit the context window."
            if note_msg is None:
                note_msg = {"role": "user", "content": text}
                messages.insert(i, note_msg)
                i += 1
            else:
                note_msg["content"] = text
        if note_msg is not None:
            if over() > 0:
                del messages[next(j for j, x in enumerate(messages) if x is note_msg)]
            done.append(f"removed {removed} old messages")
    # 5. Last resort for the tail: tool output that is also the last message.
    excess = over()
    if excess > 0:
        last = messages[-1]
        if last.get("role") == "tool":
            c = str(last.get("content") or "")
            last["content"] = shorten(c, max(200, len(c) - cal.cut_chars(c, excess) - len(CUT_NOTE) - 64))
            done.append("cut the newest tool output")
    excess = over()
    if excess > 0:
        raise ContextOverflow(
            f"the system prompt, the task and the newest message alone need ~{estimate(messages, tools, cal)} "
            f"tokens, more than the {limit} that fit in a {num_ctx}-token window. Start a new chat or shorten "
            "the request.")
    return done


SENT = "mentat_sent"  # key note_sent adds to a reply


def note_sent(reply: dict, sent_chars: int, actions: list[str]) -> None:
    """Leave on a reply how big its prompt was and how many old messages fit() shortened or removed (trace, #685)."""
    def count(pattern: str) -> int:
        return sum(int(m.group(1)) for a in actions if (m := re.fullmatch(pattern, a)))
    reply[SENT] = {"chars": sent_chars, "removed": count(r"removed (\d+) old messages"),
                   "shortened": count(r"(?:shortened|masked) (\d+) old (?:messages|tool outputs)")}


WORKER_MAX_PREDICT = 9600  # cap worker output tokens so one reply cannot eat the whole context window


def worker_options(base_opts: dict, extra_opts: dict, num_ctx: int, sent_est: int) -> dict:
    """Merge the options for a worker call, capping num_predict when not explicitly set."""
    opts = {**base_opts, **extra_opts}
    if "num_predict" not in opts:
        opts["num_predict"] = min(WORKER_MAX_PREDICT, max(512, num_ctx - sent_est - 256))
    return opts


def check_counts(sent_estimate: int, prompt_eval_count: int, eval_count: int, num_ctx: int,
                 done_reason: str = "") -> str:
    """After a reply: a loud one-line warning if the model may have lost prompt context, else ''.
    Hitting done_reason='length' with room left in the
    prompt is a recoverable output-length cut (handled by cut_continue), not silent prompt truncation."""
    if prompt_eval_count <= 0:
        return ""
    if prompt_eval_count >= num_ctx - 8:
        return (f"CONTEXT OVERFLOW: the model used {prompt_eval_count}+{eval_count} of {num_ctx} tokens; the prompt "
                "filled the window, so the reply may have lost context. This is a mentat bug, please report it.")
    if sent_estimate >= 2000 and prompt_eval_count < sent_estimate * 0.4 and prompt_eval_count >= num_ctx * 0.8:
        return (f"CONTEXT OVERFLOW: sent ~{sent_estimate} tokens but the model read {prompt_eval_count} "
                f"(window {num_ctx}); it may have dropped old messages. This is a mentat bug, please report it.")
    return ""


def prepare(messages: list[dict], num_ctx: int, tools: list | None = None,
            protect: set[int] | None = None, cal: Calibration | None = None,
            reserve: int = RESERVE_OUTPUT) -> tuple[list[str], int, int]:
    """Fit messages into budget(num_ctx) in place and return (actions, sent_chars, sent_estimate)."""
    done = fit(messages, num_ctx, tools, protect=protect, cal=cal, reserve=reserve)
    return done, prompt_chars(messages, tools), estimate(messages, tools, cal)


def verify_reply(sent_chars: int, sent_estimate: int, data: dict, num_ctx: int,
                 cal: Calibration | None = None,
                 on_warn: Callable[[str], None] | None = None) -> int:
    """Calibrate from the server's token counts and refuse (raise ContextOverflow) on overflow or truncation."""
    pec = int(data.get("prompt_eval_count") or 0)
    ec = int(data.get("eval_count") or 0)
    done_reason = str(data.get("done_reason") or "")
    if cal is not None and pec > 0:
        cal.observe(sent_chars, pec, num_ctx)
    warn = check_counts(sent_estimate, pec, ec, num_ctx, done_reason)
    if warn:
        if on_warn is not None:
            on_warn(warn)
        raise ContextOverflow(warn)
    return pec


def swa_trim_enabled() -> bool:
    """Default-ON opt-out for #397 prefix cache freeze + SWA block masking (MENTAT_SWA_TRIM=0 disables for A/B)."""
    return os.environ.get("MENTAT_SWA_TRIM", "").strip().lower() not in ("0", "off", "false", "no")


def _is_masked(content: str) -> bool:
    """True only when `content` is already a 1-2 line observation-mask stub (never triggers on read_file of ctxguard.py)."""
    lines = content.splitlines()
    return bool(lines) and len(lines) <= 2 and (
        lines[-1] == MASK_NOTE
        or (lines[-1].startswith(TRIM_NOTE[:-1]) and lines[-1].endswith(")"))
    )


def swa_high_tokens(num_ctx: int) -> int:
    """SWA trim trigger in tokens, always below budget(num_ctx) so every window masks before compact()."""
    if wide(num_ctx):
        return budget(num_ctx) - DROP_ROOM
    return min(int(num_ctx * SWA_HIGH_RATIO), max(1, budget(num_ctx) - 1))


def _mask_tool_msg(m: dict, fact_fn: Callable[[dict], str] | None = None,
                   on_mask: Callable[[dict], None] | None = None) -> int:
    """Mask one tool message in place; return characters saved (0 if already masked or too short)."""
    content = str(m.get("content") or "")
    if len(content) <= 200 or _is_masked(content):
        return 0
    first_line = content.splitlines()[0][:80]
    fact = " ".join((fact_fn(m) if fact_fn else "").split())[:160]
    replacement = (f"{first_line}\n(old output removed to save space; it showed: {fact})" if fact
                   else f"{first_line}\n{TRIM_NOTE}")
    if len(replacement) >= len(content):
        return 0
    before_chars = message_chars(m)
    m["content"] = replacement
    saved = max(0, before_chars - message_chars(m))
    if on_mask is not None:
        on_mask(m)
    return saved


def swa_block_mask(messages: list[dict], num_ctx: int, tools: list | None = None,
                   cal: Calibration | None = None, *,
                   target_ratio: float = SWA_TARGET_RATIO,
                   keep_tools: int = SWA_KEEP_RECENT_TOOLS,
                   fact_fn: Callable[[dict], str] | None = None,
                   on_mask: Callable[[dict], None] | None = None) -> int:
    """Batch-mask old thinking and tool outputs once estimated prompt tokens exceed swa_high_tokens(num_ctx),
    dropping to target_ratio * num_ctx while keeping the last `keep_tools` tool outputs verbatim.
    If still above high after pass 1 (e.g. <5 huge stale tool outputs or long recent thinking),
    drops remaining older thinking and masks older tools before the last 6 messages as a safety valve."""
    strip_dead_thinking(messages)
    est = estimate(messages, tools, cal)
    high = swa_high_tokens(num_ctx)
    if est <= high:
        return 0
    target = min(int(num_ctx * target_ratio), high)
    cpt = (cal or Calibration()).cpt
    tool_idxs = [i for i, m in enumerate(messages) if i > 0 and m.get("role") == "tool"]
    protected = set(tool_idxs[-keep_tools:]) if keep_tools > 0 else set()
    if protected:
        first_kept = min(protected)
        keep_asst_from = max((i for i in range(1, first_kept) if messages[i].get("role") == "assistant"),
                             default=first_kept)
    elif keep_tools > 0:
        keep_asst_from = max((i for i in range(1, len(messages)) if messages[i].get("role") == "assistant"),
                             default=len(messages))
    else:
        keep_asst_from = max(1, len(messages) - 1)
    masked = 0
    for i in range(1, keep_asst_from):
        if est <= target:
            break
        saved = _pop_thinking(messages[i])
        if saved:
            est -= max(1, int(saved / cpt))
            masked += 1
    est = estimate(messages, tools, cal)
    for i in tool_idxs:
        if est <= target:
            break
        if i in protected:
            continue
        saved = _mask_tool_msg(messages[i], fact_fn=fact_fn, on_mask=on_mask)
        if saved:
            est -= max(1, int(saved / cpt))
            masked += 1
    est = estimate(messages, tools, cal)
    if est > high:
        for i in range(1, max(1, len(messages) - 1)):
            if est <= target:
                break
            saved = _pop_thinking(messages[i])
            if saved:
                est -= max(1, int(saved / cpt))
                masked += 1
        est = estimate(messages, tools, cal)
    if est > high:
        cutoff = max(1, len(messages) - 6)
        for i in tool_idxs:
            if est <= target or i >= cutoff:
                break
            saved = _mask_tool_msg(messages[i], fact_fn=fact_fn, on_mask=on_mask)
            if saved:
                est -= max(1, int(saved / cpt))
                masked += 1
        est = estimate(messages, tools, cal)
        if est > high:
            for i in range(1, cutoff):
                if est <= target:
                    break
                saved = _trim_tool_call_args(messages[i])
                if saved:
                    est -= max(1, int(saved / cpt))
                    masked += 1
    return masked


def _trim_tool_call_args(m: dict, max_len: int = 300) -> int:
    """Truncate oversized string payloads ('content', 'old', 'new') in old assistant tool_calls in place."""
    if m.get("role") != "assistant":
        return 0
    calls = m.get("tool_calls")
    if not isinstance(calls, list) or not calls:
        return 0
    changed = False
    new_calls = []
    for c in calls:
        fn = c.get("function") if isinstance(c, dict) else None
        args = fn.get("arguments") if isinstance(fn, dict) else None
        if isinstance(args, dict):
            new_args = dict(args)
            call_changed = False
            for k in ("content", "old", "new"):
                val = new_args.get(k)
                if isinstance(val, str) and len(val) > max_len:
                    new_args[k] = f"[{len(val)} chars trimmed]"
                    call_changed = True
            if call_changed:
                new_fn = dict(fn, arguments=new_args)
                new_calls.append(dict(c, function=new_fn))
                changed = True
                continue
        new_calls.append(c)
    if not changed:
        return 0
    before = message_chars(m)
    m["tool_calls"] = new_calls
    return max(0, before - message_chars(m))


def legacy_trim(messages: list[dict], num_ctx: int, *,
                fact_fn: Callable[[dict], str] | None = None,
                on_mask: Callable[[dict], None] | None = None) -> int:
    """Pre-#397 raw-char chunked trim (used only when MENTAT_SWA_TRIM=0)."""
    strip_dead_thinking(messages)
    size = sum(message_chars(m) for m in messages)
    target = int(num_ctx * 0.55) * 3
    masked = 0
    for m in messages[1:-6]:
        if size <= target:
            break
        saved = _pop_thinking(m)
        if saved:
            size -= saved
            masked += 1
            if size <= target:
                break
        if m.get("role") == "tool":
            saved = _mask_tool_msg(m, fact_fn=fact_fn, on_mask=on_mask)
            if saved:
                size -= saved
                masked += 1
    return masked


def mask_old_tools(messages: list[dict], num_ctx: int, tools: list | None, cal: Calibration | None, swa: bool, *,
                   fact_fn: Callable[[dict], str] | None = None,
                   on_mask: Callable[[dict], None] | None = None) -> int:
    """Dispatch old tool masking to SWA block mask or legacy raw-char trim."""
    if swa:
        return swa_block_mask(messages, num_ctx, tools=tools, cal=cal, fact_fn=fact_fn, on_mask=on_mask)
    return legacy_trim(messages, num_ctx, fact_fn=fact_fn, on_mask=on_mask)


def is_over_high(messages: list[dict], num_ctx: int, tools: list | None = None,
                 cal: Calibration | None = None, swa: bool = True) -> bool:
    """True when messages exceed the trim trigger (clamped below budget() under SWA, raw-char under legacy)."""
    if swa:
        return estimate(messages, tools, cal) > swa_high_tokens(num_ctx)
    return sum(message_chars(m) for m in messages) > int(num_ctx * 0.75) * 3


def needs_compact(messages: list[dict], num_ctx: int, tools: list | None, cal: Calibration | None,
                  last_prompt_tokens: int, compact_ratio: float, swa: bool) -> bool:
    """Under SWA, compact only as an emergency fallback when post-trim estimate still hits budget();
    under legacy, compact once upcoming tokens reach compact_ratio * num_ctx."""
    if len(messages) <= 6:
        return False
    est = estimate(messages, tools, cal)
    if swa:
        return est >= budget(num_ctx)
    return max(last_prompt_tokens, est) >= int(num_ctx * compact_ratio)
