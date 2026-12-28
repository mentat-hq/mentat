"""`PR #12` and `issue #7` in an answer lead to the project's own repository, and nowhere else: a page that mentat read
can name any address, so only the project's git remote decides. With no remote on GitHub, or several, they stay text.

media/markdown.js draws the links on the page, by the same rule; the terminal shows the whole address under the answer.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import sites

MOST = 3  # addresses under an answer
_REPO = re.compile(r"github\.com/[\w-]+/(?!\.+$)[\w.-]+", re.ASCII)
_NAMED = re.compile(r"(?<![\w/#-])(PR|pull request|issue) #([1-9]\d{0,6})(?![\w-])(?! (?:in|of|from|at|on) (?!(?:this|the|our|your|main|github)\b))",
                    re.ASCII | re.IGNORECASE)
_CODE = re.compile(r"```.*?(?:```|\Z)", re.DOTALL)
_KEPT = re.compile(r"`[^`]+`|!?\[[^\]\n]{0,300}\]\([^)\n]{0,2000}\)|https?://\S*[^\s.,;:!?)*_]")  # code and links: the page draws those by themselves
_MARK = re.compile(r"^\s*(?:[-*+]|\d{1,3}[.)]) +")  # of a list
# "numpy PR #12" is numpy's. So right before the words stands nothing, a mark, or a word that can't name a project.
_PLAIN = re.compile(r"(?:^|[^\w\s\x00/@-]|(?<![\w./@-])(?:a|after|also|an|and|as|because|before|by|closed|closes|created|draft|during|fix|fixed|fixes|for|from|in|into|is|"
                    r"merge|merged|my|new|of|on|open|opened|or|our|per|refs|resolved|resolves|see|since|than|that|the|this|to|until|via|was|with|your))\s*$", re.IGNORECASE)


def home(access) -> dict | None:
    """The project's one repository. sure: its trusted sites have it (sites.py takes the remotes over once), so a command that
    wrote another remote since then is seen."""
    if access is None:
        return None
    try:
        found = sites.remotes(Path(access.root))
        if len(found) == 1 and _REPO.fullmatch(found[0]):
            return {"site": found[0], "sure": found[0] in sites.trusted(access)}
    except (OSError, ValueError):  # a list that can't be read
        pass
    return None


def lines(text: str, repo: dict | None) -> str:
    """For the terminal: a line for each pull request and issue that the answer names, with its whole address."""
    if not repo:
        return ""
    out = {}
    for row in _KEPT.sub("\0", _CODE.sub("\n", text)).split("\n"):
        row = _MARK.sub("", row).replace("*", "")
        for m in _NAMED.finditer(row):
            if _PLAIN.search(row[max(0, m.start() - 200):m.start()]):
                issue, n = m[1].lower() == "issue", m[2]
                out.setdefault((issue, n), f"{'issue' if issue else 'PR'} #{n}: " + "https://" + f"{repo['site']}/{'issues' if issue else 'pull'}/{n}")
    return "\n".join(list(out.values())[:MOST])
