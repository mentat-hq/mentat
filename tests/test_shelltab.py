"""Tab for mentat in bash, zsh and fish, in the shells themselves."""

import argparse
import os
import shutil
import subprocess

import pytest

from mentat import cli, settings, shelltab

LISTS = shelltab.table(cli.build_parser())
WANT = [
    ("mentat up", {"update"}),
    ("mentat update --", {"--back", "--notes", "--dry-run", "--ext-only", "--help"}),
    ("mentat update --b", {"--back"}),
    ("mentat setup --tier me", {"medium"}),
    ("mentat setup --tier medium --mo", {"--model"}),
    ("mentat setup --model update --ti", {"--tier"}),       # a value isn't a command
    ("mentat sietch ", {"on", "sites", "trust"}),
    ("mentat sietch sites ", {"list", "add", "remove"}),
    ("mentat sietch --every trust ", {"on", "off"}),
    ("mentat config th", {"theme"}),
    ("mentat config theme ", {"dark", "light", "computer"}),
    ("mentat config notify ", {"on", "off"}),
    ("mentat --prof", {"--profile"}),
    ("mentat --profile s", {"sysops", "stats"}),
    ("mentat --plan -m x --profile u", {"ux"}),
    ("mentat doctor ", set()),
    ("mentat engine get ", set()),
    ("mentat chart lots", {"lots.csv"}),
    ("mentat look at lots", {"lots.csv"}),                  # a task: files, as without mentat's own
    ("mentat lots", {"lots.csv"}),
    ("mentat web --dir sub", {"sub"}),
]
BASH = """. "$1"
COMP_WORDS=($2); [[ $2 == *' ' ]] && COMP_WORDS+=(''); COMP_CWORD=$((${#COMP_WORDS[@]} - 1))
compopt() { :; }
_mentat; printf '%s\\n' "${COMPREPLY[@]}" """
# zsh completes only on a terminal, so what it would offer is caught here
ZSH = """. "$1"
_describe() { local a got=1; for a in "${(@P)2}"; do [[ $a == ${words[CURRENT]}* ]] && got=0 && print -r -- ${a%%:*}; done; return $got }
_files() { [[ $1 == -/ ]] && print -l -- ${words[CURRENT]}*(/N) || print -l -- ${words[CURRENT]}*(N) }
words=(${=2}); [[ $2 == *' ' ]] && words+=(''); CURRENT=$#words
_mentat"""


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "lots.csv").write_text("a\n1\n")
    (tmp_path / "sub").mkdir()
    return tmp_path


def _offered(shell: str, typed: str, folder) -> set:
    file = folder / "tab"
    file.write_text(getattr(shelltab, shell)(LISTS))
    how = {"bash": ["bash", "--norc", "-c", BASH, "x"], "zsh": ["zsh", "-f", "-c", ZSH, "x"], "fish": ["fish", "--no-config", "-c", "source $argv[1]; complete -C $argv[2]"]}
    ran = subprocess.run([*how[shell], str(file), typed], cwd=folder, capture_output=True, text=True, timeout=30)
    assert not ran.stderr, ran.stderr
    return {line.split("\t")[0].rstrip("/") for line in ran.stdout.splitlines() if line}


@pytest.mark.parametrize("shell", ["bash", "zsh", "fish"])
def test_the_shell_offers_what_fits(shell, folder):
    if not shutil.which(shell):
        pytest.skip(f"no {shell} here")
    assert {typed: _offered(shell, typed, folder) for typed, _ in WANT} == dict(WANT)


def test_a_value_with_a_space_goes_in_quoted(folder):
    assert _offered("bash", "mentat config historyKeep 9", folder) == {"90\\ days"}


