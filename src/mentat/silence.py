"""#429: a warm model call that sends nothing for llm.silent_limit() seconds while the GPU is idle is stuck.
Abort it and ask once more; a second silence ends the step instead of holding the run for minutes."""
from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from .llm import Silent

GPU_IDLE = 10  # percent: below this, the GPU is not generating (same line as the panel's "drafting" test)


def stuck(first: float | None, last: float, gpu: int | None, limit: float, early: bool) -> bool:
    """No chunk for `limit` s while the GPU reads idle. Before the first chunk only when `early` (llm.armed). An
    unknown GPU or a busy one (prefill, a tool call being drafted) never counts."""
    if first is None and not early:
        return False
    return time.monotonic() - last >= limit and gpu is not None and gpu < GPU_IDLE


def gpu_idle(util: Callable[[], int | None]) -> Callable[[], bool]:
    """An idle test for llm.chat_streamed from a GPU reader (agent._gpu_util)."""
    def idle() -> bool:
        gpu = util()
        return gpu is not None and gpu < GPU_IDLE
    return idle


def once_more(call: Callable[[], Any], note: Callable[[str], Any] = lambda _: None) -> Any:
    """Run `call`; after one Silent, say so with `note` and run it again. A second Silent is a RuntimeError,
    which the run does not treat as Ollama going away (no outage wait, no more retries)."""
    try:
        return call()
    except Silent as e:
        note(str(e))
    try:
        return call()
    except Silent as e:
        raise RuntimeError(f"{e}, twice in a row (#429)") from None
