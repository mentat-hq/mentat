"""The still terminal chat's questions (asking.py): what they offer, what they reply, how they fit the row."""

import json
import re
from pathlib import Path

import pytest
from prompt_toolkit.utils import get_cwidth

from mentat import asking, linediff


@pytest.mark.parametrize("event, labels, last", [
    ({"type": "approve_edit", "path": "a.py", "diff": "-a\n+b"}, ["No", "Yes"], {"approved": True}),
    ({"type": "approve_command", "command": "rm x", "remember": {"why": "Asks every time"}}, ["No", "Yes"], {"approved": True}),
    ({"type": "approve_command", "command": "a | b", "remember": {"project": {"kind": "exact", "rule": "a | b"}}},
     ["No", "Yes", "Always this"], {"approved": True, "remember": "project"}),
    ({"type": "approve_access", "kind": "credentials", "choices": ["once"], "question": "Read x?"}, ["No", "Once"], {"choice": "once"}),
    ({"type": "ssh_prompt", "kind": "hostkey", "host": "box"}, ["No", "Yes"], {"approved": True})])
def test_nothing_is_picked_until_an_arrow_lands_on_no(event, labels, last):
    ask = asking.Ask(event)
    assert [o.label for o in ask.options] == labels
    assert ask.key("enter") is None
    ask.key("right")
    assert ask.key("enter") == ask.options[0].reply and ask.options[0].reply in ({"approved": False}, {"choice": "no"})
    for _ in range(5):
        ask.key("right")
    assert ask.key("enter") == last


def test_what_is_typed_becomes_the_reply():
    ask = asking.Ask({"type": "ask", "question": "Which one?"})
    assert not ask.options and ask.typed(" \n") is None and ask.typed("this ") == {"text": "this"}
    ask = asking.Ask({"type": "ssh_prompt", "kind": "sudo", "host": "box", "user": "me", "command": "id"})
    assert ask.secret and ask.typed("") == {"approved": False} and ask.typed(" pw ") == {"approved": True, "secret": " pw "}


def test_a_command_cannot_hide_a_part_of_itself():
    ask = asking.Ask({"type": "approve_command", "id": 1, "command": "ls \033[8m; rm x\033[0m\u202e\r"})
    assert "ls [8m; rm x[0m" in ask.text and "\u202e" not in ask.text and "\r" not in ask.text


def test_a_long_rule_never_makes_the_row_longer():
    ask = asking.Ask({"type": "approve_command", "command": "x", "remember": {"project": {"kind": "prefix", "rule": "日本" * 40}}})
    for width in (24, 40, 100):
        for _ in range(3):
            ask.key("right")
            about, keys = ask.status(width)
            assert "日本 ..." in ask.cut_rule(width)
            assert get_cwidth("".join(t for _, t in ask.row(width))) < width and get_cwidth(about) + len(keys) + 2 < width


CASES = json.loads((Path(__file__).parent / "fixtures/line_diff.json").read_text())  # the page is held to them too


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["why"])
def test_which_edits_are_one_line(case):
    got = [p.bits for p in linediff.pairs([case["old"]], case["now"].split("\n"), [0]) if p.come == 0]
    assert (got[0] if got else None) == (case["bits"] and [tuple(b) for b in case["bits"]])


def test_a_small_edit_is_one_line_of_the_diff():
    text = asking.diff_lines("--- a/x\n+++ b/x\n@@ -1,5 +1,5 @@\n keep\n-if a > 1:\n-run(limit = 100)\n-gone for good\n+if a >= 1:\n+run(max_rows = 250)\n+step = 1\n--- x\n")
    assert re.sub(r"\x1b\[[\d;]*m", "", text).split("\n") == [
        "--- a/x", "+++ b/x", "@@ -1,5 +1,5 @@", " keep", "~if a >>= 1:", "~run(limitmax_rows = 100250)", "-gone for good", "+step = 1", "--- x"]
    assert "\x1b[7;31m>\x1b[0m\x1b[4;32m>=" in text and "\x1b[9;31mlimit\x1b[0m\x1b[4;32mmax_rows" in text


def test_without_colours_old_and_new_never_run_together():
    diff = "-allow = not blocked\n-step = -1\n+allow = blocked\n+step = 1"
    assert asking.diff_lines(diff, color=False) == asking.Ask({"type": "approve_edit", "path": "a", "diff": diff}, color=False).text
    assert re.sub(r"\x1b\[[\d;]*m", "", asking.diff_lines(diff, color=False)).split("\n") == ["-allow = not blocked", "+allow = blocked", "-step = -1", "+step = 1"]
    assert "\x1b[7;9;31mnot \x1b[0m" in asking.diff_lines(diff), "a piece that is only gone doesn't rest on the strike"


def test_a_change_that_nobody_sees_stays_two_lines():
    for old, new in (("a = b", "a =\u200b b"), ("a = b", "a = b\u202e"), ("a = b", "a = b\u00a0"), ("a\x1b = b", "a = b"), ("(x)", "\ufe00\ufe01(x)"), ("()", "(\u1160)")):
        assert "~" not in asking.diff_lines(f"-{old}\n+{new}")


def test_a_letter_keeps_its_mark():
    assert linediff.pairs(["x = कि, 1, 2"], ["x = की, 1, 2"], [0])[0].bits == [("same", "x = "), ("old", "कि"), ("now", "की"), ("same", ", 1, 2")]


def test_a_diff_cannot_hide_a_part_of_itself():
    text = asking.diff_lines("-run(1, safe)\n+run(2, safe)\033[8m\u202e")
    assert "\033[8m" not in text and "\u202e" not in text and "[8m" in text


def test_a_whole_rewritten_file_is_compared_quickly():
    spent = [0]
    linediff.pairs([f"{i} " + "a b " * 90 for i in range(100)], [f"{i} " + "b a c " * 60 for i in range(100)], spent)
    assert spent[0] < linediff.WORK * 1.1
