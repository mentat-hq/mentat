"""gh's words are read as gh reads them (guard/ghwords.py)."""
import subprocess

import pytest

from mentat import approvals, outside
from mentat.guard import ghwords, typed


@pytest.mark.parametrize("words, names, options", [
    ("pr close 5 -d", "pr close 5", [("-d", "")]), ("pr close 5 -c -d", "pr close 5", [("-c", "-d")]), ("pr close 5 -cdone", "pr close 5", [("-c", "done")]), ("pr close -dc -x 5", "pr close 5", [("-d", ""), ("-c", "-x")]),
    ("pr -d 5 close", "pr close 5", [("-d", "")]), ("-R a/b issue -t x new -b y", "issue create", [("-R", "a/b"), ("-t", "x"), ("-b", "y")]), ("-Ra/b pr view -c 3", "pr view 3", [("-R", "a/b"), ("-c", "")]),
    ("pr create -dF=b.md --title=-f --draft=false", "pr create", [("-d", ""), ("-F", "b.md"), ("--title", "-f"), ("--draft", "false")]), ("pr review 5 --comment -b x", "pr review 5", [("--comment", ""), ("-b", "x")]),
    ("issue comment 5 --comment", "issue comment 5", [("--comment", "")]), ("--silent repos/a/b api -X DELETE", "api repos/a/b", [("--silent", ""), ("-X", "DELETE")]), ("issue create -- -t x", "issue create -t x", []),
    ("issue -b view create", "issue create", [("-b", "view")]), ("", "", []), ("-h view issue create", "issue create view", [("-h", "")])])
def test_what_gh_reads(words, names, options):
    got, found = ghwords.read(words.split())
    assert (" ".join(got), [o[:2] for o in found]) == (names, options)


def test_gh_passes_over_an_empty_word(tmp_path):
    (tmp_path / "gh").write_text("#!/bin/sh\nexit 0\n")
    (tmp_path / "gh").chmod(0o755)
    for command in ('gh pr "" close -d', 'gh repo "" delete --yes', 'gh "" release "" delete v1', 'gh pr close 5 -c "" -d'):
        words = [w.strip('"') for w in command.split()[1:]]
        assert approvals.push_overwrites(command), command
        assert subprocess.run([str(approvals._GUARD / "gh"), *words], env={"PATH": f"{tmp_path}:/usr/bin:/bin"}, capture_output=True).returncode == 77, command


@pytest.mark.parametrize("command, asks", [("gh pr close 5 -cdone", False), ("gh pr close 5 -c -d", False), ("gh pr close 5 --comment --delete-branch", False), ("gh pr close 5 --delete-branch=false", False),
                                           ("gh pr close 5 -c -x -d", True), ("gh pr close -dc x 5", True), ("gh pr close 5 -cx --delete-branch", True), ("if true; then /usr/bin/gh pr -R a/b close -d 5; fi", True),
                                           ("bash -c 'gh pr close 5 -d'", True), ("gh release -n - create v1", True)])
def test_a_text_is_no_option(command, asks, tmp_path):
    assert bool(approvals.push_overwrites(command)) is asks
    if command.startswith("gh pr"):  # the guard in the sandbox says the same
        (tmp_path / "gh").write_text("#!/bin/sh\nexit 0\n")
        (tmp_path / "gh").chmod(0o755)
        r = subprocess.run([str(approvals._GUARD / "gh"), *command.split()[1:]], env={"PATH": f"{tmp_path}:/usr/bin:/bin"}, capture_output=True)
        assert (r.returncode == 77) is asks


def test_what_changes_github_is_no_reading():
    for words in ("issue -b view create", "pr -b list comment 5", "issue -t list create -R a/b"):
        assert outside._gh_writes(words.split(), "gh " + words), words
    assert not outside._gh_writes("issue -R create list".split(), "gh issue -R create list")


def test_the_terminal_keeps_a_text_that_looks_like_an_option(tmp_path):
    ask = lambda *a: "one\0two\x01" if a[0] == "log" else ""
    (tmp_path / "b.md").write_text("text")
    for words in (["pr", "create", "-t", "-f", "-b", "x"], ["issue", "create", "-t", "-F", "-b", "x"], ["pr", "create", "-t", "", "-b", "-df"]):
        assert typed.texts(words, "br", ask) == words
    assert typed.texts(["pr", "create", "-df", "-B", "-x", "-l", ""], "br", ask) == ["pr", "create", "--title=one", "--body=two", "-d", "-B", "-x", "-l", ""]
    assert typed.texts(["issue", "comment", "5", "-F", str(tmp_path / "b.md"), "-R", "a/b"], "br", ask) == ["issue", "comment", "5", "--body=text", "-R", "a/b"]
