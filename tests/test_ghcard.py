"""The card for a typed `gh` command that changes GitHub (ghcard.py): what it shows is what goes out."""
import json
import re
import shlex

import pytest
from test_signin import git, place, real  # noqa: F401  (place is a fixture)
from test_typedgh import OURS
from test_typedgit import page, shop  # noqa: F401  (fixtures)
from test_webhost import until

from mentat import ghcard, sites, typedgh

PR = {"number": 12, "title": "Vouchers", "state": "OPEN", "url": f"https://{OURS}/pull/12", "headRefName": "voucher", "headRefOid": "4e5fd94" + "0" * 33, "baseRefName": "main", "isCrossRepository": False,
      "commits": [{}, {}], "statusCheckRollup": [{"name": "a", "conclusion": "FAILURE", "startedAt": "1"}, {"name": "a", "conclusion": "SUCCESS", "startedAt": "2"}, {"context": "b", "state": "SUCCESS"}]}


def look(typed, **more):
    asked = []

    def read(*words):
        asked.append(typedgh.fenced([*words], OURS, None, "topic"))
        return {"defaultBranchRef": {"name": "main"}} if words[0] == "repo" else {**PR, **({"url": f"https://{OURS}/issues/12"} if words[0] == "issue" else {}), **more}

    words = typed if isinstance(typed, list) else shlex.split(typed)
    assert ghcard.command(words)
    card = ghcard.look(words, OURS, "topic", read)
    return card, "".join(x if isinstance(x, str) else f"`{x[0]}`" for x in card.shows["say"]).replace(OURS, "P"), asked


@pytest.mark.parametrize("typed, says, sends", [
    ("pr create -t T -b B", "Open a pull request in P, from `topic` into `main`?", "pr create --title=T --body=B --head=topic --base=main"),
    ("pr create -dt T --body=B -B dev -H me:x -l a,b -r=o/team", "Open a draft pull request in P, from `me:x` into `dev`?", "pr create --draft --title=T --body=B --base=dev --head=me:x --label=a --label=b --reviewer=o/team"),
    ("issue create -tT -b ''", "Open an issue in P?", "issue create --title=T --body="),
    ("pr comment -b hi", "Comment on pull request 12 in P?", "pr comment 12 --body=hi"),
    (f"pr -R me/app comment https://{OURS}/pull/12 -b hi", "Comment on pull request 12 in P?", "pr comment 12 --body=hi"),
    ("issue comment 12 -b --admin", "Comment on issue 12 in P?", "issue comment 12 --body=--admin"),
    ("pr merge 12 -sd", "Squash and merge pull request 12 into `main` in P, and delete its branch `voucher`?", f"pr merge 12 --squash --delete-branch --match-head-commit={PR['headRefOid']}"),
    ("pr merge '#12' --rebase --auto", "Rebase and merge pull request 12 into `main` in P once GitHub allows it, with all that is pushed until then?", f"pr merge 12 --rebase --auto --match-head-commit={PR['headRefOid']}"),
    ("pr close 12 -d -c no", "Close pull request 12 in P, and delete its branch `voucher`?", "pr close 12 --delete-branch --comment=no"),
    ("issue close 12 -r 'not planned'", "Close issue 12 in P as not planned?", "issue close 12 --reason=not planned"),
    ("pr ready", "Mark pull request 12 in P as ready for review?", "pr ready 12"),
    ("pr edit 12 -B dev -b x --add-label bug --remove-assignee me", "Change pull request 12 in P, so that it goes into `dev` and not `main`, and replace its text?", "pr edit 12 --base=dev --body=x --add-label=bug --remove-assignee=me"),
    ("issue edit 12 -b ''", "Change issue 12 in P, and take its text away?", "issue edit 12 --body=")])
def test_the_sentence_and_what_goes_out(typed, says, sends):
    card, said, _ = look(typed)
    assert said == says and sorted(card.words) == sorted([*re.split(r" (?=--|\d)", sends)[0].split(), *re.split(r" (?=--|\d)", sends)[1:], "-R", OURS])
    assert card.shows["red"] == ("merge" in card.words or "--delete-branch" in card.words)


def test_reopen_only_what_is_closed():
    assert look("pr reopen 12", state="CLOSED")[1] == "Reopen pull request 12 in P?"
    for typed, state in (("pr reopen 12", "OPEN"), ("pr merge 12 -s", "MERGED"), ("issue close 12", "CLOSED"), ("pr ready 12", "CLOSED")):
        with pytest.raises(typedgh.No, match="already"):
            look(typed, state=state)


