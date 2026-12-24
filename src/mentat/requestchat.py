"""What the chat shows about one request while the conductor's worker has it: the mark on the person's message
and the worker's report. The conductor calls these from its own threads."""
from __future__ import annotations


class RequestInChat:
    def __init__(self, agent, orchestrator, entry: dict) -> None:
        self.agent, self.orchestrator = agent, orchestrator
        self.entry = entry  # the person's message, as saved

    def react(self, emoji: str) -> None:
        self.entry["reaction"] = emoji  # kept in the session JSON, shown under the bubble
        mid = {"mid": self.entry["mid"]} if "mid" in self.entry else {}
        self.agent.ui.emit({"type": "reaction", "emoji": emoji, **mid})
        self.agent.save_session()

    def done(self, summary: str, was_cancelled: bool, actions: list[dict]) -> None:
        # re/re_ask: what this report answers, so a reload still shows its "replying to" header
        # when the person wrote again before it landed (ui/src/panel/chat.ts, the "head" item).
        report = {"role": "assistant", "content": summary, "re_ask": self.entry["content"][:200]}
        title = getattr(self.orchestrator, "job_title", "")
        if isinstance(title, str) and title:
            report["re"] = title
        self.agent.messages.append(report)
        # By id only: without one the panel would mark the last message, maybe a newer one.
        # A run that didn't finish loses its "working on it".
        if mid := self.entry.get("mid"):
            self.entry["reaction"] = "✅" if self.orchestrator.finished else ""
            self.agent.ui.emit({"type": "reaction", "emoji": self.entry["reaction"], "mid": mid})
        self.agent.save_session()
        self.agent.clear_inflight()
        self.agent.ui.emit({"type": "cancelled" if was_cancelled else "done", "text": summary, "actions": actions})
