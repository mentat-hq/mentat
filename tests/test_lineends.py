"""An edit keeps the file's own line endings: a one-line edit used to turn a whole Windows file into LF."""

import contextlib
import errno
import io
import json
import os
import random
import re
import resource
import subprocess
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from mentat import agent, lineends, links, rewind, workspace, worktree

CRLF = b"x = 1\r\ny = 5\r\nz = 6\r\n"


class _UI(agent.TerminalUI):
    def __init__(self):
        super().__init__(allow=[], auto_edit=True, color=False)

    def approve_edit(self, path, diff, old=None, new=None):
        assert old is None or "\r" not in diff + old + new   # the card shows text, not endings
        return True


def _ws(root: Path, **kw) -> agent.Workspace:
    return agent.Workspace(root.resolve(), _UI(), **kw)


@pytest.mark.parametrize("call, want", [
    (("replace_in_file", "x = 1", "x = 99"), b"x = 99\r\ny = 5\r\nz = 6\r\n"),
    (("replace_in_file", "x = 1\ny = 5", "x = 2\nw = 3\ny = 5"), b"x = 2\r\nw = 3\r\ny = 5\r\nz = 6\r\n"),
    (("replace_in_file", "  y = 5  ", "y = 7"), b"x = 1\r\ny = 7\r\nz = 6\r\n"),   # found by its trimmed line
    (("replace_in_file", "y = 5", "y = 7\r\nw = 3"), b"x = 1\r\ny = 7\r\nw = 3\r\nz = 6\r\n"),   # never \r\r\n
    (("replace_lines", 2, 2, "y = 5", "y = 7"), b"x = 1\r\ny = 7\r\nz = 6\r\n"),
    (("append_file", "w = 3\n"), CRLF + b"w = 3\r\n"),
    (("write_file", "a = 1\nb = 2\n"), b"a = 1\r\nb = 2\r\n"),
    (("write_file", ""), b""),
])
def test_every_edit_tool_keeps_windows_endings_and_undo_is_exact(tmp_path: Path, call, want):
    f = tmp_path / "a.txt"
    f.write_bytes(CRLF)
    ws = _ws(tmp_path)
    assert getattr(ws, call[0])("a.txt", *call[1:]).startswith("updated")
    assert f.read_bytes() == want
    ws.undo_last()
    assert f.read_bytes() == CRLF


def test_files_without_windows_endings_are_written_as_before(tmp_path: Path):
    ws = _ws(tmp_path)
    ws.write_file("new.txt", "a\nb\n")
    assert (tmp_path / "new.txt").read_bytes() == b"a\nb\n"
    ws.write_file("new.bat", "a\r\nb\r\n")   # asked for, so kept
    assert (tmp_path / "new.bat").read_bytes() == b"a\r\nb\r\n"
    ws.replace_in_file("new.txt", "b", "c\r\nd")   # a stray one from the model
    assert (tmp_path / "new.txt").read_bytes() == b"a\nc\nd\n"


def test_two_edits_undone_one_by_one_in_a_file_with_mixed_endings(tmp_path: Path):
    was = b"a\r\nb\nc\r\nd\ne"
    f = tmp_path / "a.txt"
    f.write_bytes(was)
    ws = _ws(tmp_path)
    ws.replace_in_file("a.txt", "c", "C\nC2")
    assert f.read_bytes() == b"a\r\nb\nC\r\nC2\r\nd\ne"
    ws.replace_in_file("a.txt", "b\nC\nC2\nd", "x")
    assert f.read_bytes() == b"a\r\nx\ne"
    ws.undo_last()
    assert f.read_bytes() == b"a\r\nb\nC\r\nC2\r\nd\ne"
    ws.undo_last()
    assert f.read_bytes() == was


def test_an_edit_that_breaks_the_file_is_put_back_exactly(tmp_path: Path):
    f = tmp_path / "a.py"
    f.write_bytes(CRLF)
    assert _ws(tmp_path).replace_in_file("a.py", "y = 5", "y = (").startswith("REVERTED")
    assert f.read_bytes() == CRLF


