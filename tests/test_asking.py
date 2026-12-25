"""The still terminal chat's questions (asking.py): what they offer, what they reply, how they fit the row."""

import pytest
from prompt_toolkit.utils import get_cwidth

from mentat import asking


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
