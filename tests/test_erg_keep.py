"""Secrets of a sign-in (src/mentat/erg/keep.py), against a stand-in for secret-tool, and against the real one where a store answers."""
import os
import time

import pytest

from mentat.erg import keep

STORE = os.environ.get("MENTAT_TEST_STORE", "")  # read here, since each test starts without mentat's variables
NAME, SECRET = "snowflake acme token", 'S3cr"et\r\nä'
# As GNOME Keyring: clear says nothing about a locked store, lookup asks to unlock it
TOOL = """#!/usr/bin/env python3
import pathlib, sys, time
here = pathlib.Path(__file__).parent
with open(here / "calls", "a") as f: f.write(" ".join(sys.argv[1:]) + "\\n")
if (here / "slow").exists(): time.sleep(20)
if (here / "locked").exists():
    if sys.argv[1] == "clear": sys.exit(1)
    (here / "locked").unlink()
file = here / ("kept " + sys.argv[-1])
if sys.argv[1] == "store": file.write_bytes(sys.stdin.buffer.read())
elif sys.argv[1] == "clear": file.unlink(missing_ok=True)
elif file.exists(): sys.stdout.buffer.write(file.read_bytes())
else: sys.exit(1)
"""


@pytest.fixture(autouse=True)
def tool(tmp_path, monkeypatch, request):
    monkeypatch.setattr(keep, "_known", {})
    monkeypatch.setattr(keep, "_again", 0.0)
    if request.node.name == "test_a_real_store":
        return monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", STORE)
    monkeypatch.setattr(keep, "_PLACES", str(tmp_path))
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/run/user/1000/bus,guid=1")
    (tmp_path / "secret-tool").write_text(TOOL)
    (tmp_path / "secret-tool").chmod(0o755)
    return tmp_path


def again():
    """As after a new start of mentat."""
    keep._known.clear()


def test_a_secret_is_there_after_a_new_start_and_in_no_command(tool):
    keep.put(NAME, SECRET)
    again()
    assert keep.find(NAME) == SECRET and keep.find("snowflake other token") is None
    keep.drop(NAME, SECRET)
    assert keep.find(NAME) is None
    again()
    assert keep.find(NAME) is None
    calls = (tool / "calls").read_text()
    assert "S3cr" not in calls and "acme" not in calls


def test_a_refused_one_goes_from_a_locked_store_too(tool):
    keep.put(NAME, SECRET)
    (tool / "locked").touch()
    keep.drop(NAME, SECRET)
    assert keep.find(NAME) is None


@pytest.mark.parametrize("known", ["old", "new"])
def test_a_refused_one_leaves_the_newer_one_of_another_window_or_chat(tool, known):
    keep.put(NAME, "new")
    keep._known[NAME] = known
    keep.drop(NAME, "old")
    assert keep.find(NAME) == "new"


def test_a_store_that_never_answers_is_waited_for_once(tool, monkeypatch):
    monkeypatch.setattr(keep, "_WAIT", 1)
    (tool / "slow").touch()
    start = time.monotonic()
    assert keep.find(NAME) is None
    keep.put(NAME, SECRET)
    assert keep.find(NAME) == SECRET
    keep.drop(NAME, SECRET)
    assert keep.find(NAME) is None and time.monotonic() - start < 10 and len((tool / "calls").read_text().splitlines()) == 1
    (tool / "slow").unlink()
    monkeypatch.setattr(keep, "_again", 0.0)  # the pause is over
    keep.put(NAME, SECRET)
    again()
    assert keep.find(NAME) == SECRET


@pytest.mark.parametrize("bus", [None, "", "unix:abstract=/tmp/dbus-x,guid=1", "unix:path=/run/user/1000/bus;unix:abstract=/tmp/dbus-x", "unix:path=/home/me/bus", "unix:path=/run/../home/me/bus", "no program"])
def test_without_a_store_that_the_sandbox_hides_it_is_known_until_mentat_ends(tool, monkeypatch, bus):
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    if bus == "no program":
        (tool / "secret-tool").unlink()
    elif bus is None:
        monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS")
    else:
        monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", bus)
    keep.put(NAME, SECRET)
    assert keep.find(NAME) == SECRET and not (tool / "calls").exists()
    again()
    assert keep.find(NAME) is None


def test_the_usual_place_of_the_bus_counts(tool, monkeypatch):
    monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS")
    monkeypatch.setenv("XDG_RUNTIME_DIR", "/run/user/1000")
    keep.put(NAME, SECRET)
    again()
    assert keep.find(NAME) == SECRET


@pytest.mark.skipif(not STORE, reason="only where MENTAT_TEST_STORE is the DBUS_SESSION_BUS_ADDRESS of a real store")
def test_a_real_store():
    name = "mentat's own test"
    try:
        keep.put(name, SECRET)
        again()
        assert keep.find(name) == SECRET
    finally:
        keep.drop(name, SECRET)
    assert keep.find(name) is None
