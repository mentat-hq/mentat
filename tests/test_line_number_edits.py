"""An edit never writes read_file's line numbers into the file, and text that starts with a number stays (#738)."""

from pathlib import Path

import pytest

from mentat import agent


def _ws(tmp_path: Path, text: str) -> tuple[agent.Workspace, Path]:
    (tmp_path / "f.txt").write_text(text)
    return agent.Workspace(tmp_path.resolve(), agent.TerminalUI(allow=[], auto_edit=True, color=False)), tmp_path / "f.txt"


def test_a_number_on_one_of_two_lines_is_taken_off(tmp_path: Path):
    ws, f = _ws(tmp_path, "hi\nname = old\nend\n")
    assert "    1 hi" in ws.read_file("f.txt")  # the form that gets copied
    assert ws.replace_in_file("f.txt", "hi\nname = old", "    1 hi\nname = new").endswith("Never copy them into files.")
    assert f.read_text() == "hi\nname = new\nend\n"


@pytest.mark.parametrize("new", ["name = new", "    2 name = new"])
def test_every_edit_tool(tmp_path: Path, new):
    want = "hi\nname = new\nend\n"
    ws, f = _ws(tmp_path, "hi\nname = old\nend\n")
    ws.replace_in_file("f.txt", "name = old", new)
    assert f.read_text() == want
    ws, f = _ws(tmp_path, "hi\n  name = old  \nend\n")  # found by its trimmed text
    ws.replace_in_file("f.txt", "hi\nname = old", f"hi\n{new}")
    assert "2 name" not in f.read_text() and "name = new" in f.read_text()
    ws, f = _ws(tmp_path, "hi\nname = old\nend\n")
    ws.replace_lines("f.txt", 1, 3, "hi", f"hi\n{new}\nend")
    assert f.read_text() == want
    ws, f = _ws(tmp_path, "hi\nname = old\nend\n")
    ws.write_file("f.txt", f"hi\n{new}\nend\n")
    assert f.read_text() == want


def test_lines_added_above_do_not_hide_the_number(tmp_path: Path):
    ws, f = _ws(tmp_path, "hi\nname = old\nend\n")
    ws.replace_in_file("f.txt", "name = old", "one\ntwo\nthree\n    2 name = new")
    assert f.read_text() == "hi\none\ntwo\nthree\nname = new\nend\n"


@pytest.mark.parametrize("text, old, new", [
    ("a\nb\nc\n", "b", "2 apples"),                       # a number, but not in read_file's form
    ("a\nb\nc\n", "b", "   2 apples"),
    ("a\nb\nc\n", "b", "    7 apples"),                   # its form, but no such line
    ("a\nb\nc\n", "b", "    2 apples"),                   # its form, but nothing like that line
    ("a\nb\n\n", "b", "total = (\n    3\n)"),             # a number of its own, on its own line
    ("x\ny = [\n    0,\n]\n", "    0,", "    1,\n    2"),
    ("a = 1\nb = 2\n", "b = 2", "b = (\n    1 * SECOND,\n    2 * SECOND)"),
])
def test_text_that_starts_with_a_number_stays(tmp_path: Path, text, old, new):
    ws, f = _ws(tmp_path, text)
    out = ws.replace_in_file("f.txt", old, new)
    assert f.read_text() == text.replace(old, new) and "line numbers" not in out


def test_a_file_with_such_numbers_of_its_own_keeps_them(tmp_path: Path):
    ws, f = _ws(tmp_path, "    1 apples\n    2 pears\n")
    ws.replace_in_file("f.txt", "    2 pears", "    2 plums")
    assert f.read_text() == "    1 apples\n    2 plums\n"
    ws.write_file("f.txt", "    1 apples\n    2 figs\n")
    assert f.read_text() == "    1 apples\n    2 figs\n"
