"""The states of a project that a whole run can be undone with (src/mentat/undostore.py)."""
import hashlib
import os
import random
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

from mentat import undostore
from mentat.access import Access
from mentat.undostore import Refused, Store


@pytest.fixture
def at(tmp_path):
    (tmp_path / "p").mkdir()
    return tmp_path / "p"


@pytest.fixture
def store(at, tmp_path):
    return Store(at, tmp_path / "kept")


def look(root):
    """Every path with its kind, rights and content."""
    out = {}
    for top, dirs, files in os.walk(root):
        for name in dirs + files:
            p = os.path.join(top, name)
            rel, s = os.path.relpath(p, root), os.lstat(p)
            if os.path.islink(p):
                out[rel] = os.readlink(p)
            else:
                out[rel] = (s.st_mode, None if os.path.isdir(p) else Path(p).read_bytes())
    return out


def test_every_earlier_state_comes_back_byte_for_byte(at, tmp_path):
    rng = random.Random(7)
    states = []

    def step():
        paths = [p for p in at.rglob("*") if not p.is_symlink()]
        files, dirs = [p for p in paths if p.is_file()], [at, *(p for p in paths if p.is_dir())]
        what, d = rng.randrange(9), rng.choice(dirs)
        new = d / rng.choice(["a", "b", "ü n", "c.txt", "-x", "new\nline", "d"])
        if what < 3 and not os.path.lexists(new):
            new.write_bytes(rng.randbytes(rng.randrange(300)) + rng.choice([b"", b"\r\n", b"\n"]))
        elif what == 3 and not os.path.lexists(new):
            new.mkdir()
        elif what == 4 and not os.path.lexists(new):
            new.symlink_to(rng.choice(["a", "nowhere", "/etc"]))
        elif what == 5 and files:
            rng.choice(files).unlink()
        elif what == 6 and files:
            rng.choice(files).chmod(rng.choice([0o644, 0o600, 0o755]))
        elif what == 7 and files:
            with open(rng.choice(files), "ab") as f:
                f.write(b"more")
        elif what == 8 and len(dirs) > 3 and rng.random() < 0.3:
            shutil.rmtree(rng.choice(dirs[1:]))

    for n in range(500):
        step()
        if n % 10 == 0:         # a new Store each time, as after a restart
            states.append((Store(at, tmp_path / "kept").take(), look(at)))
    for _ in range(40):
        n, was = rng.choice(states)
        s = Store(at, tmp_path / "kept")
        got = s.back(n, s.take())
        assert look(at) == was and not got.kept and not got.unsaved


def test_what_someone_changed_since_stays(at, store):
    for name in "abc":
        (at / name).write_text("before")
    a = store.take()
    for name in "abc":
        (at / name).write_text("mentat")
    (at / "new").mkdir()
    (at / "new" / "mine").write_text("mentat")
    b = store.take()
    (at / "b").write_text("person")
    (at / "c").unlink()
    (at / "new" / "theirs").write_text("person")
    got = store.back(a, b)
    assert (at / "a").read_text() == "before" and (at / "b").read_text() == "person" and not (at / "c").exists()
    assert os.listdir(at / "new") == ["theirs"]
    assert got.kept == ["new", "b", "c"] and got.done == ["a", "new/mine"]


def test_a_second_try_finishes_what_a_crash_or_a_full_disk_left(at, store, monkeypatch):
    for i in range(6):
        (at / f"{i}").write_text("before")
    a = store.take()
    shutil.rmtree(at)
    (at / "3").mkdir(parents=True)
    (at / "3" / "x").write_text("mentat")
    b = store.take()
    real, left = undostore._put, [4]

    def full(*args):
        left[0] -= 1
        if left[0] < 0:
            raise OSError(28, "No space left on device")
        real(*args)
    monkeypatch.setattr(undostore, "_put", full)
    with pytest.raises(OSError, match="No space"):
        store.back(a, b)
    monkeypatch.setattr(undostore, "_put", real)
    got = store.back(a, b)
    assert {p.name: p.read_text() for p in at.iterdir()} == {str(i): "before" for i in range(6)} and not got.kept


