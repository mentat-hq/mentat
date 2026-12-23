"""Is a short text-only reply during a run just the answer to a message typed mid-run (#121, #649)?"""
from __future__ import annotations

import re

STEER_ENDS = re.compile(r"\b(?:stop|never ?mind|cancel|abort|that'?s (?:all|enough)|forget it|don'?t (?:do|bother)|"
                        r"no need|leave it|skip it|halt)\b", re.I)
STEER_WINDOW = 3  # model replies after a steer in which a short text-only reply still counts as answering it


def answers_steer(reply: dict, steered: dict, undo_len: int, last_steer: str) -> bool:
    """True when `reply` answers the steer instead of finishing the task, so the run goes on.

    A steer is often answered only after a tool call or two (pr248 s44 ended on "I am analyzing..."), so the window
    is STEER_WINDOW replies, not one. Once an edit has landed since the steer, a short reply is a real finish
    ("Done: renamed X."). A stop-style steer ("never mind") may end the run. `steered` holds the model replies
    counted since the steer and len(ws.undo) at the steer."""
    text = str(reply.get("content") or "").strip()
    short = bool(text) and len(text) <= 400 and text.count("\n") <= 3
    return (short and steered["replies"] <= STEER_WINDOW and undo_len == steered["undo"]
            and not STEER_ENDS.search(last_steer or ""))
