"""Saving from the page's editor: what is refused, and that nothing but the typed text changes in a file."""

import os
import stat

import pytest

from mentat import filesave
from mentat.filesave import Refused, rev, save


@pytest.fixture
def place(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    for name in ("XDG_DATA_HOME", "XDG_CACHE_HOME"):
        monkeypatch.delenv(name, raising=False)
    home, project = tmp_path / "home", tmp_path / "home" / "shop"
    project.mkdir(parents=True)
    return home, project


def put(project, name, data=b"a\nb\n"):
    p = project / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


def refused(p, place, text="x\n", was=None):
    _, project = place
    before = p.read_bytes() if p.is_file() else None
    with pytest.raises(Refused) as e:
        save(str(p), text, was or rev(before or b""), [project])
    assert (p.read_bytes() if p.is_file() else None) == before
    return e.value


@pytest.mark.parametrize("old, text, new", [
    (b"a\nb\n", "a\nc\n", b"a\nc\n"),
    (b"a\nb", "a\nc", b"a\nc"),                                  # no newline at the end stays so
    (b"a\r\nb\r\n", "a\nc\nd\n", b"a\r\nc\r\nd\r\n"),
    (b"a\r\nb\nc\r\n", "a\nb\nC\n", b"a\r\nb\nC\r\n"),            # mixed: each line keeps its own
    (b"\xef\xbb\xbfa\n", "\u00e9\n", b"\xef\xbb\xbf\xc3\xa9\n"),
    (b"\xff\xfea\0\n\0", "b\n", b"\xff\xfeb\0\n\0"),
    (b"caf\xe9\n", "caf\u00e9s\n", b"caf\xe9s\n"),                # Windows-1252
    (b"a\n", "a\r\nb\r\n", b"a\nb\n"),                           # pasted from Windows
    (b"", "a\n", b"a\n"),
])
def test_only_the_typed_text_changes(place, old, text, new):
    _, project = place
    p = put(project, "f.txt", old)
    assert save(str(p), text, rev(old), [project]) == rev(new)
    assert p.read_bytes() == new
    assert os.listdir(project) == ["f.txt"]


def test_rights_and_links_stay(place):
    _, project = place
    p = put(project, "run.sh")
    p.chmod(0o755)
    save(str(p), "x\n", rev(b"a\nb\n"), [project])
    assert stat.S_IMODE(p.stat().st_mode) == 0o755
    (project / "link.sh").symlink_to(p)
    save(str(project / "link.sh"), "z\n", rev(b"x\n"), [project])
    assert (project / "link.sh").is_symlink() and p.read_bytes() == b"z\n"


def test_a_file_with_a_second_name_is_refused(place):
    hook = put(place[1], ".git/hooks/pre-commit")
    os.link(hook, place[1] / "notes.txt")
    refused(place[1] / "notes.txt", place)


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() != 0, reason="only root gives files away")
def test_owner_and_group_stay(place):
    p = put(place[1], "f.txt")
    os.chown(p, 1234, 4321)
    p.chmod(0o640)
    save(str(p), "x\n", rev(b"a\nb\n"), [place[1]])
    assert (p.stat().st_uid, p.stat().st_gid, stat.S_IMODE(p.stat().st_mode)) == (1234, 4321, 0o640)


@pytest.mark.parametrize("swap", [False, True])
def test_where_the_owner_cant_stay_it_is_written_in_place(place, monkeypatch, tmp_path, swap):
    p, out = put(place[1], "f.txt"), put(tmp_path, "out.txt")
    p.write_bytes(b"a longer one\n")
    out.write_bytes(p.read_bytes())

    def no(*_):
        if swap:   # another program puts a link in the file's place
            p.unlink()
            p.symlink_to(out)
        return False
    monkeypatch.setattr(filesave, "_replace", no)
    if swap:
        with pytest.raises(Refused):
            save(str(p), "x\n", rev(b"a longer one\n"), [place[1]])
        assert out.read_bytes() == b"a longer one\n"
    else:
        assert save(str(p), "x\n", rev(b"a longer one\n"), [place[1]]) == rev(b"x\n") and p.read_bytes() == b"x\n"


def test_a_disk_that_fails_in_place_leaves_the_old_text(place, monkeypatch):
    p, real, calls = put(place[1], "f.txt", b"the old text\n"), filesave._fill, []

    def half(fd, data):
        calls.append(data)
        if len(calls) == 1:
            real(fd, data[:2])
            raise OSError(28, "No space left on device")
        real(fd, data)
    monkeypatch.setattr(filesave, "_replace", lambda *_: False)
    monkeypatch.setattr(filesave, "_fill", half)
    with pytest.raises(Refused, match="No space"):
        save(str(p), "new\n", rev(b"the old text\n"), [place[1]])
    assert p.read_bytes() == b"the old text\n"


