"""Hands-off never waits for good: a card nobody answers is skipped, and the run goes on.

The model hears that the step was skipped, not refused, and mustn't get it done another way. The person gets the
skipped steps as a list under the final answer. A question works the same: mentat goes on with its best guess.
"""
from __future__ import annotations

import re
import select
import sys
import time

from . import other_agents
from .approvals import hands_off_card_why

WAIT_S = 15    # a card waits this long, counted from the last sign that the person is at the panel (the person, Dec 25 2026)
MOST_AGAIN = 2  # asked this often for a step that was skipped already: the run ends

STEP = ("NOT RUN: skipped, not rejected. This needs the person's yes and nobody answered, so it is on the list they get "
        "at the end. Don't get it done another way and don't say it was done. Go on with what doesn't need it.")
AGENT = ("NOT RUN: Hands-off doesn't start another AI agent ({name}). It is on the list the person gets at the end. Don't "
         "start it or another one some other way, and don't say it was done. Do the work yourself if you can, and go on.")
QUESTION = ("Nobody is there to answer, so this question is on the list the person gets at the end. Don't ask again. "
            "Go on with your best guess, and start your next message with one line `Guess: ` that says what you chose.")
_REFUSED = re.compile(r"NOT RUN: the person declined [^\n]*?Nothing happened\.|The person rejected this change\.[^\n]*"
                      r"|the person did not allow [^\n]*|\(no answer: not a terminal\)")
_NOT_RUN = re.compile(r"(error: \[[\w-]+\] )?NOT RUN|STOPPED by the person before")
_NEEDS_THEM = re.compile(r"\b(?:once|when|until|after|as soon as|unless) you\b|\b(?:needs?|requires?|waits? for|waiting for|without) (?:your|a|the) (?:\w+ )?"
                         r"(?:yes|approval|permission|ok|okay|go-ahead|confirmation)\b|\b(?:was|were|been|got) skipped\b", re.I)
_GUESS = re.compile(r"^\W*Guess:\W*(.+)", re.M)
_PUSH = re.compile(r"force-push|git push|on the remote|pushes a ")


class Skips:
    def __init__(self) -> None:
        self.steps: list[dict] = []  # not reported yet: {"text", "why", "ask", "also"}
        self.started: list[str] = []  # commands that started another AI agent, not reported yet
        self.keys: dict = {}  # what was skipped since the person last said something
        self.no: set = set()  # what they said no to since they last wrote: it stays a no when they are gone
        self.seen = 0.0  # when the panel last saw them move the mouse or type while a card was open
        self.fresh: dict | None = None  # skipped during the tool call that runs now
        self.guess: dict | None = None  # a question whose guess the model still has to name
        self.warned = False
        self.unboxed = ""  # why commands run without the sandbox, not reported yet
        self.running = self.silent = False  # a tool runs; its question in the terminal got no answer


def of(ui) -> Skips:
    if not isinstance(getattr(ui, "skips", None), Skips):
        ui.skips = Skips()
    return ui.skips


def rest_of(ui, text: str) -> str:
    """The reply without the sentences that say that a skipped step waits for the person: they announce no step."""
    if not of(ui).steps:
        return text
    return " ".join(x for x in re.split(r"(?<=[.!?])\s+|\n+", text or "") if not _NEEDS_THEM.search(x))


def unboxed(ui) -> None:
    """A command that nobody approved runs without the sandbox: say so once a chat, and in the report."""
    s = of(ui)
    if s.warned:
        return
    s.warned = True
    from . import sietch
    s.unboxed = f"Commands ran without the sandbox. {sietch.missing()}"  # no full stop: it can end in a command
    ui.info(s.unboxed)


def limit(ui) -> float | None:
    """How many seconds a card waits for the person. None: until they answer."""
    if not getattr(ui, "hands_off", None):
        return None
    return WAIT_S


def here(ui, wrote: bool = True) -> None:
    """The person wrote, or answered a card: a skipped step may ask again."""
    s = of(ui)
    s.keys.clear()
    if wrote:
        s.no.clear()


def heard(ui, msg: dict) -> bool:
    """A message from the panel, before the agent acts on it. True: it only said that the person is there."""
    kind = msg.get("type")
    if kind in ("task", "steer", "approval", "answer"):
        here(ui, wrote=kind in ("task", "steer"))
    if kind == "here":
        of(ui).seen = time.monotonic()
    return kind == "here"


def over(ui, start: float, seconds: float | None, kind: str) -> bool:
    """A wait that began at `start` is over. Somebody who reads the card or types an answer gets the time again, and
    one who left Hands-off meanwhile all the time they want."""
    if kind != "diagnostics" and limit(ui) is None:
        return False
    since = start if kind == "diagnostics" else max(start, of(ui).seen)
    return seconds is not None and time.monotonic() - since > seconds


