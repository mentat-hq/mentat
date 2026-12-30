"""What the terminal suggests while a command is typed (src/mentat/suggest.py)."""
import json
import os
import re
import subprocess
import time

import pytest

from mentat import completions, suggest


@pytest.fixture
def shop(tmp_path):
    git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=tmp_path / "shop", check=True, capture_output=True)
    (tmp_path / "shop/web/src").mkdir(parents=True)
    git("init", "-q", "-b", "main"), git("commit", "-q", "--allow-empty", "-m", "x"), git("branch", "old"), git("pack-refs", "--all"), git("switch", "-q", "-c", "feature/voucher")
    (tmp_path / "shop/web/package.json").write_text(json.dumps({"scripts": {"test": "vitest", "test:ui": "x" * 900, "bad name": "x", "$(id)": "x", "n": 1}}))
    (tmp_path / "shop/Makefile").write_text("X := $(shell touch ran)\nVAR = a: b\n.PHONY: all\nall: build\nbuild clean:: x\n\techo no: y\n%.o: %.c\n$(X): z\n")
    return tmp_path / "shop"


# One line for each: what is typed, and a row that has to be among the first eight.
EVERYDAY = """git ch>eckout |git co>mmit |git sw>itch |git st>atus |git stash p>op |git commit --am>end |git commit -m x --am>end |git log --onel>ine |git diff --stag>ed
git push --force-w>ith-lease |git push -u>|git add -A>|git add ->p |git rebase --cont>inue |git rebase --ab>ort |git branch ->d |git reset --h>ard |git remote a>dd |git clone --dep>th
git switch >main |git checkout >main |git merge ma>in |git switch f>eature/voucher |git worktree a>dd |git tag ->a |git fetch --pr>une |git pull --re>base
npm in>stall |npm r>un |npm install --save-d>ev |docker p>s |docker ru>n |docker run --r>m |docker compose u>p |docker logs ->f |docker bu>ild |docker im>age |cargo b>uild |cargo te>st
pip in>stall |pip install ->r |uv s>ync |uv r>un |uv run --g>roup |pytest --col>or |ruff c>heck |kubectl g>et |kubectl de>scribe |gh p>r |gh pr cr>eate |gh pr ch>eckout |systemctl st>atus
make b>uild |make >all |curl --head>|python -m x --v>|terraform pl>an |yarn a>dd |pnpm i>nstall |go b>uild |go te>st |helm in>stall |brew in>stall """


def test_everyday_commands_are_right_and_quick(shop):
    wrong, took = [], []
    for line, text in (x.split(">") for x in re.split(r"[|\n]", EVERYDAY) if not x.endswith(">")):
        at = time.perf_counter()
        got = [r[0].strip() for r in suggest.rows(line, shop)[:8]]
        took.append(time.perf_counter() - at)
        if text.strip() not in got:
            wrong.append((line, text, got))
    assert not wrong and len(took) > 50 and sorted(took)[-3] < 0.05


def test_your_branches_scripts_and_targets(shop):
    assert [r[1] for r in suggest.rows("git switch ", shop)][:3] == ["main", "old", "feature/voucher"]
    assert suggest.rows("git switch fea", shop) == [("ture/voucher ", "feature/voucher", "current")]
    assert [r[0] for r in suggest.rows("npm run ", shop / "web/src", shop)] == ["test ", "test:ui "]  # one that a shell could read as more isn't offered
    assert [r[1] for r in suggest.rows("make ", shop) if r[1] in ("X", "VAR", "all", "build", "clean", "echo", "no")] == ["all", "build", "clean"]
    assert not (shop / "ran").exists()
    subprocess.run(["git", "worktree", "add", "-q", "../copy", "old"], cwd=shop, check=True, capture_output=True)
    assert {r[1] for r in suggest.rows("git merge ", shop.parent / "copy")} >= {"main", "old", "feature/voucher"}
    assert not [r for r in suggest.rows("git switch ") if r[1] == "main"]


def test_odd_files_in_a_project(shop):
    heads = shop / ".git/refs/heads"
    (heads / "--force").write_text("x"), (heads / "x.lock").write_text(""), (shop / "web/package.json").write_text('{"scripts": {"--prefix": "x", "a": "x"}}')
    assert "--force" not in str(suggest.rows("git push origin ", shop)) and [r[1] for r in suggest.rows("npm run ", shop / "web", shop)] == ["a"]
    assert suggest.rows("npm run ", shop / "web/src", shop / "web/src") == []  # not from above what was opened
    at = time.perf_counter()
    (shop / "Makefile").write_text(" " * 500_000 + "\n" + "a " * 200_000 + ": x\nfine: a\n")
    assert ("fine ", "fine", "") in suggest.rows("make ", shop) and time.perf_counter() - at < 1
    (shop / "Makefile").write_text("# TODO: later\nfine: a\n")
    assert [r[1] for r in suggest.rows("make ", shop) if not r[1].startswith("-")] == ["fine"]
    (shop / "Makefile").unlink(), (shop / "Makefile").mkdir()
    was = len(os.listdir("/proc/self/fd"))
    assert [suggest.rows("make ", shop) for _ in range(9)] == [[]] * 9 and len(os.listdir("/proc/self/fd")) == was
    (shop / "Makefile").rmdir(), os.mkfifo(shop / "Makefile")
    assert suggest.rows("make ", shop) == [] and time.perf_counter() - at < 1
    (shop.parent / "other/deep").mkdir(parents=True), (shop.parent / "other/k3y").write_text("x"), heads.rename(shop / "was"), heads.symlink_to(shop.parent / "other")
    assert "k3y" not in str(suggest.rows("git switch ", shop)) and "old" in str(suggest.rows("git switch ", shop))


