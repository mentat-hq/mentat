"""Try a PR in Settings (src/mentat/webtry.py): with a stand-in for `mentat try` and for the tried one's page."""
import json
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from mentat import devchannel, tui, webtry
from test_webhost import host, until  # noqa: F401  (host is a fixture)

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="mentat's page runs on Linux and WSL")

# Called as `python -P -m mentat try WORD --json`. 8 is merged, 9 takes long, 10's page fails.
TRY = """#!/bin/sh
echo "$5" >> {home}/asked
case "$5" in
  --list) echo '{{"prs": [{{"number": 7}}, {{"number": 8}}, {{"number": 9}}, {{"number": 10}}], "current": {{"pr": 9}}}}';;
  8) echo '{{"error": "PR 8 is merged"}}';;
  9) exec sleep 30;;
  *) at={dev}/$5; mkdir -p $at/venv/bin; cp {home}/page $at/venv/bin/mentat
     echo "a warning"; echo '{{"current": {{"sha": "s'$5'", "label": "'$5'", "cli": "'$at'/venv/bin/mentat"}}}}';;
esac
"""
PAGE = """#!/usr/bin/env python3
import fcntl, pathlib, signal, sys, time
at = pathlib.Path(__file__).parents[2]
with open({log!r}, "a") as log: log.write(" ".join(sys.argv[1:]) + "\\n")
if at.name == "10": sys.exit("  [fail] no port is free")
lock = open(at / "web.lock", "a")
try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError: sys.exit(0)
signal.signal(signal.SIGINT, lambda *_: sys.exit(0))
assert not (at / "web.sock").exists()
(at / "web.sock").touch()
time.sleep(60)
"""