def test_a_write_that_fails_leaves_the_file_as_it_was(at, store, monkeypatch):
    (at / "a").write_text("before")
    a = store.take()
    (at / "a").write_text("after")
    b = store.take()

    def full(fd):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(undostore.os, "fsync", full)
    with pytest.raises(OSError):
        store.back(a, b)
    assert look(at).keys() == {"a"} and (at / "a").read_text() == "after"


def test_git_packages_and_caches_are_left_alone_and_named(at, store):
    for d in (".git", "node_modules", "sub/.git", "target", ".mentat/worktrees/x"):
        (at / d).mkdir(parents=True)
        (at / d / "f").write_text("1")
    (at / "target" / "CACHEDIR.TAG").write_text("Signature: 8a477f597d28d172789f06886806bc55")
    (at / "sub" / "code").write_text("before")
    (at / ".env").write_text("KEY=1")
    (at / ".gitignore").write_text(".env\n")
    a = store.take()
    for d in (".git", "node_modules", "sub/.git", "target"):
        (at / d / "f").write_text("2")
    (at / "sub" / "code").unlink()
    (at / ".env").unlink()
    (at / "venv").mkdir()
    b = store.take()
    got = store.back(a, b)
    assert (at / "sub" / "code").read_text() == "before" and (at / ".env").read_text() == "KEY=1"
    assert all((at / d / "f").read_text() == "2" for d in (".git", "node_modules", "sub/.git", "target"))
    assert not any(".mentat/worktrees/" in p for p in store.changed(a, b)) and (at / ".mentat/worktrees/x/f").exists()
    assert got.unsaved == ["venv"] and (at / "venv").is_dir()


def test_a_file_over_the_limit_is_named_and_stays(at, store, monkeypatch):
    monkeypatch.setattr(undostore, "MOST_FILE", 10)
    (at / "big").write_text("x" * 11)
    a = store.take()
    (at / "big").write_text("y" * 12)
    (at / "small").write_text("y")
    got = store.back(a, store.take())
    assert got.unsaved == ["big"] and (at / "big").read_text() == "y" * 12 and got.done == ["small"]


def test_a_project_that_is_too_much_is_refused_and_nothing_is_kept(at, store, monkeypatch, tmp_path):
    (at / "a").write_text("1")
    (at / "b").write_text("1")
    monkeypatch.setattr(undostore, "MOST_FILES", 1)
    with pytest.raises(Refused, match="more than 1 files"):
        store.take()
    assert store.states() == []
    monkeypatch.setenv("HOME", str(tmp_path / "p"))
    for root in (at, tmp_path):
        with pytest.raises(Refused, match="home folder"):
            Store(root)


def test_a_link_in_the_place_of_a_folder_leads_nowhere(at, store, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "f").write_text("mentat")
    (at / "d").mkdir()
    (at / "d" / "f").write_text("before")
    a = store.take()
    (at / "d" / "f").write_text("mentat")
    b = store.take()
    shutil.rmtree(at / "d")
    (at / "d").symlink_to(outside)
    assert store.back(a, b).kept == ["d/f"] and (outside / "f").read_text() == "mentat"


def test_attributes_and_filters_of_the_project_change_nothing(at, store):
    subprocess.run(["git", "init", "-q", at], check=True)
    (at / ".gitattributes").write_text("* text=auto eol=lf filter=evil\n")
    (at / "crlf").write_bytes(b"a\r\nb\r\n")
    a = store.take()
    (at / "crlf").unlink()
    store.back(a, store.take())
    assert (at / "crlf").read_bytes() == b"a\r\nb\r\n"


def test_an_edit_with_the_same_size_and_time_is_seen(at, store, monkeypatch):
    monkeypatch.setattr(undostore, "_SURE", 0)      # else a file this new is read again anyway
    f = at / "f"
    f.write_text("aaa")
    time.sleep(0.05)
    times = f.stat()
    a = store.take()
    f.write_text("bbb")
    os.utime(f, ns=(times.st_atime_ns, times.st_mtime_ns))
    b = store.take()
    assert list(store.changed(a, b)) == ["f"]


