"""Files dropped on mentat's page (src/mentat/webdrop.py): what gets in, where it goes, and that a drop is whole or nothing."""
import os
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from mentat import sietch, tui, webdrop
from mentat.webstate import State

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="mentat's page runs on Linux and WSL")


@pytest.fixture
def host(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    project = tmp_path / "press"
    for d in (project, tmp_path / "home"):
        d.mkdir()
    h = SimpleNamespace(folders=[project], empty=False, said=[], run="", work=None, state=State(tmp_path / "state"), root=lambda: project)
    h.publish, h.busy = h.said.append, lambda: h.run
    h.drops = webdrop.Drops(h)
    return h


def begin(host, files, new=False):
    host.drops.handle({"type": "drop_begin", "id": "1", "new": new, "files": [{"name": n, "size": len(d)} for n, d in files.items()]})
    return host.said[-1]


def drop(host, files, new=False, size=3):
    """All of it, in pieces of `size` bytes."""
    got = begin(host, files, new)
    if got.get("why"):
        return got
    for n, data in enumerate(files.values()):
        for at in range(0, len(data), size):
            assert host.drops.piece(f"{got['drop']} {n} {at}", data[at:at + size])
    host.drops.handle({"type": "drop_end", "id": "2", "drop": got["drop"]})
    return host.said[-1]


def left(folder):
    return sorted(p.name for p in folder.iterdir())


def test_files_go_into_the_open_project_and_the_same_ones_again_are_used(host):
    project = host.folders[0]
    got = drop(host, {"tablets.csv": b"lot,mg\nA,1\n", "empty.py": b""})
    assert got == {"type": "drop_end", "id": "2", "folder": str(project), "paths": ["tablets.csv", "empty.py"], "cleaned": [], "apart": False}
    assert (project / "tablets.csv").read_bytes() == b"lot,mg\nA,1\n" and left(project) == ["empty.py", "tablets.csv"]
    assert "why" not in drop(host, {"tablets.csv": b"lot,mg\nA,1\n"})
    assert not host.drops.busy()


@pytest.mark.parametrize("other", [b"lot,mg\nA,2\n", b"longer than the other"])
def test_nothing_is_written_over_and_a_drop_is_whole_or_nothing(host, other):
    project = host.folders[0]
    (project / "b.csv").write_bytes(other)
    assert "another b.csv" in drop(host, {"a.csv": b"x\n1\n", "b.csv": b"lot,mg\nA,1\n"})["why"]
    assert left(project) == ["b.csv"] and (project / "b.csv").read_bytes() == other


def test_a_link_in_the_project_is_not_followed(host, tmp_path):
    (tmp_path / "secret.csv").write_bytes(b"x\n1\n")
    (host.folders[0] / "a.csv").symlink_to(tmp_path / "secret.csv")
    assert drop(host, {"a.csv": b"x\n1\n"})["why"]
    (host.folders[0] / "b.csv").symlink_to(tmp_path / "not-there.csv")
    assert drop(host, {"b.csv": b"x\n1\n"})["why"] and not (tmp_path / "not-there.csv").exists()


@pytest.mark.parametrize("fails", [False, True])
def test_a_file_that_comes_meanwhile_stays_and_the_others_go_again(host, monkeypatch, fails):
    """fails: another disk, or one that knows no second names, as Windows' drives in WSL."""
    project, link = host.folders[0], os.link

    def late(a, b):
        if Path(b).name == "b.csv":
            Path(b).write_bytes(b"theirs")
        if fails:
            raise PermissionError(1, "Operation not permitted")
        link(a, b)
    monkeypatch.setattr(os, "link", late)
    assert "another b.csv" in drop(host, {"a.csv": b"x\n", "b.csv": b"y\n"})["why"]
    assert left(project) == ["b.csv"] and (project / "b.csv").read_bytes() == b"theirs"


def test_a_new_project_is_private_trusted_and_named_after_its_data(host, tmp_path):
    got = drop(host, {"report.py": b"print(1)\n", "Dissolution_2026 (v2).csv": b"x\n1\n"}, new=True)
    at = tmp_path / "home" / "mentat-projects" / "dissolution-2026-v2"
    assert got["folder"] == str(at) and left(at) == ["Dissolution_2026 (v2).csv", "report.py"]
    assert at.stat().st_mode & 0o777 == at.parent.stat().st_mode & 0o777 == 0o700
    assert tui.is_trusted(at) and left(at.parent) == [at.name] and left(host.folders[0]) == []
    assert drop(host, {"Dissolution_2026 (v2).csv": b"x\n1\n"}, new=True)["folder"] == str(at)
    assert drop(host, {"Dissolution_2026 (v2).csv": b"x\n2\n"}, new=True)["folder"] == str(at) + "-2"


def test_a_folder_that_mentat_knew_before_gives_its_name_to_no_new_one(host):
    first = Path(drop(host, {"a.csv": b"x\n1\n"}, new=True)["folder"])
    shutil.rmtree(first)
    assert drop(host, {"a.csv": b"x\n1\n"}, new=True)["folder"] == str(first) + "-2"
    host.state.project(first.with_name("b"), gone=True)
    assert drop(host, {"b.csv": b"x\n1\n"}, new=True)["folder"].endswith("/b-2")
    (first.parent / "c").mkdir()
    assert drop(host, {"c.csv": b"x\n1\n"}, new=True)["folder"].endswith("/c-2") and left(first.parent / "c") == []


def test_without_a_project_it_is_a_new_one_and_a_run_keeps_it_from_opening(host):
    host.empty, host.run = True, "Stop the run first."
    assert begin(host, {"a.csv": b"x"})["why"] == "Stop the run first."
    host.run = ""
    assert "mentat-projects" in drop(host, {"a.csv": b"x"})["folder"]


def test_no_new_project_inside_a_repository(host, tmp_path):
    (tmp_path / "home" / ".git").mkdir()
    assert "git repository" in begin(host, {"a.csv": b"x"}, new=True)["why"]


@pytest.mark.parametrize("name", ["AGENTS.md", ".env", ".csv", ".hidden.csv", "../a.csv", "a/b.csv", "a\\b.csv", "a\n.csv", "x.exe", "json.py", "Conftest.py",
                                  "-a.csv", "settings.json", "b.xlsx", "a" * 250 + ".csv", "", "a.csv.", "rules"])
def test_what_does_something_by_itself_or_cannot_be_read_stays_out(host, name):
    assert begin(host, {name: b"x"})["why"] and left(host.folders[0]) == []


def test_odd_messages_get_a_reason(host):
    for files in (None, [], ["a.csv"], [{"name": "a.csv"}], [{"name": "a.csv", "size": -1}], [{"name": "a.csv", "size": True}], [{"name": 1, "size": 1}],
                  [{"name": "a.csv", "size": 1}, {"name": "A.csv", "size": 1}], [{"name": f"{n}.csv", "size": 1} for n in range(201)],
                  [{"name": f"{n}.jsl", "size": 15 * 2 ** 20} for n in "ab"], [{"name": "a.csv", "size": 10 ** 15}]):
        host.drops.handle({"type": "drop_begin", "id": "1", "files": files})
        assert host.said[-1]["why"], files
    assert left(host.folders[0]) == []


def test_a_jmp_script_loses_its_password_before_it_is_on_the_disk(host):
    project, script = host.folders[0], b'dbc = Create Database Connection( "DSN=qa;UID=lab;PWD=Hunter2;" );\n'
    got = begin(host, {"a.jsl": script})
    assert host.drops.piece(f"{got['drop']} 0 0", script)
    assert not [p for p in (*project.rglob("*"), *host.drops.waits.rglob("*")) if p.is_file()]
    host.drops.handle({"type": "drop_end", "id": "2", "drop": got["drop"]})
    assert host.said[-1]["cleaned"] == ["a.jsl"] and b"Hunter2" not in (project / "a.jsl").read_bytes()
    plain = 'Open( "é.csv" );\r\n'.encode("cp1252")
    assert drop(host, {"b.jsl": plain})["cleaned"] == [] and (project / "b.jsl").read_bytes() == plain


def test_a_script_that_cannot_be_made_safe_or_read_stays_out(host, monkeypatch):
    assert "isn't a text file" in drop(host, {"b.jsl": b"\x00\x01\x02\xff"})["why"]
    monkeypatch.setattr(webdrop.scrub, "clean", lambda text: None)
    assert "password" in drop(host, {"a.jsl": b"x"})["why"] and left(host.folders[0]) == []


def test_pieces_only_in_order_and_only_of_this_drop(host):
    got = begin(host, {"a.csv": b"12345"})
    word = got["drop"]
    for bad in (f"{word} 0 1", f"{word} 1 0", f"{'0' * 16} 0 0", "", f"{word} 0", f"{word} -1 0", f"{word} 0 0 ", f"{word} ٠ 0"):
        assert not host.drops.piece(bad, b"1"), bad
    assert not host.drops.piece(f"{word} 0 0", b"123456")
    assert host.drops.piece(f"{word} 0 0", b"123")
    assert "before" in begin(host, {"b.csv": b"1"})["why"] and host.drops.busy()
    host.drops.handle({"type": "drop_end", "id": "2", "drop": word})
    assert "Not all" in host.said[-1]["why"] and left(host.folders[0]) == []
    assert not host.drops.piece(f"{word} 0 3", b"45")


def test_stop_and_a_page_that_is_gone_leave_nothing(host):
    for end in (lambda word: host.drops.handle({"type": "drop_stop", "drop": word}), lambda word: host.drops.stop()):
        word = begin(host, {"a.csv": b"12345"})["drop"]
        assert host.drops.piece(f"{word} 0 0", b"123") and len(left(host.drops.waits)) == 1 and left(host.folders[0]) == []
        said = len(host.said)
        end(word)
        assert left(host.drops.waits) == [] and not host.drops.busy() and len(host.said) == said
    host.drops.handle({"type": "drop_end", "id": "2", "drop": word})
    assert host.said[-1]["why"]


def test_what_goes_wrong_on_the_disk_is_said(host, monkeypatch):
    word = begin(host, {"a.csv": b"12345"})["drop"]
    shutil.rmtree(host.drops.waits / word)
    assert not host.drops.piece(f"{word} 0 0", b"12345")
    host.drops.handle({"type": "drop_end", "id": "2", "drop": word})
    assert "No such file" in host.said[-1]["why"]
    monkeypatch.setattr(shutil, "disk_usage", lambda p: SimpleNamespace(free=webdrop.SPARE))
    assert "free space" in begin(host, {"a.csv": b"12345"})["why"] and left(host.drops.waits) == []


@pytest.mark.parametrize("new", [False, True])
def test_on_another_disk_it_is_copied_and_a_full_one_leaves_nothing(host, monkeypatch, tmp_path, new):
    def link(a, b):
        raise OSError(18, "Invalid cross-device link")

    def full(a, b, size):
        b.write(b"x")
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(os, "link", link)
    copy = shutil.copyfileobj
    monkeypatch.setattr(shutil, "copyfileobj", full)
    assert "No space left" in drop(host, {"a.csv": b"x\n1\n", "b.csv": b"y"}, new)["why"]
    assert left(host.folders[0]) == [] and (not new or left(tmp_path / "home" / "mentat-projects") == [])
    monkeypatch.setattr(shutil, "copyfileobj", copy)
    got = drop(host, {"a.csv": b"x\n1\n"}, new)
    assert (Path(got["folder"]) / "a.csv").read_bytes() == b"x\n1\n" and left(host.drops.waits) == []


def test_the_pieces_wait_where_no_command_reaches(host):
    """In the project a command could swap one for a link, and mentat would write or read outside of Sietch."""
    word = begin(host, {"a.csv": b"12345"})["drop"]
    assert host.drops.piece(f"{word} 0 0", b"123") and left(host.folders[0]) == []
    usual = webdrop.Drops(SimpleNamespace(state=State())).waits
    assert any(usual.is_relative_to(Path.home() / p) for p in sietch._PRIVATE)
    assert host.drops.waits.stat().st_mode & 0o777 == 0o700


def test_a_page_that_went_quiet_gives_way(host, monkeypatch):
    begin(host, {"a.csv": b"12345"})
    monkeypatch.setattr(webdrop, "QUIET", 0)
    assert "why" not in drop(host, {"b.csv": b"1"}) and left(host.drops.waits) == []


def test_it_says_when_the_chat_works_in_a_copy_of_its_own(host, tmp_path):
    host.work = tmp_path / "copy"
    assert drop(host, {"a.csv": b"1"})["apart"] and left(host.folders[0]) == ["a.csv"]
    assert not drop(host, {"b.csv": b"1"}, new=True)["apart"]


def test_with_several_folders_the_names_say_which(host, tmp_path, monkeypatch):
    (tmp_path / "other").mkdir()
    host.folders.append(tmp_path / "other")
    monkeypatch.setattr(webdrop.links, "of", lambda root: {"press": host.folders[0].resolve(), "other": tmp_path / "other"})
    got = drop(host, {"a.csv": b"1"})
    assert got["paths"] == ["press/a.csv"] and not got["apart"]


def test_old_leftovers_are_swept(host):
    for name, old in (("a" * 16, True), ("b" * 16, False)):
        (host.drops.waits / name).mkdir(parents=True)
        if old:
            os.utime(host.drops.waits / name, (1, 1))
    drop(host, {"a.csv": b"x"})
    assert left(host.drops.waits) == ["b" * 16]