@pytest.mark.parametrize("typed", [
    "pr create -t T -b B -H 'a into main?\n\nNothing else'", "pr create -t T -b B -B 'main in x'", "pr edit 12 -B 'a\u2028b'", f"pr create -t T -b B -H {'x' * 251}",
    "pr merge 12", "pr merge 12 -s -m", "pr merge 12 -s --admin", "pr merge 12 -s -t x", "pr merge 12 -sR other/x", "pr merge 12 13 -s", "-R other/x pr merge 12 -s", "pr merge 12 -s --auto=false", "pr merge 12 -s --match-head-commit x",
    "pr merge https://github.com/other/x/pull/1 -s", "pr merge https:/other/x/pull/1 -s", "pr comment 12", "pr comment 12 -b ' '", "pr comment 12 --edit-last -b x", "pr comment 12 -F /etc/passwd", "pr comment 12 -b x --web", "pr comment 12 -b x --",
    "pr create", "pr create -t T", "pr create -b B", "pr create -t T -b B extra", "pr create -t T -b B --web", "pr create -t T -b B -T x", "pr create -t T -b B -p x", "pr create -t T -b B --recover x", "pr create -t ' ' -b B", "pr create -t 'a\nb' -b B",
    "pr create -t T -b B -l 'a\"b'", "pr create -t T -b B -l a,,b", "issue create -t T -b B -m x", "issue comment -b x", "issue close 12 -r duplicate", "pr edit 12", "pr edit 12 --add-project x", "pr edit 12 --title", "pr ready 12 --undo",
    f"pr edit 12 {'--add-label x ' * 21}"])
def test_no_card_for_what_it_cannot_show(typed):
    with pytest.raises(typedgh.No):
        look(typed)


@pytest.mark.parametrize("option", ["-b", "-t", "--add-label"])
def test_a_key_does_not_go_out(option):
    with pytest.raises(typedgh.No, match="key or password"):
        look(["pr", "edit", "12", option, "ghp_" + "aB3dE5gH7jK9mN1pQ3sT5vW7yZ9bC1dF3gH5"])


def test_a_password_on_a_long_line_does_not_go_out():
    secret = 'password = "' + "q8Zr2Lx0" + "Vn5Tc7Yb3Mw9Kd1P" + '"'
    with pytest.raises(typedgh.No, match="key or password"):
        look(["pr", "comment", "12", "-b", "x" * 5000 + " " + secret])
    card, said, _ = look(["pr", "comment", "12", "-b", "x" * 5000 + ' password = "your-password-goes-here-1"'])
    assert said == "Comment on pull request 12 in P?" and card.shows["body"].endswith('"your-password-goes-here-1"')


def test_which_command_it_is():
    assert [ghcard.command(x.split()) for x in ("pr merge 1", "-R a/b pr --repo=a/b merge", "pr -c close reopen 7", "-c pr close 7", "pr view 1", "pr", "")] == ["pr merge", "pr merge", "", "", "", "", ""]


def test_nothing_hides_in_a_text():
    card, *_ = look(["pr", "comment", "12", "-b", "a\u202eb\u200bc\u3164\U000e0041\x1b[1m\r\nd\re\tf"], title="x\u2066y")
    assert card.shows["body"] == "a<U+202E>b<U+200B>c<U+3164><U+E0041><U+001B>[1m\nd<U+000D>e\tf" and card.shows["of"] == "x<U+2066>y"
    assert "--body=a\u202eb\u200bc\u3164\U000e0041\x1b[1m\r\nd\re\tf" in card.words
    look(["pr", "comment", "12", "-b", "x\n" * 89])
    for long in ("x\n" * 90, "x" * 66 * 91, "\u6f22" * 33 * 91):
        with pytest.raises(typedgh.No, match="too long"):
            look(["pr", "comment", "12", "-b", long])


def test_the_state_of_a_merge():
    shows = look("pr merge 12 -s")[0].shows
    assert (shows["commits"], shows["checks"], shows["state"]) == ("2 commits, up to 4e5fd94", "2 of 2 checks passed", "good")
    assert look("pr merge 12 -s", statusCheckRollup=[{"name": "a", "status": "IN_PROGRESS", "conclusion": ""}, {"name": "b", "conclusion": "SKIPPED"}])[0].shows["checks"] == "1 of 2 checks passed, 1 not done"
    assert look("pr merge 12 -s", statusCheckRollup=[{"name": "a", "conclusion": "FAILURE"}])[0].shows["state"] == "bad"
    assert look("pr merge 12 -s", statusCheckRollup=[])[0].shows["checks"] == ""
    done = {"name": "a", "status": "COMPLETED", "conclusion": "SUCCESS", "startedAt": "2026-12-30T10:00:00Z"}
    for start in ("0001-01-01T00:00:00Z", "", None, "2026-12-30T10:00:00Z", "2026-12-30T11:00:00Z"):  # run again, and that run still waits
        again = {"name": "a", "status": "QUEUED", "conclusion": "", "startedAt": start}
        for runs in ([done, again], [again, done]):
            shows = look("pr merge 12 -s", statusCheckRollup=runs)[0].shows
            assert (shows["checks"], shows["state"]) == ("0 of 1 checks passed, 1 not done", "open"), start
    with pytest.raises(typedgh.No, match="another repository"):
        look("pr merge 12 -sd", isCrossRepository=True)
    with pytest.raises(typedgh.No, match="gh pr comment 12"):
        ghcard.look(["issue", "comment", "12", "-b", "x"], OURS, "", lambda *a: PR)