@pytest.mark.parametrize("home, committed", [(CRLF, CRLF), (CRLF, CRLF.replace(b"\r", b""))])
def test_in_a_worktree_the_endings_git_checked_out_count(tmp_path: Path, home, committed):
    """Windows git with autocrlf leaves CRLF in the person's folder while the commit, and so the worktree, has LF."""
    def git(*a, cwd=tmp_path):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd, check=True,
                              capture_output=True, text=True).stdout
    git("init", "-q", "-b", "main")
    f = tmp_path / "a.txt"
    f.write_bytes(committed)
    git("add", ".")
    git("commit", "-qm", "x")
    if home != committed:
        git("config", "core.autocrlf", "true")
        f.unlink()
        git("checkout", "a.txt")
        git("config", "core.autocrlf", "false")
        git("update-index", "--assume-unchanged", "a.txt")
    assert f.read_bytes() == home
    ws = _ws(tmp_path, use_worktree=True)
    assert ws.replace_in_file("a.txt", "x = 1", "x = 99").startswith("updated")
    assert ws.root != tmp_path.resolve() and f.read_bytes() == home
    assert (ws.root / "a.txt").read_bytes() == committed.replace(b"x = 1", b"x = 99")
    assert git("diff", "--numstat", cwd=ws.root).split() == ["1", "1", "a.txt"]


def test_only_the_changed_lines_can_get_another_ending():
    assert lineends.keep("a\r\nb\nc\r\n", "a\nc\n") == "a\r\nc\r\n"   # a deleted line takes its own ending along
    rnd = random.Random(7)
    for _ in range(3000):
        pieces = [f"line {n}" + rnd.choice(["\r\n", "\n", "\r"]) for n in range(rnd.randint(0, 6))]
        end = rnd.choice(["", "z"])
        raw = "".join(pieces) + end
        assert lineends.keep(raw, lineends.plain(raw)) == raw
        i = rnd.randint(0, len(pieces))
        j = rnd.randint(i, len(pieces))
        top, tail = "".join(pieces[:i]), "".join(pieces[j:]) + end
        new = lineends.plain(top) + "".join(f"new {k}\n" for k in range(rnd.randint(0, 3))) + lineends.plain(tail)
        got = lineends.keep(raw, new)
        assert lineends.plain(got) == new and got.startswith(top) and got.endswith(tail)


def test_two_edits_at_once_leave_the_lines_between_them_alone():
    assert lineends.keep("a\r\nb\nc\r\nd\ne\r\n", "a\nnew\nb\nc\nd\nE\n") == "a\r\nnew\r\nb\nc\r\nd\nE\r\n"
    assert lineends.plain(lineends.keep("\rb\n\n\r", "\n\n\n")) == "\n\n\n"   # no \r and \n that become one
    rnd = random.Random(8)
    for _ in range(2000):
        pieces = [f"line {n}" + rnd.choice(["\r\n", "\n", "\r"]) for n in range(rnd.randint(4, 12))]
        i, j = sorted(rnd.sample(range(len(pieces)), 2))
        new = [p for n, p in enumerate(pieces) for p in (["new\n"] * rnd.randint(0, 3) if n in (i, j) else [p])]
        got = lineends.keep("".join(pieces), lineends.plain("".join(new)))
        assert lineends.plain(got) == lineends.plain("".join(new))
        there = re.findall(r"[^\r\n]*(?:\r\n|\r|\n)", got)
        assert all(p in there for n, p in enumerate(pieces) if n not in (i, j)), (pieces, new, got)


