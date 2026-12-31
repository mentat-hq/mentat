"""Tests for live `mentat --json` daemon registry and idle-only update restart (#577)."""

from __future__ import annotations

import argparse
import importlib.metadata
import io
import json
import os
import queue
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from mentat import agent, cli, daemons


def test_register_unregister_and_dead_pid_pruning(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MENTAT_CACHE_DIR", str(tmp_path))
    cur = {"version": "0.2.0", "commit": "newsha1"}

    # Dead PID file should be pruned, corrupt JSON should be pruned, own PID ignored.
    dead_pid = 999998
    live_stale_pid = 424242
    live_fresh_pid = 434343
    own_pid = os.getpid()

    daemons.register(tmp_path / "dead", {"version": "0.1.0", "commit": "oldsha1"}, pid=dead_pid)
    daemons.register(tmp_path / "stale", {"version": "0.1.0", "commit": "oldsha1"}, pid=live_stale_pid)
    daemons.register(tmp_path / "fresh", cur, pid=live_fresh_pid)
    daemons.register(tmp_path / "self", {"version": "0.1.0", "commit": "oldsha1"}, pid=own_pid)
    corrupt = daemons.daemons_dir() / "corrupt.json"
    corrupt.write_text("{not json", encoding="utf-8")

    monkeypatch.setattr(daemons, "pid_alive", lambda pid: pid in {live_stale_pid, live_fresh_pid, own_pid})

    stale = daemons.stale_daemons(cur)
    assert [s["pid"] for s in stale] == [live_stale_pid]
    assert not (daemons.daemons_dir() / f"{dead_pid}.json").exists()
    assert not corrupt.exists()
    assert (daemons.daemons_dir() / f"{live_stale_pid}.json").is_file()
    assert (daemons.daemons_dir() / f"{live_fresh_pid}.json").is_file()
    assert (daemons.daemons_dir() / f"{own_pid}.json").is_file()

    daemons.unregister(live_stale_pid)
    assert not (daemons.daemons_dir() / f"{live_stale_pid}.json").exists()
    daemons.unregister(own_pid)
    assert not (daemons.daemons_dir() / f"{own_pid}.json").exists()


def test_is_stale_version_and_commit_comparisons(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MENTAT_CACHE_DIR", str(tmp_path))

    # No stamp on disk -> not stale
    assert daemons.is_stale({"version": "0.1.0", "commit": "abc"}) is False

    # Both have commits -> commit comparison wins over version
    assert daemons.is_stale(
        {"version": "0.1.0", "commit": "aaa"},
        {"version": "0.1.0", "commit": "bbb"},
    ) is True
    assert daemons.is_stale(
        {"version": "0.1.0", "commit": "aaa"},
        {"version": "0.2.0", "commit": "aaa"},
    ) is False

    # Missing commit on either side -> falls back to version comparison
    assert daemons.is_stale(
        {"version": "0.1.0", "commit": ""},
        {"version": "0.2.0", "commit": ""},
    ) is True
    assert daemons.is_stale(
        {"version": "0.2.0", "commit": ""},
        {"version": "0.2.0", "commit": ""},
    ) is False

    # Daemon with empty version and commit -> not stale
    assert daemons.is_stale(
        {"version": "", "commit": ""},
        {"version": "0.2.0", "commit": "bbb"},
    ) is False

    # Non-prod channels (dev, editable) are never stale against prod's stamp
    prod_stamp = {"version": "0.2.0", "commit": "bbb", "channel": "prod"}
    assert daemons.is_stale(
        {"version": "0.1.0", "commit": "aaa", "channel": "dev"},
        prod_stamp,
    ) is False
    assert daemons.is_stale(
        {"version": "0.1.0", "commit": "", "channel": "editable"},
        prod_stamp,
    ) is False


def test_cmd_update_writes_stamp_and_warns_without_killing(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setenv("MENTAT_CACHE_DIR", str(tmp_path))

    stale_pid = 424242
    daemons.register(tmp_path / "proj", {"version": "0.1.0", "commit": "oldsha123", "channel": "prod"}, pid=stale_pid)

    monkeypatch.setattr(
        daemons,
        "current_build",
        lambda: {"version": "0.2.0", "commit": "newsha456", "channel": "prod"},
    )
    monkeypatch.setattr(daemons, "pid_alive", lambda pid: pid == stale_pid)

    kill_calls: list[tuple[int, int]] = []
    real_kill = os.kill
    monkeypatch.setattr(os, "kill", lambda pid, sig: kill_calls.append((pid, sig)) or real_kill(pid, sig))

    monkeypatch.setattr(cli, "detect", lambda: SimpleNamespace(os="linux"))

    rc = cli.cmd_update(argparse.Namespace(dry_run=False, ext_only=True, back=False))
    assert rc == 0
    assert daemons.read_installed_stamp() == {
        "version": "0.2.0",
        "commit": "newsha456",
        "channel": "prod",
    }
    out = capsys.readouterr().out
    assert str(stale_pid) in out
    assert "older version" in out
    assert kill_calls == []


def test_cmd_update_dry_run_does_not_write_stamp(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MENTAT_CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(
        daemons,
        "current_build",
        lambda: {"version": "0.2.0", "commit": "newsha456", "channel": "prod"},
    )

    monkeypatch.setattr(cli, "detect", lambda: SimpleNamespace(os="linux"))

    rc = cli.cmd_update(argparse.Namespace(dry_run=True, ext_only=True, back=False))
    assert rc == 0
    assert not daemons.stamp_path().exists()
    assert daemons.read_installed_stamp() is None


def test_should_exit_for_update_only_when_completely_idle(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MENTAT_CACHE_DIR", str(tmp_path))
    my_build = {"version": "0.1.0", "commit": "oldsha"}
    daemons.write_installed_stamp({"version": "0.2.0", "commit": "newsha"})

    def make_state():
        a = SimpleNamespace(incognito=False, busy=False, runs_pending=0)
        ui = SimpleNamespace(waiting={}, _q=queue.Queue())
        orch = SimpleNamespace(busy=False)
        return a, ui, orch

    a, ui, orch = make_state()
    assert daemons.should_exit_for_update(my_build, a, ui, orch) is True

    a, ui, orch = make_state()
    a.busy = True
    assert daemons.should_exit_for_update(my_build, a, ui, orch) is False

    a, ui, orch = make_state()
    orch.busy = True
    assert daemons.should_exit_for_update(my_build, a, ui, orch) is False

    a, ui, orch = make_state()
    ui.waiting = {"req-1": object()}
    assert daemons.should_exit_for_update(my_build, a, ui, orch) is False

    a, ui, orch = make_state()
    a.runs_pending = 1
    assert daemons.should_exit_for_update(my_build, a, ui, orch) is False

    a, ui, orch = make_state()
    a.incognito = True
    assert daemons.should_exit_for_update(my_build, a, ui, orch) is False

    a, ui, orch = make_state()
    ui._q.put({"type": "task", "text": "hello"})
    assert daemons.should_exit_for_update(my_build, a, ui, orch) is False

    a, ui, orch = make_state()
    a.steer = "follow up"
    assert daemons.should_exit_for_update(my_build, a, ui, orch) is False

    a, ui, orch = make_state()
    orch.pending_steer = "redirect"
    assert daemons.should_exit_for_update(my_build, a, ui, orch) is False

    a, ui, orch = make_state()
    ui.chat_rules = {"bash:ls"}
    assert daemons.should_exit_for_update(my_build, a, ui, orch) is False

    a, ui, orch = make_state()
    ui.ssh_rules = [{"host": "loki", "kind": "prefix", "rule": "docker restart"}]
    assert daemons.should_exit_for_update(my_build, a, ui, orch) is False

    a, ui, orch = make_state()
    ui.edit_pending = True
    assert daemons.should_exit_for_update(my_build, a, ui, orch) is False

    a, ui, orch = make_state()
    ui._q.put({"type": "task", "text": "queued"})
    assert daemons.should_exit_for_update(my_build, a, ui, orch) is False


def test_poll_interval_validation(monkeypatch):
    for bad in ("off", "abc", "0", "-1", "nan", "inf"):
        monkeypatch.setenv("MENTAT_DAEMON_POLL_S", bad)
        assert daemons.poll_interval() is None

    monkeypatch.setenv("MENTAT_DAEMON_POLL_S", "2.5")
    assert daemons.poll_interval() == 2.5


def test_json_repl_exits_cleanly_when_updated_while_idle(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MENTAT_CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("MENTAT_DAEMON_POLL_S", "0.05")
    monkeypatch.setattr(
        daemons,
        "current_build",
        lambda: {"version": "0.1.0", "commit": "oldsha", "channel": "prod"},
    )

    rfd, wfd = os.pipe()
    inp = os.fdopen(rfd, "r")
    feed = os.fdopen(wfd, "w")
    out = io.StringIO()
    ui = agent.JsonUI(inp=inp, out=out)
    a = agent.Agent(tmp_path, "m", ui)

    result: list[int] = []

    def run():
        result.append(agent.json_repl(a, inp=inp))

    th = threading.Thread(target=run, daemon=True)
    th.start()

    try:
        pid_file = tmp_path / "daemons" / f"{os.getpid()}.json"
        deadline = time.time() + 5.0
        while time.time() < deadline:
            if pid_file.is_file() and '"type": "ready"' in out.getvalue():
                break
            time.sleep(0.02)
        assert pid_file.is_file()

        daemons.write_installed_stamp({"version": "0.2.0", "commit": "newsha", "channel": "prod"})
        th.join(5.0)
        assert not th.is_alive()
    finally:
        for f in (feed, inp):
            try:
                f.close()
            except OSError:
                pass

    assert result == [0]
    events = [json.loads(line) for line in out.getvalue().splitlines() if line.strip()]
    assert any(
        e.get("type") == "info"
        and e.get("text") == "(mentat updated on disk; restarting idle backend)"
        for e in events
    )
    assert not (tmp_path / "daemons" / f"{os.getpid()}.json").exists()


def _installed_as(monkeypatch, direct_url):
    """Fake how mentat was installed: direct_url.json's content, None without one, or an exception to raise."""
    def distribution(name):
        assert name == "mentat"
        if isinstance(direct_url, Exception):
            raise direct_url
        raw = None if direct_url is None else json.dumps(direct_url)
        return SimpleNamespace(read_text=lambda f: raw if f == "direct_url.json" else None)

    monkeypatch.setattr(importlib.metadata, "distribution", distribution)


def test_a_release_wheel_restarts_after_an_update_like_a_git_install(monkeypatch):
    url = "https://github.com/mentat-hq/mentat/releases/download/v0.2.9/mentat-0.2.9-py3-none-any.whl"
    _installed_as(monkeypatch, {"url": url, "archive_info": {}})
    monkeypatch.setattr(daemons, "__version__", "0.2.9")
    build = daemons.current_build()
    assert build["channel"] == "prod"
    assert daemons.is_stale(build, {"version": "0.2.10", "commit": "bbb", "channel": "prod"})


@pytest.mark.parametrize("direct_url, channel", [
    ({"url": "file:///src/mentat", "dir_info": {"editable": True}}, "editable"),
    (importlib.metadata.PackageNotFoundError("mentat"), "editable"),
    ({"url": "file:///tmp/mentat-0.2.9-py3-none-any.whl", "archive_info": {}}, "prod"),  # offline package
    (None, "prod"),
    ({"url": "https://github.com/mentat-hq/mentat", "vcs_info": {"vcs": "git", "commit_id": "abc"}}, "prod"),
])
def test_only_a_checkout_counts_as_editable(monkeypatch, direct_url, channel):
    _installed_as(monkeypatch, direct_url)
    assert daemons.current_build()["channel"] == channel


@pytest.mark.parametrize("newest, dry_run", [("0.2.9", False), ("0.2.8", False), ("0.2.9", True)])
def test_update_on_the_newest_release(tmp_path, monkeypatch, capsys, newest, dry_run):
    monkeypatch.setenv("MENTAT_CACHE_DIR", str(tmp_path))
    ran, repaired = [], []
    monkeypatch.setattr(cli, "__version__", "0.2.9")
    monkeypatch.setattr(cli, "detect", lambda: SimpleNamespace(os="linux"))
    monkeypatch.setattr("shutil.which", lambda name, path="": name)
    monkeypatch.setattr(cli.offline, "is_on", lambda: False)
    monkeypatch.setattr(cli.release, "newest", lambda: (newest, "0" * 64))
    monkeypatch.setattr(cli, "_models_after_update", lambda r: None)
    monkeypatch.setattr(cli, "setup_app", lambda r, m, quiet: repaired.append(r.dry_run))
    monkeypatch.setattr(cli.Runner, "run", lambda self, cmd, **kw: ran.append(cmd))
    monkeypatch.setattr(daemons, "current_build", lambda: {"version": "0.2.9", "commit": "abc", "channel": "prod"})
    assert cli.cmd_update(argparse.Namespace(dry_run=dry_run, ext_only=False, back=False)) == 0
    assert repaired == [dry_run]
    if dry_run:  # it never asks for the newest release, and changes nothing
        assert ran[0][:3] == ["uv", "tool", "install"] and not daemons.stamp_path().exists()
    else:
        assert ran == [] and "already up to date" in (said := capsys.readouterr().out)
        assert ("This one, 0.2.9, is newer than the last release, 0.2.8." in said) == (newest == "0.2.8")
        assert daemons.read_installed_stamp()["commit"] == "abc"  # idle older backends restart


def test_a_stamp_from_before_the_start_restarts_nobody(tmp_path, monkeypatch):
    """Update to 0.2.9, then the offline package of 0.2.10: that writes no stamp, and must not restart for good."""
    monkeypatch.setenv("MENTAT_CACHE_DIR", str(tmp_path))
    mine = {"version": "0.2.10", "commit": "", "channel": "prod"}
    idle = SimpleNamespace()
    daemons.write_installed_stamp({"version": "0.2.9", "commit": "", "channel": "prod"})
    monkeypatch.setattr(daemons, "_STARTED", time.time() + 5)
    assert not daemons.should_exit_for_update(mine, idle, idle)
    monkeypatch.setattr(daemons, "_STARTED", time.time() - 5)
    assert daemons.should_exit_for_update(mine, idle, idle)