def _step(card: dict) -> tuple[tuple, dict]:
    """A card as (what makes it the same step, its line in the list)."""
    kind, why = card.get("type"), str((card.get("remember") or {}).get("why") or "")
    text = " ".join(str(card.get("command") or card.get("question") or card.get("path") or "").split())
    if kind == "ask":
        return (kind, text.lower()), {"text": text, "why": "", "ask": True, "also": [], "again": 0}
    if kind == "approve_edit":
        text, why = f"edit {card.get('path')}", "It is outside your folders"
    elif kind == "ssh_prompt":
        text = f"{'trust the new host' if card.get('kind') == 'hostkey' else 'type the password for'} {card.get('host')}"
    elif card.get("host"):
        text = f"on {card['host']}: {text}"
    # A push in other words may be the same push: the list names both on one line.
    return (kind, "push" if _PUSH.search(why) else text), {"text": text, "why": why, "ask": False, "also": [], "again": 0}


def known(ui, card: dict) -> bool:
    """This step was skipped already and nobody came back since: no second card."""
    s, (key, step) = of(ui), _step(card)
    if limit(ui) is None or key not in s.keys:
        return False
    s.fresh = first = s.keys[key]
    first["again"] += 1
    if step["text"] not in (first["text"], *first["also"]):
        first["also"].append(step["text"])
    return True


def missed(ui, card: dict) -> None:
    """Nobody answered this card."""
    s, (key, step) = of(ui), _step(card)
    s.fresh = step
    s.keys[key] = step
    s.steps.append(step)
    ui.info(f"Nobody answered, so mentat goes on without: {step['text'][:200]}")


def ask(ui, card: dict, what: str, expected_type: str) -> dict:
    """Show the panel a card and wait. {}: the run stopped, or in Hands-off nobody answered in time."""
    if known(ui, card):
        return {}
    req_id = ui._next_id()
    ui.emit({**card, "id": req_id})
    msg = ui._wait(req_id, expected_type, what, limit=limit(ui))
    stopped = ui._reader_done or (ui._agent is not None and ui._agent.cancel.is_set())
    s, key = of(ui), _step(card)[0]
    if msg:
        here(ui, wrote=False)
        if msg.get("approved") is False:
            s.no.add(key)
    elif limit(ui) is not None and not stopped:
        ui.emit({"type": "skipped", "id": req_id})
        if key in s.no:
            return {"approved": False}
        missed(ui, card)
    return msg


def call(ui, tool, name: str, args: dict, said: str = "") -> str:
    """Run a tool. The model hears about a card in it that nobody answered. `said`: what the model wrote with the call."""
    s = of(ui)
    _guessed(s, said)
    if name == "run_command" and (told := _other_agent(ui, str(args.get("command") or ""))):
        return told
    s.fresh, s.running, s.silent = None, True, False
    try:
        result = tool(name, args)
    finally:
        s.running = False
    if limit(ui) is not None and s.silent:  # the terminal has no cards: what it asked follows from the tool
        card = _terminal_card(ui, name, args)
        if not known(ui, card):
            missed(ui, card)
    if s.fresh is None:
        if name == "run_command" and limit(ui) is not None and not _NOT_RUN.match(result) and other_agents.started(command := str(args.get("command") or "")):
            s.started.append(" ".join(command.split()))
        return result
    if s.fresh["ask"]:
        s.guess = s.fresh
        return QUESTION
    told, n = _REFUSED.subn(lambda _: STEP, result, count=1)
    return told if n else f"{STEP}\n{result}"


def _other_agent(ui, command: str) -> str:
    """What the model hears when Hands-off rejects this command, without a card, because it starts another AI agent."""
    if limit(ui) is None:
        return ""
    name, what = other_agents.held(ui, command)
    if what != "reject":
        return ""
    s, text = of(ui), " ".join(command.split())
    if (step := s.keys.get(("agent", name))) is None:
        step = {"text": text, "why": "", "ask": False, "agent": name, "also": [], "again": 0}
        s.keys["agent", name] = step
        s.steps.append(step)
        ui.info(f"Hands-off doesn't start {name}, so mentat goes on without: {text[:200]}")
    else:
        step["again"] += 1
        if text not in (step["text"], *step["also"]):
            step["also"].append(text)
    return AGENT.format(name=name)