FORMS = {   # how a file is saved -> its bytes for this text
    "cp1252": lambda t: t.encode("cp1252"), "utf-8 with a mark": lambda t: t.encode("utf-8-sig"),
    "utf-32": lambda t: b"\xff\xfe\0\0" + t.encode("utf-32-le"), "utf-16": lambda t: b"\xff\xfe" + t.encode("utf-16-le"), "utf-16 big": lambda t: b"\xfe\xff" + t.encode("utf-16-be"),
}
TEXT = "name = 'café – 5 €'\r\ny = 5\r\n"


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize("call, want", [
    (("replace_in_file", "café", "thé"), TEXT.replace("café", "thé")),
    (("replace_lines", 1, 1, "name = 'café – 5 €'", "name = 'é'"), "name = 'é'\r\ny = 5\r\n"),
    (("append_file", "z = 'ü'\n"), TEXT + "z = 'ü'\r\n"),
    (("write_file", "z = 'ü'\n"), "z = 'ü'\r\n"),
])
def test_every_edit_tool_keeps_the_encoding_and_undo_is_exact(tmp_path: Path, form, call, want):
    f, saved = tmp_path / "a.txt", FORMS[form]
    f.write_bytes(saved(TEXT))
    ws = _ws(tmp_path)
    assert ws.read_file("a.txt").splitlines()[0] == "    1 name = 'café – 5 €'"
    assert getattr(ws, call[0])("a.txt", *call[1:]).startswith("updated")
    assert f.read_bytes() == saved(want)
    ws.undo_last()
    assert f.read_bytes() == saved(TEXT)


@pytest.mark.parametrize("call", [("replace_in_file", "y = 5", "y = '日'"), ("replace_lines", 2, 2, "y = 5", "y = '日'"),
                                  ("append_file", "\n日\n"), ("write_file", "a\n日\n")])
def test_text_the_encoding_cannot_hold_writes_nothing(tmp_path: Path, call, monkeypatch):
    f, was = tmp_path / "a.txt", FORMS["cp1252"](TEXT)
    f.write_bytes(was)
    ws = _ws(tmp_path)
    monkeypatch.setattr(ws.ui, "approve_edit", lambda *a, **k: pytest.fail("asked for an edit that can't be made"))
    said = getattr(ws, call[0])("a.txt", *call[1:])
    assert "nothing written" in said and "cp1252, which has no '日' (line " in said
    assert f.read_bytes() == was and not ws.undo


def test_a_utf8_file_with_a_broken_byte_reads_as_utf8_and_is_not_edited(tmp_path: Path):
    f, was = tmp_path / "a.txt", "Résumé ✓\nlast = 1\n".encode() + b"\xe9\n"
    f.write_bytes(was)
    a = agent.Agent(tmp_path, "m", ui=_UI())
    assert "1 Résumé ✓" in a.ws.read_file("a.txt")
    assert "broken bytes" in a.call("replace_in_file", {"path": "a.txt", "old": "last = 1", "new": "last = 'é'"}) and f.read_bytes() == was


def test_a_file_that_is_no_text_is_still_not_edited(tmp_path: Path):
    f, was = tmp_path / "a.png", b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR"
    f.write_bytes(was)
    a = agent.Agent(tmp_path, "m", ui=_UI())
    assert "not a text file" in a.call("append_file", {"path": "a.png", "content": "x"}) and f.read_bytes() == was
    assert "PNG" in a.ws.read_file("a.png")


def test_an_edit_that_breaks_a_json_file_with_a_mark_is_put_back(tmp_path: Path):
    f, was = tmp_path / "a.json", FORMS["utf-8 with a mark"]('{"a": 1}\n')
    f.write_bytes(was)
    assert _ws(tmp_path).replace_in_file("a.json", "1", "[").startswith("REVERTED")
    assert f.read_bytes() == was


def test_search_and_git_diffs_take_a_file_that_is_not_utf8(tmp_path: Path):
    from mentat import churn, prtext

    def git(*a):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-q")
    f = tmp_path / "a.txt"
    f.write_bytes(FORMS["cp1252"](TEXT))
    git("add", ".")
    git("commit", "-qm", "x")
    ws = _ws(tmp_path)
    ws.ui.allow = ["cat"]
    ws.replace_in_file("a.txt", "café", "thé")
    assert "name = 'th" in ws.search("name") and "y = 5" in ws.run_command("cat a.txt")
    assert not churn.whitespace_only_diff(tmp_path) and "+name" in prtext._git(tmp_path, "diff")