@pytest.mark.parametrize("when", ["_folder", "_save"])
def test_a_folder_that_becomes_a_link_leads_nowhere_else(place, monkeypatch, tmp_path, when):
    p, out, real = put(place[1], "src/f.txt"), put(tmp_path, "out/f.txt"), getattr(filesave, when)

    def swap(*a):
        p.parent.rename(place[1] / "moved")
        p.parent.symlink_to(out.parent)
        return real(*a)
    monkeypatch.setattr(filesave, when, swap)
    if when == "_folder":
        with pytest.raises(Refused):
            save(str(p), "x\n", rev(b"a\nb\n"), [place[1]])
    else:
        save(str(p), "x\n", rev(b"a\nb\n"), [place[1]])
        assert (place[1] / "moved/f.txt").read_bytes() == b"x\n"
    assert out.read_bytes() == b"a\nb\n" and [f.name for f in out.parent.iterdir()] == ["f.txt"]


def test_a_file_that_changed_or_went_is_left_alone(place):
    p = put(place[1], "f.txt")
    assert refused(p, place, was=rev(b"older")).changed
    p.unlink()
    assert refused(p, place).changed
    assert not p.exists()


def test_a_change_during_the_save_wins(place, monkeypatch):
    _, project = place
    p = put(project, "f.txt")
    real = filesave.shutil.copystat
    monkeypatch.setattr(filesave.shutil, "copystat", lambda a, b: (real(a, b), p.write_bytes(b"mentat's\n")))
    with pytest.raises(Refused) as e:
        save(str(p), "mine\n", rev(b"a\nb\n"), [project])
    assert e.value.changed and p.read_bytes() == b"mentat's\n" and os.listdir(project) == ["f.txt"]


def test_a_full_disk_leaves_the_old_file(place, monkeypatch):
    _, project = place
    p = put(project, "f.txt")

    def full(_fd):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(filesave.os, "fsync", full)
    assert "No space" in str(refused(p, place))
    assert os.listdir(project) == ["f.txt"]


@pytest.mark.parametrize("name", [".git/hooks/pre-commit", ".git/config", "sub/.GIT/config", ".env", "a/.env.local", ".envrc", ".ENV", "key.pem", "id_rsa"])
def test_git_and_secrets_are_refused(place, name):
    assert not refused(put(place[1], name), place).changed


def test_outside_is_refused_also_through_a_link(place, tmp_path):
    home, project = place
    out = put(tmp_path, "out.txt")
    refused(out, place)
    (project / "l.txt").symlink_to(out)
    (project / "d").symlink_to(tmp_path)
    refused(project / "l.txt", place)
    refused(project / "d" / "out.txt", place)
    refused(project / ".." / ".." / "out.txt", place)
    (project / "g").symlink_to(put(project, ".git/config"))
    refused(project / "g", place)
    put(home, "shop-2/f.txt")
    refused(home / "shop-2" / "f.txt", place)


def test_of_the_projects_mentat_folder_only_the_rules(place):
    for name in (".mentat/loops.jsonl", ".mentat/checks", ".mentat/worktrees/w1/f.txt"):
        refused(put(place[1], name), place)
    rules, copy = put(place[1], ".mentat/rules.md"), place[1] / ".mentat/worktrees/w1/f.txt"
    save(str(rules), "x\n", rev(b"a\nb\n"), [place[1]])
    save(str(copy), "x\n", rev(b"a\nb\n"), [place[1], copy.parent])   # the chat's own copy
    assert rules.read_bytes() == copy.read_bytes() == b"x\n"


def test_mentats_own_folders_are_refused_but_a_chats_copy_is_not(place):
    home, _ = place
    own = put(home, ".local/share/mentat/sessions/1.json")
    copy = put(home, ".local/share/mentat/worktrees/shop/f.txt")
    for p in (own, put(home, ".config/mentat/settings.json")):
        refused(p, (home, home))   # the home folder as the project
    save(str(copy), "x\n", rev(b"a\nb\n"), [copy.parent])
    assert copy.read_bytes() == b"x\n"


def test_no_new_file_and_only_normal_ones(place, monkeypatch):
    _, project = place
    refused(project / "new.txt", place)
    with monkeypatch.context() as m:
        closed, close = [], os.close
        m.setattr(filesave.os, "close", lambda fd: (closed.append(fd), close(fd)))
        (project / "src").mkdir()
        refused(project / "src", place)
        assert closed
    os.mkfifo(project / "pipe")
    refused(project / "pipe", place)
    for path in ("", "f.txt", str(project / "a\0b"), "/\ud800", None, 7):
        with pytest.raises(Refused):
            save(path, "x", rev(b""), [project])


def test_what_is_not_text_or_too_big_is_refused(place):
    refused(put(place[1], "a.png", b"\x89PNG\0\0"), place)
    refused(put(place[1], "n.txt"), place, text="a\0b")
    refused(put(place[1], "u.txt", "a\0\n".encode("utf-16-le")), place)
    refused(put(place[1], "big.txt", b"a" * (filesave.MOST + 1)), place)
    refused(put(place[1], "f.txt"), place, "a" * (filesave.MOST + 1))
    assert "line 2" in str(refused(put(place[1], "w.txt", b"caf\xe9\n"), place, "a\n\u4e2d\n"))
    refused(put(place[1], "s.txt"), place, "\ud800")


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="root may write anything")
def test_a_read_only_file_is_refused(place):
    p = put(place[1], "f.txt")
    p.chmod(0o444)
    assert "read-only" in str(refused(p, place))