def test_stashes_remotes_tags_worktrees_and_changed_files(shop):
    git = lambda *a, at=shop: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=at, check=True, capture_output=True)
    typed = lambda line, at=shop: [r[0].strip() for r in suggest.rows(line, at, shop)]
    for name in ("same.py", "edit.py", "gone.py", "web/src/a.ts", "two words", "touched.py"):
        (shop / name).write_text("one\n")
    git("add", "."), git("commit", "-qm", "files"), git("tag", "v1"), git("remote", "add", "origin", "https://git.example.com/a/b"), git("remote", "add", "fork", "x")
    git("update-ref", "refs/remotes/origin/later", "HEAD")
    for n in ("first", "sec\x1bond"):
        (shop / "edit.py").write_text(n), git("stash", "push", "-m", n)
    assert suggest.rows("git stash pop ", shop) == [("0 ", "0", "On feature/voucher: sec\x1bond".replace("\x1b", "")), ("1 ", "1", "On feature/voucher: first")]
    assert typed("git push ") == ["origin", "fork"] and typed("git push origin feat") == ["ure/voucher"]
    assert "v1" in typed("git checkout ") and "origin/later" in typed("git merge ") and "origin/later" not in typed("git switch ")
    git("worktree", "add", "-q", "../copy", "old")
    assert suggest.rows("git worktree remove ", shop) == [("../copy ", "../copy", "old")]
    assert typed("git stash drop ", shop.parent / "copy") == ["0", "1"] and typed("git add ") == []
    for version in ("2", "4"):
        git("update-index", "--index-version", version)
        (shop / "edit.py").write_text("two\n"), (shop / "gone.py").unlink(), (shop / "web/src/a.ts").write_text("longer\n"), (shop / "two words").write_text("x"), (shop / "new.py").write_text("x")
        os.utime(shop / "web/src/a.ts", (9e9, 9e9)), os.utime(shop / "touched.py", (8e9, 8e9))
        assert [r[1:] for r in suggest.rows("git add ", shop) if r[1] != "."] == [("web/src/a.ts", "changed"), ("edit.py", "changed"), ("gone.py", "deleted")]
        assert typed("git restore a", shop / "web/src") == [".ts"] and typed("git diff ../../e", shop / "web/src") == ["dit.py"]
        git("checkout", "--", ".")
    index = (shop / ".git/index").read_bytes()
    for broken in (b"", index[:100], index[:-60], b"DIRC" + b"\xff" * 90):
        (shop / ".git/index").write_bytes(broken)
        typed("git add ")


def test_the_most_used_come_first_and_a_big_project_is_quick(tmp_path):
    assert [r[1] for r in suggest.rows("git ")][:5] == ["status", "add", "commit", "diff", "push"] and [r[1] for r in suggest.rows("gh pr ")][:3] == ["create", "view", "list"]
    for path, first in suggest.FIRST.items():
        assert {r[1] for r in suggest.rows(path + " ")} >= set(first)
    (tmp_path / "src").mkdir()
    for n in range(8000):
        (tmp_path / f"src/{n}.py").write_text(str(n))
    subprocess.run("git init -q && git add . && touch src/*", shell=True, cwd=tmp_path, check=True, capture_output=True)
    (tmp_path / "src/7.py").write_text("changed")
    at = time.perf_counter()
    assert ("src/7.py ", "src/7.py", "changed") in suggest.rows("git add ", tmp_path) and time.perf_counter() - at < 1   # about 0.1 s


def test_a_file_that_leads_elsewhere_is_not_read(shop):
    (shop.parent / "secret").write_text("k3y: x\n")
    (shop / "Makefile").unlink(), (shop / "Makefile").symlink_to(shop.parent / "secret")
    assert suggest.rows("make ", shop) == []


@pytest.mark.parametrize("line", ["", "git", " ", "./git ch", "X=1 git ch", "nosuchtool a", "git commit -m 'x --am", 'git "ch', "git log | gi", "git a; git ch", "git $(ch", "git `ch", "a && git ch",
                                  "git \\ch", "git ch\n", "git switch ~", "sudo ap", "git commit -m ", "git log > a"])
def test_nothing_where_it_is_not_sure(line, shop):
    assert suggest.rows(line, shop) == []


def test_whatever_the_lists_hold_a_row_only_adds_plain_letters(monkeypatch):
    bad = ["ab\nrm", "ab;x", "ab x", "ab$(x)", "ab`", "ab\x1b", "ab'", "ab\u202e", "ab*"]
    monkeypatch.setattr(completions, "tool", lambda name: {"n": ["t"], "s": [{"n": [b]} for b in [*bad, "abc"]], "o": [{"n": ["--ab" + b, "--abd"], "q": ";"} for b in bad], "a": [{"v": [[b] for b in bad]}]})
    assert suggest.rows("t ab") == [("c ", "abc", "")] and suggest.rows("t --ab") == []


def test_every_tool_gives_rows_that_go_on_with_what_is_typed():
    for name in list(completions.index())[::9]:
        for word in ("", "-", "--", "s"):
            for text, shown, _ in suggest.rows(f"{name} {word}"):
                assert re.fullmatch(r"[\w./:@%+,-]+[ =]?", text, re.ASCII) and word in shown