def test_a_file_the_person_saved_is_read_before_it_is_written_over(tmp_path: Path):
    f = tmp_path / "a.txt"
    f.write_text("one\n")
    a = agent.Agent(tmp_path, "m", ui=_UI())
    a.ws.read_file("a.txt")
    f.write_text("mine\n")
    ui = agent.JsonUI(out=io.StringIO(), inp=io.StringIO(json.dumps({"type": "person_saved", "path": str(f)}) + "\n"))
    ui.start_reader(a)
    assert ui.next_message(timeout=10) is None   # taken at once, not after the run
    assert "Read it with read_file first" in a.ws.write_file("a.txt", "two\n") and f.read_text() == "mine\n"
    a.ws.read_file("a.txt")
    assert a.ws.write_file("a.txt", "two\n").startswith("updated")


def test_a_saved_file_of_a_linked_project_is_read_again_too(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (a := tmp_path / "etl").mkdir()
    (b := tmp_path / "front").mkdir()
    (a / "a.txt").write_text("one\n")
    ws = agent.Workspace(links.folder([a, b]), _UI())
    ws.read_file("etl/a.txt")
    (a / "a.txt").write_text("mine\n")
    ws.person_saved(str((a / "a.txt").resolve()))
    assert "Read it with read_file first" in ws.write_file("etl/a.txt", "two\n")


@pytest.mark.parametrize("kind", ["repo", "subfolder", "links"])
def test_a_file_saved_before_the_worktree_is_made_is_read_again_in_it(tmp_path: Path, monkeypatch, kind):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    for name in ("etl", "front"):
        (at := tmp_path / name / ("sub" if kind == "subfolder" else "")).mkdir(parents=True)
        (at / "a.txt").write_text("one\n")
        (at / "b.txt").write_text("b\n")
        for args in (["init", "-q", "-b", "main"], ["add", "."], ["commit", "-qm", "x"]):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args], cwd=tmp_path / name, check=True, capture_output=True)
    etl, front = (tmp_path / "etl").resolve(), (tmp_path / "front").resolve()
    root, pre = {"repo": (etl, ""), "subfolder": (etl / "sub", ""), "links": (links.folder([etl, front]), "etl/")}[kind]
    f = root / pre / "a.txt"
    ws = agent.Workspace(root, _UI(), use_worktree=True)
    ws.read_file(pre + "a.txt")
    f.write_text("mine\n")
    ws.person_saved(str(f.resolve()))
    assert ws.write_file(pre + "b.txt", "c\n").startswith("updated") and ws.worktree is not None
    assert "Read it with read_file first" in ws.write_file(pre + "a.txt", "two\n")
    assert "mine" in ws.read_file(pre + "a.txt")
    assert ws.write_file(pre + "a.txt", "two\n").startswith("updated") and f.read_text() == "mine\n"
    if kind == "links":   # another project moves later: what mentat wrote itself isn't somebody else's by that
        assert ws.write_file("front/b.txt", "c\n").startswith("updated") and set(ws.worktree.trees) == {"etl", "front"}
        assert ws.write_file("etl/a.txt", "three\n").startswith("updated")


def test_going_back_says_that_the_persons_own_change_goes_too(tmp_path: Path):
    git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *a], cwd=tmp_path, check=True, capture_output=True, text=True).stdout.strip()  # noqa: E731
    git("init", "-q", "-b", "main")
    for name in ("a.txt", "b.txt"):
        (tmp_path / name).write_text("one\n")
    git("add", ".")
    git("commit", "-qm", "x")
    wt = worktree.Worktree(tmp_path, "main", start := git("rev-parse", "HEAD"), tmp_path)
    (tmp_path / "b.txt").write_text("mentat\n")
    (tmp_path / "a.txt").write_text("mine\n")
    worktree.person_saved(wt, str(tmp_path / "a.txt"))
    worktree.person_saved(wt, "/elsewhere/c.txt")
    worktree.checkpoint(wt, "step 1")
    assert rewind._risks(wt, start) == ["What you changed yourself in a.txt goes too."] and rewind._risks(wt, git("rev-parse", "HEAD")) is None