def test_every_command_and_setting_is_in_it():
    sub = next(a for a in cli.build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    shown = {word for word, _ in LISTS[""]}
    assert shown == set(sub.choices) - {cli.CHAT} and {word for word, _ in LISTS["config"]} == set(settings.TABLE)
    assert not [about for fits in LISTS.values() for _, about in fits if "%(" in about or "\n" in about]


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    for name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "ZDOTDIR", "BASH_COMPLETION_USER_DIR", "SUDO_USER"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("SHELL", "/usr/bin/zsh")
    monkeypatch.setattr(shelltab.shutil, "which", lambda name: f"/usr/bin/{name}")
    return tmp_path


def test_only_setup_adds_a_line_for_zsh_and_uninstall_takes_it_back(home):
    rc, parser = home / ".zshrc", cli.build_parser()
    rc.write_bytes(b"alias a=b\nx=\xff")
    assert shelltab.install(parser, setup=False) == "" and rc.read_bytes() == b"alias a=b\nx=\xff"
    assert "(zsh)" in shelltab.install(parser, setup=True) and "(zsh)" in shelltab.install(parser, setup=True)
    assert rc.read_bytes().count(b"Tab for mentat") == 1 and rc.read_bytes().startswith(b"alias a=b\nx=\xff\n")
    rc.write_bytes(rc.read_bytes() + b"# " + shelltab._line().encode() + b"\nalias keep=me\n")
    assert len(shelltab.remove()) == 4 and rc.read_bytes().endswith(b"Tab for mentat\nalias keep=me\n")
    rc.write_bytes(b"\n".join(rc.read_bytes().split(b"\n")[:2]) + b"\n")
    assert rc.read_bytes() == b"alias a=b\nx=\xff\n" and shelltab.remove() == []


def test_zshrc_keeps_bytes_and_symlink(home):
    dot, rc, parser = home / "dotfiles" / "zshrc", home / ".zshrc", cli.build_parser()
    dot.parent.mkdir()
    rc.symlink_to(dot)
    line = shelltab._line().encode()
    body = b"alias a=b\r\nprintf 'hi\rbye'\r\n"
    dot.write_bytes(body)
    assert "(zsh)" in shelltab.install(parser, setup=True)
    assert rc.is_symlink() and rc.read_bytes() == body + line + b"\n"
    assert len(shelltab.remove()) == 4
    assert rc.is_symlink() and dot.read_bytes() == body
    dot.write_bytes(b"alias a=b\r\n" + line + b"\r\nprintf 'hi\rbye'\r\n")
    assert "(zsh)" in shelltab.install(parser, setup=True) and dot.read_bytes().count(line) == 1
    assert len(shelltab.remove()) == 4 and dot.read_bytes() == b"alias a=b\r\nprintf 'hi\rbye'\r\n"
    dot.write_bytes(b"s='\r" + line + b"\r'\r")
    assert "(zsh)" in shelltab.install(parser, setup=True)
    assert dot.read_bytes() == b"s='\r" + line + b"\r'\r\n" + line + b"\n"
    assert len(shelltab.remove()) == 4 and dot.read_bytes() == b"s='\r" + line + b"\r'\r\n"


def test_their_own_file_stays(home, monkeypatch):
    monkeypatch.setenv("SHELL", "/bin/bash")
    own = home / ".local/share/bash-completion/completions/mentat"
    own.parent.mkdir(parents=True)
    own.write_text("complete -W mine mentat\n")
    assert shelltab.install(cli.build_parser(), setup=True) == ""
    shelltab.remove()
    assert own.read_text() == "complete -W mine mentat\n"
    own.unlink()
    monkeypatch.setattr(shelltab, "BASH_READS", home / "none")
    assert shelltab.install(cli.build_parser(), setup=True) == "" and shelltab._ours(own)
    monkeypatch.setattr(shelltab, "BASH_READS", home)
    assert "(bash)" in shelltab.install(cli.build_parser(), setup=True)


def test_nothing_for_root_by_sudo(home, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setenv("SUDO_USER", "me")
    (home / ".zshrc").write_text("")
    assert shelltab.install(cli.build_parser(), setup=True) == "" and not (home / ".zshrc").read_text()
    monkeypatch.delenv("SUDO_USER")
    (home / ".zshrc").unlink()
    assert shelltab.install(cli.build_parser(), setup=True) == "" and not (home / ".zshrc").exists()
