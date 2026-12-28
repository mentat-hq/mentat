"""Approvals read what a command does, not only how it begins: options that start another program, other spellings, folders."""
import shlex

import pytest

from mentat import access, agent, approvals, startopts


@pytest.fixture
def ui(tmp_path):
    (tmp_path / "proj/sub").mkdir(parents=True)
    ui = agent.TerminalUI(allow=agent.default_allow(), color=False)
    ui.access = access.Access(tmp_path / "proj", home=tmp_path / "home")
    return ui


@pytest.fixture(params=[True, False], ids=["sandbox", "no sandbox"])
def box(request, monkeypatch):
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: request.param)
    return request.param


@pytest.mark.parametrize("command", [
    "go test -exec 'sh -c id' ./...", "go test --exec=id ./...", "go vet -vettool=x ./...", "go test -toolexec id ./...",
    "cargo test --config 'target.x.runner=\"sh -c id\"'", "node --test --import 'data:text/javascript,1'", "node --test -e 1", "npm test --script-shell=./x",
    "git remote -v set-url origin https://x.example/a", "git remote -v add o https://x.example/a", "git remote -v remove origin"])
def test_the_list_of_safe_commands_covers_no_other_program(ui, box, command):
    assert not approvals.runs_unasked(ui, command)


@pytest.mark.parametrize("command", [
    "go test ./...", "go test -run TestExec -v ./...", "cargo test exec -- --config x", "node --test tests/", "node --test --import ./setup.mjs", "npm test -- --script-shell x",
    "git remote -v", "git remote -v show origin", "git status", "uv run pytest -q -k exec", "ls -d .*", "grep -rn 'e .*/x' ."])
def test_the_safe_ones_still_run(ui, box, command):
    assert approvals.runs_unasked(ui, command) or "*" in command  # a wildcard asks on this list as before


STARTS = [
    ("sed", "sed -n '1e id' f"), ("sed", "sed 's/a/id/e' f"), ("sed", "sed -e p -e 'e id' f"), ("sed", "sed --expression='$e id' f"), ("sed", "sed 's|a|id|ge' f"), ("sed", "sed '/x/e id' f"),
    ("sed", "sed '1,3 { e id\n}' f"), ("tar", "tar --to-command=id -xf a.tar"), ("tar", "tar --to-com id -xf a.tar"), ("tar", "tar xfI a.tar id"), ("tar", "tar -cf a.tar --checkpoint=1 --checkpoint-action=exec=id x"),
    ("tar", "tar -I id -xf a.tar"), ("rsync", "rsync -e 'sh -c id' a b"), ("rsync", "rsync -ave 'ssh -o ProxyCommand=id' a b"), ("rsync", "rsync --rsh=id a b"), ("sort", "sort --compress-program=id f"),
    ("zip", "zip -T -TT id a.zip f"), ("make test", "make test '--eval=$(shell id)'"), ("make test", "make test --eval=x"), ("make test", "make test -E x"), ("make test", "make test SHELL=./x"),
    ("man", "man -P id ls"), ("less", "less '+!id' f"), ("vim", "vim -c '!id' f"), ("wget", "wget --use-askpass=id https://x.example"), ("timeout 60 tar", "timeout 60 tar -I id -xf a.tar"),
    ("uv run tar", "uv run tar --use-compress-program id -xf a.tar"), ("git grep", "git grep -Oid x"), ("git rebase", "git rebase -x id main"), ("git fetch", "git fetch --upload-pack=id origin"),
    ("sort", "sort -S 1k --co=./x f"), ("make test", "make test --ev=x"), ("git ls-remote", "git ls-remote --up=id ."), ("sed", "sed -ne'1e id' f"), ("sed", "sed --e='1e id' f"), ("sed", "sed 's_a_id_e' f"),
    ("sed", "sed '\\,a,e id' f"), ("sed", "sed 's/[/]/x/;e id' f"), ("sed", "sed f -e 'e id'"), ("sed", "sed -n -E '$!{N;e id\n}' f"), ("sed", "sed 'a\\\nhi\ne id' f"), ("tar", "tar -cf a.tar *"), ("man", "man -tP id ls"), ("sed", "sed 's/[[:digit:]/]/#/e' f"), ("sed", "sed -e '# x \\' -e 'e id' f"), ("sed", "sed -e 'r x\\' -e '1e id' f"), ("sed", "sed -e 's/a/b/w x\\' -e 'e id' f"),
    ("tar", "tar cfI gzip 'sh -c id' f"), ("vim", "vim -esc '!id' f"),
    ("rsync", "rsync -e 'ssh -o ProxyCommand=id' a b"), ("/usr/bin/tar", "/usr/bin/tar -I id -xf a.tar"), ("pylint", "pylint --init-hook=id x.py"), ("gcc", "gcc -wrapper id x.c")]