@pytest.mark.parametrize("codec", ["utf-16-le", "utf-16-be"])
def test_utf_16_without_a_mark_is_read_and_edited_as_that(tmp_path: Path, codec):
    p, ws = tmp_path / "a.txt", _ws(tmp_path)
    p.write_bytes("[x]\r\nname = é\r\n".encode(codec))
    assert ws.read_file("a.txt") == "    1 [x]\n    2 name = é"
    assert ws.append_file("a.txt", "y = 1\n").startswith("updated")
    assert p.read_bytes() == "[x]\r\nname = é\r\ny = 1\r\n".encode(codec)


@pytest.mark.parametrize("text", ["привет\nмир\n", "one line", "a\rb\r", "wide\u3000space\u0100\n", "日本\n", "می\u200cخواهم\n"])
@pytest.mark.parametrize("codec", ["utf-16-le", "utf-16-be"])
def test_utf_16_without_a_mark_in_other_languages(text, codec):
    assert lineends.decode(text.encode(codec)) == (text, (b"", codec))


@pytest.mark.parametrize("data", [b"a\0b\0c", b"one\0two\0\n", b"ab\0\0cd\n\0", b"\0\0\0\0", b"\1\0\n\0\2\0", b"abc123\0\n", b"SGVsbG8sIHdvcmxkIQ==\0\n", b"12345\0\n\0", b"\x89PNG\r\n\x1a\n\0\0\0\r"])
def test_other_files_with_zeros_are_not_edited(tmp_path: Path, data):
    p, ws = tmp_path / "a.bin", _ws(tmp_path)
    p.write_bytes(data)
    with pytest.raises(ValueError, match="not a text file"):
        ws.append_file("a.bin", "x\n")
    assert p.read_bytes() == data and ws.read_file("a.bin")


def test_split_is_splitlines_with_line_feeds_only():
    for text in ("", "a", "a\n", "a\n\n", "\n", "a\nb"):
        assert lineends.split(text) == text.splitlines() and lineends.split(text, ends=True) == text.splitlines(True)
    assert lineends.split("a\x0cb\u2028c\x85d\ne") == ["a\x0cb\u2028c\x85d", "e"]


def test_line_numbers_are_those_of_search_and_git(tmp_path: Path):
    p, ws = tmp_path / "a.py", _ws(tmp_path)
    p.write_text('x = "a\u2028b"\n\x0c\ndef f():\n    return 1\n', encoding="utf-8")
    assert "\n    3 def f():\n    4     return 1" in ws.read_file("a.py")
    assert "3" in ws.search("def f", "a.py").split("def")[0]
    assert "3-4" in ws.outline("a.py")
    line = 'x = "a\u2028b"'
    assert "replaced lines 1-1 with 1 line(s)" in ws.replace_lines("a.py", 1, 1, line, line + "  # ok")
    assert "replaced lines 4-4 with 1 line(s)" in ws.replace_lines("a.py", 4, 4, "    return 1", "    return 2")
    assert ws.replace_in_file("a.py", "def f(): \n    return 2", "def g():\n    return 3").startswith("updated")   # by its trimmed lines
    assert p.read_text(encoding="utf-8") == 'x = "a\u2028b"  # ok\n\x0c\ndef g():\n    return 3\n'


# ---- a change made outside mentat's page, by an editor that tells nobody

HAS_CHANGED = "a.txt has changed since you read it. Read it with read_file first"


def test_a_file_changed_in_another_editor_is_read_before_it_is_written_over(tmp_path: Path):
    f, ws = tmp_path / "a.txt", _ws(tmp_path)
    f.write_text("one\ntwo\n")
    ws.read_file("a.txt")
    f.write_text("mine\ntwo\n")
    assert HAS_CHANGED in ws.write_file("a.txt", "x\n") and f.read_text() == "mine\ntwo\n"
    ws.read_file("a.txt", 2, 2)   # that part doesn't show the change
    assert HAS_CHANGED in ws.write_file("a.txt", "x\n")
    ws.read_file("a.txt")
    assert ws.write_file("a.txt", "x\n").startswith("updated") and ws.write_file("a.txt", "y\n").startswith("updated")
    f.write_text("mine again\n")   # after mentat's own edit
    assert HAS_CHANGED in ws.write_file("a.txt", "z\n") and f.read_text() == "mine again\n"


