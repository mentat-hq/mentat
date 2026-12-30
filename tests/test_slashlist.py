"""The rows of the list of commands (slashlist.py). How it lies over the chat: test_termchat.py."""

import re

import pytest
from prompt_toolkit.utils import get_cwidth

from mentat import commands
from mentat.slashlist import SlashList


def _open(*typed, during=False):
    got = SlashList()
    for text in ("/", *typed):
        got.follow(text, during)
    return got


@pytest.mark.parametrize("width", [24, 40, 60, 80, 200])
@pytest.mark.parametrize("height", [4, 9])
@pytest.mark.parametrize("color", [True, False])
def test_every_row_fits(width, height, color):
    got = _open()
    for _ in commands.COMMANDS:
        rows = got.rows(width, height, color, True)
        plain = [re.sub(r"\033\[[0-9;]*m", "", r) for r in rows]
        assert len(rows) == height and max(map(get_cwidth, plain)) <= width and (color or plain == rows)
        assert any(got.hits[got.cur][0] in r for r in plain)
        got.move(1)
    assert got.cur == len(commands.COMMANDS) - 1    # it stops at the end


def test_what_is_typed_picks_the_rows():
    names = lambda got: [c[0] for c in got.hits]  # noqa: E731
    assert names(_open("/m", "/mo", "/mod", "/mode")) == ["/mode", "/model"] and names(_open("/M")) == ["/model", "/mode"]
    assert names(_open("/m", "/model", "/model ")) == names(_open("/x")) == [] and names(_open("/q")) == ["/quote", "/exit"]
    assert names(_open("/m", "/")) == [c[0] for c in commands.COMMANDS]
    got = _open()
    got.close()
    got.follow("/s", False)
    assert not got.hits     # Escape holds until the next /
    got.follow("", False), got.follow("/", False)
    assert got.hits
