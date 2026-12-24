"""What the terminal shows of an answer: one line for the thinking (issue 856). `Answer` takes a run's events (think,
say, and anything else as `end`) and returns what to print. It prints nothing and knows no clock, so whatever shows
the chat can use it.
"""

from __future__ import annotations

import re

from .banner import DIM, _c


class Answer:
    """The model's thinking is kept, not shown: `thought for 12s` stays above the text that follows, and `thoughts`
    has the rest. A thought that ends in a tool call leaves nothing."""

    def __init__(self) -> None:
        self._thoughts: list[str] = []
        self._thinking = False   # a thought that nothing was printed for yet
        self.begun = False      # the text has begun

    def think(self, text: str) -> bool:
        """Keep it. True when a new thought starts."""
        self._thoughts.append(text)
        starts = bool(text.strip()) and not self._thinking and not self.begun
        self._thinking = self._thinking or starts
        return starts

    def say(self, text: str, seconds: float, columns: int) -> str:
        """`seconds`: how long the thought before this text took."""
        row = ""
        if not self.begun:
            text = text.lstrip("\n")
            if not text.strip():
                return ""
            if self._thinking:
                took, hint = f"thought for {max(1, int(seconds))}s", " · /thoughts shows it"
                row = _c(DIM, took + (hint if len(took + hint) < columns else ""), True) + "\n\n"
        self.begun, self._thinking = True, False
        return row + text

    def end(self) -> None:
        """Something else comes, or the run is over."""
        self.begun = self._thinking = False

    def thoughts(self) -> str:
        return re.sub(r"\n{3,}", "\n\n", "".join(self._thoughts)).strip()