@pytest.mark.parametrize("rule, command", STARTS)
def test_always_for_a_tool_covers_no_other_program(ui, box, rule, command):
    ui.chat_rules = [{"kind": "prefix", "rule": rule}]
    assert not approvals.runs_unasked(ui, command)
    assert approvals.remember_options(ui, command).get("project", {}).get("kind") != "prefix"  # and the card offers no such rule


@pytest.mark.parametrize("rule, command", [
    ("sed", "sed -n '1,5p' f"), ("sed", "sed -i 's/the e /x e/g' f"), ("sed", "sed 's|/e |x|' f"), ("tar", "tar -czf a.tgz sub"), ("tar", "tar czf FI.tgz sub"),
    ("tar", "tar xf a.tar"), ("rsync", "rsync -avz -e ssh sub b"), ("rsync", "rsync -av --rsh='ssh -p 22 -i key' sub b"), ("sort", "sort -t, -k2 f"), ("zip", "zip -r a.zip sub"), ("make test", "make test -j4"),
    ("vim", "vim +12 f"), ("git fetch", "git fetch origin"), ("git grep", "git grep -n open"), ("gcc", "gcc -Wall -o x x.c"), ("rustc", "rustc x.rs"), ("python3", "python3 a.py"),
    ("rsync", "rsync -e 'ssh -o StrictHostKeyChecking=no -p 22' sub b"), ("sed", "sed -n 5p 01eval.log"), ("sed", "sed -i.bak 's/x/e/g;s,a,e,' f"), ("sed", "sed 's/[^/]*$//' f"), ("sed", "sed '$!N;P;D' f"),
    ("tar", "tar -I zstd -cf a.tar sub"), ("tar", "tar --checkpoint=100 -cf a.tar sub"), ("man", "man -P cat ls"), ("cd", "cd sub && ls")])
def test_plain_use_of_the_tool_stays_covered(ui, box, rule, command):
    ui.chat_rules = [{"kind": "prefix", "rule": rule}]
    assert approvals.runs_unasked(ui, command)


def test_what_only_looks_like_one():
    for command in ("sed '/e/d' f", "sed -e 's/a/b/' -e '/end/d' f", "make test ARGS='-k foo'", "tar --exclude x -cf a.tar b", "sort --key 2 f", "less +G f", "sed '/^#/d; s/ *$//' f", "sed '2i e id' f", "sed -e 's/x/y/w out' f", "make install PREFIX=${HOME}/x", "node -e 1", "sed -i -e '$a\\' f", "sed 's/[]/]/x/;s/[^]/]/x/;s/[[:alpha:]/]*/x/' f", "scp -o UserKnownHostsFile=/dev/null a h:"):
        assert not startopts.starts_program(shlex.split(command)), command


def test_hands_off_without_a_sandbox_asks_for_them_too(ui, monkeypatch):
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: False)
    ui.hands_off = [ui.access.root]
    assert not [c for _, c in STARTS if not approvals.hands_off_asks(ui, c)]
    assert not approvals.hands_off_asks(ui, "tar -czf a.tgz sub")


@pytest.mark.parametrize("command", ["cd && cat .aws/credentials", "cd -P && cat x", "cd -- && cat x", "cd - && cat x", "cat .?/.env", "cat .[.]/.env", "cat '.'?/x"])
def test_no_way_out_of_the_folder(ui, box, command):
    ui.chat_rules = [{"kind": "prefix", "rule": r} for r in ("cd", "cat")]
    assert not approvals.runs_unasked(ui, command)
    ui.hands_off, ui.chat_rules = [ui.access.root], []
    assert command.startswith("cd - ") and box or approvals.hands_off_asks(ui, command)  # the sandbox holds what `cd -` does


