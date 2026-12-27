"""A question of the session in the still terminal chat: what is printed, the row to pick from, and the reply.

State and drawing only. termchat.py feeds it keys and sends the reply. Nothing is picked at first, so neither Enter nor a
letter answers a question that nobody has read yet.
"""

from __future__ import annotations

from typing import NamedTuple

from prompt_toolkit.utils import get_cwidth as wide

from . import linediff
from .banner import DIM, _c
from .menu import cut

CARDS = ("approve_edit", "approve_command", "approve_access", "ssh_prompt", "ask")
YELLOW, PURPLE = "33", "35"
OVER = "over"


class Option(NamedTuple):
    label: str
    about: str
    reply: dict


def plain(text) -> str:
    """One line without control characters: a colour code in a command could hide what it does."""
    return "".join(c if c.isprintable() else " " for c in str(text or "")).strip()


def coloured(code: str, text) -> str:
    return "\n".join(_c(code, "".join(c for c in line if c.isprintable() or c == "\t"), True) for line in str(text or "").split("\n"))


def _edited(bits: list[linediff.Bit]) -> str:
    """The old piece red and struck, the new one beside it green and underlined. An old piece also stands on red when it has
    no new one beside it, since some terminals draw no strike, and a sign or a space only does, since a strike would hide it."""
    def look(i: int) -> str:
        kind, text = bits[i]
        if kind in ("old", "cut"):
            if text.startswith("-") or not any(c.isalnum() for c in text):
                return "7;31"
            return "9;31" if i + 1 < len(bits) and bits[i + 1][0] == "now" else "7;9;31"
        return "4;32" if kind == "now" else "0"
    return coloured(DIM, "~") + "".join(coloured(look(i), text) for i, (_, text) in enumerate(bits))


def _seen(text: str) -> bool:
    """Whether it takes a place on the screen: a letter without width would leave a row that marks nothing."""
    return wide("".join(c for c in text.replace("\t", " ") if c.isprintable())) > 0


def diff_lines(diff: str, color: bool = True) -> str:
    """A small edit is one line (linediff.py), an old line and its new self stand together. Without colours every line stays
    whole: old and new pieces in a row would read as one word."""
    out: list[str] = []
    gone: list[str] = []
    come: list[str] = []
    spent = [0]
    inside = False

    def put() -> None:
        i = j = 0
        for p in [*linediff.pairs([ln[1:] for ln in gone], [ln[1:] for ln in come], spent), linediff.Pair(len(gone), len(come), None, 0)]:
            out.extend([*(coloured("31", ln) for ln in gone[i:p.gone]), *(coloured("32", ln) for ln in come[j:p.come])])
            if p.bits and color and all(kind == "same" or _seen(text) for kind, text in p.bits):
                out.append(_edited(p.bits))
            else:
                out.extend([*(coloured("31", ln) for ln in gone[p.gone:p.gone + 1]), *(coloured("32", ln) for ln in come[p.come:p.come + 1])])
            i, j = p.gone + 1, p.come + 1
        gone.clear()
        come.clear()

    for line in diff.splitlines():
        inside = not line.startswith("diff --git") and (inside or line.startswith("@@") or (line[:1] in ("-", "+") and line[:3] not in ("---", "+++")))
        if inside and line.startswith("-"):
            if come:
                put()
            gone.append(line)
        elif inside and line.startswith("+"):
            come.append(line)
        else:
            put()
            out.append(coloured("0", line))
    put()
    return "\n".join(out)