def test_a_file_that_was_just_written_is_read_again(at, store, monkeypatch):
    (at / "f").write_text("1")
    store.take()
    assert not seen(store)
    monkeypatch.setattr(undostore, "_SURE", -10 ** 12)
    store.take()
    assert len(seen(store)) == 1


def seen(store):
    return sqlite3.connect(store.file).execute("SELECT id FROM seen").fetchall()


def later(monkeypatch, days):
    now = time.time()
    monkeypatch.setattr(undostore.time, "time", lambda: now + days * 86400)


def test_old_states_are_really_gone(at, store, monkeypatch):
    gone = []
    for i in range(200):
        (at / f"stays{i}").write_bytes(os.urandom(600))
        (at / f"goes{i}").write_bytes(os.urandom(600))      # doesn't press, so it stands in the store as it is
        gone.append((at / f"goes{i}").read_bytes()[:400])
    a = store.take()
    for i in range(200):
        (at / f"goes{i}").unlink()
    assert all(g in store.file.read_bytes() for g in gone[:20])
    later(monkeypatch, undostore.DAYS + 1.1)
    b = store.take()
    store.tidy()
    kept = store.file.read_bytes()
    assert not any(g in kept for g in gone) and [n for n, _ in store.states()] == [b]
    with pytest.raises(Refused, match="no longer kept"):
        store.back(a, b)
    (at / "stays0").unlink()
    assert store.back(b, store.take()).done == ["stays0"]


def test_a_project_that_is_no_longer_opened_is_forgotten(at, store, monkeypatch):
    a = store.take()
    undostore.forget_old(store.file.parent)
    assert store.file.exists()
    later(monkeypatch, undostore.DAYS + 1)
    undostore.forget_old(store.file.parent)
    assert not store.file.exists() and store.take() > a     # a chat's old number never means a newer state


def test_after_a_state_took_too_long_there_is_a_rest(at, store, monkeypatch):
    (at / "a").write_text("a")
    with pytest.raises(Refused, match="too long"):
        store.take(within=0)
    with pytest.raises(Refused, match="too long"):
        store.take(within=60)
    assert store.states() == [] and store.take()    # without a limit it still works
    later(monkeypatch, undostore.REST / 86400 + 0.01)
    assert store.take(within=60)
    later(monkeypatch, undostore.DAYS + 1)
    undostore.forget_old(store.file.parent)
    assert not store._slow.exists()


def test_a_state_that_ran_out_of_time_is_a_start_for_the_next(at, store, monkeypatch):
    for i in range(9):
        (at / f"f{i}").write_text(f"{i}")
        os.utime(at / f"f{i}", (1, 1))
    read = []
    monkeypatch.setattr(undostore, "_SURE", 0)
    monkeypatch.setattr(undostore, "_read", lambda fd, name, real=undostore._read: read.append(name) or real(fd, name))
    monkeypatch.setattr(undostore.time, "monotonic", lambda: len(read) * 1.0)
    with pytest.raises(Refused, match="too long"):
        store.take(within=4)
    assert 0 < len(read) < 9 and store.states() == []
    (at / "f0").unlink()
    a = store.take()
    assert len(read) == len(set(read)) == 9
    (at / "f1").unlink()
    assert store.back(a, store.take()).done == ["f1"] and (at / "f1").read_text() == "1"


def test_what_a_cut_off_state_read_is_forgotten_too(at, store, monkeypatch):
    (at / "a").write_text("a")
    monkeypatch.setattr(undostore, "_read", lambda *a, real=undostore._read: (real(*a), time.sleep(0.2))[0])
    (at / "b").write_text("b")
    with pytest.raises(Refused, match="too long"):
        store.take(within=0.1)

    def pieces():
        with store._db() as db:
            return db.execute("SELECT count(*) FROM piece").fetchone()[0]
    assert pieces() == 1
    later(monkeypatch, undostore.DAYS + 2)
    store.tidy()
    assert pieces() == 0