GH = f"""#!/bin/sh
echo "$*" >> "$HOME/ran"
case "$*" in "pr view"*) cat <<'E'
{json.dumps(PR)}
E
;; "repo view"*) echo '{{"defaultBranchRef": {{"name": "main"}}}}' ;; *--title=fail*) echo 'no such thing' >&2; exit 4 ;; *) echo "did it" ;; esac
"""


@pytest.fixture
def pane(shop, page, monkeypatch):  # noqa: F811
    page.host.terminal.shell.end(), until(lambda: not page.host.terminal.shell)
    monkeypatch.setattr(sites, "trusted", lambda a: [OURS]), monkeypatch.setattr(sites, "trusts", lambda a, x, git=False: x.lower() == f"https://{OURS}")
    (shop.home / ".local/bin/gh").write_text(GH), (shop.home / ".local/bin/gh").chmod(0o755)
    git(shop.proj, "remote", "set-url", "origin", f"https://{OURS}.git")
    n = page.text().count("mine> ")
    page.open(), until(lambda: page.text().count("mine> ") > n or page.text().endswith("mine> "))
    page.cards = lambda: [m for m in list(page.said) if m["type"] == "term_gh"]
    page.ran = lambda: [x for x in (shop.home / "ran").read_text().splitlines() if " view " not in x] if (shop.home / "ran").exists() else []
    return page


def answer(pane, command, yes=True):
    had, n = len(pane.text()), len(pane.cards())
    pane.keys(command + "; echo EN''D$?\r"), until(lambda: len(pane.cards()) > n)
    before = pane.ran()
    pane.send("push", yes=pane.cards()[-1]["id"] if yes else "")
    until(lambda: re.search(r"END\d", pane.text()[had:]))
    return pane.cards()[-1], pane.text()[had:], pane.ran()[len(before):]


@real
def test_a_typed_change_asks_and_then_runs(pane, shop):  # noqa: F811
    card, out, ran = answer(pane, "gh pr comment 12 -b 'hi there'", yes=False)
    assert card["body"] == "hi there" and card["of"] == "Vouchers" and "nothing sent" in out and "END1" in out and not ran, out
    card, out, ran = answer(pane, "printf 'a\\n\\n$x `y`\\n' > b.md; gh pr comment 12 --body-file b.md")
    assert card["body"] == "a\n\n$x `y`\n" and "did it" in out and "END0" in out and ran == ["pr comment 12 --body=a", "", "$x `y`", f" -R {OURS}"], out
    card, out, ran = answer(pane, "gh pr create --fill -l x")
    assert card["title"] == "v" and card["chips"] == [{"sign": "", "kind": "label", "text": "x"}] and ran == [f"pr create --title=v --body= --head=voucher --base=main --label=x -R {OURS}"], out
    git(shop.proj, "commit", "-qm", "w\n\nmore", "--allow-empty")
    card, out, ran = answer(pane, "gh pr create --fill --title fail")
    assert card["title"] == "fail" and card["body"] == "- v\n- w" and "no such thing" in out and "git push sends it" in out and "END4" in out, out
    assert not pane.host.busy()


@real
def test_one_card_for_each_enter_and_only_for_the_one_who_typed(pane, shop):  # noqa: F811
    (shop.proj / "loop.sh").write_text("for i in 1 2 3; do gh pr merge 12 -s; done; echo EN''D\n")
    had = len(pane.text())
    pane.keys("sh loop.sh\r"), until(lambda: pane.cards())
    pane.send("push", yes="made up"), until(lambda: "END" in pane.text()[had:])
    assert len(pane.cards()) == 1 and pane.text()[had:].count("just typed") == 2 and not pane.ran()
    out = pane.run("(sleep 0.3; gh pr merge 12 -s; echo EN''D) &", "END")
    assert "just typed" in out and len(pane.cards()) == 1 and not pane.ran(), out
    out = pane.run("gh pr merge 12 -s --admin; echo EN''D", "END")
    assert "own terminal" in out and len(pane.cards()) == 1 and not pane.ran(), out
    pane.keys("gh pr merge 12 -s; echo EN''D7\r"), until(lambda: len(pane.cards()) == 2)
    pane.keys("\x03"), until(lambda: not pane.host.terminal._push)
    pane.send("push", yes=pane.cards()[-1]["id"]), until(lambda: [m for m in pane.said if m["type"] == "term_note"])
    assert not pane.ran()
