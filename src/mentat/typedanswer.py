"""A card answered by typing in the chat: "yes", "no", or the answer to a question.

Plain code decides, never the model, so neither a guess nor a file can approve anything. The client says which card the
words are for (`re`): it alone knows what was on the screen when the person began to type. Words that answer nothing go on
to the conductor, and the card keeps waiting.
"""
from __future__ import annotations

import re

YES = {"y", "yes", "yes please", "yep", "yeah", "ok", "okay", "sure", "allow", "allow it", "approve", "approved", "accept",
       "go", "go ahead", "do it", "run it"}
NO = {"n", "no", "no thanks", "nope", "don't", "do not", "deny", "decline", "reject", "refuse"}
# The conductor says that a card was answered. It can't know: whoever answered it, no model was asked. "It isn't approved
# yet" and "it goes on once you allow it" are true, and stay.
CLAIM = re.compile(r"\b(?:allowed|approved|accepted|granted|confirmed|declined|rejected|denied|go-ahead|running (?:it|that) now|"
                   r"(?:goes|carries|carrying) on|(?:goes|going) ahead|continues|proceeds|(?:is|now) (?:continuing|proceeding))\b", re.I)
HEDGE = re.compile(r"n['’]t\b|\b(?:not|never|no|yet|until|once|before|after|if|when|unless|needs?|waits?|waiting|can|could|should|"
                   r"must|be)\b", re.I)


def means(text: str) -> bool | None:
    """Yes, no, or None for anything else: more words, another language, a typo."""
    said = " ".join(text.replace("’", "'").lower().split()).rstrip(" .!,")
    return True if said in YES else False if said in NO else None


def _card_only(card: dict) -> bool:
    """A password, a new host's key and credentials take more than a word."""
    return card.get("type") == "ssh_prompt" or card.get("kind") == "credentials"


def _reply(card: dict, text: str) -> tuple[dict, str] | None:
    """What the words say to this card, as the card itself would send it, and how the card ends. None: nothing."""
    kind, yes = card.get("type"), means(text)
    if kind == "ask":
        return {"type": "answer", "text": text}, "replied"
    if yes is None or yes and _card_only(card):
        return None
    reply = {"type": "approval", "approved": yes}
    if kind == "approve_access":
        reply["choice"] = "once" if yes else "no"
    return reply, "accepted" if yes else "rejected"


def heard(msg: dict, ui, orchestrator) -> bool:
    """A message as it arrives. True: it answered the card it was typed for, and nothing else is left to do with it."""
    if "re" not in msg:
        return False
    ui.types_answers = True
    text = str(msg.get("text") or "").strip()
    if not text or msg.get("images") or text.startswith(">"):
        return False
    with ui.run_log.lock:  # one card, one answer: no second message gets in between
        cards = ui.run_log.cards()
        if type(msg["re"]) is not int or len(cards) != 1 or cards[0].get("id") != msg["re"] or (got := _reply(cards[0], text)) is None:
            return False
        reply, state = got
        ui.run_log.answered(msg["re"])
    ui.emit({"type": "card_answered", "id": msg["re"], "state": state, "text": reply.get("text", "")})
    if msg.get("type") == "steer":
        ui.steered([msg.get("id")])
    if orchestrator is not None:
        orchestrator.answered_worker(text)
    ui.file_reply({**reply, "id": msg["re"]})
    msg["_answered"] = msg["_stopped"] = True  # like a typed Stop it is kept in the chat, and starts nothing
    return True


def ways_on(ui) -> tuple[str, str]:
    """What the person can do about an open question where they are: answer it, stop the run."""
    return getattr(ui, "ways_on", ("answer the card in the chat", "press Stop"))


def still_waiting(ui, waiting: dict) -> str:
    what = " ".join(str(waiting.get("what") or "answer a question").split())[:200]
    answer, stop = ways_on(ui)
    how = f"{answer[0].upper()}{answer[1:]}, or {stop}."
    if getattr(ui, "types_answers", False) and len(cards := ui.run_log.cards()) == 1 and not _card_only(cards[0]):
        how = f"Type {'your answer' if waiting.get('kind') == 'answer' else 'yes or no'}, or use the card."
    return f"The worker waits for you to {what}{'' if what.endswith('?') else '.'} {how}"


def told(ui, waiting: dict, content: str) -> str:
    """The conductor's words while a card is open: none that say it was answered, and what it waits for under them."""
    parts = re.split(r"((?<=[.!?])\s+|\n+)", content)
    true = "".join(p for p in parts if not CLAIM.search(p) or HEDGE.search(p)).strip()
    return "\n\n".join(x for x in (true, still_waiting(ui, waiting)) if x)