def test_a_small_edit_doesnt_hide_a_change_that_was_never_read(tmp_path: Path):
    f, ws = tmp_path / "a.txt", _ws(tmp_path)
    f.write_text("one\ntwo\n")
    ws.read_file("a.txt")
    f.write_text("one\ntwo\nmine\n")
    assert ws.replace_in_file("a.txt", "one", "1").startswith("updated")   # it keeps the rest
    assert HAS_CHANGED in ws.write_file("a.txt", "1\n2\n") and f.read_text() == "1\ntwo\nmine\n"


def test_mentats_own_changes_are_no_surprise(tmp_path: Path):
    f, ws = tmp_path / "a.txt", _ws(tmp_path)
    ws.ui.approve_command = lambda *a, **k: True
    f.write_text("one\n")
    ws.read_file("a.txt")
    ws.replace_in_file("a.txt", "one", "two")
    ws.append_file("a.txt", "three\n")
    assert ws.write_file("a.txt", "four\n").startswith("updated")
    ws.run_command("python3 -c \"open('a.txt', 'w').write('five\\n')\"")
    assert f.read_text() == "five\n" and ws.write_file("a.txt", "six\n").startswith("updated")
    f.write_bytes(b"six\r\n")   # only its line ends are others
    assert ws.write_file("a.txt", "seven\n").startswith("updated")
    assert ws.write_file("new.txt", "1\n").startswith("created") and ws.write_file("new.txt", "2\n").startswith("updated")


def test_a_change_of_the_persons_isnt_taken_for_the_commands(tmp_path: Path):
    f, ws = tmp_path / "a.txt", _ws(tmp_path)
    ws.ui.allow = ["cat"]
    f.write_text("one\n")
    ws.read_file("a.txt")
    f.write_text("mine\n")
    ws.run_command("cat a.txt")
    assert HAS_CHANGED in ws.write_file("a.txt", "x\n")


def test_an_edit_that_its_check_undid_is_no_surprise(tmp_path: Path, monkeypatch):
    f, ws = tmp_path / "a.py", _ws(tmp_path)
    f.write_text("x = 1\n")
    ws.read_file("a.py")
    tx = SimpleNamespace(before=lambda *a: None, after=lambda *a: "it broke a.py", note=lambda *a: "undone", reverted=["a.py"], last_warning="")
    monkeypatch.setattr(ws, "_edit_check", lambda p: tx)
    assert ws.write_file("a.py", "x = 2\n").startswith("undone") and f.read_text() == "x = 1\n"
    monkeypatch.setattr(ws, "_edit_check", lambda p: None)
    assert ws.write_file("a.py", "x = 3\n").startswith("updated")


def test_a_file_changed_before_the_worktree_is_made_is_read_again_in_it(tmp_path: Path):
    for name in ("a.txt", "b.txt"):
        (tmp_path / name).write_text("one\n")
    for args in (["init", "-q", "-b", "main"], ["add", "."], ["commit", "-qm", "x"]):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args], cwd=tmp_path, check=True, capture_output=True)
    ws = agent.Workspace(tmp_path, _UI(), use_worktree=True)
    ws.read_file("a.txt"), ws.read_file("b.txt")
    (tmp_path / "a.txt").write_text("mine\n")
    assert ws.write_file("b.txt", "two\n").startswith("updated") and ws.worktree is not None
    assert "has changed since you read it" in ws.write_file("a.txt", "x\n")
    assert ws.write_file("b.txt", "three\n").startswith("updated")


# ---- a full disk, and the person's own changes while a command runs

@contextlib.contextmanager
def _full_disk():
    """A write keeps its first 3 bytes and then fails, as on a full disk."""
    was = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (3, was[1]))
    try:
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, was)


def test_a_full_disk_leaves_the_file_as_it_was_and_the_undo_too(tmp_path: Path):
    f, ws = tmp_path / "a.txt", _ws(tmp_path)
    f.write_text("the first text\n")
    f.chmod(0o755)
    ws.replace_in_file("a.txt", "first", "second")
    assert f.stat().st_mode & 0o777 == 0o755
    with _full_disk():
        with pytest.raises(OSError):
            ws.replace_in_file("a.txt", "second", "third")
        assert f.read_text() == "the second text\n" and len(ws.undo) == 1
        said = ws.undo_step()
    assert "could not undo the edit of a.txt: File too large" in said and f.read_text() == "the second text\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.txt"]
    assert ws.undo_step() == "reverted a.txt" and f.read_text() == "the first text\n"