@pytest.fixture
def tries(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    dev = devchannel.dev_dir()
    dev.mkdir(parents=True)
    (tmp_path / "page").write_text(PAGE.format(log=str(tmp_path / "log")))
    (tmp_path / "python").write_text(TRY.format(home=tmp_path, dev=dev))
    for name in ("page", "python"):
        (tmp_path / name).chmod(0o755)
    monkeypatch.setattr(webtry, "sys", SimpleNamespace(executable=str(tmp_path / "python")))
    made = []

    def another():
        said = []
        t = webtry.Tries(SimpleNamespace(engine=SimpleNamespace(work={})), said.append)
        t.said, t.home, t.another = said, tmp_path, another
        made.append(t)
        return t
    yield another()
    for t in made:
        t.close()


def go(t, *refs, **m):
    """What it answers. `refs`: try these, with the list loaded first."""
    for ref in refs:
        if not t.known:
            go(t, type="pr_list")
        m = {"type": "pr_try", "ref": ref}
    n = len(t.said)
    t.handle(m)
    until(lambda: len(t.said) > n)
    return t.said[n]


def asked(t):
    return (t.home / "asked").read_text().split()


def test_one_runs_until_another_is_tried(tries):
    assert go(tries, type="pr_list")["current"] == {}  # 9 was tried last, but it doesn't run
    assert go(tries, "7")["current"]["label"] == "7"
    first = tries.proc
    assert go(tries, type="pr_list")["current"]["label"] == "7"
    assert "error" not in go(tries, "7") and tries.proc is first and first.poll() is None  # only its window once more
    demo = tries.home / "mentat-dev-demo"
    assert (tries.home / "log").read_text() == f"web --dir {demo}\n" * 2
    assert go(tries, "main")["current"]["label"] == "main"
    assert first.poll() is not None and tries.proc.poll() is None


def test_it_gets_a_demo_project_of_its_own(tries):
    folder = webtry.project()
    assert folder != tries.home / "mentat-demo" and tui.is_trusted(folder.resolve()) and "demo --reset" not in (folder / "TRY.md").read_text()
    assert not list(tries.home.rglob("prefill.json"))  # the message that waits for ~/mentat-demo stays
    (folder / "TRY.md").write_text("mine")
    assert (webtry.project() / "TRY.md").read_text() == "mine"


def test_stop_ends_it_and_the_page_hears_so(tries):
    go(tries, "7")
    assert go(tries, type="pr_stop") == {"type": "pr_done", "current": {}, "busy": ""} and tries.proc.poll() is not None


def test_stop_ends_an_install_first_and_then_the_one_that_runs(tries):
    go(tries, "7")
    tries.handle({"type": "pr_try", "ref": "9"})
    until(lambda: "9" in asked(tries) and "try" in tries.jobs)
    assert go(tries, type="pr_try", ref="8")["busy"] == "9"  # one at a time
    said = go(tries, type="pr_stop")
    assert said["ref"] == "9" and said["current"]["label"] == "7" and not said["busy"]
    assert go(tries, type="pr_stop")["current"] == {}


def test_a_slow_end_leaves_the_next_ones_pid(tries):
    go(tries, "7")
    webtry._pid().write_text("12345")
    tries._end_page()
    assert webtry._pid().read_text() == "12345"


def test_your_own_mentat_does_not_open_the_demo_of_a_tried_one(tries):
    from mentat import webhost, webstate
    mine = tries.home / "mine"
    mine.mkdir()
    tui.remember_trust(mine)
    webstate.State().opened(mine)
    webstate.State().project(webtry.project(), last=int(time.time()) + 9, gone=False)  # as one from an older branch notes it
    assert webhost.last_project() == [mine]


@pytest.mark.parametrize("end", ["stop", "close"])
def test_an_install_can_be_ended(tries, end):
    go(tries, type="pr_list")
    tries.handle({"type": "pr_try", "ref": "9"})
    until(lambda: "try" in tries.jobs and "9" in asked(tries))
    assert go(tries, type="pr_list")["busy"] == "9"  # a page that loads again shows it
    job = tries.jobs["try"]
    getattr(tries, end)()
    until(lambda: not tries.busy and tries.said[-1]["type"] == "pr_done")
    assert job.poll() is not None and tries.said[-1] == {"type": "pr_done", "ref": "9", "current": {}, "busy": ""}


def test_an_install_that_hangs_ends_by_itself(tries, monkeypatch):
    monkeypatch.setattr(webtry, "INSTALL", 0.3)
    assert "took more than" in go(tries, "9")["error"] and not tries.busy and not tries.jobs


def test_the_end_of_the_page_ends_it(tries):
    go(tries, "7")
    tries.close()
    assert tries.proc.poll() is not None
    tries.handle({"type": "pr_try", "ref": "7"})
    time.sleep(0.1)
    assert asked(tries) == ["--list", "7"]


def test_what_does_not_work_is_said(tries):
    assert go(tries, "8")["error"] == "PR 8 is merged"
    assert go(tries, "10")["error"] == "Its page didn't open: no port is free"
    tries.host.engine.work = {"update": None}
    assert "update" in go(tries, "7")["error"] and "update" in go(tries, type="pr_list")["error"]
    assert asked(tries) == ["--list", "8", "10"] and not tries.busy


def test_only_what_the_list_shows_is_tried(tries):
    for ref in ("--all", "back", "7; ls", "", 7, None, "7"):  # no list yet
        assert go(tries, type="pr_try", ref=ref)["error"] == "Refresh the list"
    go(tries, type="pr_list")
    assert go(tries, type="pr_try", ref="11")["error"] == "Refresh the list" and asked(tries) == ["--list"]


def test_one_that_outlived_a_killed_mentat_is_ended(tries):
    go(tries, "7")
    left = tries.proc
    threading.Thread(target=left.wait, daemon=True).start()  # as init does for one without a parent
    new = tries.another()
    go(new, type="pr_list")
    until(lambda: left.returncode is not None)
    stranger = subprocess.Popen(["sleep", "30"], start_new_session=True)
    webtry._pid().write_text(str(stranger.pid))  # its number belongs to another program now
    try:
        go(tries.another(), type="pr_list")
        assert stranger.poll() is None
    finally:
        stranger.kill()
        stranger.wait()


def test_a_socket_left_by_a_killed_one_is_not_taken_for_its_page(tries):
    at = devchannel.dev_dir() / "7"
    at.mkdir()
    (at / "web.sock").touch()
    assert "error" not in go(tries, "7") and tries.proc.poll() is None  # the stand-in fails when it finds one


def test_the_real_program_answers(tries, monkeypatch):
    monkeypatch.setattr(webtry, "sys", sys)
    assert tries.ask("list", 60, "--status") == {"current": {}} and devchannel.is_me() is False


def test_settings_passes_it_on_unless_this_is_a_tried_one(host, monkeypatch):  # noqa: F811
    got, ended, tries = [], [], host.settings.tries
    monkeypatch.setattr(tries, "handle", got.append)
    monkeypatch.setattr(tries, "close", lambda: ended.append(1))

    def rows():
        host.page.clear()
        host.on_message({"type": "settings", "msg": {"type": "ready"}})
        until(lambda: any('"state"' in json.dumps(m) for m in host.page))
        return json.dumps(host.page)
    for me in (False, True):
        monkeypatch.setattr(devchannel, "is_me", lambda me=me: me)
        host.on_message({"type": "settings", "msg": {"type": "pr_list"}})
        assert ("action:try_pr" in rows()) is not me
    assert got == [{"type": "pr_list"}]
    host.close()
    assert ended


def test_an_update_waits_for_an_install(host, monkeypatch):  # noqa: F811
    host.settings.tries.busy = "7"
    host.engine.start("update", "Updating", ["update"], lambda *_: None)
    assert not host.engine.work and any("Try a PR" in str(m.get("text")) for m in host.page)
