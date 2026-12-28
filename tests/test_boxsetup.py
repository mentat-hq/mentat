"""Setup and update install what the sandbox needs (boxsetup.py). Nothing is installed here: a stand-in runs the commands."""
import types
from pathlib import Path

import pytest

from mentat import approvals, boxsetup, cli, offline, sietch, skipped
from mentat.boxsetup import install


@pytest.fixture
def pc(monkeypatch, tmp_path):
    """A Linux computer without bubblewrap. `works`: whether it starts once it is there."""
    it = types.SimpleNamespace(ran=[], has={"apt-get"}, works=True, tty=True, offline=False, stop=None, dry_run=False, root=False, gap="")

    def run(cmd, check=True, **said):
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
    monkeypatch.setattr(sietch, "gap", lambda: sietch.missing() or it.gap)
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


@pytest.fixture
def ubuntu(pc, monkeypatch, tmp_path):
    """Ubuntu 24.04: bubblewrap is there and blocked until the rule is."""
    rule = tmp_path / "bwrap-userns-restrict"
    pc.has, pc.answers, pc.helps, pc.asked = {"apt-get", "bwrap", "apparmor_parser"}, [""], True, 0
    monkeypatch.setattr(sietch, "PROFILE", str(rule))
    monkeypatch.setattr(sietch, "blocked", lambda: not rule.exists())
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: rule.exists() and pc.helps)

    def run(cmd, check=True, input=None, **said):
        pc.ran.append(" ".join(cmd))
        if cmd[0] == "sh":
            (Path(cmd[-1]) / "usr/share/apparmor/extra-profiles").mkdir(parents=True)
            pc.make(Path(cmd[-1]) / "usr/share/apparmor/extra-profiles" / rule.name)
        elif "rm -f" in cmd[-3]:
            rule.unlink(missing_ok=True), Path(f"{rule}~").unlink(missing_ok=True)
        else:
            (Path(f"{rule}~") if pc.between else rule).write_text(input)
        if len(pc.ran) == pc.ctrl_c:
            raise KeyboardInterrupt
        return types.SimpleNamespace(returncode=0)
    pc.make, pc.ctrl_c, pc.between = lambda f: f.write_text("profile bwrap"), 0, False

    def answer(q):
        pc.asked += 1
        return pc.answers.pop(0)
    pc.run = run
    monkeypatch.setattr("builtins.input", answer)
    return pc


def test_ubuntu_24_asks_and_yes_is_the_default(ubuntu, capsys):
    assert install(ubuntu) == "" and ubuntu.asked == 1 and len(ubuntu.ran) == 2 and Path(sietch.PROFILE).read_text() == "profile bwrap"
    said = capsys.readouterr().out
    assert "security setting" in said and "Flatpak" in said and "To undo it: sudo apparmor_parser -R" in said


def test_a_no_changes_nothing(ubuntu):
    ubuntu.answers = ["n"]
    assert "mentat sietch on" in install(ubuntu) and not ubuntu.ran


def test_nobody_to_answer_changes_nothing(ubuntu):
    assert "mentat sietch on" in install(ubuntu, asked=False)  # an update
    ubuntu.tty = False
    assert "mentat sietch on" in install(ubuntu)
    ubuntu.tty = True
    assert "mentat sietch on" in install(ubuntu, question=False)  # setup --yes
    ubuntu.offline = True
    assert "downloads are off" in install(ubuntu) and not ubuntu.asked and not ubuntu.ran


def test_a_rule_that_does_not_help_goes_again(ubuntu):
    ubuntu.helps = False
    assert "taken back" in install(ubuntu) and not Path(sietch.PROFILE).exists() and "-R" in ubuntu.ran[-1]


@pytest.mark.parametrize("at, helps", [(1, True), (2, True), (2, False), (3, False)])
def test_ctrl_c_leaves_nothing_half_done(ubuntu, at, helps):
    ubuntu.ctrl_c, ubuntu.helps = at, helps
    assert bool(install(ubuntu)) != (at == 2 and helps) and Path(sietch.PROFILE).exists() == (at == 2 and helps)


def test_ctrl_c_between_loading_and_naming_takes_it_back(ubuntu, monkeypatch):
    ubuntu.ctrl_c, ubuntu.between, half = 2, True, Path(f"{sietch.PROFILE}~")
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: half.exists())  # loaded: the sandbox starts
    assert "taken back" in install(ubuntu) and not half.exists() and not Path(sietch.PROFILE).exists()


def test_a_link_in_the_download_is_not_followed(ubuntu, tmp_path):
    (tmp_path / "private").write_text("made up")
    ubuntu.make = lambda f: f.symlink_to(tmp_path / "private")
    assert "couldn't be downloaded" in install(ubuntu) and not Path(sietch.PROFILE).exists()


def test_an_update_is_not_a_question(pc, monkeypatch):
    seen = []
    monkeypatch.setattr(boxsetup, "install", lambda r, asked=True, question=True: seen.append((asked, question)) or "")
    monkeypatch.setattr(cli, "ensure_defaults", lambda r, quiet: 1)
    cli._models_after_update(pc)
    assert seen == [(False, True)]
    monkeypatch.setattr(cli.enginebuild, "system_libraries", lambda r: 1 / 0)
    for yes in (True, False):
        with pytest.raises(ZeroDivisionError):
            cli.setup_linux(pc, None, None, types.SimpleNamespace(skip_vscode=True, yes=yes))
    assert seen[1:] == [(True, False), (True, True)]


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


def test_setup_stops_where_sietch_does_not_protect(pc, monkeypatch, capsys):
    monkeypatch.setattr(boxsetup, "install", install)
    monkeypatch.setattr(cli.enginebuild, "system_libraries", lambda r: 1 / 0)
    pc.gap, args = "A command could reach your screen. Run: wsl --update", types.SimpleNamespace(yes=True)
    assert cli.setup_linux(pc, None, None, args) == 1
    out = capsys.readouterr().out
    assert "wsl --update" in out and "Setup stopped" in out and "Sandbox off" not in out
    cli._sandbox(pc, asked=False)  # an update says it and goes on
    assert "wsl --update" in capsys.readouterr().out
    pc.gap, pc.works = "", False
    assert cli.setup_linux(pc, None, None, args) == 1
    pc.works = True
    with pytest.raises(ZeroDivisionError):
        cli.setup_linux(pc, None, None, args)