def test_a_file_written_in_place_gets_its_text_back(tmp_path: Path, monkeypatch):
    f, ws, real, calls = tmp_path / "a.txt", _ws(tmp_path), os.write, []
    f.write_text("the first text\n")
    os.link(f, tmp_path / "b.txt")   # both names keep one text, so there is no new file in its place

    def write(fd, data):
        calls.append(1)
        if len(calls) == 2:
            raise OSError(errno.ENOSPC, "full")
        return real(fd, data[:3] if len(calls) == 1 else data)

    with monkeypatch.context() as m:
        m.setattr(os, "write", write)
        with pytest.raises(OSError, match="full"):
            ws.replace_in_file("a.txt", "the first text", "another, which is longer")
    assert len(calls) == 3 and f.read_text() == "the first text\n" and not ws.undo
    assert ws.replace_in_file("a.txt", "the first text", "2").startswith("updated") and (tmp_path / "b.txt").read_text() == "2\n"


def test_the_copy_of_a_private_file_is_private_and_a_read_only_one_is_not_replaced(tmp_path: Path, monkeypatch):
    f, ws, real, modes = tmp_path / ".env.txt", _ws(tmp_path), os.fchmod, []
    f.write_text("a\n")
    f.chmod(0o600)
    monkeypatch.setattr(os, "fchmod", lambda fd, mode: (modes.append(os.fstat(fd).st_mode & 0o777), real(fd, mode)))
    ws.replace_in_file(".env.txt", "a", "b")
    assert modes == [0o600] and f.stat().st_mode & 0o777 == 0o600
    monkeypatch.setattr(os, "access", lambda *a, **k: False)   # root may write everything
    was = f.stat().st_ino
    ws.replace_in_file(".env.txt", "b", "c")
    assert f.stat().st_ino == was and f.read_text() == "c\n"


def test_a_long_file_says_how_to_read_all_of_it(tmp_path: Path):
    f, ws = tmp_path / "a.txt", _ws(tmp_path)
    ws.write_file("a.txt", "1\r\n" * 400)
    assert ws.write_file("a.txt", "2\n" * 400).startswith("updated")   # its own line ends are no change
    f.write_text("mine\n" * 400)
    assert "start=1, end=400" in ws.write_file("a.txt", "x\n")
    ws.read_file("a.txt", 1, 400)
    assert ws.write_file("a.txt", "x\n").startswith("updated")


@pytest.mark.parametrize("command, own", [
    ("pytest a.txt", False), ("cat a.txt", False), ("ruff check .", False), ("git log --format=%H", False), ("make test", False),
    ("sed -i s/a/b/ *.txt", True), ("cat b > a.txt", True), ("ruff format .", True), ("ruff check --fix .", True), ("npm run lint:fix", True),
    ("npx prettier --write .", True), ("gofmt -w .", True), ("cargo fmt", True), ("black .", True), ("python3 fix.py a.txt", True)])
def test_which_command_changes_a_file(command, own):
    assert workspace._own_change(command, Path("a.txt")) is own


@pytest.mark.parametrize("command, says, left", [("true", "kept a.txt", "mine\n"), ("true ruff format .", "reverted a.txt", "one\n")])
def test_what_the_person_saves_while_a_command_runs_isnt_undone(tmp_path: Path, command, says, left):
    f, ws = tmp_path / "a.txt", _ws(tmp_path)
    ws.ui.approve_command = lambda *a, **k: True
    f.write_text("one\n")
    ws.replace_in_file("a.txt", "one", "two")
    save = threading.Timer(0.3, f.write_text, ("mine\n",))   # or the formatter does
    save.start()
    ws.run_command(f"until grep -q mine a.txt; do sleep 0.1; done; {command}", timeout=20)
    save.join()
    assert says in ws.undo_step() and f.read_text() == left