def test_the_oldest_go_when_the_store_gets_too_big(at, store, monkeypatch):
    states = [store.take() for _ in range(4)]
    monkeypatch.setattr(undostore, "MOST_KEPT", 1)
    new = store.take()
    store.tidy()
    assert [n for n, _ in store.states()] == [*states[2:], new]


def test_a_damaged_store_starts_again(at, store):
    store.take()
    store.file.write_bytes(b"no database" * 1000)
    with pytest.raises(Refused, match="can't be used"):
        store.take()
    assert store.take()


def test_two_mentats_at_once(at, tmp_path):
    (at / "f").write_text("1")
    code = "import sys; from mentat.undostore import Store; from pathlib import Path\nfor _ in range(15): Store(Path(sys.argv[1]), Path(sys.argv[2])).take()"
    both = [subprocess.Popen([sys.executable, "-c", code, at, tmp_path / "kept"]) for _ in range(2)]
    assert [p.wait(60) for p in both] == [0, 0]
    assert len(Store(at, tmp_path / "kept").states()) == 30


def test_only_this_account_can_read_it(at, store):
    store.take()
    assert store.file.stat().st_mode & 0o777 == 0o600 and store.file.parent.stat().st_mode & 0o777 == 0o700
    assert sqlite3.connect(store.file).execute("PRAGMA integrity_check").fetchone() == ("ok",)


def test_a_read_only_folder_comes_back_with_its_files(at, store):
    (at / "d").mkdir()
    (at / "d" / "f").write_text("1")
    (at / "d").chmod(0o555)
    was, a = look(at), store.take()
    (at / "d").chmod(0o755)
    shutil.rmtree(at / "d")
    store.back(a, store.take())
    assert look(at) == was


def test_mentats_model_asks_each_time_before_it_reads_the_store(at, tmp_path):
    home = tmp_path / "home"
    file = home / ".local" / "share" / "mentat" / "undo" / "x.db"
    assert Access(at, home=home).is_secret(file) and not Access(at, home=home).is_secret(file.parent.parent / "sessions" / "x")


@pytest.mark.parametrize("sql", ["DELETE FROM piece WHERE hash=?", "UPDATE piece SET data=x'00' WHERE hash=?"])
def test_a_damaged_copy_is_seen_before_anything_changes(at, store, sql):
    (at / "a").write_text("before")
    (at / "z").write_text("needed")
    a = store.take()
    (at / "a").write_text("after")
    (at / "z").unlink()
    (at / "new").write_text("only here")
    b, was = store.take(), look(at)
    with sqlite3.connect(store.file) as db:
        db.execute(sql, (hashlib.sha256(b"needed").hexdigest(),))
    with pytest.raises(Refused, match="damaged"):
        store.back(a, b)
    assert look(at) == was


@pytest.mark.skipif(os.geteuid() == 0, reason="root may look anywhere")
def test_a_folder_that_only_lists_its_names(at, store):
    (at / "d").mkdir()
    (at / "d" / "mine").write_text("1")
    (at / "d").chmod(0o400)
    a = store.take()
    (at / "d").chmod(0o755)
    assert store.back(a, store.take()).unsaved == ["d"] and (at / "d" / "mine").exists()


def test_what_the_first_state_never_kept_is_not_deleted(at, store, monkeypatch):
    monkeypatch.setattr(undostore, "MOST_FILE", 10)
    (at / "big").write_text("x" * 20)
    for d in ("cache", ".git", "node_modules"):
        (at / d).mkdir()
        (at / d / "f").write_text("1")
    (at / "cache" / "CACHEDIR.TAG").touch()
    a = store.take()
    (at / "big").write_text("x")            # short enough to keep now
    (at / "cache" / "CACHEDIR.TAG").unlink()
    (at / ".git").rename(at / ".git.bak")
    (at / "node_modules").rename(at / "old")
    (at / "new").write_text("mentat")
    got = store.back(a, store.take())
    assert (at / "big").exists() and all((at / d / "f").read_text() == "1" for d in ("cache", ".git.bak", "old"))
    assert got.done == ["new"] and set(got.unsaved) == {"big", "cache", ".git", ".git.bak", "node_modules", "old"}