def _terminal_card(ui, name: str, args: dict) -> dict:
    kind = {"ask_user": "ask", "run_command": "approve_command", "read_file": "approve_access"}.get(name)
    if kind is None and args.get("path"):
        kind = "approve_edit"
    if name != "run_command":
        return {**args, "type": kind or name, "command": "" if args.get("question") or args.get("path") else f"{name} {args.get('command') or ''}"}
    return {"type": kind, "command": args.get("command"), "remember": {"why": hands_off_card_why(ui, str(args.get("command") or ""))}}


def _guessed(s: Skips, said: str) -> None:
    if s.guess is not None and (m := _GUESS.search(said or "")):
        s.guess["why"], s.guess = f"I went with: {m[1].strip()[:200]}", None


def stuck(ui, loops) -> str:
    """"stop" when the model keeps asking for a step that was skipped."""
    if not (often := [x for x in of(ui).keys.values() if x["again"] >= MOST_AGAIN]):
        return ""
    for x in often:
        x["again"] = 0
    loops.what = "a step that needs your yes" if any(not x.get("agent") for x in often) else "another AI agent, which Hands-off doesn't start"
    return "stop"


def report(ui, answer: str) -> str:
    """The answer, and under it what was skipped. Each step is reported once."""
    s = of(ui)
    _guessed(s, answer)
    steps, s.steps, s.guess = s.steps, [], None
    out = [answer]
    lines = {x["text"]: f"- `{x['text'][:300]}`" + (f": {x['why']}" if x["why"] else "")
             + (f" (also tried: {', '.join(f'`{a[:300]}`' for a in x['also'])})" if x["also"] else "") for x in steps if not x["ask"]}
    agents = {x["text"] for x in steps if x.get("agent")}
    if todo := [line for text, line in lines.items() if text not in agents]:
        out.append("**Skipped, these need your yes**\n\n" + "\n".join(todo) + "\n\nTell me which ones to do.")
    if agents:
        out.append("**Not run, you haven't allowed these AI agents in Hands-off**\n\n" + "\n".join(lines[x] for x in lines if x in agents)
                   + "\n\nYou can change this in Settings under Security, or with `mentat config otherAgents NAME=ask` in the terminal.")
    if s.unboxed:
        out.append(s.unboxed)
        s.unboxed = ""
    if s.started:
        out.append("**Other AI agents I started**\n\n" + "\n".join(f"- `{x[:300]}`" for x in dict.fromkeys(s.started)))
        s.started = []
    if asked := [f"- {x['text'][:300]} {x['why'] or 'Nobody answered.'}" for x in steps if x["ask"]]:
        out.append("**Questions I had**\n\n" + "\n".join(asked))
    return "\n\n".join(x for x in out if x)


def starts(agent) -> None:
    """A run of an agent that the person writes to: they are here."""
    if not getattr(agent.ws, "in_worker", False):
        here(agent.ui)


def ends(agent, answer: str) -> str:
    """The end of a run of an agent that talks to the person itself: the list goes in the chat too. A worker's list
    waits for the conductor's report."""
    if getattr(agent.ws, "in_worker", False):
        return answer
    told = report(agent.ui, answer)
    if told != answer:
        if agent.messages[-1].get("role") == "assistant":
            agent.messages[-1]["content"] = told
            agent.save_session()
        if not hasattr(agent.ui, "emit") or not answer.startswith("Stopped"):  # the panel gets that one only at the end
            agent.ui.say("\n\n" + told.removeprefix(answer).strip())
    return told


# ---------- the terminal ----------

def typed(ui) -> bool:
    """False when Hands-off is on and nobody typed a line in time. The question is on the screen already."""
    s, wait = of(ui), limit(ui)
    if wait is None or not s.running:
        return True
    try:
        answered = bool(select.select([sys.stdin], [], [], wait)[0])
    except (OSError, ValueError, TypeError):  # Windows can't wait on a console: the question stays
        return True
    if answered:
        here(ui)
    else:
        s.silent = True
        print(file=sys.stderr)
    return answered


def answer(ui, line) -> str:
    """The answer to a question. Typing one can take longer than the wait, so in Hands-off Enter says that they are there."""
    if limit(ui) is None:
        return line("> ")
    if (text := line("Press Enter to answer. > ")) or of(ui).silent:
        return text
    print("> ", end="", flush=True, file=ui._side())
    return input()


def password(ui, prompt: str, ask) -> str | None:
    """ask(prompt), the hidden prompt, or None when nobody presses Enter in time to say that they are there."""
    if limit(ui) is not None:
        print("Press Enter to type it. ", end="", flush=True, file=sys.stderr)
        if not typed(ui):
            return None
        sys.stdin.readline()
    return ask(prompt) or None