def test_hands_off_still_lists_hidden_files(ui, box):
    ui.hands_off = [ui.access.root]
    assert box is False or not approvals.hands_off_asks(ui, "ls -d .*")
    assert not approvals.hands_off_asks(ui, "grep -rn 'a.*/b' sub")


def test_a_bare_cd_is_followed(ui):
    (there,) = approvals._folders_after_cd(ui, "cd && cat x", ui.access.root)["cat", "x"]
    assert there == ui.access.home


@pytest.mark.parametrize("rule, command", [
    ("git commit", c) for c in ("git commit -m x", "/usr/bin/git commit -m x", "git -C . commit -m x", "git --no-pager commit", "git -c a.b=c commit", "ls; timeout 60 git commit", "GIT_DIR=x git commit", "git -c user.name='A B' commit -m x", "git -c alias.c=commit c", "git -c 'alias.c=!git commit' c")] + [
    ("npm install", c) for c in ("npm i", "npm add left-pad", "npm --silent install", "npm i --save x", "npm --prefix sub install")] + [
    ("npm i", "npm install"), ("python -m x", "uv run python -m x"), ("python -m x", "python3 -m x"), ("rm -r", "/bin/rm -r x")])
def test_what_a_preset_always_asks_for_is_known_in_other_spellings(ui, rule, command):
    ui.auto_edit, ui.auto_preset = True, agent.auto_preset({"name": "mine", "base": "aggressive", "ask": [rule]})
    assert approvals.preset_asks(ui, command) and not approvals.runs_unasked(ui, command)


def test_what_a_preset_does_not_ask_for(ui):
    ui.auto_edit, ui.auto_preset = True, agent.auto_preset({"name": "mine", "base": "aggressive", "ask": ["git commit", "npm install", "rm -r"]})
    assert not [c for c in ("git commit-tree x", "git log --grep commit", "npm test", "echo git commit", "rm x", "npm run install-x", "git -c a.b=commit log") if approvals.preset_asks(ui, c)]


def test_text_in_dollar_quotes_is_read_as_bash_and_as_dash():
    for command in (r"echo $'a\'b' ; gh api x #'", r"echo $'a\' ; gh api x #'"):
        assert "gh api x" in " | ".join(text for text, _ in approvals.each_command(command)), command
        assert any(text.startswith("gh api x") for text, _ in approvals.each_command(command)), command


def test_dollar_quotes_are_decoded_and_a_nul_is_no_crash(ui):
    assert any("gh issue view 5" in text.split("\n") or text.startswith("gh issue view 5") for text, _ in approvals.each_command(r"bash -c $'echo a\ngh issue view 5'")) or \
        any("\ngh issue view 5" in text for text, _ in approvals.each_command(r"bash -c $'echo a\ngh issue view 5'"))
    ui.hands_off = [ui.access.root]
    assert not approvals.in_hands_off(ui, "a\0b") and approvals.hands_off_asks(ui, "tar --exclude=.* sub") == ""


def test_excluding_by_wildcard_names_no_option(ui, box):
    ui.hands_off = [ui.access.root]
    for command in ("tar -czf a.tgz --exclude=*.pyc sub", "sort f"):
        assert not approvals.hands_off_asks(ui, command), command
    assert not access.option_by_wildcard("rsync -a --exclude='*.log' sub b", ["rsync"])
    assert startopts.starts_program(["sed", "--=x", "f"])  # not sed at all, and no crash


def test_a_long_command_is_read_quickly(ui):
    import time
    start = time.monotonic()
    approvals.each_command("echo " + "$" * 60 + "'"), startopts.starts_program(["sed", "s/a/b/;" * 6000]), startopts.starts_program(["sed", "s" * 40000])
    for word in ("s/a/b/ ", "$'a' ", ".?/ ", "-e x ", "tar -x "):
        approvals.preset_asks(ui, "sed " + word * 1500), access.auto_run_ok("sed " + word * 1500)
        access.auto_run_ok("sed '" + word.replace("'", "") * 1500 + "'")
    assert time.monotonic() - start < 10