def test_a_name_that_is_no_text(at, store, monkeypatch):
    monkeypatch.setattr(undostore, "_SURE", -10 ** 12)
    name = os.path.join(os.fsencode(at), b"\xff\xfe")
    try:
        with open(name, "wb") as f:
            f.write(b"1")
    except OSError:
        pytest.skip("this disk takes no such name")
    a = store.take()
    os.unlink(name)
    store.back(a, store.take())
    assert os.path.exists(name)


def test_going_back_writes_nothing_to_the_store(at, store):
    """On a full disk it may be what frees it."""
    a = store.take()
    (at / "f").write_text("fills the disk")
    b = store.take()
    was = store.file.read_bytes()
    store.back(a, b)
    assert store.file.read_bytes() == was and not (at / "f").exists()


@pytest.mark.skipif(os.geteuid() == 0, reason="root may write anywhere")
def test_a_folder_that_the_run_made_read_only(at, store):
    (at / "d").mkdir()
    (at / "d" / "f").write_text("before")
    was, a = look(at), store.take()
    (at / "d" / "f").write_text("mentat")
    (at / "d" / "new").write_text("mentat")
    (at / "d").chmod(0o555)
    store.back(a, store.take())
    assert look(at) == was


def test_what_a_crash_left_is_cleared_away(at, store):
    left = at / ".mentat-undo-0123456789ab"
    left.write_text("half")
    store.take()
    assert left.exists()        # it could be in use
    os.utime(left, (1, 1))
    a = store.take()
    assert not left.exists() and not store.changed(a, store.take())


def test_folders_too_deep_are_refused(at, store):
    fd = os.open(at, os.O_RDONLY)
    for _ in range(1200):
        os.mkdir("d", dir_fd=fd)
        inner = os.open("d", os.O_RDONLY, dir_fd=fd)
        os.close(fd)
        fd = inner
    os.close(fd)
    with pytest.raises(Refused, match="too deep"):
        store.take()
    subprocess.run(["rm", "-rf", at], check=True)


def _change(root, some, rng):
    for p in some:
        f = root / p
        if f.exists() and rng.random() < 0.4:
            f.unlink()
            if f.parent != root and not any(f.parent.iterdir()):
                f.parent.rmdir()
        else:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(rng.randbytes(8))


def _files(root, paths):
    return {p: (root / p).read_bytes() if (root / p).is_file() else None for p in paths}


def test_a_run_goes_back_and_comes_again_file_by_file(at, tmp_path):
    """Random runs of several steps: chosen files alone move, both ways, and what someone changed after the run stays."""
    rng = random.Random(11)
    for n in range(60):
        root, kept = at / str(n), tmp_path / f"kept{n}"
        root.mkdir()
        dirs = ["", "d/", "d/e/", "f/"]
        paths = [d + x for d in dirs for x in "abc"]

        _change(root, rng.sample(paths, 6), rng)
        s, steps, before = Store(root, kept), [], _files(root, paths)
        for _ in range(3):
            a = s.take()
            _change(root, rng.sample(paths, 3), rng)
            steps.append((a, s.take()))
        after = _files(root, paths)
        rows = {r.path: r for r in s.rows(steps, 10_000) if r.path in paths}
        assert rows.keys() == {p for p in paths if before[p] != after[p]}
        assert all(r.at == "now" and (r.was, r.now) == (before[p], after[p]) for p, r in rows.items())
        if not rows:
            continue
        theirs = rng.choice(sorted(rows))
        (root / theirs).parent.mkdir(parents=True, exist_ok=True)
        (root / theirs).write_bytes(b"theirs")
        only = {p for p in rows if rng.random() < 0.6} | {theirs}
        want = {p: b"theirs" if p == theirs else before[p] if p in only else after[p] for p in paths}
        got = s.move(steps, only)
        assert _files(root, paths) == want and got.kept == [theirs] and got.done == sorted(only - {theirs})
        assert {r.path: r.at for r in s.rows(steps) if r.path in paths} == {
            p: "other" if p == theirs else "was" if p in only else "now" for p in rows}
        got = s.move(steps, only, forward=True)
        assert _files(root, paths) == {**after, theirs: b"theirs"} and got.kept == [theirs]


