"""Lets mentat go on from a saved chat (early-push-solves.py). First in PYTHONPATH, Python runs it at each start; only `mentat --json` hears it.

GOES_ON names a JSON file: {"messages": the saved request's, "thought": characters its worker had thought by then, "early": push now?}.
The conductor's first call is skipped and its first worker gets the saved chat instead of a new one. All after that is mentat's own."""
import json
import os
import re
import sys


def own(messages: list[dict]) -> list[dict]:
    """The engine's form of the messages (llamacpp._messages) -> mentat's own."""
    out = []
    for m in messages:
        new = {"role": m["role"], "content": m["content"]}
        if m.get("reasoning_content"):
            new["thinking"] = m["reasoning_content"]
        if m.get("tool_calls"):
            new["tool_calls"] = [{"function": {**c["function"], "arguments": json.loads(c["function"]["arguments"])}} for c in m["tool_calls"]]
        if m["role"] == "tool":
            new["tool_name"] = m["name"]
        out.append(new)
    return out


class Chat(list):
    """The first message put in is the brief; what had followed it comes along."""

    def __init__(self, system: dict, rest: list[dict]) -> None:
        super().__init__([system])
        self.rest = rest

    def append(self, m: dict) -> None:
        super().append(m)
        self.extend(self.rest)
        self.rest = []


def look_again(ws, messages: list[dict]) -> None:
    """The worker's reads, so that this copy knows what it has seen."""
    for c in (c["function"] for m in messages for c in m.get("tool_calls", ())):
        if c["name"] in ("read_file", "outline", "search"):
            try:
                getattr(ws, c["name"])(**c["arguments"])
            except Exception:  # noqa: BLE001, S110 - a call that failed then fails now
                pass


def patch(saved: dict) -> None:
    from mentat import agent, ctxguard, editpush, orchestrator
    system, brief, *rest = own(saved["messages"])
    ask, run, push = orchestrator.Orchestrator._ask_front, agent.Agent._run, editpush.EditPush
    asked, begun = [], []

    def ask_front(self, *a, **k):
        if asked:
            return ask(self, *a, **k)
        asked.append(1)
        return "", [{"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}]

    class First(push):
        def __init__(self, on: bool, ws=None) -> None:
            super().__init__(on, ws)
            if on and begun == [1]:
                begun.append(2)
                self.thought = max(saved["thought"], editpush.THOUGHT + 1) if saved["early"] else saved["thought"]
                self.tail = "".join(m.get("thinking", "") for m in rest)[-editpush.TAIL:]

    def go_on(self, task, images=None):
        if begun or not getattr(self.ws, "in_worker", False):
            return run(self, task, images)
        begun.append(1)
        home = re.search(r"working in the project folder (\S+/self-[a-z-]+)", system["content"])[1]  # the copy lies elsewhere now
        here = json.loads(json.dumps([system, brief, *rest]).replace(json.dumps(home)[1:-1], json.dumps(str(self.ws.root))[1:-1]))
        system.update(here[0]), brief.update(here[1])
        rest[:] = here[2:]
        look_again(self.ws, rest)
        self.messages, self.ctx_cal = Chat(system, rest), ctxguard.Calibration(3.3)  # what the saved runs had learned
        return run(self, brief["content"], images)

    orchestrator.Orchestrator._ask_front, agent.Agent._run, editpush.EditPush = ask_front, go_on, First


if os.environ.get("GOES_ON") and "--json" in sys.orig_argv and sys.orig_argv[1:3] == ["-m", "mentat"]:
    with open(os.environ["GOES_ON"], encoding="utf-8") as f:
        patch(json.load(f))
