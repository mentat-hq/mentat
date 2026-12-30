"""The card for a `gh` command, typed in the page's terminal, that changes something on GitHub. Any program there can ask for one (typedgit.py),
so mentat takes the command apart, knows every option of it or refuses, and puts gh's words together again from those same pieces:
what the card shows is what goes out. The person's yes is for exactly that, and gh then runs as for reading (typedgh.py)."""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

from . import pushing, secretscan
from .typedgh import No

# Each option with its letter. One that isn't here has no place on the card, so the command is refused
_TAKES = {"pr create": "title=t body=b base=B head=H label=l assignee=a reviewer=r", "issue create": "title=t body=b label=l assignee=a",
          "pr comment": "body=b", "issue comment": "body=b", "pr merge": "", "pr ready": "", "pr close": "comment=c", "issue close": "comment=c reason=r",
          "pr reopen": "comment=c", "issue reopen": "comment=c",
          "pr edit": "title=t body=b base=B add-label= remove-label= add-assignee= remove-assignee= add-reviewer= remove-reviewer=",
          "issue edit": "title=t body=b add-label= remove-label= add-assignee= remove-assignee="}
_ALONE = {"pr create": "draft=d", "pr merge": "squash=s merge=m rebase=r auto= delete-branch=d", "pr close": "delete-branch=d"}
_LISTS = re.compile(r"((add|remove)-)?(label|assignee|reviewer)")
_KINDS = {"squash": "Squash and merge", "merge": "Merge", "rebase": "Rebase and merge"}
_OPEN = ("QUEUED", "IN_PROGRESS", "PENDING", "WAITING", "REQUESTED", "EXPECTED")
WIDE, ROWS = 66, 90  # signs in a line of the card, and 5 pages of it
# Signs that take no room, or show none, beside those that unicodedata names
_BLANK = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2800\u3164\ufe00-\ufe0d\uffa0\U000e0000-\U000e0fff]")


@dataclass(frozen=True)
class Card:
    words: list[str]  # for gh
    shows: dict       # for the page (ui/src/app/GhBox.tsx)


def command(words: list[str]) -> str:
    """gh's two words, such as `pr merge`. "" for one that changes nothing, or that mentat has no card for."""
    found, i = [], 0
    while i < len(words) and len(found) < 2:
        if words[i][:1] != "-":
            found.append(words[i])
        elif words[i].partition("=")[0] not in ("-R", "--repo"):
            return ""  # its value could look like one of the two
        i += 2 if words[i] in ("-R", "--repo") else 1
    name = " ".join(found)
    return name if name in _TAKES else ""


def _taken(words: list[str], name: str) -> tuple[dict[str, list[str]], list[str]]:
    """The options with their values and the other words, as gh reads them."""
    takes, alone = (dict(x.split("=") for x in f"{all_.get(name, '')} {more}".split()) for all_, more in ((_TAKES, "repo=R"), (_ALONE, "")))
    letters = {letter: x for x, letter in (*takes.items(), *alone.items()) if letter}
    options, others, left = {}, [], list(words)

    def value() -> str:
        if not left:
            raise No("a word is missing at the end")
        return left.pop(0)

    while left:
        w = left.pop(0)
        if not w.startswith("-") or w == "-":
            others.append(w)
            continue
        x, is_, given = w[2:].partition("=")
        if w.startswith("--") and x in takes:
            options.setdefault(x, []).append(given if is_ else value())
        elif w.startswith("--") and x in alone and not is_:
            options[x] = [""]
        elif w.startswith("--"):
            raise No(f"mentat doesn't know this option of gh {name}. For it {pushing.OWN}")
        rest = "" if w.startswith("--") else w[1:]
        while rest:
            x, rest = letters.get(rest[0], ""), rest[1:]
            if x in takes:
                options.setdefault(x, []).append(rest.removeprefix("=") if rest else value())
                break
            if not x:
                raise No(f"mentat doesn't know this option of gh {name}. For it {pushing.OWN}")
            options[x] = [""]
    return options, others[2:]