class Ask:
    """One open question. Without `options` the answer is typed into the input row."""

    def __init__(self, ev: dict, color: bool = True):
        kind, host, path = ev["type"], plain(ev.get("host")), plain(ev.get("path"))
        self.id, self.kind = ev.get("id"), kind
        self.secret = kind == "ssh_prompt" and ev.get("kind") != "hostkey"
        self.cur: int | None = None
        self.options = [] if self.secret or kind == "ask" else [
            Option("No", "The answer is no, mentat goes on without it", {"approved": False}), Option("Yes", "Only this time", {"approved": True})]
        if kind == "approve_edit":
            self.question, self.text = f"Apply this change to {path}?", diff_lines(str(ev.get("diff") or ""), color)
        elif kind == "approve_command":
            remember = ev.get("remember") or {}
            self.question = f"Allow on {host}?" if host else "Allow this command?"
            self.text = coloured(YELLOW, f"{host}$ {ev.get('command')}")
            if remember.get("why"):
                self.text += "\n" + coloured(DIM, remember["why"])
            if rule := remember.get("project"):
                exact, words, where = rule.get("kind") == "exact", plain(rule.get("rule")), f"on {host}" if host else "in this project"
                self.options.append(Option("Always this" if exact else f"Always {words}",
                                           f"{'This exact command' if exact else f'{words} ...'} runs without asking {where}",
                                           {"approved": True, "remember": "project"}))
            if site := plain(remember.get("site")):
                self.text += "\n" + site
                self.options.append(Option("Trust site", f"Always send to {site} in this project", {"approved": True, "remember": "site"}))
        elif kind == "approve_access":
            self.question = plain(ev.get("question"))
            self.text = coloured(YELLOW, self.question)
            always = "mentat reads .env files here without asking" if ev.get("kind") == "env" else "mentat reads that folder without asking"
            self.options = [Option("No", "mentat goes on without it", {"choice": "no"}), *(
                Option(c.capitalize(), always if c == "always" else "Only this time", {"choice": c}) for c in ev.get("choices") or [])]
        elif self.secret:
            self.question = f"{'sudo password' if ev.get('kind') == 'sudo' else 'password'} for {plain(ev.get('user'))}@{host}:"
            self.text = coloured(YELLOW, f"{host}$ {ev['command']}\n{self.question}" if ev.get("command") else self.question)
        elif kind == "ssh_prompt":
            self.question = f"Trust {host}?"
            self.text = coloured(YELLOW, "\n  ".join([f"{host} ({plain(ev.get('address'))}) is not known yet. Its keys:",
                                                      *map(plain, ev.get("fingerprints") or [])]))
        else:
            self.question = plain(str(ev.get("question") or "").strip().split("\n")[-1])
            self.text = coloured(PURPLE, f"? {ev.get('question')}")

    @classmethod
    def over(cls) -> Ask:
        """In place of a question that ended while somebody was at it: what they still type goes nowhere until Enter."""
        ask = cls({"type": "ask", "question": "Nobody answered in time, mentat went on"})
        ask.id, ask.options, ask.cur, ask.text = OVER, [Option("OK", "Back to your message", {})], 0, ""
        return ask

    def cut_rule(self, width: int) -> str:
        """The rule of "Always", when the row has no room for all of it."""
        shown = "".join(t for _, t in self.row(width))
        return next((f"Always: {it.about}" for it in self.options if it.reply.get("remember") and it.label not in shown), "")

    def typed(self, text: str) -> dict | None:
        """The reply for what was typed. None: Enter on an empty row, which answers nothing but a password (no)."""
        if self.secret:
            return {"approved": True, "secret": text} if text else {"approved": False}
        return {"text": text.strip()} if text.strip() else None

    def key(self, name: str) -> dict | None:
        """An arrow moves the pick, the first one to No. Enter gives the reply, once something is picked."""
        if name == "enter":
            return None if self.cur is None else self.options[self.cur].reply
        step = 1 if name == "right" else -1
        self.cur = 0 if self.cur is None else max(0, min(len(self.options) - 1, self.cur + step))
        return None

    def row(self, width: int) -> list[tuple[str, str]]:
        """The options, in the row where the text goes. Too long a rule is cut, the last column stays free."""
        out, left = [("", " ")], width - 2
        for i, it in enumerate(self.options):
            label = f" {cut(it.label, left - 2 - 6 * (len(self.options) - 1 - i))} "
            out += [("reverse bold" if i == self.cur else "", label), ("", " ")]
            left -= wide(label) + 1
        return out

    def status(self, width: int) -> tuple[str, str]:
        """(what the pick does, the keys), the first cut to what fits. ("", keys): nothing is picked yet."""
        if not self.options:
            return "", "enter sends, empty refuses" if self.secret else "enter answers"
        if self.cur is None:
            return "", "arrows pick"
        keys = "arrows move · enter pick"
        about = self.options[self.cur].about
        if wide(about) + len(keys) + 4 > width:
            keys = ""
        return cut(about, width - len(keys) - 4), keys