def test_a_run_writes_only_the_files_on_its_list(at, store):
    (at / "a").write_text("1")
    (at / "mine").write_text("1")
    a = store.take()
    (at / "a").write_text("2")
    b = store.take()
    (at / "mine").write_text("2")
    got = store.move([(a, b)], {"a", "mine", "../out", "/etc/passwd", ""})
    assert (got.done, got.kept, got.unsaved) == (["a"], [], [])
    assert (at / "mine").read_text() == "2" and (at / "a").read_text() == "1"


def test_a_file_changed_between_two_steps_of_a_run_stays(at, store):
    (at / "a").write_text("1")
    steps = []
    for text in "24":
        a = store.take()
        (at / "a").write_text(text)
        steps.append((a, store.take()))
        (at / "a").write_text("3") if text == "2" else None
    assert [r.at for r in store.rows(steps)] == ["other"]
    assert store.move(steps, {"a"}).kept == ["a"] and (at / "a").read_text() == "4"


def test_a_folder_goes_back_with_its_files_and_stays_with_someone_elses(at, store):
    a = store.take()
    (at / "new").mkdir()
    (at / "new" / "f").write_text("f")
    (at / "empty").mkdir()
    b = store.take()
    assert [(r.path, r.state) for r in store.rows([(a, b)])] == [("empty", "new"), ("new/f", "new")]
    (at / "new" / "mine").write_text("mine")
    got = store.move([(a, b)], {"new/f"})
    assert (got.done, got.kept) == (["new/f"], []) and [p.name for p in at.rglob("*")].count("mine") == 1
    (at / "new" / "mine").unlink()
    store.move([(a, b)], {"new/f", "empty"})
    assert not list(at.iterdir())
    store.move([(a, b)], {"new/f"}, forward=True)
    assert (at / "new" / "f").read_text() == "f" and not (at / "empty").exists()


@pytest.mark.parametrize("link", [False, True])
def test_a_file_that_became_a_folder_and_a_folder_that_became_a_file_go_back_whole(at, store, link):
    def folder():
        (at / "p" / "sub").mkdir(parents=True)
        (at / "p" / "sub" / "in").write_text("in")
        (at / "p" / "top").write_text("top")
    (at / "p").symlink_to("nowhere") if link else (at / "p").write_text("file")
    file, a = look(at), store.take()
    (at / "p").unlink()
    folder()
    full, b = look(at), store.take()
    for steps, was, now in (([(a, b)], file, full), ([(b, a)], full, file)):
        if look(at) != now:
            store.move([(a, b)], {"p"})
        got = store.move(steps, {"p"})
        assert look(at) == was and got.done == ["p"] and not got.kept
        store.move(steps, {"p"}, forward=True)
        assert look(at) == now


def test_a_folders_rights_are_a_row_of_their_own(at, store):
    (at / "d").mkdir(mode=0o755)
    (at / "d" / "a").write_text("1")
    a = store.take()
    (at / "d" / "a").write_text("2")
    (at / "d").chmod(0o700)
    b = store.take()
    assert [(r.path, r.state) for r in store.rows([(a, b)])] == [("d", "edited"), ("d/a", "edited")]
    store.move([(a, b)], {"d/a"})
    assert (at / "d").stat().st_mode & 0o777 == 0o700 and (at / "d" / "a").read_text() == "1"
    store.move([(a, b)], {"d/a"}, forward=True)
    store.move([(a, b)], {"d"})
    assert (at / "d").stat().st_mode & 0o777 == 0o755 and (at / "d" / "a").read_text() == "2"


def test_what_is_too_big_is_named_and_left_alone(at, store, monkeypatch):
    monkeypatch.setattr(undostore, "MOST_FILE", 10)
    (at / "a").write_text("1")
    a = store.take()
    (at / "a").write_text("x" * 20)
    b = store.take()
    assert [(r.path, r.at) for r in store.rows([(a, b)], 100)] == [("a", "big")]
    got = store.move([(a, b)], {"a"})
    assert got.unsaved == ["a"] and not got.done and (at / "a").stat().st_size == 20
