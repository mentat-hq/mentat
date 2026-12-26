"""Setup and update install what the sandbox needs (boxsetup.py). Nothing is installed here: a stand-in runs the commands."""
import types

import pytest

from mentat import approvals, boxsetup, cli, offline, sietch, skipped
from mentat.boxsetup import install


@pytest.fixture
def pc(monkeypatch, tmp_path):
    """A Linux computer without bubblewrap. `works`: whether it starts once it is there."""
    it = types.SimpleNamespace(ran=[], has={"apt-get"}, works=True, tty=True, offline=False, stop=None, dry_run=False, root=False)

    def run(cmd, check=True):
        it.ran.append(" ".join(cmd))
        if it.stop:
            raise it.stop
        if "install" in cmd:
            it.has.add("bwrap")
    it.run = run
    monkeypatch.setattr(sietch.shutil, "which", lambda x: f"/usr/bin/{x}" if x in it.has else None)
    monkeypatch.setattr(approvals, "_BWRAP_OK", {})
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: "bwrap" in it.has and it.works)
    monkeypatch.setattr(boxsetup.sys, "platform", "linux")
    monkeypatch.setattr(boxsetup.sys, "stdin", types.SimpleNamespace(isatty=lambda: it.tty))
    monkeypatch.setattr(boxsetup, "sudo_prefix", lambda non_interactive=False: [] if it.root else ["sudo", "-n"] if non_interactive else ["sudo"])
    monkeypatch.setattr(offline, "is_on", lambda: it.offline)
    monkeypatch.setenv("HOME", str(tmp_path))
    return it


def test_it_is_installed_only_when_missing(pc):
    assert install(pc) == "" and pc.ran == ["sudo apt-get update -q", "sudo apt-get install -y bubblewrap"]
    assert install(pc) == "" and len(pc.ran) == 2 and not boxsetup._declined().exists()


def test_fedora_and_others(pc):
    pc.has = {"dnf"}
    assert install(pc) == "" and pc.ran == ["sudo dnf install -y bubblewrap"]
    pc.has, pc.ran = set(), []
    assert "Install the package bubblewrap" in install(pc) and not pc.ran


def test_an_update_from_the_panel_never_waits_for_a_password(pc):
    pc.tty = False
    assert install(pc, asked=False) == "" and pc.ran == ["sudo -n apt-get install -y bubblewrap"]
    pc.has, pc.ran, pc.root, pc.tty = {"apt-get"}, [], True, True  # setup from Windows, or a container: no password at all
    assert install(pc, asked=False) == "" and pc.ran == ["apt-get update -q", "apt-get install -y bubblewrap"]
    pc.has, pc.stop = {"apt-get"}, OSError("no network")
    assert install(pc, asked=False) and not boxsetup._declined().exists()  # nobody said no


@pytest.mark.parametrize("stop", [KeyboardInterrupt(), OSError("no sudo")])
def test_a_no_is_asked_once(pc, stop):
    pc.stop = stop
    assert "mentat sietch on" in install(pc, asked=False) and len(pc.ran) == 1
    assert "mentat sietch on" in install(pc, asked=False) and len(pc.ran) == 1  # the next update
    assert "wasn't installed" in install(pc)  # not once more the command that just failed
    pc.stop = None
    assert install(pc) == "" and not boxsetup._declined().exists()


def test_a_system_that_blocks_it_is_left_as_it_is(pc):
    pc.works = False
    why = install(pc)
    assert "bubblewrap" in why and "sietch on" not in why and not [c for c in pc.ran if "apparmor" in c or "sysctl" in c]
    pc.ran.clear()
    assert install(pc) == why and not pc.ran


def test_offline_or_another_system_installs_nothing(pc, monkeypatch):
    pc.offline = True
    assert "Install the package" in install(pc) and not pc.ran
    pc.offline = False
    monkeypatch.setattr(boxsetup.sys, "platform", "darwin")
    assert "Linux" in install(pc) and not pc.ran


def test_a_dry_run_only_shows_the_commands(pc):
    pc.dry_run, pc.stop = True, None
    assert install(pc) == "" and pc.ran and not boxsetup._declined().exists()


def test_an_update_is_not_a_question(pc, monkeypatch):
    seen = []
    monkeypatch.setattr(boxsetup, "install", lambda r, asked=True: seen.append(asked) or "")
    monkeypatch.setattr(cli, "ensure_defaults", lambda r: 1)
    cli._models_after_update(pc)
    assert seen == [False]


def test_the_same_words_everywhere(pc, monkeypatch, capsys):
    said = []
    monkeypatch.setattr(boxsetup, "install", install)
    skipped.unboxed(types.SimpleNamespace(info=said.append))
    assert said[0].endswith("mentat sietch on") and sietch.missing() in said[0]
    pc.stop = OSError("no sudo")
    monkeypatch.setattr(cli, "Runner", lambda: pc)
    assert cli.main(["sietch", "on"]) == 1 and "Sandbox off. The package" in capsys.readouterr().out
    pc.stop = None
    assert cli.main(["sietch", "on"]) == 0 and boxsetup.ON in capsys.readouterr().out