def shown(text: str) -> str:
    """With a mark for each sign that can't be seen or that turns the direction of a text."""
    return "".join(f"<U+{ord(c):04X}>" if c not in "\n\t" and (unicodedata.category(c) in ("Cc", "Cf", "Cn", "Co", "Cs", "Zl", "Zp") or _BLANK.match(c)) else c
                   for c in text.replace("\r\n", "\n"))


def _rows(text: str) -> int:
    return sum(max(1, -(-sum(8 if c == "\t" else 2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in line) // WIDE)) for line in text.split("\n"))


def look(words: list[str], place: str, branch: str, read: Callable[..., dict]) -> Card:
    """`read`: what gh says as JSON to a command that only reads. `No`: why there is no card."""
    name = command(words)
    thing, does = name.split()
    options, others = _taken(words, name)
    if any((x if x.count("/") > 1 else "github.com/" + x).lower() != place.lower() for x in options.pop("repo", [])):
        raise No(f"here gh works only for {place}. For others use your own terminal")
    lists = {x: [one for v in options.pop(x) for one in v.split(",")] for x in [*options] if _LISTS.fullmatch(x)}
    one = {x: v[-1] for x, v in options.items()}  # the last one counts, as for gh
    if len(others) > (does != "create"):
        raise No("one at a time")
    if any(not x.strip() or len(x) > 100 or re.search(r'["\r\n]', x) for v in lists.values() for x in v) or sum(map(len, lists.values())) > 20:
        raise No(f"mentat can't show these labels or names. For this {pushing.OWN}")
    title, text = one.get("title"), one.get("body", one.get("comment"))
    if title is not None and (not title.strip() or len(title) > 256 or re.search(r"[\r\n]", title)):
        raise No("a title is one line of at most 256 signs")
    if does == "comment" and not (text or "").strip() or does == "create" and (title is None or text is None):
        raise No("write the text with it: --body" if does == "comment" else "write the text with it: --title and --body" + (", or --fill" if thing == "pr" else ""))
    if not all(re.fullmatch(r"[^\s~^?*\[\\\x00-\x1f\x7f]{0,250}", x) for x in (branch, one.get("head", ""), one.get("base", ""))):  # they stand in mentat's own sentence
        raise No("a branch has no such name")
    if any(secretscan.scan_line(line, marks=False) or secretscan.PRIVATE_KEY.search(line) for v in (*one.values(), *(x for v in lists.values() for x in v)) for line in v.splitlines()):
        raise No("its text holds what looks like a key or password, so mentat doesn't send it")
    if _rows(shown(text or "")) > ROWS:
        raise No(f"its text is too long to look through on a card (over {ROWS} lines). For this {pushing.OWN}")
    out = {"title": title, "body": text or None, "chips": [{"sign": sign, "kind": kind, "text": shown(x)} for full, v in lists.items() for sign, _, kind in [full.rpartition("-")] for x in v]}
    more: list[str | list[str]] = []  # the sentence after the place. In a list: a branch
    if does == "create":
        if thing == "pr":
            one["head"] = one.get("head") or branch
            one["base"] = one.get("base") or (read("repo", "view", "--json", "defaultBranchRef").get("defaultBranchRef") or {}).get("name", "")
            if not one["head"] or not one["base"]:
                raise No("name the branches with it: --head and --base")
            more = [", from ", [one["head"]], " into ", [one["base"]]]
        what = "a draft pull request" if "draft" in one else "a pull request" if thing == "pr" else "an issue"
        return _card([thing, does], one, lists, place, [f"Open {what} in {place}", *more], out)

    if not others and thing == "issue":
        raise No("name the issue by its number")
    asks = "number,title,state,url" + (",headRefName,headRefOid,baseRefName,isCrossRepository" if thing == "pr" else "") + (",commits,statusCheckRollup" if does == "merge" else "")
    now = read(thing, "view", *(x[1:] if re.fullmatch(r"#\d+", x) else x for x in others), "--json", asks)
    number, state = int(now["number"]), now["state"].lower()
    what = f"{'pull request' if thing == 'pr' else 'issue'} {number}"
    if thing == "issue" and re.search(r"/pull/\d+$", now["url"]):
        raise No(f"{number} is a pull request, so type gh pr {does} {number}")
    if does in ("merge", "close", "ready", "reopen") and (state == "open") == (does == "reopen"):
        raise No(f"{what} is {state} already")
    out["of"], red = shown(now["title"]), does == "merge" or "delete-branch" in one
    say: list[str | list[str]] = [f"{what} in {place}"]
    if does == "comment":
        say = ["Comment on ", *say]
    elif does == "merge":
        if len(how := [x for x in _KINDS if x in one]) != 1:
            raise No("say how to merge: --squash, --merge or --rebase")
        say = [f"{_KINDS[how[0]]} {what} into ", [now["baseRefName"]], f" in {place}"]
        if "auto" in one:
            say.append(" once GitHub allows it, with all that is pushed until then")
        one["match-head-commit"] = now["headRefOid"]
        out |= _facts(now)
    elif does == "edit":
        if not one and not lists:
            raise No("say what to change, such as --title or --add-label")
        say = ["Change ", *say]
        if "base" in one:
            say += [", so that it goes into ", [one["base"]], " and not ", [now["baseRefName"]]]
        if text is not None:
            say.append(", and replace its text" if text else ", and take its text away")
        if title is not None:
            out["old"] = shown(now["title"])
    else:
        say = [{"close": "Close ", "reopen": "Reopen ", "ready": "Mark "}[does], *say]
        if "reason" in one:
            one["reason"] = one["reason"].lower()
            if one["reason"] not in ("completed", "not planned"):
                raise No("the reason is completed or not planned")
            say.append(f" as {one['reason']}")
        if does == "ready":
            say.append(" as ready for review")
    if "delete-branch" in one:
        if now["isCrossRepository"]:  # gh would leave it
            raise No("its branch is in another repository, so leave --delete-branch out")
        say += [", and delete its branch ", [now["headRefName"]]]
    return _card([thing, does, str(number)], one, lists, place, say, out, red)


def _card(words: list[str], one: dict[str, str], lists: dict[str, list[str]], place: str, say: list[str | list[str]], out: dict, red: bool = False) -> Card:
    alone = [x.partition("=")[0] for x in _ALONE.get(" ".join(words[:2]), "").split()]
    words += [f"--{x}" if x in alone else f"--{x}={v}" for x, v in one.items()] + [f"--{x}={v}" for x, them in lists.items() for v in them]
    return Card([*words, "-R", place], {"say": [[shown(x[0])] if isinstance(x, list) else x for x in (*say, "?")], "red": red} | {k: shown(v) if k in ("title", "body") and v else v for k, v in out.items()})


def _facts(now: dict) -> dict:
    """The newest run of each check, as GitHub counts them, and which commits go in."""
    end = lambda c: (c.get("conclusion") or c.get("status") or c.get("state") or "").upper()

    def began(c: dict) -> tuple[bool, str, bool]:
        """A run that waits has no start, which gh writes as the year 1: it is the newest, not the oldest."""
        start = "" if (c.get("startedAt") or "").startswith("0001-") else c.get("startedAt") or ""
        return end(c) in _OPEN and not start, start, end(c) in _OPEN

    last = {(c.get("workflowName"), c.get("name") or c.get("context")): c for c in sorted(now["statusCheckRollup"] or [], key=began)}
    ends = [end(c) for c in last.values()]
    good, open_ = sum(x in ("SUCCESS", "NEUTRAL", "SKIPPED") for x in ends), sum(x in _OPEN for x in ends)
    n = len(now["commits"])
    return {"commits": f"{n}{' or more' if n >= 100 else ''} commit{'s' * (n != 1)}, up to {now['headRefOid'][:7]}",
            "checks": f"{good} of {len(ends)} checks passed" + (f", {open_} not done" if open_ else "") if ends else "",
            "state": "good" if good == len(ends) else "open" if good + open_ == len(ends) else "bad"}
